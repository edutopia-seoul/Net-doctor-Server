import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.performance import PerformancePolicy, evaluate_performance, load_performance_policy
from app.ai import _measured_facts, analyze_performance
from test_throughput_schema import api_database, HEADERS
from app.models import AIDiagnosis, Measurement, RuleDiagnosis, HealthScore
from sqlalchemy import func, select


def measurement():
    raw = json.loads((Path(__file__).parent / 'fixtures/throughput_full.json').read_text())
    t = raw['metrics']['throughput']
    t.update(tcp_duration_seconds=6, udp_duration_seconds=6, tcp_requested_duration_seconds=6,
             udp_requested_duration_seconds=6, tcp_retransmits=0, udp_loss_pct=0, udp_lost_packets=0)
    return raw


def by_code(result, code):
    return next(r for p in (result.tcp, result.udp) for r in p.rules if r.code == code)


def test_normal_preview_and_unconfirmed_retransmission_cutoff():
    result = evaluate_performance(measurement())
    assert result.status == 'NO_VIOLATION'
    assert result.mode == 'LAB' and result.computed_on_read
    assert result.tcp.rules[1].state == 'POLICY_DISABLED'
    assert result.tcp.derived['receiver_target_ratio'] == pytest.approx(1.02)
    assert result.tcp.observed['retransmits'] == 0


@pytest.mark.parametrize('protocol', ['tcp', 'udp'])
def test_below_target_does_not_mean_maximum_bandwidth(protocol):
    raw = measurement(); t = raw['metrics']['throughput']
    t[f'{protocol}_receiver_mbps'] = 0.5
    result = evaluate_performance(raw)
    rule = by_code(result, f'IPERF_{protocol.upper()}_THROUGHPUT_BELOW_TARGET')
    assert rule.state == 'DEGRADED'
    assert rule.unit == 'ratio'
    assert result.status == 'DEGRADED'
    assert '최대' in result.limitations[1]


def test_udp_loss_and_rate_are_grouped_without_deleting_evidence():
    raw = measurement(); t = raw['metrics']['throughput']
    t.update(udp_receiver_mbps=1, udp_lost_packets=100, udp_total_packets=1000, udp_loss_pct=10, udp_jitter_ms=25)
    result = evaluate_performance(raw)
    rate, loss, jitter = result.udp.rules
    assert rate.state == 'SUPPRESSED_DUPLICATE'
    assert rate.value == 0.5
    assert rate.cause_group == loss.cause_group
    assert loss.state == jitter.state == 'DEGRADED'
    assert len(result.findings) == 2


@pytest.mark.parametrize('field,value', [('tcp_duration_seconds', 3), ('udp_duration_seconds', 3), ('udp_total_packets', 5)])
def test_short_or_low_sample_is_not_normal_or_fault(field, value):
    raw = measurement(); raw['metrics']['throughput'][field] = value
    result = evaluate_performance(raw)
    assert result.status == 'INSUFFICIENT_DATA'
    assert 'LOW_SAMPLE' in {r.state for p in (result.tcp, result.udp) for r in p.rules}


@pytest.mark.parametrize('status,state', [('error', 'TEST_ERROR'), ('timeout', 'TEST_ERROR'), ('skipped', 'SKIPPED')])
def test_failed_udp_is_never_loss_or_zero_mbps(status, state):
    raw = measurement(); raw['metrics']['throughput']['udp_test_status'] = status
    result = evaluate_performance(raw)
    assert all(value is None for value in result.udp.observed.values())
    assert all(r.state == state for r in result.udp.rules)
    assert result.tcp.observed['receiver_mbps'] == 5.1
    assert result.status == ('PARTIAL' if state == 'TEST_ERROR' else 'INSUFFICIENT_DATA')
    assert not any(f.startswith('throughput.udp_') for f in _measured_facts(raw))


def test_both_skipped_and_empty_old_schema():
    raw = measurement()
    for p in ('tcp', 'udp'):
        raw['metrics']['throughput'][p + '_test_status'] = 'skipped'
    assert evaluate_performance(raw).status == 'SKIPPED'
    assert evaluate_performance({'metrics': {}}).tcp.execution_status == 'not_measured'
    old = evaluate_performance({'metrics': {'throughput': {'tcp_mbps': 5, 'udp_loss_pct': 0}}})
    assert old.tcp.observed['receiver_mbps'] == 5
    assert old.status == 'INSUFFICIENT_DATA'


@pytest.mark.parametrize('field', ['tcp_target_mbps', 'udp_target_mbps', 'test_direction', 'udp_datagram_bytes'])
def test_unknown_settings_are_not_filled(field):
    raw = measurement(); raw['metrics']['throughput'][field] = None
    result = evaluate_performance(raw)
    assert any(r.state == 'UNKNOWN_CONFIGURATION' for p in (result.tcp, result.udp) for r in p.rules)
    if field.endswith('target_mbps'):
        assert getattr(result, field[:3]).derived['receiver_target_ratio'] is None


@pytest.mark.parametrize('ratio,state', [(0.8999, 'DEGRADED'), (0.9, 'NO_VIOLATION'), (1.05, 'NO_VIOLATION')])
def test_ratio_boundaries(ratio, state):
    raw = measurement(); raw['metrics']['throughput']['tcp_receiver_mbps'] = 5 * ratio
    assert evaluate_performance(raw).tcp.rules[0].state == state


