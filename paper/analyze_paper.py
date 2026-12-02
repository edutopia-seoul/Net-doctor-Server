"""Reproduce paper statistics from included shared files. No DB, HTTP, LLM or network tests."""
from pathlib import Path
import csv,json,statistics,math,collections,hashlib,datetime,re
ROOT=Path(__file__).resolve().parent; INPUT=ROOT/'paper-data/inputs'; OUT=ROOT/'paper-data/derived'

def read(n):
 with (INPUT/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def num(x):
 if x is None or x in ('','null','None'):return None
 v=float(x);assert math.isfinite(v);return v
def summary(v):
 x=[num(t) for t in v if num(t) is not None]
 return dict(n=len(x),mean=statistics.mean(x) if x else None,sd=statistics.stdev(x) if len(x)>1 else None,min=min(x) if x else None,max=max(x) if x else None)
def close(a,b):return a is None and b is None or a is not None and b is not None and math.isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-8)
def write_csv(n,rows):
 with (OUT/n).open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def pm(s,d=3):return '--' if s['mean'] is None else f"{s['mean']:.{d}f} $\\pm$ {s['sd']:.{d}f}" if s['sd'] is not None else f"{s['mean']:.{d}f}"
def table(n,cols,head,rows):
 (OUT/n).write_text('\\begin{tabular}{'+cols+'}\n\\toprule\n'+head+'\\\\\\midrule\n'+'\n'.join(' & '.join(re.sub(r'(?<!\\)_', r'\\_', str(c)) for c in r)+r' \\' for r in rows)+'\n\\bottomrule\n\\end{tabular}\n',encoding='utf-8')
