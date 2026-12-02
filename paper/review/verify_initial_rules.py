from pathlib import Path
import importlib.util,json,csv
B=Path(__file__).resolve().parents[1]/'verification-engine';D=Path(__file__).resolve().parents[1]/'paper-data/inputs'
spec=importlib.util.spec_from_file_location('audit_readonly_rule20',B/'rule_engine.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
checks=[]
for r in csv.DictReader((D/'four_condition_measurements.csv').open(encoding='utf-8-sig')):
 def num(k):return None if r[k] in ('null','') else float(r[k])
 metrics={'gateway_ping':{'avg_rtt_ms':num('gateway_rtt_ms'),'packet_loss_pct':num('gateway_loss_pct')},'internet_ping':{'avg_rtt_ms':num('internet_rtt_ms'),'packet_loss_pct':num('internet_loss_pct')},'dns':{k:num('dns_'+k) for k in ['system_ms','google_ms','cloudflare_ms']},'tcp':{'retransmission_pct':num('tcp_retransmission_pct')},'http':{'ttfb_ms':num('http_ttfb_ms')}}
 out=m.diagnose(metrics,str(B/'rules.yaml'));assert out['severity']==r['rule_severity'];assert set(out['triggered_rules'])==set(json.loads(r['triggered_rules']))
 checks.append({'measurement_id':r['measurement_id'],'label':r['label'],'severity':out['severity'],'rules':out['triggered_rules'],'result':'PASS'})
assert len(checks)==20
(Path(__file__).parent/'initial_rule20_check.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n');print('20/20 stored Rule states/codes match archived policy on the archived metric subset')
