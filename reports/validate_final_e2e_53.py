"""Audit frozen read-only PostgreSQL data and existing GET results; never POST."""
from pathlib import Path
import json
import hashlib
import math
from urllib.request import Request, urlopen

from app.ai import _measured_facts
from app.ai_evidence import AIExplanationOut
from app.ai_v2 import validate_narrative

root = Path(__file__).resolve().parents[1]
backup = Path(Path('/tmp/netdoctor-final-e2e-backup-path').read_text().strip())
data = json.loads((backup / 'db-before.json').read_text())
prior_path = Path(Path('/tmp/netdoctor-release-backup-path').read_text().strip())
prior = json.loads((prior_path / 'db-before.json').read_text())
key = next(x.split('=', 1)[1].strip().strip('\"\'') for x in (root / '.env').read_text().splitlines() if x.startswith('AGENT_API_KEY='))

def get(path):
    with urlopen(Request('http://127.0.0.1:8000' + path, headers={'X-NetDoctor-Key': key}), timeout=10) as response:
        assert response.status == 200
        return json.load(response)

m = next(r for r in data['measurements'] if r['id'] == 53)
api = get('/api/v1/measurements/53')
diagnosis = get('/api/v1/diagnoses/53')
score = get('/api/v1/measurements/53/health-score')
perf = get('/api/v1/measurements/53/performance')
layers = get('/api/v1/measurements/53/network-layers?policy_version=network-layer-v1.1')
for field in ['agent_id', 'network', 'metrics', 'collector_status', 'target_profile']:
    assert api[field] == m[field], field
assert diagnosis['measurement'] == api
assert perf == api['performance_evaluation']
checks = []
def equal(path, actual, expected, digits=None):
    match = round(actual, digits) == expected if digits is not None else actual == expected
    checks.append({'path': path, 'agent_report': expected, 'stored': actual, 'match': match,
                   'comparison': f'rounded {digits} decimals' if digits is not None else 'exact'})
    assert match, checks[-1]

link = m['metrics']['link_layer']; tcp = m['metrics']['tcp']; probe = tcp['controlled_probe']; t = m['metrics']['throughput']
for field, expected in {'interface': 'enp1s0', 'carrier': True, 'operstate': 'up', 'speed_mbps': 100, 'duplex': 'full', 'counter_interval_valid': True}.items():
    equal('metrics.link_layer.' + field, link[field], expected)
for field, expected in {'rx_packets': 3693, 'tx_packets': 6872, 'rx_errors': 0, 'tx_errors': 0, 'rx_dropped': 0, 'tx_dropped': 0}.items():
    equal('metrics.link_layer.counters_delta.' + field, link['counters_delta'][field], expected)
    assert link['counters_after'][field] - link['counters_before'][field] == expected
for field, expected in {'tcp_target_mbps': 5, 'tcp_retransmits': 0, 'udp_target_mbps': 2, 'udp_loss_pct': 0, 'udp_total_packets': 1037, 'udp_receiver_packets': 1037}.items():
    equal('metrics.throughput.' + field, t[field], expected)
for field, expected in {'tcp_receiver_mbps': 5.065981, 'udp_receiver_mbps': 2.001272, 'udp_jitter_ms': .056575}.items():
    equal('metrics.throughput.' + field, t[field], expected, 6)
assert math.isclose(t['tcp_duration_seconds'], 6, abs_tol=.01) and math.isclose(t['udp_duration_seconds'], 6, abs_tol=.01)
equal('metrics.tcp.captured_packets', tcp['captured_packets'], 26)
equal('metrics.tcp.controlled_probe.captured_packets', probe['captured_packets'], 240)
equal('metrics.tcp.controlled_probe.successful_connections', probe['successful_connections'], 20)
equal('metrics.tcp.controlled_probe.requested_connections', probe['requested_connections'], 20)
statuses = m['collector_status']; equal('collector_status.ok_count', sum(x['status']=='ok' for x in statuses), 9)
assert [x['name'] for x in statuses if x['status']=='partial'] == ['dns']
assert m['metrics']['dns']['cloudflare_ms'] is None
assert m['metrics']['dns']['resolver_results']['cloudflare'] == {'status':'connection_refused','rcode':None,'transport':'udp'}
assert diagnosis['rule_diagnosis'] == {'severity':'normal','findings':[],'triggered_rules':[]}
assert score['score_version']=='health-score-v1.1' and score['overall']['score']==100 and score['overall']['quality']=='low_confidence'
assert score['categories']['tcp']['sample_size']==26 and score['categories']['dns']['quality']=='partial'
assert perf['policy_version']=='iperf-lab-v1' and perf['status']=='NO_VIOLATION'
assert layers['policy_version']=='network-layer-v1.1'
assert [x['assessment_status'] for x in layers['layers']] == ['NO_VIOLATION']*4 + ['NOT_ASSESSED']*2 + ['WARNING']

