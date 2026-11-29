import asyncio
import copy
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app import ai_v2, main
from app.ai_evidence import build_evidence
from app.config import settings
from app.models import AIExplanation, AIDiagnosis, Measurement
from test_throughput_schema import api_database, HEADERS, NORMAL


FULL = json.loads((Path(__file__).parent / 'fixtures/link_layer_full.json').read_text())
RULE = {'severity': 'normal', 'triggered_rules': [], 'findings': []}


def narrative():
    return {'summary': {'text': '운영 규칙의 평가 범위에서 경보가 관측되지 않았습니다.', 'evidence_ids': ['rule_engine']},
            'possible_causes': [],
            'impact': {'text': '사용자 영향은 추가 관측을 통해 확인해야 합니다.', 'evidence_ids': ['measurement_scope']},
            'recommended_checks': [{'text': 'Resolver별 응답 상태를 나누어 확인하세요.', 'evidence_ids': ['metrics.dns']}]}


def chat_response(value=None, **changes):
    value = copy.deepcopy(value or narrative())
    cause = value['possible_causes'][0] if value['possible_causes'] else None
    value = {'summary': value['summary']['text'], 'summary_evidence_ids': value['summary']['evidence_ids'],
             'possible_cause': cause['text'] if cause else None, 'possible_cause_evidence_ids': cause['evidence_ids'] if cause else [],
             'recommended_check': value['recommended_checks'][0]['text'], 'check_evidence_ids': value['recommended_checks'][0]['evidence_ids']}
    return {'done': True, 'done_reason': 'stop', 'eval_count': 100,
            'message': {'content': json.dumps(value, ensure_ascii=False)}, **changes}


def test_evidence_includes_real_link_probe_dns_and_policy_scopes():
    raw = copy.deepcopy(FULL)
    raw['metrics']['tcp']['controlled_probe'] = {'status': 'ok', 'captured_packets': 236}
    raw['metrics']['dns']['resolver_results'] = {'cloudflare': {'status': 'connection_refused', 'rcode': None}}
    snapshot = copy.deepcopy(raw)
    context = build_evidence(raw | {'health_score': {'overall': {'score': 100, 'quality': 'low_confidence'}, 'categories': {}}}, RULE, [])
    source = {e['evidence_id']: e['value'] for e in context['evidence']}
    assert source['metrics.link_layer'] == raw['metrics']['link_layer']
    assert source['metrics.tcp.controlled_probe']['captured_packets'] == 236
    assert 'controlled_probe' not in source['metrics.tcp']
    assert source['metrics.dns']['resolver_results']['cloudflare']['rcode'] is None
    assert source['health_score']['overall']['score'] == 100 and context['confidence'] == 'LOW'
    assert source['network_layers.L5']['assessment_status'] == 'NOT_ASSESSED'
    assert source['network_layers.L6']['assessment_status'] == 'NOT_ASSESSED'
    assert raw == snapshot


@pytest.mark.parametrize('text,ref,reason', [
    ('확인되지 않은 지표를 사용했습니다.', 'invented.metric', 'unknown_evidence'),
    ('인터넷 응답은 999밀리초입니다.', 'metrics.internet_ping', 'model_generated_number'),
    ('추가 측정이 필요할 가능성', 'rule_engine', 'incomplete_sentence'),
    ('추가 측정이 필요할 가능성.', 'rule_engine', 'incomplete_sentence'),
    ('네트워크 상태는 정상입니다.', 'health_score', 'unsupported_scope'),
    ('전체 경로가 정상입니다.', 'rule_engine', 'unsupported_scope'),
    ('방화벽을 비활성화하세요.', 'metrics.dns', 'unsupported_intervention'),
    ('케이블을 교체하세요.', 'metrics.link_layer', 'unsupported_intervention'),
    ('ISP 장애가 발생했습니다.', 'metrics.dns', 'unsupported_scope'),
    ('세션 계층은 정상입니다.', 'network_layers.L5', 'unsupported_scope'),
    ('DNS 응답 코드 REFUSED가 확인되었습니다.', 'metrics.dns', 'transport_refusal'),
    ('Cloudflare 질의는 성공했습니다.', 'metrics.dns', 'resolver_status_contradiction'),
    ('UDP 데이터그램의 재전송을 분석하세요.', 'performance.udp', 'udp_retransmissions_are_not'),
])
def test_rejects_unsupported_claims(text, ref, reason):
    context = build_evidence({'metrics': {'dns': {'resolver_results': {'cloudflare': {'status': 'connection_refused', 'rcode': None}}}}}, RULE, [])
    value = narrative(); value['summary'] = {'text': text, 'evidence_ids': [ref]}
    with pytest.raises(ValueError, match=reason):
        ai_v2.validate_narrative(value, context)


