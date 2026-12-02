"""Read-only supplement audit. Keeps the original campaign and production data unchanged."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
import time

from validate_final_tcp_udp import read, close, numeric, verify_raw, expected_state, write_csv, write_json
from app.performance import evaluate_performance, load_performance_policy
from app.schemas import ThroughputMetrics
from app.ai import _measured_facts, analyze_performance


BASE = Path(__file__).resolve().parent
ORIGINAL = BASE / 'final_tcp_udp_validation/final_tcp_udp_validation_2026-11-29'
SUPPLEMENT = BASE / 'final_tcp_udp_validation/supplement_2026-11-30/final_tcp_udp_supplement_2026-11-30'
METRICS = ['tcp_receiver_mbps','tcp_sender_mbps','tcp_retransmits','tcp_duration_seconds',
           'udp_receiver_mbps','udp_sender_mbps','udp_jitter_ms','udp_loss_pct','udp_lost_packets',
           'udp_total_packets','udp_receiver_packets','udp_duration_seconds']


def verify_manifest(root):
    entries = (root/'SHA256SUMS').read_text().splitlines()
    names = []
    for line in entries:
        digest, name = line.split(None,1)
        p = (root/name.lstrip(' *')).resolve(); p.relative_to(root.resolve())
        assert hashlib.sha256(p.read_bytes()).hexdigest() == digest, name
        names.append(name)
    assert len(names) == len(set(names))
    return len(entries)


def statistics_for(records, condition, metric):
    group = [r for r in records if r['metadata']['condition'] == condition]
    values = [r['throughput'].get(metric) for r in group if numeric(r['throughput'].get(metric))]
    return {'attempted_n':len(group),'valid_n':len(values),'missing_n':len(group)-len(values),
            'mean':statistics.mean(values) if values else None,
            'sample_stddev':statistics.stdev(values) if len(values)>1 else None,
            'min':min(values) if values else None,'max':max(values) if values else None}


def main(with_ai=False):
    original_entries, supplement_entries = verify_manifest(ORIGINAL), verify_manifest(SUPPLEMENT)
    report = SUPPLEMENT.parent/'FINAL_TCP_UDP_SUPPLEMENT_AGENT.md'
    assert hashlib.sha256(report.read_bytes()).hexdigest() == '20e90e1ab7ae318c563b43c1e81db7104066f57b8089ab5c086564e201030611'
    old_inputs, new_inputs = read(ORIGINAL/'diagnostic_inputs.json'), read(SUPPLEMENT/'diagnostic_inputs.json')
    old, new = old_inputs['isolated_lab'], new_inputs['isolated_lab']
    assert len(old)==13 and len(new)==15
    assert new_inputs['reference_policy_snapshot'] == old_inputs['policy_snapshot'] == load_performance_policy().model_dump(mode='json')
    assert new_inputs['reference_policy_hash'] == old_inputs['policy_hash']
    labels = [r['record_id'] for r in old+new]
    assert len(set(labels))==28
    missing = {r['record_id'] for r in read(ORIGINAL/'measurements.json') if r['outcome']=='not_run_after_stop'}
    assert {r['record_id'] for r in new if r['metadata']['condition']!='JITTER_HIGH'} == missing
    assert set(r['record_id'] for r in new if r['metadata']['condition']=='JITTER_HIGH') == {'JITTER_HIGH-01','JITTER_HIGH-02','JITTER_HIGH-03'}
    compatibility = []
    for condition in ('NORMAL','DELAY','JITTER','LOSS','BANDWIDTH'):
        unknown_configuration=[]
        old_group = [r for r in old if r['metadata']['condition']==condition]
        new_group = [r for r in new if r['metadata']['condition']==condition]
        a = ORIGINAL/old_group[0]['metadata']['raw_directory']
        expected_shaping = read(a/'shaping-commands.json')
        for r in old_group+new_group:
            source = ORIGINAL if r in old_group else SUPPLEMENT
            directory = source/r['metadata']['raw_directory']
            assert read(directory/'shaping-commands.json') == expected_shaping
            for p in ('tcp','udp'):
                assert read(directory/f'{p}-run.json')['command'] == read(a/f'{p}-run.json')['command']
            for key in ('iperf_contract_version','iperf_version','test_direction','tcp_target_mbps','udp_target_mbps',
                        'tcp_requested_duration_seconds','udp_requested_duration_seconds','tcp_streams','udp_streams','udp_datagram_bytes'):
                if r['throughput'][key] is None and r['throughput']['udp_test_status']=='error' and key.startswith('udp_'):
                    unknown_configuration.append({'label':r['record_id'],'field':key})
                else:
                    assert r['throughput'][key] == old_group[0]['throughput'][key],(r['record_id'],key)
        compatibility.append({'condition':condition,'shaping_commands_equal':True,'client_commands_equal':True,
                              'workload_contract_equal':True,'listener_lifecycle_equal':False,
                              'historical_unknown_configuration':unknown_configuration,
                              'pool_statistics_across_sessions':False,
                              'reason':'persistent listener vs per-protocol one-off, readiness/exit checks, and server limits changed'})
    evaluated, rule_rows, logs, raw_checks = [], [], [], 0
    for session, records, source in [('original_persistent',old,ORIGINAL),('supplement_oneoff',new,SUPPLEMENT)]:
        for r in records:
            raw_checks += verify_raw(source,r)
            ThroughputMetrics.model_validate(r['throughput'])
            raw = {'metrics':{'throughput':r['throughput']},'target_profile':r['target_profile']}
            result = evaluate_performance(raw)
            assert result.policy_hash == old_inputs['policy_hash']
            evaluated.append({'session':session,'label':r['record_id'],'condition':r['metadata']['condition'],
                              'source':str(source/r['metadata']['raw_directory']), 'evaluation':result.model_dump(mode='json')})
            for protocol in ('tcp','udp'):
                for rule in getattr(result,protocol).rules:
                    assert rule.state == expected_state(r,rule.code),(r['record_id'],rule.code,rule.state)
                    rule_rows.append({'session':session,'label':r['record_id'],'condition':r['metadata']['condition'],
                                      'protocol':protocol,'execution_status':getattr(result,protocol).execution_status,
                                      'quality':getattr(result,protocol).quality,'overall_status':result.status,
                                      'code':rule.code,'state':rule.state,'value':rule.value,'unit':rule.unit,
                                      'threshold':rule.threshold['value'],'operator':rule.threshold['operator'],
                                      'cause_group':rule.cause_group,'evidence_consistent':'YES','reason':rule.reason})
            if session=='supplement_oneoff':
                directory=source/r['metadata']['raw_directory']
                t=r['throughput']; assert t['tcp_test_status']==t['udp_test_status']=='ok'
                timeline=read(directory/'timeline.json')
                events={ (e['protocol'],e['event']):e for e in timeline }
                timestamp=lambda value:datetime.fromisoformat(value)
                previous=None
                for p in ('tcp','udp'):
                    listener, run = read(directory/f'{p}-listener.json'), read(directory/f'{p}-run.json')
                    assert listener['exit_code']==run['exit_code']==0 and listener['aborted'] is False
                    assert not run['json_error']
                    assert '-1' in listener['command'] and '--server-bitrate-limit' in listener['command']
                    assert listener['command'][listener['command'].index('--server-bitrate-limit')+1]=='10M'
                    assert listener['command'][listener['command'].index('--server-max-duration')+1]=='10'
                    ready=events[(p,'listener_ready')]
                    assert 'LISTEN' in ready['sockets']
                    assert timestamp(listener['started_at']) <= timestamp(ready['at']) <= timestamp(run['started_at'])
                    assert timestamp(run['finished_at']) <= timestamp(listener['finished_at'])
                    if previous is not None: assert previous<=timestamp(listener['started_at'])
                    previous=timestamp(listener['finished_at'])
                    stderr = (directory/f'{p}-listener.stderr.txt').read_text()
                    client_stderr=(directory/f'{p}.stderr.txt').read_text()
                    logs.append({'label':r['record_id'],'protocol':p,'listener_exit':0,'client_exit':0,
                                 'listener_ready_before_client':True,'prior_listener_exited':True,
                                 'listener_stderr_nonempty':bool(stderr.strip()),'client_stderr_nonempty':bool(client_stderr.strip()),
                                 'tcp_duration':t['tcp_duration_seconds'],'udp_duration':t['udp_duration_seconds'],
                                 'udp_total_packets':t['udp_total_packets']})
                assert not read(directory/'cleanup.json')['errors']
                for name in ('qdisc-before.json','qdisc-applied.json','qdisc-after-tcp.json','qdisc-after-udp.json','qdisc-restored.json'):
                    assert (directory/name).is_file()
    checked_stats=[]
    new_stats=read(SUPPLEMENT/'condition_statistics.json')
    campaign_reference=read(SUPPLEMENT/'campaign_statistics.json')['statistics']
    for cohort, rows, records in [('supplement',new_stats,new),('agent_pooled_reference_only',campaign_reference,old+new)]:
        for expected in rows:
            actual=statistics_for(records,expected['condition'],expected['metric'])
            for k,v in actual.items():
                assert (expected[k] is None if v is None else close(expected[k],v)),(cohort,expected,k,v)
            assert expected['planned_n']==actual['attempted_n']
            checked_stats.append({'cohort':cohort,'condition':expected['condition'],'metric':expected['metric'],'match':True})
    stats=[]
    for session, records in [('original_persistent',old),('supplement_oneoff',new)]:
        for condition in dict.fromkeys(r['metadata']['condition'] for r in records):
            for metric in METRICS:
                stats.append({'session':session,'condition':condition,'metric':metric,**statistics_for(records,condition,metric)})
    counts=[]
    for condition in ('NORMAL','DELAY','JITTER','LOSS','BANDWIDTH','JITTER_HIGH'):
        group=[r for r in old+new if r['metadata']['condition']==condition]
        ev=[e for e in evaluated if e['condition']==condition]
        counts.append({'condition':condition,'attempted':len(group),
                       'tcp_ok':sum(r['throughput']['tcp_test_status']=='ok' for r in group),
                       'udp_ok':sum(r['throughput']['udp_test_status']=='ok' for r in group),
                       'complete':sum(r['throughput']['test_status']=='ok' for r in group),
                       'partial':sum(r['throughput']['test_status']=='partial' for r in group),
                       'degraded_sets':sum(e['evaluation']['status']=='DEGRADED' for e in ev),
                       'no_violation_sets':sum(e['evaluation']['status']=='NO_VIOLATION' for e in ev)})
    assert sum(r['complete'] for r in counts)==27 and sum(r['partial'] for r in counts)==1
    high=[e for e in evaluated if e['condition']=='JITTER_HIGH']
    assert len(high)==3
    assert all(next(r for r in e['evaluation']['udp']['rules'] if r['code']=='IPERF_UDP_JITTER_HIGH')['state']=='DEGRADED' for e in high)
    assert len(rule_rows)==140
    write_csv('tcp_udp_full_campaign_rule_evaluation.csv',rule_rows)
    write_csv('tcp_udp_full_campaign_statistics.csv',stats)
    write_csv('tcp_udp_full_campaign_counts.csv',counts)
    write_csv('tcp_udp_supplement_listener_checks.csv',logs)
    write_json('tcp_udp_supplement_evidence.json',{'checked_at':datetime.now().astimezone().isoformat(),
               'source':str(SUPPLEMENT),'files_transferred':sum(p.is_file() for p in SUPPLEMENT.parent.rglob('*')),
               'original_manifest_entries':original_entries,'supplement_manifest_entries':supplement_entries,
               'policy_version':old_inputs['policy_version'],'policy_hash':old_inputs['policy_hash'],
               'policy_snapshot':old_inputs['policy_snapshot'],'raw_metric_checks':raw_checks,
               'statistics_rows_checked':len(checked_stats),'statistics_checks':checked_stats,
               'compatibility':compatibility,'counts':counts,'evaluations':evaluated,
               'agent_tests':read(SUPPLEMENT/'tests.json'),'pooled_statistics_authorized':False})
    print('CHECKS',{'old_manifest':original_entries,'new_manifest':supplement_entries,'raw_values':raw_checks,
                    'stats':len(checked_stats),'rule_states':dict(Counter(r['state'] for r in rule_rows))},flush=True)
    print('COUNTS',counts,flush=True)
    if with_ai:
        r=next(r for r in new if r['record_id']=='JITTER_HIGH-01')
        raw={'metrics':{'throughput':r['throughput']},'target_profile':r['target_profile']}
        from app import ai
        post=ai.httpx.post; captured={}
        def capture(*args,**kwargs):
            response=post(*args,**kwargs);captured.update(response.json());return response
        ai.httpx.post=capture; started=time.monotonic()
        try: result,error=analyze_performance(raw)
        finally: ai.httpx.post=post
        if result: assert set(result.measured_facts)==set(_measured_facts(raw))
        output={'label':r['record_id'],'available':result is not None,'stored':False,'seconds':round(time.monotonic()-started,3),
                'facts_exact':result is not None,'error':error,'result':result.model_dump(mode='json') if result else None,
                'model_narrative_before_validation':captured.get('message',{}).get('content')}
        write_json('tcp_udp_supplement_ai_validation.json',output)
        print('AI',r['record_id'],output['available'],output['seconds'],'error=',error,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ai',action='store_true',help='One actual non-storing Ollama call')
    main(parser.parse_args().ai)
