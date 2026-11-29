import copy
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import main
from app.ai import StructuredAI, _measured_facts
from app.config import settings
from app.db import Base, get_db
from app.models import Agent, Measurement
from app.rule_engine import diagnose
from app.schemas import MeasurementIn, ThroughputMetrics
from app.scoring import calculate_score, load_score_config


FIXTURES = Path(__file__).parent / "fixtures"
FULL = json.loads((FIXTURES / "throughput_full.json").read_text())
NORMAL = json.loads((FIXTURES / "normal.json").read_text())
HEADERS = {"X-NetDoctor-Key": "test-key"}
LEGACY_FIELDS = {"tcp_mbps", "udp_mbps", "udp_jitter_ms", "udp_loss_pct"}
OBSERVED = {
    "tcp": ("mbps", "sender_mbps", "receiver_mbps", "retransmits", "duration_seconds"),
    "udp": ("mbps", "sender_mbps", "receiver_mbps", "jitter_ms", "loss_pct", "lost_packets", "total_packets", "receiver_packets", "duration_seconds"),
}


def partial_payload(tcp_status="ok", udp_status="ok"):
    payload = copy.deepcopy(FULL)
    throughput = payload["metrics"]["throughput"]
    for protocol, status in (("tcp", tcp_status), ("udp", udp_status)):
        throughput[f"{protocol}_test_status"] = status
        if status != "ok":
            for field in OBSERVED[protocol]:
                throughput[f"{protocol}_{field}"] = None
    statuses = (tcp_status, udp_status)
    aggregate = "ok" if statuses == ("ok", "ok") else "partial" if "ok" in statuses else "skipped" if statuses == ("skipped", "skipped") else "error"
    throughput["test_status"] = aggregate
    payload["collector_status"][1]["status"] = aggregate
    return payload


def test_fixture_and_openapi_include_every_detail_field():
    assert set(FULL["metrics"]["throughput"]) == set(ThroughputMetrics.model_fields)
    schemas = main.app.openapi()["components"]["schemas"]
    assert set(schemas["ThroughputMetrics"]["properties"]) == set(ThroughputMetrics.model_fields)
    assert schemas["ThroughputMetrics"]["additionalProperties"] is False
    assert "iperf_port" in schemas["TargetProfile"]["properties"]


@pytest.fixture
def api_database(tmp_path, monkeypatch):
    url = os.environ.get("NETDOCTOR_TEST_DATABASE_URL")
    if url:
        # Never run write tests against the operational netdoctor database.
        assert make_url(url).database == "netdoctor_schema_test"
        engine = create_engine(url)
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'schema.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    connection = engine.connect()
    transaction = connection.begin()

    def test_db():
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            yield db

    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        db.add(Agent(agent_id="demo-agent", hostname="isolated-test", os="test", agent_version="test"))
        db.commit()
    main.app.dependency_overrides[get_db] = test_db
    monkeypatch.setattr(settings, "agent_api_key", "test-key")
    sent = []

    def fake_ai(raw, rules, history):
        sent.append(copy.deepcopy(raw))
        return StructuredAI(severity=rules["severity"], confidence="LOW", primary_cause="test only",
                            measured_facts=_measured_facts(raw), rule_findings=rules["findings"]), None

    monkeypatch.setattr(main, "analyze", fake_ai)
    try:
        yield TestClient(main.app), connection, sent
    finally:
        main.app.dependency_overrides.clear()
        transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.mark.parametrize("tcp_status,udp_status", [
    ("ok", "ok"), ("ok", "error"), ("error", "ok"), ("skipped", "skipped"),
    ("ok", "timeout"), ("timeout", "ok"), ("error", "timeout"),
])
def test_round_trip_and_existing_pipeline(api_database, tcp_status, udp_status):
    client, connection, sent = api_database
    payload = partial_payload(tcp_status, udp_status)
    expected = MeasurementIn.model_validate(payload).model_dump(mode="json")
    response = client.post("/api/v1/measurements", json=payload, headers=HEADERS)
    assert response.status_code == 200, response.text
    row = response.json()
    stored = connection.execute(select(Measurement.metrics, Measurement.target_profile).where(Measurement.id == row["id"])).one()
    assert stored.metrics == expected["metrics"]
    assert stored.target_profile == expected["target_profile"]
    if connection.dialect.name == "postgresql":
        assert connection.execute(text("SELECT pg_typeof(metrics)::text FROM measurements WHERE id=:id"), {"id": row["id"]}).scalar_one() == "jsonb"
    paths = [f"/api/v1/measurements/{row['id']}", "/api/v1/measurements?agent_id=demo-agent",
             "/api/v1/agents/demo-agent/history", f"/api/v1/diagnoses/{row['id']}", "/api/v1/diagnoses"]
    for path in paths:
        result = client.get(path, headers=HEADERS)
        assert result.status_code == 200, result.text
        body = result.json()
        body = body[0] if isinstance(body, list) else body
        measurement = body.get("measurement", body)
        assert measurement["metrics"]["throughput"] == expected["metrics"]["throughput"]
        assert measurement["target_profile"]["iperf_port"] == 5201
    diagnosis = client.get(paths[3], headers=HEADERS).json()
    rule = diagnose(NORMAL["metrics"], settings.rules_path)
    assert diagnosis["rule_diagnosis"] == rule
    score = calculate_score(payload, load_score_config(settings.health_score_path), row["id"], rule_diagnosis=rule).model_dump(mode="json")
    score["created_at"] = row["health_score"]["created_at"]
    assert row["health_score"] == score
    assert row["health_score"]["overall"]["score"] == 100
    assert sent[-1]["metrics"]["throughput"] == expected["metrics"]["throughput"]
    assert sent[-1]["performance_evaluation"]["mode"] == "LAB"
    assert sent[-1]["target_profile"]["iperf_port"] == 5201
    assert not any("target_mbps" in fact or "requested_duration" in fact for fact in diagnosis["ai_diagnosis"]["measured_facts"])