def test_hypotheses_must_be_tentative_and_reference_real_input():
    context = build_evidence(NORMAL, RULE, [])
    value = narrative(); value['possible_causes'] = [{'text': '공통 경로의 영향 때문입니다.', 'evidence_ids': ['metrics.gateway_ping']}]
    with pytest.raises(ValueError, match='tentative'):
        ai_v2.validate_narrative(value, context)
    value['possible_causes'][0]['text'] = '공통 경로의 영향일 가능성이 있습니다.'
    assert ai_v2.validate_narrative(value, context)


def test_traceroute_claim_needs_trace_reference_and_cannot_imply_access_failure():
    context = build_evidence(NORMAL, RULE, [])
    value = narrative()
    value['summary'] = {'text': '트래서루트에 타임아웃이 관측되었습니다.', 'evidence_ids': ['metrics.gateway_ping']}
    with pytest.raises(ValueError, match='claim_reference_mismatch'):
        ai_v2.validate_narrative(value, context)


def test_user_experience_is_not_measured_and_dns_partial_is_not_global_health():
    context = build_evidence(NORMAL, RULE, [])
    value = narrative(); value['impact']['text'] = '사용자의 웹 브라우저는 정상적으로 작동합니다.'
    with pytest.raises(ValueError, match='impact_must_be_conditional'):
        ai_v2.validate_narrative(value, context)
    value = narrative(); value['summary'] = {'text': 'DNS는 일부만 작동하고 있습니다.', 'evidence_ids': ['metrics.dns']}
    with pytest.raises(ValueError, match='describe_resolver'):
        ai_v2.validate_narrative(value, context)
    value['summary'] = narrative()['summary']
    value['possible_causes'] = [{'text': '라우팅 정보가 누락되었을 수 있습니다.', 'evidence_ids': ['metrics.traceroute']}]
    with pytest.raises(ValueError, match='traceroute_does_not_prove'):
        ai_v2.validate_narrative(value, context)


def test_schema_output_and_completion_metadata(monkeypatch):
    sent = []
    monkeypatch.setattr(ai_v2, '_chat', lambda body, seconds: sent.append(body) or chat_response())
    result, error = ai_v2.analyze_v2(NORMAL, RULE, [])
    assert error is None and result.explanation['source'] == 'ollama'
    assert sent[0]['format']['required'] == ['summary', 'summary_evidence_ids', 'possible_cause', 'possible_cause_evidence_ids', 'recommended_check', 'check_evidence_ids']
    assert '$defs' not in sent[0]['format']
    assert sent[0]['format']['properties']['summary']['pattern'] == '^[^0-9]+$'
    assert result.explanation['generation']['attempts'][0]['done_reason'] == 'stop'
    assert result.rule_findings == RULE['findings']
    assert 'metrics.dns' in sent[0]['format']['properties']['summary_evidence_ids']['items']['enum']
    assert 'impact' not in sent[0]['format']['properties']
    assert result.explanation['impact']['text'] == ai_v2.IMPACT_LIMIT


