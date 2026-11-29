import copy
import json
from pathlib import Path

import pytest
from sqlalchemy import event, select

from app.config import settings
from app.models import AIDiagnosis, HealthScore, Measurement, RuleDiagnosis
from app.network_layers import analyze_network_layers
from app.rule_engine import diagnose
from app.scoring import calculate_score, load_score_config
from app import main
from test_performance import measurement as performance_measurement
from test_throughput_schema import api_database, HEADERS, NORMAL


def analysis(raw, rules=True):
    rule = diagnose(main.legacy_diagnostic_metrics(raw.get("metrics") or {}), settings.rules_path) if rules else None
    return analyze_network_layers(raw, rule)


def layer(result, number):
    return result.layers[number - 1]


def test_seven_layer_mapping_preserves_unmeasured_layers():
    result = analysis(NORMAL)
    assert [r.layer_number for r in result.layers] == list(range(1, 8))
    assert [r.tcp_ip_layer for r in result.layers] == ["Network Access", "Network Access", "Internet", "Transport", "Application", "Application", "Application"]
    assert result.policy_version == "network-layer-v1" and result.computed_on_read is True
    for n in (1, 2):
        assert layer(result, n).assessment_status == "INSUFFICIENT_DATA"
    for n in (5, 6):
        assert layer(result, n).assessment_status == "NOT_ASSESSED"
    for n in (3, 4, 7):
        assert layer(result, n).assessment_status == "NO_VIOLATION"
    assert not layer(result, 6).observed_evidence
    assert any(e.path == "metrics.http.tls_ms" for e in layer(result, 7).observed_evidence)


@pytest.mark.parametrize("raw", [{}, {"metrics": {}}, {"metrics": {"tcp": None, "dns": None, "http": None}}])
def test_empty_and_null_never_mean_normal(raw):
    result = analysis(raw)
    assert all(r.assessment_status in ("INSUFFICIENT_DATA", "NOT_ASSESSED") for r in result.layers)
    assert result.correlations == []


def test_context_only_ip_and_traceroute_do_not_prove_network_health():
    raw = {"network": NORMAL["network"], "metrics": {"traceroute": {"hop_count": 12, "hops": [{"hop": 1, "timeout": True}]}}}
    result = analysis(raw)
    assert layer(result, 3).assessment_status == "INSUFFICIENT_DATA"
    assert not result.correlations
    assert layer(result, 1).assessment_status == "INSUFFICIENT_DATA"


@pytest.mark.parametrize("code,n,status", [
    ("GATEWAY_UNREACHABLE", 3, "CRITICAL"), ("INTERNET_UNREACHABLE", 3, "CRITICAL"),
    ("LOCAL_HIGH_LATENCY", 3, "WARNING"), ("EXTERNAL_HIGH_LATENCY", 3, "WARNING"),
    ("LOCAL_PACKET_LOSS", 3, "WARNING"), ("EXTERNAL_PACKET_LOSS", 3, "WARNING"),
    ("TCP_RETRANSMISSION_HIGH", 4, "WARNING"), ("DNS_DELAY", 7, "WARNING"),
    ("HTTP_SERVER_RESPONSE_DELAY", 7, "WARNING"),
])
def test_only_related_stored_rule_affects_layer(code, n, status):
    result = analyze_network_layers(NORMAL, {"severity": "critical", "triggered_rules": [code]})
    assert layer(result, n).assessment_status == status
    assert layer(result, n).related_rule_codes == [code]
    assert all(code not in r.related_rule_codes for r in result.layers if r.layer_number != n)


def test_no_stored_rule_does_not_silently_recompute_historical_rules():
    result = analysis(NORMAL, rules=False)
    assert result.rule_source == "unavailable"
    assert layer(result, 3).assessment_status == layer(result, 4).assessment_status == "INSUFFICIENT_DATA"


@pytest.mark.parametrize("names,n", [(["gateway_ping"], 3), (["tshark"], 4), (["dns", "http"], 7)])
def test_failed_collectors_cannot_turn_leftover_values_into_normal(names, n):
    raw = copy.deepcopy(NORMAL)
    raw["collector_status"] = [{"name": name, "status": "error"} for name in names]
    result = analysis(raw)
    assert layer(result, n).assessment_status == "INSUFFICIENT_DATA"
    assert layer(result, n).data_quality in ("partial", "low_sample")


