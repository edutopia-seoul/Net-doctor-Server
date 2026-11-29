import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text

from app import main
from app.link_layer import LinkCounters, LinkLayerMetrics
from app.models import Measurement
from app.network_layers import analyze_network_layers
from app.network_layers_v1_1 import analyze_network_layers_v1_1
from app.schemas import MeasurementIn
from app.scoring import calculate_score, load_score_config
from app.rule_engine import diagnose
from app.config import settings
from test_throughput_schema import api_database, HEADERS


FULL = json.loads((Path(__file__).parent / "fixtures/link_layer_full.json").read_text())
LINK = FULL["metrics"]["link_layer"]


def analysis(link):
    raw = copy.deepcopy(FULL)
    raw["metrics"]["link_layer"] = link
    return analyze_network_layers_v1_1(raw, {"triggered_rules": [], "severity": "normal"})


def test_complete_contract_and_deployed_openapi_models():
    result = MeasurementIn.model_validate(FULL)
    assert result.metrics.link_layer.counters_delta.rx_errors == 0
    schemas = main.app.openapi()["components"]["schemas"]
    assert "link_layer" in schemas["Metrics"]["properties"]
    assert set(schemas["LinkLayerMetrics"]["properties"]) == set(LINK)
    assert schemas["LinkLayerMetrics"]["additionalProperties"] is False
    assert set(schemas["LinkCounters"]["properties"]) == set(LINK["counters_before"])


@pytest.mark.parametrize("field,value", [
    ("rx_packets", -1), ("rx_errors", -1), ("rx_dropped", -1), ("tx_packets", -1), ("tx_errors", -1), ("tx_dropped", -1),
    ("rx_packets", 1.2), ("rx_packets", True), ("rx_packets", "1"), ("rx_packets", float("nan")),
    ("rx_packets", float("inf")), ("rx_packets", 2**64),
])
def test_invalid_counter_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        LinkCounters.model_validate({field: value})


@pytest.mark.parametrize("field,value", [
    ("speed_mbps", 0), ("speed_mbps", -1), ("speed_mbps", float("nan")), ("speed_mbps", float("inf")),
    ("duration_seconds", 0), ("duration_seconds", -1), ("duration_seconds", float("nan")), ("duration_seconds", float("inf")),
    ("carrier", 0), ("carrier", "false"), ("counter_interval_valid", "true"),
    ("status", "down"), ("operstate", "online"), ("duplex", "automatic"),
    ("contract_version", "v1"), ("interface", " "),
    ("sample_started_at", "2026-11-30T02:00:00"), ("sample_started_at", 12345),
    ("sample_finished_at", float("nan")), ("counter_invalid_reason", "   "),
])
def test_invalid_scalars_enums_and_times_are_rejected(field, value):
    raw = copy.deepcopy(LINK); raw[field] = value
    with pytest.raises(ValidationError):
        LinkLayerMetrics.model_validate(raw)


def test_100mbps_and_full_duplex_are_not_fault_or_complete_normal_proofs():
    result = analysis(LINK)
    assert result.policy_version == "network-layer-v1.1"
    assert result.layers[0].assessment_status == result.layers[1].assessment_status == "NO_VIOLATION"
    assert result.layers[0].data_quality == result.layers[1].data_quality == "complete"
    assert LINK["counters_before"]["rx_errors"] == 8
    raw = copy.deepcopy(LINK); raw.update(carrier=None, operstate=None)
    assert analysis(raw).layers[0].assessment_status == "INSUFFICIENT_DATA"
    raw = copy.deepcopy(LINK); raw["duplex"] = "half"
    assert analysis(raw).layers[0].assessment_status == "NO_VIOLATION"


@pytest.mark.parametrize("field,value", [("carrier", False), ("operstate", "down"), ("operstate", "lowerlayerdown"), ("operstate", "notpresent")])
def test_actual_carrier_or_operstate_down_is_observed_warning(field, value):
    raw = copy.deepcopy(LINK); raw[field] = value
    result = analysis(raw)
    assert result.layers[0].assessment_status == "WARNING"
    assert result.layers[0].related_rule_codes == []
    assert result.layers[1].assessment_status == "NO_VIOLATION"


@pytest.mark.parametrize("field", ["rx_errors", "tx_errors", "rx_dropped", "tx_dropped"])
def test_actual_interval_increase_is_warning_without_cause_certainty(field):
    raw = copy.deepcopy(LINK)
    raw["counters_after"][field] += 2; raw["counters_delta"][field] = 2
    result = analysis(raw)
    assert result.layers[1].assessment_status == "WARNING"
    assert field in result.layers[1].assessment_basis[0]
    assert "확정하지" in result.layers[1].assessment_basis[0]