def test_loss_needs_both_percentage_and_lost_sample():
    raw = measurement(); t = raw['metrics']['throughput']
    t.update(udp_loss_pct=4, udp_lost_packets=2)
    assert evaluate_performance(raw).udp.rules[1].state == 'NO_VIOLATION'
    t['udp_lost_packets'] = 3
    assert evaluate_performance(raw).udp.rules[1].state == 'DEGRADED'


def test_absolute_retransmits_never_becomes_percentage_or_fault():
    raw = measurement(); raw['metrics']['throughput']['tcp_retransmits'] = 1000
    result = evaluate_performance(raw)
    assert result.tcp.rules[1].value == 1000
    assert result.tcp.rules[1].unit == 'count'
    assert result.tcp.rules[1].state == 'POLICY_DISABLED'


def test_policy_validation_and_no_input_mutation():
    policy = load_performance_policy().model_dump()
    for value in (0, float('nan'), float('inf')):
        with pytest.raises(ValidationError):
            PerformancePolicy.model_validate(policy | {'min_duration_seconds': value})
    raw = measurement(); before = copy.deepcopy(raw)
    assert evaluate_performance(raw).policy_hash == evaluate_performance(raw).policy_hash
    assert raw == before


def test_measured_facts_exclude_settings_and_alias_duplicates():
    facts = _measured_facts(measurement())
    assert 'throughput.tcp_receiver_mbps=5.1' in facts
    assert 'throughput.tcp_retransmits=0' in facts
    assert not any('target' in f or 'streams=' in f or 'requested' in f or 'test_status' in f or 'iperf_version' in f for f in facts)
    assert not any(f.startswith('throughput.tcp_mbps=') for f in facts)


def test_performance_ai_context_grounding_and_failure(monkeypatch):
    from app import ai
    sent = {}
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {'message': {'content': json.dumps({'severity': 'critical', 'confidence': 'HIGH',
                'measured_facts': ['made up 999 Mbps'], 'hypotheses': ['추가 확인이 필요할 수 있습니다'],
                'recommendations': ['반복 측정하세요']})}}
    def post(*args, **kwargs):
        sent.update(kwargs['json']); return Response()
    monkeypatch.setattr(ai.httpx, 'post', post)
    raw = measurement(); raw['metrics']['throughput']['udp_duration_seconds'] = 3
    result, error = analyze_performance(raw)
    assert not error and result.confidence == 'LOW' and result.severity == 'normal'
    assert result.measured_facts == _measured_facts({'metrics': {'throughput': raw['metrics']['throughput']}})
    assert '보류' in result.primary_cause
    context = json.loads(sent['messages'][1]['content'])['measurement']['performance_context']
    tcp = context['protocols']['tcp']
    assert tcp['configured_parameters']['target_mbps'] == 5
    assert tcp['observed_metrics']['receiver_mbps'] == 5.1
    assert tcp['derived_values']['receiver_target_ratio'] == pytest.approx(1.02)
    def unavailable(*a, **k): raise RuntimeError('unavailable')
    monkeypatch.setattr(ai.httpx, 'post', unavailable)
    result, error = analyze_performance(raw)
    assert result is None and error


def test_readonly_api_ai_and_history_do_not_change_stored_rows(api_database, monkeypatch):
    client, connection, _ = api_database
    response = client.post('/api/v1/measurements', json=measurement(), headers=HEADERS)
    assert response.status_code == 200, response.text
    identifier = response.json()['id']
    from app import ai
    # The API now invokes the versioned engine; the legacy helper remains unit tested.
    monkeypatch.setattr('app.main.analyze', lambda *a: (None, 'unavailable'))
    models = [Measurement, RuleDiagnosis, AIDiagnosis, HealthScore]
    counts = [connection.scalar(select(func.count()).select_from(m)) for m in models]
    original = client.get(f'/api/v1/diagnoses/{identifier}', headers=HEADERS).json()
    assert client.get(f'/api/v1/measurements/{identifier}/performance').status_code == 401
    result = client.get(f'/api/v1/measurements/{identifier}/performance', headers=HEADERS)
    assert result.status_code == 200
    assert result.json()['policy_version'] == 'iperf-lab-v1'
    assert result.json()['tcp']['rules'][0]['state'] == 'NO_VIOLATION'
    fallback = client.post(f'/api/v1/measurements/{identifier}/performance-analysis', headers=HEADERS)
    assert fallback.status_code == 200 and not fallback.json()['available']
    assert fallback.json()['stored'] is False
    assert client.get(f'/api/v1/measurements/{identifier + 100}/performance', headers=HEADERS).status_code == 404
    assert client.get('/api/v1/agents/demo-agent/history', headers=HEADERS).json()[0]['performance_evaluation'] == result.json()
    assert [connection.scalar(select(func.count()).select_from(m)) for m in models] == counts
    assert client.get(f'/api/v1/diagnoses/{identifier}', headers=HEADERS).json() == original


@pytest.mark.parametrize('udp_status,expected', [('ok', '수집은 성공'), ('error', '일부 프로토콜'), ('skipped', '자료가 부족')])
def test_ai_primary_distinguishes_short_success_from_failed_test(monkeypatch, udp_status, expected):
    from app import ai
    monkeypatch.setattr(ai, 'analyze', lambda *a: (ai.StructuredAI(), None))
    raw = measurement(); raw['metrics']['throughput'].update(tcp_duration_seconds=3, udp_duration_seconds=3, udp_test_status=udp_status)
    result, error = analyze_performance(raw)
    assert error is None and expected in result.primary_cause