def test_simultaneous_gateway_and_internet_loss_are_grouped_without_tcp_claims():
    raw = copy.deepcopy(NORMAL)
    for name in ("gateway_ping", "internet_ping"):
        raw["metrics"][name]["packet_loss_pct"] = 10
    result = analysis(raw)
    assert [c.code for c in result.correlations] == ["SHARED_PACKET_LOSS"]
    assert layer(result, 4).assessment_status == "NO_VIOLATION"


def test_shared_delay_and_http_are_one_observation_group():
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["gateway_ping"]["avg_rtt_ms"] = 203
    raw["metrics"]["internet_ping"]["avg_rtt_ms"] = 203
    raw["metrics"]["http"]["ttfb_ms"] = 850
    raw["metrics"]["dns"]["system_ms"] = 350
    result = analysis(raw)
    assert [c.code for c in result.correlations] == ["SHARED_LATENCY"]
    assert result.correlations[0].related_rule_codes.count("HTTP_SERVER_RESPONSE_DELAY") == 1
    assert "DNS_DELAY" in result.correlations[0].related_rule_codes
    assert result.correlations[0].fault_location == "UNDETERMINED"


def test_loss_and_tcp_retransmission_form_an_association_not_a_location():
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["internet_ping"]["packet_loss_pct"] = 10
    raw["metrics"]["tcp"]["retransmission_pct"] = 8.333
    result = analysis(raw)
    assert [c.code for c in result.correlations] == ["LOSS_TRANSPORT_ASSOCIATION"]
    assert result.correlations[0].layers == [3, 4]
    assert "인과관계는 입증되지" in result.correlations[0].interpretation


@pytest.mark.parametrize("status", ["connection_refused", "timeout", "dns_error", "no_answer"])
def test_actual_resolver_failure_warns_only_application(status):
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["dns"].update(cloudflare_ms=None, query_success={"system": True, "google": True, "cloudflare": False},
        resolver_results={"cloudflare": {"status": status, "rcode": "REFUSED" if status == "dns_error" else None, "transport": "udp"}})
    result = analysis(raw)
    assert layer(result, 3).assessment_status == "NO_VIOLATION"
    assert layer(result, 7).assessment_status == "WARNING"
    assert layer(result, 7).related_rule_codes == []
    assert [c.code for c in result.correlations] == ["RESOLVER_ACCESS"]
    assert "DNS 전체 장애" in result.correlations[0].interpretation


@pytest.mark.parametrize("status", ["error", "skipped"])
def test_collector_error_or_skip_is_not_a_performance_fault(status):
    raw = {"metrics": {"dns": {"resolver_results": {"system": {"status": status}}, "system_ms": None}},
           "collector_status": [{"name": "dns", "status": "error"}]}
    result = analysis(raw)
    assert layer(result, 7).assessment_status == "INSUFFICIENT_DATA"
    assert layer(result, 7).data_quality == "partial"
    assert result.correlations == []


def test_missing_legacy_resolver_does_not_invent_a_failure_and_preserves_real_zero():
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["dns"].update(system_ms=0, cloudflare_ms=None)
    raw["collector_status"] = [{"name": "dns", "status": "partial"}]
    result = analysis(raw)
    assert layer(result, 7).assessment_status == "NO_VIOLATION"
    assert layer(result, 7).data_quality == "partial"
    assert any(e.path == "metrics.dns.system_ms" and e.value == 0 for e in layer(result, 7).observed_evidence)
    assert not result.correlations


def test_probe_is_separate_and_never_upgrades_the_existing_low_sample():
    raw = json.loads((Path(__file__).parent / "fixtures/measurement_quality.json").read_text())
    result = analysis(raw)
    l4 = layer(result, 4)
    assert l4.assessment_status == "NO_VIOLATION" and l4.data_quality == "low_sample"
    evidence = {e.path: e for e in l4.observed_evidence}
    assert evidence["metrics.tcp.captured_packets"].value == 30
    assert evidence["metrics.tcp.controlled_probe.captured_packets"].value == 200
    assert evidence["metrics.tcp.captured_packets"].scope != evidence["metrics.tcp.controlled_probe.captured_packets"].scope
    assert layer(result, 7).assessment_status == "WARNING"


def test_lab_warning_is_separate_from_operational_transport_status():
    raw = performance_measurement()
    raw["metrics"]["throughput"].update(udp_receiver_mbps=1, udp_lost_packets=100, udp_total_packets=1000, udp_loss_pct=10, udp_jitter_ms=25)
    result = analysis(raw)
    assert result.lab_evaluation.status == "DEGRADED"
    assert layer(result, 4).assessment_status == "NO_VIOLATION"
    assert not layer(result, 4).related_rule_codes
    assert [c.scope for c in result.correlations] == ["LAB"]
    assert result.lab_evaluation.udp.rules[0].state == "SUPPRESSED_DUPLICATE"