def test_old_payload_and_existing_row_are_not_backfilled(api_database):
    client, connection, _ = api_database
    response = client.post("/api/v1/measurements", json=NORMAL, headers=HEADERS)
    assert response.status_code == 200
    identifier = response.json()["id"]
    before = {"tcp_mbps": 5.236, "udp_mbps": 2.002, "udp_jitter_ms": 0.4101799845633257, "udp_loss_pct": 0.0}
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        row = db.get(Measurement, identifier)
        row.metrics = row.metrics | {"throughput": before.copy()}
        db.commit()
    read = client.get(f"/api/v1/measurements/{identifier}", headers=HEADERS).json()["metrics"]["throughput"]
    assert all(read[key] == value for key, value in before.items())
    assert set(read) == set(ThroughputMetrics.model_fields)
    assert all(value is None for key, value in read.items() if key not in before)
    assert connection.execute(select(Measurement.metrics).where(Measurement.id == identifier)).scalar_one()["throughput"] == before


@pytest.mark.parametrize("protocol", ["tcp", "udp"])
def test_receiver_only_fills_alias_on_new_upload(api_database, protocol):
    client, _, _ = api_database
    payload = copy.deepcopy(FULL)
    payload["metrics"]["throughput"][f"{protocol}_mbps"] = None
    response = client.post("/api/v1/measurements", json=payload, headers=HEADERS)
    assert response.status_code == 200
    result = response.json()["metrics"]["throughput"]
    assert result[f"{protocol}_mbps"] == result[f"{protocol}_receiver_mbps"]


@pytest.mark.parametrize("field,value", [
    ("tcp_mbps", -1), ("udp_mbps", -1), ("tcp_receiver_mbps", -1), ("udp_receiver_mbps", -1),
    ("tcp_sender_mbps", -1), ("udp_sender_mbps", -1), ("tcp_target_mbps", 0), ("udp_target_mbps", 0),
    ("udp_jitter_ms", -1), ("udp_loss_pct", -0.1), ("udp_loss_pct", 100.1),
    ("tcp_duration_seconds", 0), ("udp_duration_seconds", -1),
    ("tcp_requested_duration_seconds", 0), ("udp_requested_duration_seconds", -1),
    ("tcp_retransmits", -1), ("tcp_retransmits", 1.5), ("tcp_retransmits", True), ("tcp_retransmits", "2"),
    ("udp_lost_packets", -1), ("udp_total_packets", -1), ("udp_lost_packets", 0.5), ("udp_total_packets", True),
    ("udp_receiver_packets", -1), ("udp_receiver_packets", 0.5), ("udp_receiver_packets", True),
    ("tcp_streams", 0), ("udp_streams", 1.5), ("udp_datagram_bytes", 0),
    ("tcp_receiver_mbps", "5.1"), ("tcp_sender_mbps", True), ("udp_jitter_ms", False),
    ("tcp_test_status", "SUCCESS"), ("udp_test_status", "FAILED"), ("test_status", "normal"),
    ("test_direction", "reverse"), ("iperf_contract_version", "v2"), ("iperf_version", 320),
    ("unrecognized_sender_mbps", 5),
])
def test_invalid_values_return_422_without_storage(api_database, field, value):
    client, connection, _ = api_database
    payload = copy.deepcopy(FULL)
    payload["metrics"]["throughput"][field] = value
    response = client.post("/api/v1/measurements", json=payload, headers=HEADERS)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]
    assert connection.execute(select(func.count()).select_from(Measurement)).scalar_one() == 0


