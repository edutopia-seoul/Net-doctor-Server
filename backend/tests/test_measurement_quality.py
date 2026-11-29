import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text

from app import main
from app.config import settings
from app.models import Measurement
from app.performance import evaluate_performance
from app.rule_engine import diagnose
from app.schemas import ControlledTCPProbe, DNSMetrics, MeasurementIn
from app.scoring import calculate_score, load_score_config
from test_throughput_schema import api_database, HEADERS, NORMAL


FIXTURE = Path(__file__).parent / "fixtures/measurement_quality.json"
FULL = json.loads(FIXTURE.read_text())


def test_quality_round_trip_and_ai_input_is_unchanged(api_database, monkeypatch):
    client, connection, sent = api_database
    histories = []
    analyze = main.analyze

    def capture(raw, rule, history):
        histories.append(copy.deepcopy(history))
        return analyze(raw, rule, history)

    monkeypatch.setattr(main, "analyze", capture)
    expected = MeasurementIn.model_validate(FULL).model_dump(mode="json")
    for _ in range(2):
        result = client.post("/api/v1/measurements", json=FULL, headers=HEADERS)
        assert result.status_code == 200, result.text
    mid = result.json()["id"]
    stored = connection.execute(select(Measurement.metrics).where(Measurement.id == mid)).scalar_one()
    assert stored == expected["metrics"]
    if connection.dialect.name == "postgresql":
        assert connection.execute(text("SELECT pg_typeof(metrics)::text FROM measurements WHERE id=:id"), {"id": mid}).scalar_one() == "jsonb"
    for path in (f"/api/v1/measurements/{mid}", "/api/v1/measurements?agent_id=demo-agent",
                 "/api/v1/agents/demo-agent/history", f"/api/v1/diagnoses/{mid}"):
        response = client.get(path, headers=HEADERS)
        assert response.status_code == 200
        rows = response.json() if isinstance(response.json(), list) else [response.json()]
        for item in rows:
            assert item.get("measurement", item)["metrics"] == stored
    legacy = main.legacy_diagnostic_metrics(expected["metrics"])
    assert sent[-1]["metrics"] == legacy
    assert histories[-1] and histories[-1][0]["metrics"]["dns"] == legacy["dns"]
    assert stored["dns"]["query_success"]["cloudflare"] is False
    assert stored["dns"]["system_ms"] == 0
    assert stored["tcp"]["captured_packets"] == 30
    assert stored["tcp"]["controlled_probe"]["captured_packets"] == 200
    assert result.json()["health_score"]["categories"]["tcp"]["sample_size"] == 30
    assert result.json()["health_score"]["categories"]["tcp"]["quality"] == "low_sample"


def test_new_metadata_does_not_change_policies():
    new = MeasurementIn.model_validate(FULL).model_dump(mode="json")
    old = new | {"metrics": main.legacy_diagnostic_metrics(new["metrics"])}
    rule = diagnose(old["metrics"], settings.rules_path)
    assert diagnose(new["metrics"], settings.rules_path) == rule
    assert evaluate_performance(new) == evaluate_performance(old)
    for name in ("health_score.yaml", "health_score_v1_1.yaml"):
        config = load_score_config(str(Path(main.__file__).with_name(name)))
        assert calculate_score(new, config, rule_diagnosis=rule) == calculate_score(old, config, rule_diagnosis=rule)


def test_legacy_request_and_old_stored_json_are_not_backfilled(api_database):
    client, connection, _ = api_database
    result = client.post("/api/v1/measurements", json=NORMAL, headers=HEADERS)
    assert result.status_code == 200
    mid = result.json()["id"]
    # Reproduce an old DB row without either optional quality object.
    legacy = copy.deepcopy(NORMAL["metrics"])
    connection.execute(Measurement.__table__.update().where(Measurement.id == mid).values(metrics=legacy))
    data = client.get(f"/api/v1/measurements/{mid}", headers=HEADERS).json()["metrics"]
    assert data["dns"] == legacy["dns"] and data["tcp"] == legacy["tcp"]
    assert connection.execute(select(Measurement.metrics).where(Measurement.id == mid)).scalar_one() == legacy


@pytest.mark.parametrize("status", ["ok", "timeout", "connection_refused", "dns_error", "no_answer", "error", "skipped"])
def test_resolver_states_and_null(status):
    dns = DNSMetrics.model_validate({"system_ms": 0 if status == "ok" else None,
        "query_success": {"system": status == "ok"},
        "resolver_results": {"system": {"status": status, "rcode": "REFUSED" if status == "dns_error" else None, "transport": "udp"}}})
    assert dns.resolver_results.system.status == status
    assert dns.google_ms is None and dns.resolver_results.google is None


@pytest.mark.parametrize("change", [
    {"query_success": {"system": "false"}}, {"query_success": {"system": 1}},
    {"query_success": {"other": True}}, {"resolver_results": {"other": {"status": "ok"}}},
    {"resolver_results": {"system": {"status": "refused"}}},
    {"resolver_results": {"system": {"status": "ok", "transport": "icmp"}}},
    {"resolver_results": {"system": {"status": "connection_refused", "rcode": "REFUSED"}}},
    {"resolver_results": {"system": {"status": "ok", "rcode": "REFUSED"}}},
    {"system_ms": 0, "query_success": {"system": False}},
    {"system_ms": 0, "resolver_results": {"system": {"status": "timeout"}}},
    {"query_success": {"system": True}, "resolver_results": {"system": {"status": "no_answer"}}},
])
def test_inconsistent_dns_is_rejected(change):
    with pytest.raises(ValidationError):
        DNSMetrics.model_validate(change)