def test_quality_can_cite_score_sample_and_resolved_ip_is_not_resolver():
    context = build_evidence(NORMAL, RULE, [])
    value = narrative(); value['summary'] = {'text': 'TCP 표본 품질의 확인이 필요합니다.', 'evidence_ids': ['health_score']}
    assert ai_v2.validate_narrative(value, context)
    value['recommended_checks'][0] = {'text': '해당 IP 주소를 DNS 서버로 질의하여 확인하세요.', 'evidence_ids': ['metrics.dns']}
    with pytest.raises(ValueError, match='resolved_address_is_not'):
        ai_v2.validate_narrative(value, context)


def test_performance_focus_and_relevant_fallback_for_isolated_data(monkeypatch):
    sent = []
    monkeypatch.setattr(ai_v2, '_chat', lambda body, seconds: sent.append(body) or chat_response(done_reason='length'))
    raw = {'analysis_scope': 'isolated_namespace', 'metrics': {'throughput': {'tcp_test_status': 'ok', 'udp_test_status': 'error'}}}
    result, error = ai_v2.analyze_v2(raw, RULE, [])
    assert error and 'EXPECTED' in sent[0]['messages'][0]['content']
    assert len(result.explanation['recommended_checks']) == 1
    assert result.explanation['recommended_checks'][0]['evidence_ids'] == ['performance.tcp', 'performance.udp']
    assert all('DNS' not in c for c in result.recommendations)


@pytest.mark.parametrize('response', [
    chat_response(message={'content': '{"summary":'}),
    chat_response(done_reason='length'),
    chat_response(done=False),
    chat_response(message={'content': '{}'}),
])
def test_invalid_output_has_bounded_retry_and_explicit_fallback(monkeypatch, response):
    calls = []
    monkeypatch.setattr(ai_v2, '_chat', lambda *a: calls.append(1) or response)
    result, error = ai_v2.analyze_v2(NORMAL, RULE, [])
    assert error and len(calls) == 2
    assert result.explanation['source'] == 'deterministic_fallback'
    assert result.explanation['possible_causes'] == []


def test_retry_can_recover_without_patching_sentence(monkeypatch):
    values = iter([chat_response(done_reason='length'), chat_response()])
    monkeypatch.setattr(ai_v2, '_chat', lambda *a: next(values))
    result, error = ai_v2.analyze_v2(NORMAL, RULE, [])
    assert error is None and len(result.explanation['generation']['attempts']) == 2


def test_async_http_has_absolute_deadline(monkeypatch):
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, *args, **kwargs): await asyncio.sleep(1)
    monkeypatch.setattr(ai_v2.httpx, 'AsyncClient', Client)
    with pytest.raises(TimeoutError):
        ai_v2._chat({}, .01)


def test_unavailable_does_not_escape_and_preserves_actual_null(monkeypatch):
    def unavailable(*args): raise httpx.ConnectError('offline')
    monkeypatch.setattr(ai_v2, '_chat', unavailable)
    raw = {'metrics': {'dns': {'system_ms': None, 'google_ms': 0}}}
    result, error = ai_v2.analyze_v2(raw, RULE, [])
    assert error and result.explanation['source'] == 'deterministic_fallback'
    dns = next(x for x in result.explanation['observed_findings'] if x['evidence_id'] == 'metrics.dns')['value']
    assert dns['system_ms'] is None and dns['google_ms'] == 0


def test_new_upload_stores_versioned_sidecar_and_preview_is_readonly(api_database, monkeypatch):
    client, connection, _ = api_database
    monkeypatch.setattr(ai_v2, '_chat', lambda *args: chat_response())
    monkeypatch.setattr(main, 'analyze', ai_v2.analyze_v2)
    row = client.post('/api/v1/measurements', json=NORMAL, headers=HEADERS).json()
    path = f"/api/v1/measurements/{row['id']}/ai-analysis"
    original = client.get(f"/api/v1/diagnoses/{row['id']}", headers=HEADERS).json()
    assert original['ai_diagnosis']['available']
    assert original['ai_diagnosis']['explanation']['policy_version'] == 'ai-diagnosis-v2'
    assert connection.scalar(select(func.count()).select_from(AIExplanation)) == 1
    assert client.post(path).status_code == 401
    preview = client.post(path, headers=HEADERS)
    assert preview.status_code == 200 and preview.json()['stored'] is False
    assert preview.json()['analysis']['explanation']['source'] == 'ollama'
    assert client.get(f"/api/v1/diagnoses/{row['id']}", headers=HEADERS).json() == original
    assert connection.scalar(select(func.count()).select_from(AIExplanation)) == 1
    assert client.post('/api/v1/measurements/999/ai-analysis', headers=HEADERS).status_code == 404


