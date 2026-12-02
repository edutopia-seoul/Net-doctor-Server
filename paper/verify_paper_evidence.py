"""Independent submission audit. Reads shared files; no DB, model, upload or network test."""
from pathlib import Path
import csv,json,math,statistics,collections,datetime
D=Path(__file__).resolve().parent;O=D/'paper-data/verification'
O.mkdir(exist_ok=True)
I=D/'paper-data/inputs'
def rows(n):return list(csv.DictReader((I/n).open(encoding='utf-8-sig')))
def number(x):return None if x in (None,'','null','None') else float(x)
def close(a,b):return a is None and b is None or a is not None and b is not None and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8)
initial=rows('four_condition_measurements.csv');assert len(initial)==20
initial_stats=[]
for c in ['NORMAL','HIGH_LATENCY','PACKET_LOSS','MIXED']:
 r=[x for x in initial if x['condition']==c];assert len(r)==5
 for metric in ['gateway_rtt_ms','gateway_loss_pct','internet_rtt_ms','internet_loss_pct','http_ttfb_ms','tcp_retransmission_pct','dns_system_ms','dns_google_ms']:
  vs=[number(x[metric]) for x in r if number(x[metric]) is not None]
  initial_stats.append(dict(condition=c,metric=metric,n=len(vs),mean=statistics.mean(vs),sample_sd=statistics.stdev(vs),minimum=min(vs),maximum=max(vs)))
for r in rows('four_condition_statistics.csv'):
 s=next((s for s in initial_stats if s['condition']==r['condition'] and s['metric']==r['metric']),None)
 if s:
  assert int(r['valid_n'])==s['n'] and close(number(r['mean']),s['mean']) and close(number(r['sample_sd']),s['sample_sd'])
sc=rows('health_score_v1_vs_v1_1.csv');score=[]
for c in ['NORMAL','HIGH_LATENCY','PACKET_LOSS','MIXED']:
 r=[x for x in sc if x['condition']==c];assert len(r)==5
 score.append({'condition':c,'v1':statistics.mean(number(x['v1_overall']) for x in r),'v11':statistics.mean(number(x['v1_1_overall']) for x in r),'v11_states':dict(collections.Counter(x['v1_1_final_status'] for x in r))})
lab=rows('tcp_udp_lab_28_measurements.csv');expected={(r['label'],r['code']):r for r in rows('tcp_udp_full_campaign_rule_evaluation.csv')};results=[]
for r in lab:
 assert r['iperf_contract_version']=='iperf-summary-v1' and r['test_direction']=='agent_to_target'
 for p in ['tcp','udp']:
  if r[p+'_test_status']=='ok':
   assert number(r[p+'_duration_seconds'])>=5 and number(r[p+'_streams'])==1
   if p=='udp':assert number(r['udp_total_packets'])>=500 and number(r['udp_datagram_bytes'])>0
  ratio=number(r[p+'_receiver_mbps'])/number(r[p+'_target_mbps']) if r[p+'_test_status']=='ok' else None
  rules=[(f'IPERF_{p.upper()}_THROUGHPUT_BELOW_TARGET',ratio,0.9,ratio is not None and ratio<0.9)]
  if p=='tcp':rules.append(('IPERF_TCP_RETRANSMITS_ELEVATED',number(r['tcp_retransmits']),None,False))
  else:rules += [('IPERF_UDP_PACKET_LOSS_HIGH',number(r['udp_loss_pct']),3,number(r['udp_loss_pct']) is not None and number(r['udp_loss_pct'])>3 and number(r['udp_lost_packets'])>=3),('IPERF_UDP_JITTER_HIGH',number(r['udp_jitter_ms']),20,number(r['udp_jitter_ms']) is not None and number(r['udp_jitter_ms'])>20)]
  for code,value,threshold,violated in rules:
   state='TEST_ERROR' if r[p+'_test_status']=='error' else 'POLICY_DISABLED' if code=='IPERF_TCP_RETRANSMITS_ELEVATED' else 'DEGRADED' if violated else 'NO_VIOLATION'
   if code=='IPERF_UDP_THROUGHPUT_BELOW_TARGET' and violated and number(r['udp_loss_pct'])>3 and number(r['udp_lost_packets'])>=3:state='SUPPRESSED_DUPLICATE'
   ex=expected[(r['label'],code)];assert state==ex['state'] and close(value,number(ex['value'])) and close(threshold,number(ex['threshold'])),(r['label'],code)
   results.append({'label':r['label'],'condition':r['condition'],'rule':code,'expected_from_independent_predicate':state,'archived_state':ex['state'],'result':'PASS'})
