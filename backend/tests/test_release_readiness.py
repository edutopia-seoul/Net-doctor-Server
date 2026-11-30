"""Release gates: real HTTP disconnects against an isolated DB, never production."""
import copy
import json
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import ai_v2, main
from app.ai import StructuredAI
from app.ai_evidence import build_evidence
from app.config import settings
from app.db import Base, get_db
from app.models import Agent, Measurement, RuleDiagnosis, AIDiagnosis, HealthScore, AIExplanation
from test_ai_v2 import chat_response, narrative, RULE


@pytest.mark.parametrize('text,ref', [
    ('공유기를 재시작하세요.', 'metrics.gateway_ping'),
    ('DNS 서버를 구글로 바꾸세요.', 'metrics.dns'),
    ('DNS 설정을 바꿔 주세요.', 'metrics.dns'),
    ('DNS 구성을 수정하세요.', 'metrics.dns'),
    ('DNS 서버를 교체하세요.', 'metrics.dns'),
    ('방화벽을 중지하세요.', 'metrics.gateway_ping'),
    ('방화벽을 내려 주세요.', 'metrics.gateway_ping'),
    ('방화벽을 꺼 주세요.', 'metrics.gateway_ping'),
    ('방화벽을 disable 하세요.', 'metrics.gateway_ping'),
    ('방화벽을 turn off 하세요.', 'metrics.gateway_ping'),
])
def test_readonly_checks_reject_intervention_variants(text, ref):
    context = build_evidence({'metrics': {'dns': {'system_ms': 10}}}, RULE, [])
    candidate = narrative()
    candidate['recommended_checks'] = [{'text': text, 'evidence_ids': [ref]}]
    with pytest.raises(ValueError, match='unsupported_intervention'):
        ai_v2.validate_narrative(candidate, context)


def test_unsafe_advice_is_retried_then_replaced_by_explicit_fallback(monkeypatch):
    candidate = narrative()
    candidate['recommended_checks'][0]['text'] = 'DNS 서버를 구글로 바꾸세요.'
    attempts = []
    monkeypatch.setattr(ai_v2, '_chat', lambda *args: attempts.append(1) or chat_response(candidate))
    result, error = ai_v2.analyze_v2({'metrics': {'dns': {'system_ms': 10}}}, RULE, [])
    assert error == 'unsupported_intervention' and len(attempts) == 2
    assert result.explanation['source'] == 'deterministic_fallback'
    assert not any('바꾸' in x for x in result.recommendations)


def wait_until(predicate):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError('isolated HTTP test did not settle')


@pytest.fixture
def request_server(tmp_path, monkeypatch):
    url = os.environ.get('NETDOCTOR_TEST_DATABASE_URL')
    if url:
        assert make_url(url).database == 'netdoctor_schema_test'
    else:
        url = f"sqlite:///{tmp_path / 'release.db'}"
    engine = create_engine(url, connect_args={'check_same_thread': False} if url.startswith('sqlite') else {})
    Base.metadata.create_all(engine)
    agent_id = 'release-test-' + uuid.uuid4().hex
    with Session(engine) as db:
        db.add(Agent(agent_id=agent_id, hostname='isolated', os='test', agent_version='test'))
        db.commit()

    def isolated_db():
        with Session(engine) as db:
            yield db

    main.app.dependency_overrides[get_db] = isolated_db
    monkeypatch.setattr(settings, 'agent_api_key', 'isolated-release-key')
    monkeypatch.setattr(main, 'analyze', lambda raw, rule, history: (StructuredAI(severity=rule['severity']), None))
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    server = uvicorn.Server(uvicorn.Config(main.app, lifespan='off', access_log=False, log_level='critical'))
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    wait_until(lambda: server.started)
    payload = json.loads((Path(__file__).parent / 'fixtures/normal.json').read_text())
    payload['agent_id'] = agent_id

    def counts():
        with Session(engine) as db:
            mids = select(Measurement.id).where(Measurement.agent_id == agent_id)
            values = {'measurements': db.scalar(select(func.count()).select_from(Measurement).where(Measurement.agent_id == agent_id))}
            for name, model in [('rules', RuleDiagnosis), ('scores', HealthScore), ('ai', AIDiagnosis), ('explanations', AIExplanation)]:
                values[name] = db.scalar(select(func.count()).select_from(model).where(model.measurement_id.in_(mids)))
            return values

    release = threading.Event()
    state = SimpleNamespace(url=f'http://127.0.0.1:{listener.getsockname()[1]}',
                            headers={'X-NetDoctor-Key': 'isolated-release-key'}, payload=payload,
                            engine=engine, agent_id=agent_id, counts=counts, release=release)
    try:
        yield state
    finally:
        release.set()
        server.should_exit = True
        thread.join(timeout=8)
        assert not thread.is_alive()
        listener.close()
        main.app.dependency_overrides.clear()
        with Session(engine) as db:
            mids = select(Measurement.id).where(Measurement.agent_id == agent_id)
            for model in (AIExplanation, AIDiagnosis, HealthScore, RuleDiagnosis):
                db.execute(delete(model).where(model.measurement_id.in_(mids)))
            db.execute(delete(Measurement).where(Measurement.agent_id == agent_id))
            db.execute(delete(Agent).where(Agent.agent_id == agent_id))
            db.commit()
        engine.dispose()


def block_ai(state, monkeypatch):
    entered = threading.Event()

    def waiting(raw, rule, history):
        entered.set()
        assert state.release.wait(5), 'release test worker leaked'
        return StructuredAI(severity=rule['severity']), None

    monkeypatch.setattr(main, 'analyze', waiting)
    return entered