@pytest.mark.parametrize("field", ["tcp_mbps", "udp_receiver_mbps", "tcp_duration_seconds", "udp_jitter_ms", "udp_loss_pct", "tcp_target_mbps"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_values_return_json_safe_422(api_database, field, value):
    client, connection, _ = api_database
    payload = copy.deepcopy(FULL)
    payload["metrics"]["throughput"][field] = value
    response = client.post("/api/v1/measurements", content=json.dumps(payload), headers=HEADERS | {"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["detail"]
    assert connection.execute(select(func.count()).select_from(Measurement)).scalar_one() == 0


@pytest.mark.parametrize("change", [
    {"tcp_mbps": 4.8}, {"udp_mbps": 1.9}, {"udp_lost_packets": 626}, {"udp_loss_pct": 4},
    {"udp_total_packets": 0, "udp_lost_packets": 0},
    {"udp_receiver_packets": 626}, {"udp_receiver_packets": 0},
    {"tcp_test_status": "error"}, {"test_status": "partial"}, {"udp_test_status": None},
])
def test_cross_field_conflicts(api_database, change):
    client, _, _ = api_database
    payload = copy.deepcopy(FULL)
    payload["metrics"]["throughput"].update(change)
    assert client.post("/api/v1/measurements", json=payload, headers=HEADERS).status_code == 422


def test_loss_tolerance_and_no_sample_nulls():
    assert ThroughputMetrics(udp_lost_packets=10, udp_total_packets=1000, udp_loss_pct=1.01).udp_loss_pct == 1.01
    with pytest.raises(ValidationError):
        ThroughputMetrics(udp_lost_packets=10, udp_total_packets=1000, udp_loss_pct=1.0101)
    value = ThroughputMetrics(udp_lost_packets=0, udp_total_packets=0)
    assert value.udp_loss_pct is None and value.udp_jitter_ms is None
    assert ThroughputMetrics(udp_loss_pct=100).udp_loss_pct == 100
    assert ThroughputMetrics(tcp_mbps=0).tcp_mbps == 0
    assert ThroughputMetrics(tcp_receiver_mbps=6, tcp_target_mbps=5).tcp_mbps == 6


def test_iperf_loss_denominator_is_not_receiver_counter():
    # iperf 3.20 prefers sender count in lost_percent, even in sum_received.
    summary = ThroughputMetrics(udp_lost_packets=40, udp_total_packets=635,
                                udp_receiver_packets=615, udp_loss_pct=100 * 40 / 635)
    assert summary.udp_receiver_packets == 615
    assert summary.udp_loss_pct != 100 * 40 / 615
    with pytest.raises(ValidationError):
        ThroughputMetrics(udp_lost_packets=40, udp_total_packets=615, udp_loss_pct=summary.udp_loss_pct)
    with pytest.raises(ValidationError):
        ThroughputMetrics(udp_receiver_packets=0, udp_loss_pct=0)


def test_collector_and_port_validation(api_database):
    client, _, _ = api_database
    payload = copy.deepcopy(FULL)
    payload["collector_status"][1]["status"] = "partial"
    assert client.post("/api/v1/measurements", json=payload, headers=HEADERS).status_code == 422
    for port in (0, 65536, True, "5201"):
        payload = copy.deepcopy(FULL)
        payload["target_profile"]["iperf_port"] = port
        assert client.post("/api/v1/measurements", json=payload, headers=HEADERS).status_code == 422


def test_aggregate_can_be_derived_and_missing_is_not_zero():
    payload = partial_payload("ok", "error")
    payload["metrics"]["throughput"]["test_status"] = None
    result = MeasurementIn.model_validate(payload).metrics.throughput
    assert result.test_status == "partial"
    assert result.udp_receiver_mbps is None and result.udp_loss_pct is None
    old = ThroughputMetrics(tcp_mbps=5.236)
    assert old.tcp_receiver_mbps is None and old.tcp_test_status is None
    assert ThroughputMetrics(tcp_test_status="unknown", udp_test_status="skipped").test_status == "unknown"


def test_fallback_keeps_settings_out_and_preserves_observed_details(api_database, monkeypatch):
    client, _, _ = api_database
    monkeypatch.setattr(main, "analyze", lambda *_: (None, "test unavailable"))
    response = client.post("/api/v1/measurements", json=FULL, headers=HEADERS)
    assert response.status_code == 200
    diagnosis = client.get(f"/api/v1/diagnoses/{response.json()['id']}", headers=HEADERS).json()
    assert diagnosis["ai_diagnosis"]["available"] is False
    expected = MeasurementIn.model_validate(FULL).model_dump(mode="json")["metrics"]
    assert set(diagnosis["ai_diagnosis"]["measured_facts"]) == set(_measured_facts({"metrics": expected}))
    assert not any("target_mbps" in fact for fact in diagnosis["ai_diagnosis"]["measured_facts"])
    assert response.json()["metrics"]["throughput"]["tcp_retransmits"] == 2