def main():
 OUT.mkdir(parents=True,exist_ok=True); checks={};stats=[]
 initial=read('four_condition_measurements.csv');assert len(initial)==20 and {int(x['measurement_id']) for x in initial}==set(range(21,41))
 conds=['NORMAL','HIGH_LATENCY','PACKET_LOSS','MIXED']; labels=['Normal','Latency','Loss','Mixed']
 imetrics=['gateway_rtt_ms','internet_rtt_ms','internet_loss_pct','http_ttfb_ms','tcp_retransmission_pct','dns_system_ms']; ini={}
 for c in conds:
  r=[x for x in initial if x['condition']==c];assert len(r)==5
  ini[c]={m:summary([x[m] for x in r]) for m in imetrics}
  stats.extend(dict(cohort='historical_wifi',session='2026-09-28',condition=c,metric=m,**s) for m,s in ini[c].items())
 for old in read('four_condition_statistics.csv'):
  if old['metric'] in imetrics:
   s=ini[old['condition']][old['metric']]
   assert int(old['valid_n'])==s['n'] and all(close(num(old[k]),s[v]) for k,v in [('mean','mean'),('sample_sd','sd'),('min','min'),('max','max')])
 checks['initial_20_statistics_match']=True
 table('initial_table.tex','lrrrrr',r'조건 & Gateway RTT & Internet RTT & ICMP 손실 & HTTP TTFB & TCP 재전송',[[lab]+[pm(ini[c][m]) for m in imetrics[:5]] for c,lab in zip(conds,labels)])
 compare=read('health_score_v1_vs_v1_1.csv');assert len(compare)==20;score=[]
 for c,lab in zip(conds,labels):
  r=[x for x in compare if x['condition'] in (c,{'HIGH_LATENCY':'LATENCY','PACKET_LOSS':'LOSS'}.get(c,c))]
  assert len(r)==5
  row={'condition':c,'v1':summary([x['v1_overall'] for x in r])['mean'],'v11':summary([x['v1_1_overall'] for x in r])['mean']}
  row.update({m:summary([x[m] for x in r])['mean'] for m in ['local','internet','dns','tcp','http']});score.append(row)
 table('score_table.tex','lrrrrrrr',r'조건 & v1 Overall & v1.1 Overall & Local & Internet & DNS & TCP & HTTP',[[lab]+[f"{x[k]:.2f}" for k in ['v1','v11','local','internet','dns','tcp','http']] for x,lab in zip(score,labels)])
 write_csv('score_means.csv',score)
 wired=read('wired_baseline_46_50.csv');assert [int(x['measurement_id']) for x in wired]==list(range(46,51)) and all(x['lab_status']=='NO_VIOLATION' for x in wired)
 table('wired_table.tex','rrrrrrr',r'ID & TCP 수신(Mbps) & UDP 수신(Mbps) & Jitter (ms) & Loss (\%) & UDP packets & Score',[[x['measurement_id'],f"{num(x['tcp_receiver_mbps']):.6f}",f"{num(x['udp_receiver_mbps']):.6f}",f"{num(x['udp_jitter_ms']):.6f}",f"{num(x['udp_loss_pct']):.3f}",x['udp_total_packets'],x['health_score_v1_1']] for x in wired])
 wifi=read('wifi_measurements.csv');assert len(wifi)==12
 wm=['tcp_receiver_mbps','tcp_retransmits','udp_receiver_mbps','udp_jitter_ms','udp_loss_pct'];wifi_stats={}
 for c in ['NORMAL','DELAY','JITTER','LOSS']:
  r=[x for x in wifi if x['condition']==c];assert len(r)==3
  wifi_stats[c]={m:summary([x[m] for x in r]) for m in wm}
  for s in read('wifi_condition_summary.csv'):
   if s['condition']==c:
    for m in wm:assert close(wifi_stats[c][m]['mean'],num(s[m+'_mean'])) and close(wifi_stats[c][m]['sd'],num(s[m+'_sd']))
 table('wifi_table.tex','lrrrrr',r'조건 & TCP 수신(Mbps) & TCP 재전송(회) & UDP 수신(Mbps) & Jitter (ms) & Loss (\%)',[[c]+[pm(wifi_stats[c][m]) for m in wm] for c in wifi_stats])
 lab=read('tcp_udp_lab_28_measurements.csv');ar=read('agent_lab_28.csv');assert len(lab)==len(ar)==28
 A={x['label']:x for x in ar};assert len(A)==28
 for x in lab:
  for k in ['tcp_receiver_mbps','udp_receiver_mbps','udp_jitter_ms','udp_loss_pct','tcp_retransmits','udp_lost_packets','udp_total_packets']:
   assert close(num(x[k]),num(A[x['label']][k])),(x['label'],k)
 lm=['tcp_receiver_mbps','tcp_retransmits','udp_receiver_mbps','udp_jitter_ms','udp_loss_pct','tcp_duration_seconds','udp_duration_seconds','udp_total_packets','tcp_sender_mbps','udp_sender_mbps','udp_lost_packets','udp_receiver_packets'];groups={}
 order=['NORMAL','DELAY','JITTER','LOSS','BANDWIDTH','JITTER_HIGH']
 for sess in ['original_persistent','supplement_oneoff']:
  for c in order:
   rows=[x for x in lab if x['session']==sess and x['condition']==c]
   if not rows:continue
   g={m:summary([x[m] for x in rows]) for m in lm};groups[(sess,c)]=g
   stats.extend(dict(cohort='isolated_veth',session=sess,condition=c,metric=m,**s) for m,s in g.items())
 for old in read('tcp_udp_full_campaign_statistics.csv'):
  if old['metric'] not in lm:continue
  s=groups[old['session'],old['condition']][old['metric']]
  assert int(old['valid_n'])==s['n'] and all(close(num(old[k]),s[v]) for k,v in [('mean','mean'),('sample_stddev','sd'),('min','min'),('max','max')]),old
 tcp_rows=[];udp_rows=[]
 for (sess,c),g in groups.items():
  se='초기' if sess=='original_persistent' else '보완'
  tcp_rows.append([se,c,g['tcp_receiver_mbps']['n'],pm(g['tcp_receiver_mbps'],6),pm(g['tcp_retransmits'],3)])
  udp_rows.append([se,c,g['udp_receiver_mbps']['n'],pm(g['udp_receiver_mbps'],6),pm(g['udp_jitter_ms'],6),pm(g['udp_loss_pct'],6)])
 table('lab_tcp_table.tex','llrrr',r'세션 & 조건 & 유효 n & TCP 수신(Mbps) & 재전송(회)',tcp_rows)
 table('lab_udp_table.tex','llrrrr',r'세션 & 조건 & 유효 n & UDP 수신(Mbps) & Jitter (ms) & Loss (\%)',udp_rows)
 rules=read('tcp_udp_full_campaign_rule_evaluation.csv');assert len(rules)==140
 counter=collections.Counter(x['state'] for x in rules);assert counter=={'DEGRADED':21,'NO_VIOLATION':88,'POLICY_DISABLED':28,'TEST_ERROR':3};assert all(x['evidence_consistent']=='YES' for x in rules)
 codes={'tcp':'IPERF_TCP_THROUGHPUT_BELOW_TARGET','loss':'IPERF_UDP_PACKET_LOSS_HIGH','jitter':'IPERF_UDP_JITTER_HIGH'}
 rule_rows=[]
 for c in order:
  rows=[x for x in lab if x['condition']==c];co=[x for x in rules if x['condition']==c]
  hits={k:sum(x['code']==code and x['state']=='DEGRADED' for x in co) for k,code in codes.items()}
  rule_rows.append([c,len(rows),sum(x['tcp_test_status']=='ok' for x in rows),sum(x['udp_test_status']=='ok' for x in rows),hits['tcp'],hits['loss'],hits['jitter']])
 table('rule_table.tex','lrrrrrr',r'조건 & 세트 & TCP성공 & UDP성공 & TCP목표미달 & UDP손실 & UDP지터',rule_rows)
 raw_checks=0
 for sess,n in [('original','original_diagnostic_inputs.json'),('supplement','supplement_diagnostic_inputs.json')]:
  obj=json.loads((INPUT/n).read_text())
  for record in obj['isolated_lab']:
   t=record['throughput'];base=INPUT/'raw_iperf'/sess/record['metadata']['raw_directory']
   for proto in ['tcp','udp']:
    j=json.loads((base/(proto+'.json')).read_text());end=j.get('end') or {}
    if t[proto+'_test_status']!='ok':assert j.get('error') and t[proto+'_receiver_mbps'] is None;continue
    rec=end['sum_received'];send=end['sum_sent']
    assert close(t[proto+'_receiver_mbps'],rec['bits_per_second']/1e6)
    assert close(t[proto+'_sender_mbps'],send['bits_per_second']/1e6)
    assert close(t[proto+'_duration_seconds'],rec['seconds'])
    if proto=='udp':
     assert close(t['udp_jitter_ms'],rec['jitter_ms']) and close(t['udp_loss_pct'],rec['lost_percent'])
     assert t['udp_lost_packets']==rec['lost_packets'] and t['udp_receiver_packets']==rec['packets']
     assert t['udp_total_packets']==send['packets']
     if t['udp_total_packets'] and t['udp_lost_packets'] is not None:assert abs(t['udp_loss_pct']-100*t['udp_lost_packets']/t['udp_total_packets'])<=0.01+1e-12
    else:assert t['tcp_retransmits']==send['retransmits']
    raw_checks+=1
 assert raw_checks==55
 ai=read('ai_v2_representative_evaluation.csv');assert len(ai)==12
 assert collections.Counter(x['source'] for x in ai)=={'ollama':10,'deterministic_fallback':2}
 assert collections.Counter(x['model_facts'] for x in ai)=={'PASS':8,'PARTIAL':4}
 assert collections.Counter(x['model_checks'] for x in ai)=={'PASS':5,'PARTIAL':6,'FAIL':1}
 table('ai_table.tex','lrlrr',r'사례 & 시간 (s) & 최종 설명 출처 & 서술 사실 & 권고',[[x['label'].replace('Measurement-','ID '),x['seconds'],'Fallback' if x['source']=='deterministic_fallback' else 'Ollama',x['model_facts'],x['model_checks']] for x in ai])
 agent=json.loads((INPUT/'agent_measurement_53.json').read_text());get=json.loads((INPUT/'agent_53_get_measurement.json').read_text())
 def normalize(v):
  if isinstance(v,dict):return {k:normalize(x) for k,x in v.items()}
  if isinstance(v,list):return [normalize(x) for x in v]
  if isinstance(v,str) and len(v)>20 and v[4:5]=='-' and 'T' in v:
   try:return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).isoformat()
   except ValueError:pass
  return v
 for k in ['timestamp','network','metrics','collector_status','target_profile']:assert normalize(agent[k])==normalize(get[k]),k
 assert get['id']==53
 m=agent['metrics'];ll=m['link_layer'];assert ll['counters_delta']['rx_packets']==3693 and ll['counters_delta']['tx_packets']==6872
 for k,v in ll['counters_delta'].items():assert v==ll['counters_after'][k]-ll['counters_before'][k]
 diagnosis=json.loads((INPUT/'agent_53_diagnosis.json').read_text());AI=diagnosis['ai_diagnosis'];ex=AI['explanation'];assert len(AI['measured_facts'])==47 and AI['available'] and ex['source']=='ollama' and ex['policy_version']=='ai-diagnosis-v2'
 assert m['tcp']['captured_packets']==26 and m['tcp']['controlled_probe']['captured_packets']==240
 assert m['dns']['cloudflare_ms'] is None and m['dns']['resolver_results']['cloudflare']['rcode'] is None
 table('counter_table.tex','lrrr',r'Counter & 시작 & 종료 & 증가량',[[k.replace('_',r'\_'),ll['counters_before'][k],ll['counters_after'][k],ll['counters_delta'][k]] for k in ll['counters_delta']])
 quality=[]
 for mid in [51,52,53]:
  j=json.loads((INPUT/f'agent_measurement_{mid}.json').read_text());v=j['metrics'];p=v['tcp']['controlled_probe'];quality.append([mid,v['tcp']['captured_packets'],p['captured_packets'],str(p['successful_connections'])+'/'+str(p['requested_connections']),v['dns']['system_ms'],v['dns']['google_ms']])
 table('quality_table.tex','rrrrrr',r'ID & 기존TCP표본 & Probe표본 & 성공/요청연결 & System DNS (ms) & Google DNS (ms)',quality)
 # Compact plot CSVs keep the full precision of means and n−1 SD.
 write_csv('initial_plot.csv',[dict(x=i,condition=c,**{m:s['mean'] for m,s in ini[c].items()},**{m+'_sd':s['sd'] for m,s in ini[c].items()}) for i,c in enumerate(conds)])
 sample_rows=[]
 for ci,c in enumerate(conds):
  for j,r in enumerate([x for x in initial if x['condition']==c]):
   sample_rows.append(dict(x=ci+(j-2)*0.045,measurement_id=r['measurement_id'],**{m:r[m] for m in imetrics}))
 write_csv('initial_samples.csv',sample_rows)
 write_csv('score_plot.csv',[dict(x=i,**x) for i,x in enumerate(score)])
 labplots=[]
 for i,c in enumerate(order):
  row={'x':i,'condition':c}
  for sess,pref in [('original_persistent','o'),('supplement_oneoff','s')]:
   for met in lm[:5]:
    su=groups.get((sess,c),{}).get(met,{});row[pref+'_'+met]=su.get('mean');row[pref+'_'+met+'_sd']=su.get('sd')
  labplots.append(row)
 write_csv('lab_plot.csv',[{k:('nan' if v is None else v) for k,v in r.items()} for r in labplots])
 jitter=[x for x in lab if x['condition']=='JITTER_HIGH'];assert len(jitter)==3 and all(num(x['udp_jitter_ms'])>20 for x in jitter)
 write_csv('jitter_positive.csv',[dict(x=i+1,label=x['label'],jitter_ms=x['udp_jitter_ms']) for i,x in enumerate(jitter)])
 write_csv('all_statistics.csv',stats)
 ratio=ini['HIGH_LATENCY']['http_ttfb_ms']['mean']/ini['NORMAL']['http_ttfb_ms']['mean']
 data={'initial':ini,'score':score,'wifi':wifi_stats,'lab':{s+'|'+c:g for (s,c),g in groups.items()},'raw_protocol_summaries_verified':raw_checks,'rule_states':dict(counter),'rule_rows':rule_rows,'ai_median_seconds':statistics.median(num(x['seconds']) for x in ai),'ai_mean_seconds':statistics.mean(num(x['seconds']) for x in ai),'agent_53_shared_payload_matches_archived_get':True,'agent_53_source_scope':'Sanitized payload vs archived sanitized GET; no new live DB query','http_latency_ratio':ratio,'overall_test_pass_sum':384+19+193}
 (OUT/'verification.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 macros={'LatencyTtfbRatio':f'{ratio:.3f}','AITimeMedian':f"{data['ai_median_seconds']:.3f}",'RawSummariesChecked':str(raw_checks)}
 (OUT/'numbers.tex').write_text('\n'.join('\\newcommand{\\'+k+'}{'+v+'}' for k,v in macros.items())+'\n')
 print(json.dumps({'historical_n':len(initial),'wired_n':len(wired),'wifi_n':len(wifi),'lab_sets':len(lab),'raw_summaries':raw_checks,'rule_rows':len(rules),'ai_median':data['ai_median_seconds'],'e2e_shared_comparison':True},ensure_ascii=False))
if __name__=='__main__':main()