def test_identical_repost_currently_creates_two_distinct_measurements(request_server):
    s = request_server
    first = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload)
    second = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload)
    assert first.status_code == second.status_code == 200
    assert first.json()['id'] != second.json()['id']
    assert first.json()['timestamp'] == second.json()['timestamp']
    assert s.counts() == {'measurements': 2, 'rules': 2, 'scores': 2, 'ai': 2, 'explanations': 0}


def test_read_timeout_leaves_first_commit_and_retry_duplicates(request_server, monkeypatch):
    s = request_server
    entered = block_ai(s, monkeypatch)
    with pytest.raises(httpx.ReadTimeout):
        httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload, timeout=.15)
    assert entered.is_set()
    assert s.counts() == {'measurements': 1, 'rules': 1, 'scores': 1, 'ai': 0, 'explanations': 0}
    s.release.set()
    wait_until(lambda: s.counts()['ai'] == 1)
    retry = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload)
    assert retry.status_code == 200
    assert s.counts()['measurements'] == s.counts()['ai'] == 2


def test_response_connection_loss_does_not_rollback_then_retry_duplicates(request_server, monkeypatch):
    s = request_server
    entered = block_ai(s, monkeypatch)
    data = json.dumps(s.payload).encode()
    port = int(s.url.rsplit(':', 1)[1])
    with socket.create_connection(('127.0.0.1', port), timeout=2) as connection:
        head = (f'POST /api/v1/measurements HTTP/1.1\r\nHost: localhost\r\n'
                f'X-NetDoctor-Key: isolated-release-key\r\nContent-Type: application/json\r\n'
                f'Content-Length: {len(data)}\r\nConnection: close\r\n\r\n').encode()
        connection.sendall(head + data)
        assert entered.wait(2)
    assert s.counts()['measurements'] == 1 and s.counts()['ai'] == 0
    s.release.set()
    wait_until(lambda: s.counts()['ai'] == 1)
    retry = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload)
    assert retry.status_code == 200 and s.counts()['measurements'] == 2


def test_concurrent_identical_requests_also_have_no_deduplication(request_server, monkeypatch):
    s = request_server
    block_ai(s, monkeypatch)
    with ThreadPoolExecutor(2) as executor:
        requests = [executor.submit(httpx.post, s.url + '/api/v1/measurements', headers=s.headers, json=s.payload) for _ in range(2)]
        wait_until(lambda: s.counts()['measurements'] == 2)
        s.release.set()
        responses = [f.result(timeout=5) for f in requests]
    assert all(r.status_code == 200 for r in responses)
    assert len({r.json()['id'] for r in responses}) == 2


def test_ai_timeout_still_returns_saved_rule_score_and_explicit_fallback(request_server, monkeypatch):
    s = request_server
    monkeypatch.setattr(main, 'analyze', ai_v2.analyze_v2)
    monkeypatch.setattr(settings, 'ai_total_timeout_seconds', .02)

    def timed_out(payload, seconds):
        time.sleep(seconds + .001)
        raise TimeoutError('isolated deadline')

    monkeypatch.setattr(ai_v2, '_chat', timed_out)
    result = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=s.payload)
    assert result.status_code == 200
    assert result.json()['health_score']['score_version'] == 'health-score-v1.1'
    row = httpx.get(s.url + f"/api/v1/diagnoses/{result.json()['id']}", headers=s.headers).json()
    assert row['ai_diagnosis']['available'] is False
    assert row['ai_diagnosis']['explanation']['source'] == 'deterministic_fallback'
    assert len(row['ai_diagnosis']['explanation']['generation']['attempts']) <= 1
    assert s.counts() == {'measurements': 1, 'rules': 1, 'scores': 1, 'ai': 1, 'explanations': 1}


def test_all_collector_contracts_reach_the_new_ai_sidecar_without_changing_policies(request_server, monkeypatch):
    s = request_server
    fixtures = Path(__file__).parent / 'fixtures'
    payload = copy.deepcopy(s.payload)
    payload['metrics']['link_layer'] = json.loads((fixtures / 'link_layer_full.json').read_text())['metrics']['link_layer']
    quality = json.loads((fixtures / 'measurement_quality.json').read_text())
    for name in ['tcp', 'dns']:
        payload['metrics'][name] = quality['metrics'][name]
    payload['metrics']['throughput'] = json.loads((fixtures / 'throughput_full.json').read_text())['metrics']['throughput']
    monkeypatch.setattr(main, 'analyze', ai_v2.analyze_v2)
    monkeypatch.setattr(ai_v2, '_chat', lambda *args: chat_response())
    response = httpx.post(s.url + '/api/v1/measurements', headers=s.headers, json=payload)
    assert response.status_code == 200, response.text
    mid = response.json()['id']
    got = httpx.get(s.url + f'/api/v1/measurements/{mid}', headers=s.headers).json()
    for category in ['link_layer', 'dns', 'tcp', 'throughput']:
        assert got['metrics'][category] == response.json()['metrics'][category]
    perf = httpx.get(s.url + f'/api/v1/measurements/{mid}/performance', headers=s.headers).json()
    layers = httpx.get(s.url + f'/api/v1/measurements/{mid}/network-layers?policy_version=network-layer-v1.1', headers=s.headers).json()
    diagnosis = httpx.get(s.url + f'/api/v1/diagnoses/{mid}', headers=s.headers).json()
    assert perf['policy_version'] == 'iperf-lab-v1'
    assert layers['policy_version'] == 'network-layer-v1.1'
    assert diagnosis['ai_diagnosis']['explanation']['policy_version'] == 'ai-diagnosis-v2'
    assert s.counts() == {'measurements': 1, 'rules': 1, 'scores': 1, 'ai': 1, 'explanations': 1}