def test_counter_reset_is_preserved_with_null_delta_not_negative_or_zero():
    raw = copy.deepcopy(LINK); raw["counters_after"]["rx_packets"] = 5
    parsed = LinkLayerMetrics.model_validate(raw)
    assert parsed.counters_before.rx_packets == 1000 and parsed.counters_after.rx_packets == 5
    assert parsed.counter_interval_valid is False and parsed.counter_invalid_reason == "counter_decreased"
    assert parsed.counters_delta is None
    result = analysis(parsed.model_dump(mode="json"))
    assert result.layers[1].assessment_status == "INSUFFICIENT_DATA"


@pytest.mark.parametrize("changes", [
    {"sample_finished_at": "2026-11-30T02:00:00+09:00"},
    {"sample_finished_at": "2026-11-30T01:59:59+09:00"},
    {"duration_seconds": 6}, {"sample_started_at": None}, {"sample_finished_at": None}, {"duration_seconds": None},
    {"interface": None}, {"counters_before": None, "counters_after": None},
])
def test_unverifiable_intervals_clear_delta_and_explain(changes):
    raw = copy.deepcopy(LINK); raw.update(changes)
    result = LinkLayerMetrics.model_validate(raw)
    assert result.counter_interval_valid is False and result.counter_invalid_reason
    assert result.counters_delta is None


def test_agent_invalid_or_unknown_interval_never_retains_delta():
    for valid, reason in ((False, "interface_changed"), (None, "unsupported")):
        raw = copy.deepcopy(LINK); raw.update(counter_interval_valid=valid, counter_invalid_reason=reason)
        raw["counters_delta"]["rx_errors"] = 900
        parsed = LinkLayerMetrics.model_validate(raw)
        assert parsed.counters_delta is None and parsed.counter_invalid_reason == reason


def test_missing_timing_in_unknown_interval_stays_unknown_not_invalid():
    for field in ("duration_seconds", "sample_started_at", "sample_finished_at"):
        raw = copy.deepcopy(LINK); raw.update(counter_interval_valid=None); raw[field] = None
        result = LinkLayerMetrics.model_validate(raw)
        assert result.counter_interval_valid is None and result.counter_invalid_reason is None
        assert result.counters_delta is None
        assert analysis(result.model_dump(mode="json")).layers[1].assessment_status == "INSUFFICIENT_DATA"


def test_valid_delta_mismatch_or_missing_endpoint_is_rejected():
    raw = copy.deepcopy(LINK); raw["counters_delta"]["rx_packets"] = 99
    with pytest.raises(ValidationError): LinkLayerMetrics.model_validate(raw)
    raw = copy.deepcopy(LINK); raw["counters_before"]["rx_errors"] = None
    with pytest.raises(ValidationError): LinkLayerMetrics.model_validate(raw)


def test_partial_unsupported_counter_is_missing_and_never_filled():
    raw = copy.deepcopy(LINK)
    for key in ("counters_before", "counters_after", "counters_delta"): raw[key]["rx_errors"] = None
    raw["status"] = "partial"
    assert LinkLayerMetrics.model_validate(raw).counters_delta.rx_errors is None
    assert analysis(raw).layers[1].assessment_status == "INSUFFICIENT_DATA"
    raw["counters_after"]["tx_dropped"] += 1; raw["counters_delta"]["tx_dropped"] = 1
    assert analysis(raw).layers[1].assessment_status == "WARNING"
    assert analysis(raw).layers[1].data_quality == "partial"


def test_completely_unsupported_counters_and_unknown_interval_stay_unassessed():
    raw = copy.deepcopy(LINK)
    raw.update(status="partial", counters_before=None, counters_after=None, counters_delta=None,
               counter_interval_valid=None, counter_invalid_reason="unsupported")
    result = analysis(raw)
    assert result.link_layer.counters_before is None and result.link_layer.counters_delta is None
    assert result.layers[1].assessment_status == "INSUFFICIENT_DATA"
    assert LinkCounters(rx_packets=2**64 - 1).rx_packets == 2**64 - 1


@pytest.mark.parametrize("status", ["error", "skipped"])
def test_collection_failure_is_not_carrier_down_or_zero_errors(status):
    result = analysis({"contract_version": "link-layer-v1", "status": status})
    assert all(l.assessment_status == "INSUFFICIENT_DATA" for l in result.layers[:2])
    assert result.link_layer.counters_delta is None and result.link_layer.carrier is None
    with pytest.raises(ValidationError): LinkLayerMetrics.model_validate({"contract_version": "link-layer-v1", "status": status, "carrier": False})