ai = next(r for r in data['ai'] if r['measurement_id']==53)
sidecar = next(r for r in data['explanations'] if r['measurement_id']==53)
e = sidecar['result']; AIExplanationOut.model_validate(e)
assert sidecar['policy_version']==e['policy_version']=='ai-diagnosis-v2'
assert ai['available'] is True and ai['error'] is None and e['source']=='ollama'
assert diagnosis['ai_diagnosis']['explanation']==e
for field in ['severity','primary_cause','confidence','measured_facts','rule_findings','hypotheses','impact','recommendations','additional_checks','model','error','available']:
    assert diagnosis['ai_diagnosis'][field]==ai[field],field
facts = _measured_facts({'metrics':m['metrics']})
assert len(facts)==len(ai['measured_facts'])==47 and set(facts)==set(ai['measured_facts'])
sources = {x['evidence_id']:x for x in e['observed_findings']}
assert len(sources)==len(e['observed_findings'])
for category in ['link_layer','gateway_ping','internet_ping','dns','traceroute','http']:
    assert sources['metrics.'+category]['value']==m['metrics'][category]
assert sources['metrics.tcp']['value']=={k:v for k,v in tcp.items() if k!='controlled_probe'}
assert sources['metrics.tcp.controlled_probe']['value']==probe
stored_score = next(x for x in data['scores'] if x['measurement_id']==53)
assert sources['health_score']['value']==stored_score['result'] | {'created_at': stored_score['created_at'].replace('+00:00', 'Z')}
for protocol in ['tcp','udp']:
    assert sources['performance.'+protocol]['value']['observed']==perf[protocol]['observed']
for layer in layers['layers']:
    assert sources[f"network_layers.L{layer['layer_number']}"]['value']=={key:layer[key] for key in ['layer_name','data_quality','layer_number','assessment_status','related_rule_codes']}
texts=[e['summary'],e['impact'],*e['possible_causes'],*e['recommended_checks']]
assert all(ref in sources for text in texts for ref in text['evidence_ids'])
validate_narrative({k:e[k] for k in ['summary','impact','possible_causes','recommended_checks']},{'evidence':e['observed_findings']})
assert e['generation']['attempts'][0]['done_reason']=='stop' and e['generation']['attempts'][0]['valid'] is True
assert ai['hypotheses']==[] and e['possible_causes']==[]

new_ids=sorted({r['id'] for r in data['measurements']}-{r['id'] for r in prior['measurements']})
assert new_ids==[53]
assert [r['id'] for r in data['measurements'] if r['agent_id']==m['agent_id'] and r['timestamp']==m['timestamp']]==[53]
protected={}
for table in ['measurements','rules','ai','scores','explanations']:
    key_name='id' if table=='measurements' else 'measurement_id'
    current=[r for r in data[table] or [] if 21<=r[key_name]<=52]
    original=[r for r in prior[table] or [] if 21<=r[key_name]<=52]
    assert current==original,table
    protected[table]=current
hash53=hashlib.sha256(json.dumps({k:[r for r in data[k] or [] if r['id' if k=='measurements' else 'measurement_id']==53] for k in ['measurements','rules','ai','scores','explanations']},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
result={'measurement_id':53,'actual_agent_id':m['agent_id'],'timestamp':m['timestamp'],'independent_agent_original_file_checked':False,'agent_comparison_source':'Current user message; supplied Agent original #53 file not present in reports dataset','agent_report_checks':checks,'all_jsonb_api_values_equal':True,'collectors':statuses,'actual_durations':{k:t[k] for k in ['tcp_duration_seconds','udp_duration_seconds']},'rule':diagnosis['rule_diagnosis'],'score':score,'performance':perf,'layers':layers,'new_ids_since_release_readiness':new_ids,'same_agent_timestamp_ids':[53],'server_permanent_deduplication':False,'measured_fact_count':47,'measured_facts_exact':True,'valid_evidence_ids':list(sources),'stored_ai_explanation':e,'protected_21_52_sha256':hashlib.sha256(json.dumps(protected,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),'measurement_53_all_results_sha256':hash53}
(root/'reports/final_e2e_53_crosscheck.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'id':53,'report_values_matched':len(checks),'facts_exact':len(facts),'evidence_ids_valid':len(sources),'new_ids':new_ids,'jsonb_api_equal':True,'independent_agent_file':False},ensure_ascii=False))