assert len(results)==140
labstats=[]
for old in rows('tcp_udp_full_campaign_statistics.csv'):
 rs=[r for r in lab if r['session']==old['session'] and r['condition']==old['condition']]
 k=old['metric']
 if k not in rs[0]:continue
 vs=[number(r[k]) for r in rs if number(r[k]) is not None]
 assert int(old['valid_n'])==len(vs)
 if vs:assert close(number(old['mean']),statistics.mean(vs)) and close(number(old['sample_stddev']),statistics.stdev(vs) if len(vs)>1 else None)
 labstats.append({'session':old['session'],'condition':old['condition'],'metric':k,'n':len(vs),'result':'PASS'})
raw_count=0;raw_errors=0
for session,n in [('original','original_diagnostic_inputs.json'),('supplement','supplement_diagnostic_inputs.json')]:
 for r in json.loads((I/n).read_text())['isolated_lab']:
  t=r['throughput']
  for p in ['tcp','udp']:
   raw=json.loads((I/'raw_iperf'/session/r['metadata']['raw_directory']/(p+'.json')).read_text())
   if t[p+'_test_status']!='ok':assert t[p+'_receiver_mbps'] is None and raw.get('error');raw_errors+=1;continue
   rec=raw['end']['sum_received'];send=raw['end']['sum_sent']
   assert close(rec['bits_per_second']/1e6,t[p+'_receiver_mbps']) and close(send['bits_per_second']/1e6,t[p+'_sender_mbps']) and close(rec['seconds'],t[p+'_duration_seconds'])
   if p=='udp':assert close(rec['jitter_ms'],t['udp_jitter_ms']) and close(rec['lost_percent'],t['udp_loss_pct']) and rec['lost_packets']==t['udp_lost_packets']
   raw_count+=1
assert (raw_count,raw_errors)==(55,1)
ai=rows('ai_v2_representative_evaluation.csv');assert len(ai)==12
assert collections.Counter(x['source'] for x in ai)=={'ollama':10,'deterministic_fallback':2}
assert collections.Counter(x['model_facts'] for x in ai)=={'PASS':8,'PARTIAL':4}
assert collections.Counter(x['model_checks'] for x in ai)=={'PASS':5,'PARTIAL':6,'FAIL':1}
raw=json.loads((I/'agent_measurement_53.json').read_text());diag=json.loads((I/'agent_53_diagnosis.json').read_text());facts=diag['ai_diagnosis']['measured_facts'];assert len(facts)==47
for fact in facts:
 path,seen=fact.split('=',1);value=raw['metrics']
 for k in path.split('.'):value=value[k]
 if isinstance(value,(int,float)):assert close(float(value),float(seen)),fact
 elif 'T' in str(value) and str(value)[:4].isdigit():assert datetime.datetime.fromisoformat(str(value).replace('Z','+00:00'))==datetime.datetime.fromisoformat(seen.replace('Z','+00:00')),fact
 else:assert str(value)==seen,(fact,value)
assert raw['metrics']['tcp']['captured_packets']==26 and raw['metrics']['tcp']['controlled_probe']['captured_packets']==240
assert sum(x['status']=='ok' for x in raw['collector_status'])==9
assert raw['metrics']['dns']['cloudflare_ms'] is None
wired=rows('wired_baseline_46_50.csv');assert len(wired)==5 and all(r['lab_status']=='NO_VIOLATION' for r in wired)
for name,rs in [('independent_rule_check.csv',results),('initial_statistics.csv',initial_stats),('lab_statistics_check.csv',labstats)]:
 with (O/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
s={'initial_measurements':20,'initial_stat_groups':len(initial_stats),'score_means':score,'lab_sets':len(lab),'protocol_successes':raw_count,'protocol_failures':raw_errors,'independent_rule_predicates_checked':len(results),'rule_states':dict(collections.Counter(r['archived_state'] for r in results)),'numeric_active_rules':sum(r['archived_state'] in ['DEGRADED','NO_VIOLATION'] for r in results),'session_statistics_checked':len(labstats),'ai_cases':12,'ai_median_seconds':statistics.median(float(r['seconds']) for r in ai),'facts_53_exact':47,'wired_no_violation':len(wired),'component_test_sum_record':384+19+193}
(O/'numeric_summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n');print(json.dumps(s,ensure_ascii=False,indent=2))