def test_other_interface_is_not_used_as_default_interface_evidence():
    raw = copy.deepcopy(LINK); raw.update(interface="eth-other", carrier=False)
    assert all(l.assessment_status == "INSUFFICIENT_DATA" for l in analysis(raw).layers[:2])


def test_v1_analysis_rules_ai_inputs_and_scores_stay_unchanged():
    raw = copy.deepcopy(FULL); previous = copy.deepcopy(raw); previous["metrics"].pop("link_layer")
    raw["metrics"]["link_layer"]["carrier"] = False
    rule = diagnose(main.legacy_diagnostic_metrics(raw["metrics"]), settings.rules_path)
    original = copy.deepcopy(raw)
    old = analyze_network_layers(previous, rule)
    assert analyze_network_layers(raw, rule) == old
    new = analyze_network_layers_v1_1(raw, rule)
    assert new.layers[2:] == old.layers[2:] and new.correlations == old.correlations and new.lab_evaluation == old.lab_evaluation
    assert new.layers[4].assessment_status == new.layers[5].assessment_status == "NOT_ASSESSED"
    assert main.legacy_diagnostic_metrics(raw["metrics"]) == main.legacy_diagnostic_metrics(previous["metrics"])
    for version in ("health_score.yaml", "health_score_v1_1.yaml"):
        config = load_score_config(str(Path(main.__file__).with_name(version)))
        assert calculate_score(raw, config, rule_diagnosis=rule) == calculate_score(previous, config, rule_diagnosis=rule)
    assert raw == original


@pytest.mark.parametrize("reset", [False, True])
def test_post_jsonb_get_history_and_policy_version_roundtrip(api_database, reset):
    client, connection, sent = api_database
    body = copy.deepcopy(FULL)
    if reset: body["metrics"]["link_layer"]["counters_after"]["rx_packets"] = 5
    expected = MeasurementIn.model_validate(body).model_dump(mode="json")
    response = client.post("/api/v1/measurements", json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    mid = response.json()["id"]
    stored = connection.execute(select(Measurement.metrics).where(Measurement.id == mid)).scalar_one()
    assert stored == expected["metrics"]
    if connection.dialect.name == "postgresql":
        assert connection.execute(text("SELECT pg_typeof(metrics)::text FROM measurements WHERE id=:id"), {"id":mid}).scalar_one() == "jsonb"
    for path in (f"/api/v1/measurements/{mid}", "/api/v1/measurements?agent_id=demo-agent", "/api/v1/agents/demo-agent/history", f"/api/v1/diagnoses/{mid}"):
        result = client.get(path, headers=HEADERS); assert result.status_code == 200
        row = result.json()[0] if isinstance(result.json(), list) else result.json(); row = row.get("measurement", row)
        assert row["metrics"]["link_layer"] == expected["metrics"]["link_layer"]
    assert "link_layer" not in sent[-1]["metrics"]
    old = client.get(f"/api/v1/measurements/{mid}/network-layers", headers=HEADERS).json()
    new = client.get(f"/api/v1/measurements/{mid}/network-layers?policy_version=network-layer-v1.1", headers=HEADERS).json()
    assert old["policy_version"] == "network-layer-v1" and "link_layer" not in old
    assert old["layers"][0]["assessment_status"] == "INSUFFICIENT_DATA"
    assert new["policy_version"] == "network-layer-v1.1" and new["link_layer"] == expected["metrics"]["link_layer"]
    assert new["layers"][1]["assessment_status"] == ("INSUFFICIENT_DATA" if reset else "NO_VIOLATION")
    assert client.get(f"/api/v1/measurements/{mid}/network-layers?policy_version=invalid", headers=HEADERS).status_code == 422


def test_old_measurement_is_not_backfilled(api_database):
    client, connection, _ = api_database
    body = copy.deepcopy(FULL); body["metrics"].pop("link_layer")
    row = client.post("/api/v1/measurements", json=body, headers=HEADERS).json()
    # Simulate an actual pre-extension JSONB row with no new key.
    before = connection.execute(select(Measurement.metrics)).scalar_one(); before.pop("link_layer")
    connection.execute(Measurement.__table__.update().values(metrics=before))
    read = client.get(f"/api/v1/measurements/{row['id']}", headers=HEADERS).json()
    assert "link_layer" not in read["metrics"]
    result = client.get(f"/api/v1/measurements/{row['id']}/network-layers?policy_version=network-layer-v1.1", headers=HEADERS).json()
    assert result["link_layer"] is None
    assert all(l["assessment_status"] == "INSUFFICIENT_DATA" for l in result["layers"][:2])
    assert connection.execute(select(Measurement.metrics)).scalar_one() == before