@pytest.mark.parametrize("status", ["error", "timeout", "skipped"])
def test_failed_or_skipped_udp_is_not_zero_bandwidth_or_loss(status):
    raw = performance_measurement()
    raw["metrics"]["throughput"]["udp_test_status"] = status
    result = analysis(raw)
    assert all(e.scope != "iperf_udp" for e in layer(result, 4).observed_evidence)
    assert result.lab_evaluation.udp.observed["loss_pct"] is None
    assert layer(result, 4).assessment_status == "NO_VIOLATION"


def test_short_test_and_disabled_tcp_retransmission_remain_unevaluated():
    raw = performance_measurement()
    raw["metrics"]["throughput"].update(tcp_duration_seconds=3, udp_duration_seconds=3, tcp_retransmits=1000)
    result = analysis(raw)
    assert result.lab_evaluation.status == "INSUFFICIENT_DATA"
    assert not result.correlations
    assert layer(result, 4).assessment_status == "NO_VIOLATION"


def test_dns_http_impact_cannot_exclude_lower_layer_causes():
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["dns"]["system_ms"] = 350
    raw["metrics"]["http"]["ttfb_ms"] = 850
    result = analysis(raw)
    assert [c.code for c in result.correlations] == ["APPLICATION_IMPACT"]
    assert result.correlations[0].fault_location == "UNDETERMINED"


def test_http_error_uses_existing_policy_without_a_new_rule():
    raw = copy.deepcopy(NORMAL)
    raw["metrics"]["http"]["status_code"] = 503
    result = analysis(raw)
    assert layer(result, 7).assessment_status == "WARNING"
    assert not layer(result, 7).related_rule_codes
    assert result.quality_policy["http_error_status_min"] == 400


def test_analysis_never_mutates_measurement_rules_or_score_policy():
    raw = performance_measurement()
    original = copy.deepcopy(raw)
    rule = diagnose(raw["metrics"], settings.rules_path)
    before_rule = copy.deepcopy(rule)
    configs = [load_score_config(str(Path(main.__file__).with_name(name))) for name in ("health_score.yaml", "health_score_v1_1.yaml")]
    scores = [calculate_score(raw, cfg, rule_diagnosis=rule) for cfg in configs]
    first = analyze_network_layers(raw, rule)
    assert first == analyze_network_layers(raw, rule)
    assert raw == original and rule == before_rule
    assert scores == [calculate_score(raw, cfg, rule_diagnosis=rule) for cfg in configs]


def test_evidence_order_does_not_depend_on_jsonb_key_order():
    raw = copy.deepcopy(NORMAL)
    for name, value in raw["metrics"].items():
        if isinstance(value, dict):
            raw["metrics"][name] = dict(reversed(list(value.items())))
    assert analysis(raw) == analysis(NORMAL)


def test_api_is_authenticated_read_only_and_preserves_existing_outputs(api_database):
    client, connection, _ = api_database
    posted = client.post("/api/v1/measurements", json=NORMAL, headers=HEADERS)
    assert posted.status_code == 200
    mid = posted.json()["id"]
    path = f"/api/v1/measurements/{mid}/network-layers"
    assert client.get(path).status_code == 401
    assert client.get("/api/v1/measurements/9999/network-layers", headers=HEADERS).status_code == 404
    before = [connection.execute(select(model.__table__)).all() for model in (Measurement, RuleDiagnosis, AIDiagnosis, HealthScore)]
    existing = client.get(f"/api/v1/diagnoses/{mid}", headers=HEADERS).json()
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", capture)
    try:
        response = client.get(path, headers=HEADERS)
        assert response.status_code == 200, response.text
        assert response.json() == client.get(path, headers=HEADERS).json()
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert statements and all(sql.lstrip().upper().startswith(("SELECT", "SAVEPOINT", "ROLLBACK TO SAVEPOINT", "RELEASE SAVEPOINT")) for sql in statements)
    assert response.json()["policy_version"] == "network-layer-v1"
    assert response.json()["rule_source"] == "stored"
    assert before == [connection.execute(select(model.__table__)).all() for model in (Measurement, RuleDiagnosis, AIDiagnosis, HealthScore)]
    assert existing == client.get(f"/api/v1/diagnoses/{mid}", headers=HEADERS).json()
    assert client.get(f"/api/v1/measurements/{mid}", headers=HEADERS).json() == posted.json()