@pytest.mark.parametrize("status", ["ok", "partial", "error", "skipped"])
def test_probe_states_allow_missing_observations(status):
    result = ControlledTCPProbe.model_validate({"status": status})
    assert result.captured_packets is None and result.retransmission_pct is None


@pytest.mark.parametrize("change", [
    {"captured_packets": -1}, {"captured_packets": 1.5}, {"captured_packets": True},
    {"requested_connections": "4"}, {"retransmissions": -1}, {"duplicate_ack": -1},
    {"rst": -1}, {"zero_window": -1}, {"successful_connections": -1},
    {"duration_seconds": 0}, {"duration_seconds": -1}, {"duration_seconds": float("nan")},
    {"duration_seconds": float("inf")}, {"retransmission_pct": float("-inf")},
    {"retransmission_pct": -0.1}, {"retransmission_pct": 100.1},
    {"status": "timeout"}, {"unexpected": 1},
    {"requested_connections": 2, "successful_connections": 3},
    {"captured_packets": 10, "retransmissions": 11},
    {"captured_packets": 10, "rst": 11},
    {"captured_packets": 0, "retransmission_pct": 0},
    {"captured_packets": 100, "retransmissions": 2, "retransmission_pct": 3},
])
def test_invalid_probe_is_rejected(change):
    with pytest.raises(ValidationError):
        ControlledTCPProbe.model_validate({"status": "partial"} | change)


def test_invalid_api_returns_json_safe_422_and_writes_nothing(api_database):
    client, connection, _ = api_database
    body = copy.deepcopy(FULL)
    body["metrics"]["tcp"]["controlled_probe"]["duration_seconds"] = float("nan")
    result = client.post("/api/v1/measurements", content=json.dumps(body), headers=HEADERS | {"Content-Type": "application/json"})
    assert result.status_code == 422
    assert connection.execute(select(Measurement.id)).all() == []


def test_openapi_describes_quality_contract():
    schemas = main.app.openapi()["components"]["schemas"]
    assert {"query_success", "resolver_results"} <= schemas["DNSMetrics"]["properties"].keys()
    assert "controlled_probe" in schemas["TCPMetrics"]["properties"]
    assert schemas["DNSQuerySuccess"]["additionalProperties"] is False
    assert set(schemas["ControlledTCPProbe"]["properties"]) == set(FULL["metrics"]["tcp"]["controlled_probe"])


@pytest.mark.parametrize("status", ["ok", "partial", "error", "skipped"])
def test_partial_or_unmeasured_probe_round_trip(api_database, status):
    client, connection, _ = api_database
    body = copy.deepcopy(FULL)
    body["metrics"]["tcp"]["controlled_probe"] = {"status": status}
    result = client.post("/api/v1/measurements", json=body, headers=HEADERS)
    assert result.status_code == 200, result.text
    probe = result.json()["metrics"]["tcp"]["controlled_probe"]
    assert probe["status"] == status
    assert all(value is None for field, value in probe.items() if field != "status")
    stored = connection.execute(select(Measurement.metrics)).scalar_one()
    assert stored["tcp"]["controlled_probe"] == probe


@pytest.mark.parametrize("policy", ["health_score.yaml", "health_score_v1_1.yaml"])
def test_quality_metadata_never_changes_rules_score_guard_or_passive_sample(policy):
    body = copy.deepcopy(FULL)
    body["metrics"]["tcp"]["controlled_probe"].update(captured_packets=1000, retransmissions=900, retransmission_pct=90)
    old = copy.deepcopy(body)
    old["metrics"] = main.legacy_diagnostic_metrics(body["metrics"])
    before_rule = diagnose(old["metrics"], settings.rules_path)
    assert before_rule == diagnose(main.legacy_diagnostic_metrics(body["metrics"]), settings.rules_path)
    config = load_score_config(str(Path(main.__file__).with_name(policy)))
    new_score = calculate_score(body, config, rule_diagnosis=before_rule)
    assert new_score == calculate_score(old, config, rule_diagnosis=before_rule)
    assert new_score.categories["tcp"].sample_size == 30
    assert new_score.categories["tcp"].low_sample is True
    assert evaluate_performance(body) == evaluate_performance(old)


def test_metadata_only_does_not_hide_insufficient_data(api_database):
    client, _, _ = api_database
    body = copy.deepcopy(NORMAL)
    body["metrics"] = {"dns": {"resolver_results": {"cloudflare": {"status": "timeout"}}},
                       "tcp": {"controlled_probe": FULL["metrics"]["tcp"]["controlled_probe"]}}
    result = client.post("/api/v1/measurements", json=body, headers=HEADERS)
    assert result.status_code == 200
    rule = client.get(f"/api/v1/diagnoses/{result.json()['id']}", headers=HEADERS).json()["rule_diagnosis"]
    assert rule["triggered_rules"] == ["INSUFFICIENT_DATA"]
