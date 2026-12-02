"""Offline audit of the supplied campaign. No DB writes, imports of Agent scripts, or traffic tests.

PYTHONPATH=backend .venv/bin/python reports/validate_final_tcp_udp.py --source PATH --database PRIVATE_SNAPSHOT [--ai]
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

from app.performance import evaluate_performance, load_performance_policy
from app.schemas import ThroughputMetrics, MeasurementIn
from app.ai import _measured_facts, analyze_performance


OUTPUT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def write_json(name, value):
    (OUTPUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def write_csv(name, rows):
    with (OUTPUT / name).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-9)


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def expected_state(record, code):
    t = record['throughput']
    protocol = 'tcp' if code.startswith('IPERF_TCP_') else 'udp'
    if t[f'{protocol}_test_status'] != 'ok':
        return 'TEST_ERROR'
    assert t[f'{protocol}_duration_seconds'] >= 5
    if protocol == 'udp':
        assert t['udp_total_packets'] >= 500
    if code.endswith('RETRANSMITS_ELEVATED'):
        return 'POLICY_DISABLED'
    if code.endswith('THROUGHPUT_BELOW_TARGET'):
        violation = t[f'{protocol}_receiver_mbps'] / t[f'{protocol}_target_mbps'] < 0.90
    elif code.endswith('PACKET_LOSS_HIGH'):
        violation = t['udp_loss_pct'] > 3 and t['udp_lost_packets'] >= 3
    else:
        assert code.endswith('JITTER_HIGH')
        violation = t['udp_jitter_ms'] > 20
    return 'DEGRADED' if violation else 'NO_VIOLATION'


def verify_raw(source, record):
    t = record['throughput']
    directory = source / record['metadata']['raw_directory']
    checks = 0
    for p in ('tcp', 'udp'):
        raw = read(directory / f'{p}.json')
        run = read(directory / f'{p}-run.json')
        if t[f'{p}_test_status'] != 'ok':
            assert run['exit_code'] != 0 and raw.get('error')
            assert t[f'{p}_receiver_mbps'] is None
            continue
        assert run['exit_code'] == 0
        sent, received = raw['end']['sum_sent'], raw['end']['sum_received']
        test = raw['start']['test_start']
        pairs = {
            f'{p}_sender_mbps': sent['bits_per_second'] / 1e6,
            f'{p}_receiver_mbps': received['bits_per_second'] / 1e6,
            f'{p}_mbps': received['bits_per_second'] / 1e6,
            f'{p}_duration_seconds': received['seconds'],
            f'{p}_target_mbps': test['target_bitrate'] / 1e6,
            f'{p}_requested_duration_seconds': test['duration'], f'{p}_streams': test['num_streams'],
        }
        if p == 'tcp':
            pairs['tcp_retransmits'] = sent['retransmits']
        else:
            total = sent.get('packets') or received['packets']
            pairs.update(udp_jitter_ms=received['jitter_ms'], udp_loss_pct=received['lost_percent'],
                         udp_lost_packets=received['lost_packets'], udp_total_packets=total,
                         udp_receiver_packets=received['packets'], udp_datagram_bytes=test['blksize'])
            assert abs(100 * received['lost_packets'] / total - t['udp_loss_pct']) <= 0.01
        for key, value in pairs.items():
            assert close(t[key], value), (record['record_id'], key, t[key], value)
            checks += 1
    return checks


def audit(source, database):
    manifest = (source / 'SHA256SUMS').read_bytes()
    manifest_entries = manifest.decode().splitlines()
    for line in manifest_entries:
        digest, name = line.split(None, 1)
        path = (source / name.lstrip('* ')).resolve()
        path.relative_to(source.resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    inputs = read(source / 'diagnostic_inputs.json')
    policy = load_performance_policy().model_dump(mode='json')
    assert inputs['policy_snapshot'] == policy
    records = inputs['physical_baseline'] + inputs['isolated_lab']
    assert len(inputs['physical_baseline']) == 5 and len(inputs['isolated_lab']) == 13
    plans = read(source / 'measurements.json')
    assert len(plans) == 30
    assert sum(row['outcome'] == 'not_run_after_stop' for row in plans) == 12
    csv_rows = list(csv.DictReader((source / 'all_experiments.csv').open()))
    assert len(csv_rows) == len(plans)
    for source_row, csv_row in zip(plans, csv_rows):
        for key, value in source_row.items():
            actual = csv_row[key]
            assert (actual == '' if value is None else close(actual, value) if numeric(value) else actual == str(value)), (key, value)
    db_rows = {row['id']: row for row in database['measurements']}
    scores = {(row['measurement_id'], row['score_version']): row for row in database['scores']}
    ai_rows = {row['measurement_id']: row for row in database['ai']}
    evaluations, wired, rule_rows, raw_checks, intervals, tcp_diagnostics = [], [], [], 0, [], []
    codes = None
    for record in records:
        raw_checks += verify_raw(source, record)
        tcp_raw = read(source / record['metadata']['raw_directory'] / 'tcp.json')
        sender = tcp_raw['end']['streams'][0]['sender']
        tcp_diagnostics.append({'scope': record['metadata']['scope'], 'label': record['record_id'],
                                **{key: sender.get(key) for key in ('retransmits','reorder','max_snd_cwnd','max_snd_wnd','mean_rtt','min_rtt','max_rtt')},
                                'sender_seconds': tcp_raw['end']['sum_sent']['seconds'],
                                'receiver_seconds': tcp_raw['end']['sum_received']['seconds']})
        for index, interval in enumerate(tcp_raw['intervals']):
            stream = interval['streams'][0]
            intervals.append({'scope': record['metadata']['scope'], 'label': record['record_id'], 'interval': index+1,
                              'start_s': stream['start'], 'end_s': stream['end'], 'sender_mbps': stream['bits_per_second']/1e6,
                              **{key: stream.get(key) for key in ('bytes','retransmits','snd_cwnd','rtt','rttvar','reorder')}})
        ThroughputMetrics.model_validate(record['throughput'])
        raw = {'target_profile': record['target_profile'], 'metrics': {'throughput': record['throughput']}}
        result = evaluate_performance(raw, record.get('measurement_id'))
        assert result.policy_hash == inputs['policy_hash']
        scope = record['metadata']['scope']
        evaluations.append({'scope': scope, 'label': record['record_id'], 'condition': record['metadata']['condition'],
                            'measurement_id': record.get('measurement_id'), 'evaluation': result.model_dump(mode='json')})
        codes = [r.code for p in (result.tcp, result.udp) for r in p.rules]
        for p in (result.tcp, result.udp):
            for rule in p.rules:
                assert rule.state == expected_state(record, rule.code), (record['record_id'], rule)
                rule_rows.append({'scope': scope, 'label': record['record_id'], 'measurement_id': record.get('measurement_id'),
                                  'condition': record['metadata']['condition'], 'protocol': 'tcp' if rule.code.startswith('IPERF_TCP_') else 'udp',
                                  'execution_status': p.execution_status, 'overall_status': result.status, 'quality': p.quality,
                                  'rule_code': rule.code, 'state': rule.state, 'value': rule.value, 'unit': rule.unit,
                                  'operator': rule.threshold['operator'], 'threshold': rule.threshold['value'],
                                  'cause_group': rule.cause_group, 'evidence_consistent': 'YES',
                                  'evidence': json.dumps(rule.evidence, ensure_ascii=False), 'reason': rule.reason})
        if scope == 'physical_ethernet':
            mid = record['measurement_id']; db = db_rows[mid]
            original = read(source / record['metadata']['raw_directory'] / 'measurement-original.json')
            declared = MeasurementIn.model_validate(original).model_dump(mode='json')
            assert db['agent_id'] == original['agent_id']
            assert datetime.fromisoformat(db['timestamp']) == datetime.fromisoformat(original['timestamp'])
            for field in ('target_profile', 'network', 'metrics', 'collector_status'):
                assert db[field] == declared[field], (mid, field)
            assert db['metrics']['throughput'] == record['throughput'] and len(record['throughput']) == 27
            assert result.model_dump(mode='json') == record['server_lab_evaluation']
            assert result.status == 'NO_VIOLATION'
            score = scores[(mid, 'health-score-v1.1')]
            ai = ai_rows[mid]
            assert set(ai['measured_facts']) == set(_measured_facts(db))
            t = record['throughput']
            dropped = [f'metrics.{section}.{key}' for section, values in original['metrics'].items() if isinstance(values,dict)
                       for key in values if key not in db['metrics'].get(section,{})]
            wired.append({'measurement_id': mid, 'timestamp': db['timestamp'],
                          'agent_payload_metrics_exact': db['metrics'] == original['metrics'], 'tcp_udp_27_fields_exact': True,
                          'declared_schema_serialization_match': True, 'dropped_extra_fields': ';'.join(dropped),
                          **t, 'lab_status': result.status, 'lab_quality': result.quality,
                          'health_score_v1_1': score['overall_score'], 'health_status': score['overall_severity'],
                          'health_data_quality': score['result']['overall']['quality'],
                          'stored_ai_available': ai['available'], 'stored_ai_facts_exact': True})
    for plan in plans:
        if plan['outcome'] != 'not_run_after_stop':
            continue
        for code in codes:
            rule_rows.append({key: value for key, value in zip(rule_rows[0], [
                'isolated_veth', plan['record_id'], None, plan['condition'], 'tcp' if code.startswith('IPERF_TCP_') else 'udp',
                'NOT_EXECUTED', 'NOT_EXECUTED', 'not_evaluated', code, 'NOT_EXECUTED', None, None, None, None,
                None, 'NOT_APPLICABLE', '{}', '중단 이후 미실행; 정상/장애/미탐으로 집계하지 않음'])})
    summaries = []
    metrics = ['tcp_receiver_mbps', 'tcp_sender_mbps', 'tcp_retransmits', 'tcp_duration_seconds',
               'tcp_receiver_target_ratio', 'udp_receiver_mbps', 'udp_sender_mbps', 'udp_jitter_ms', 'udp_loss_pct',
               'udp_lost_packets', 'udp_total_packets', 'udp_receiver_packets', 'udp_duration_seconds', 'udp_receiver_target_ratio']
    for scope, condition in [('physical_ethernet', 'NORMAL')] + [('isolated_veth', c) for c in ('NORMAL', 'DELAY', 'JITTER', 'LOSS', 'BANDWIDTH')]:
        group = [p for p in plans if p['scope'] == scope and p['condition'] == condition]
        attempted = [p for p in group if p['outcome'] != 'not_run_after_stop']
        ev = [e for e in evaluations if e['scope'] == scope and e['condition'] == condition]
        summary = {'scope': scope, 'condition': condition, 'planned': len(group), 'attempted': len(attempted),
                   'complete': sum(p['outcome'] == 'ok' for p in attempted), 'partial': sum(p['outcome'] == 'partial' for p in attempted),
                   'not_executed': len(group) - len(attempted),
                   'degraded_sets': sum(e['evaluation']['status'] == 'DEGRADED' for e in ev),
                   'no_violation_sets': sum(e['evaluation']['status'] == 'NO_VIOLATION' for e in ev)}
        for metric in metrics:
            values = [p[metric] for p in attempted if numeric(p.get(metric))]
            summary.update({f'{metric}_n': len(values), f'{metric}_missing': len(attempted) - len(values),
                            f'{metric}_mean': statistics.mean(values) if values else None,
                            f'{metric}_sample_sd': statistics.stdev(values) if len(values) > 1 else None,
                            f'{metric}_min': min(values) if values else None, f'{metric}_max': max(values) if values else None})
        summaries.append(summary)
    stat_checks = []
    for expected in csv.DictReader((source / 'condition_statistics.csv').open()):
        group = [p for p in plans if p['scope'] == expected['scope'] and p['condition'] == expected['condition']]
        attempted = [p for p in group if p['outcome'] != 'not_run_after_stop']
        values = [p[expected['metric']] for p in attempted if numeric(p.get(expected['metric']))]
        actual = {'sets_planned': len(group), 'sets_attempted': len(attempted), 'not_executed_n': len(group)-len(attempted),
                  'valid_n': len(values), 'missing_n': len(attempted)-len(values),
                  'mean': statistics.mean(values) if values else None, 'sample_sd': statistics.stdev(values) if len(values)>1 else None,
                  'min': min(values) if values else None, 'max': max(values) if values else None}
        for key, value in actual.items():
            assert expected[key] == '' if value is None else close(expected[key], value), (expected, key, value)
        stat_checks.append({'scope': expected['scope'], 'condition': expected['condition'], 'metric': expected['metric'], 'match': True})
    write_csv('final_wired_baseline.csv', wired)
    write_csv('final_tcp_udp_lab_summary.csv', summaries)
    write_json('final_tcp_udp_lab_summary.json', summaries)
    write_csv('final_tcp_udp_rule_evaluation.csv', rule_rows)
    write_csv('final_tcp_udp_tcp_intervals.csv', intervals)
    write_json('final_tcp_udp_tcp_diagnostics.json', tcp_diagnostics)
    evidence = {'checked_at': datetime.now().astimezone().isoformat(), 'source_directory': str(source),
                'manifest_sha256': hashlib.sha256(manifest).hexdigest(), 'checksum_entries': len(manifest_entries),
                'policy_version': inputs['policy_version'], 'policy_hash': inputs['policy_hash'], 'policy_snapshot': policy,
                'raw_metric_checks': raw_checks, 'statistics_rows_verified': len(stat_checks), 'evaluations': evaluations}
    write_json('final_tcp_udp_validation_evidence.json', evidence)
    write_json('final_tcp_udp_statistics_checks.json', stat_checks)
    print(json.dumps({'checksums': len(manifest_entries), 'raw_metric_checks': raw_checks, 'stats': len(stat_checks),
                      'summary': [{k:s[k] for k in list(s)[:9]} for s in summaries]}, ensure_ascii=False), flush=True)
    return records


def check_ai(records):
    from app import ai
    output = []
    # One physical case, one per fault condition, and the partial-success case.
    chosen = [('physical_ethernet', 'NORMAL-01')] + [('isolated_veth', label) for label in ('DELAY-01','JITTER-01','LOSS-01','BANDWIDTH-01','JITTER-03')]
    post = ai.httpx.post
    for scope, label in chosen:
        record = next(r for r in records if r['metadata']['scope'] == scope and r['record_id'] == label)
        raw = {'metrics': {'throughput': record['throughput']}, 'target_profile': record['target_profile']}
        captured = {}
        def capture(*args, **kwargs):
            response = post(*args, **kwargs)
            captured.update(response.json())
            return response
        ai.httpx.post = capture
        start = time.monotonic()
        try:
            result, error = analyze_performance(raw)
        finally:
            ai.httpx.post = post
        if result:
            assert set(result.measured_facts) == set(_measured_facts(raw))
            if record['throughput']['udp_test_status'] == 'error':
                assert not any(f.startswith('throughput.udp_') for f in result.measured_facts)
        content = captured.get('message', {}).get('content')
        try:
            model_narrative = json.loads(content) if content else None
        except ValueError:
            model_narrative = content
        row = {'scope': scope, 'label': label, 'available': result is not None, 'stored': False,
               'seconds': round(time.monotonic()-start,3), 'error': error,
               'facts_exact': result is not None, 'final': result.model_dump(mode='json') if result else None,
               'model_narrative_before_server_validation': model_narrative}
        output.append(row)
        write_json('final_tcp_udp_ai_validation.json', output)
        print('AI', scope, label, row['available'], row['seconds'], 'facts=',len(result.measured_facts) if result else 0, 'error=',error, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--ai', action='store_true', help='Explicit actual non-persisting Ollama calls; no traffic tests')
    args = parser.parse_args()
    records = audit(args.source, read(args.database))
    if args.ai:
        check_ai(records)