def test_v2_failure_keeps_measurement_rule_score_and_marks_unavailable(api_database, monkeypatch):
    client, connection, _ = api_database
    monkeypatch.setattr(ai_v2, '_chat', lambda *args: chat_response(done_reason='length'))
    monkeypatch.setattr(main, 'analyze', ai_v2.analyze_v2)
    row = client.post('/api/v1/measurements', json=NORMAL, headers=HEADERS).json()
    diagnosis = client.get(f"/api/v1/diagnoses/{row['id']}", headers=HEADERS).json()
    assert not diagnosis['ai_diagnosis']['available']
    assert diagnosis['ai_diagnosis']['explanation']['source'] == 'deterministic_fallback'
    assert diagnosis['rule_diagnosis']['severity'] == 'normal'
    assert row['health_score']['overall']['score'] == 100


@pytest.mark.parametrize('protocol,text,error', [
    ('udp', 'UDP 손실이 발생했습니다.', 'failed_test_is_not_performance'),
    ('tcp', 'TCP 재전송률을 확인했습니다.', 'retransmit_count_is_not'),
])
def test_failed_udp_and_tcp_count_are_not_reinterpreted(protocol, text, error):
    context = build_evidence(NORMAL, RULE, [])
    source = next(x for x in context['evidence'] if x['evidence_id'] == f'performance.{protocol}')
    source['value']['execution_status'] = 'error' if protocol == 'udp' else 'ok'
    value = narrative(); value['summary'] = {'text': text, 'evidence_ids': [f'performance.{protocol}']}
    with pytest.raises(ValueError, match=error): ai_v2.validate_narrative(value, context)


def test_no_second_attempt_after_total_deadline(monkeypatch):
    clock = iter([0, 0, 121, 121])
    monkeypatch.setattr(ai_v2.time, 'monotonic', lambda: next(clock))
    calls = []
    monkeypatch.setattr(ai_v2, '_chat', lambda *args: calls.append(1) or chat_response(done_reason='length'))
    result, error = ai_v2.analyze_v2(NORMAL, RULE, [])
    assert error == 'total_deadline_exceeded' and len(calls) == 1
    assert result.explanation['source'] == 'deterministic_fallback'


def test_isolated_scope_is_explicit_and_missing_metrics_are_not_filled():
    raw = {'analysis_scope': 'isolated_namespace', 'metrics': {'throughput': {}}}
    context = build_evidence(raw, RULE | {'available': False}, [])
    sources = {x['evidence_id']: x['value'] for x in context['evidence']}
    assert sources['metrics.link_layer'] is None and sources['metrics.internet_ping'] is None
    assert sources['health_score'] is None
    assert sources['measurement_scope']['scope'] == 'isolated_namespace'
    assert any('Namespace' in item for item in context['limitations'])


def test_engine_exception_cannot_rollback_saved_measurement(api_database, monkeypatch):
    client, connection, _ = api_database
    def broken(*args): raise ValueError('invalid_context')
    monkeypatch.setattr(main, 'analyze', broken)
    response = client.post('/api/v1/measurements', json=NORMAL, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()['health_score']['overall']['score'] == 100
    assert connection.scalar(select(func.count()).select_from(Measurement)) == 1
    assert connection.scalar(select(AIDiagnosis.available)) is False
