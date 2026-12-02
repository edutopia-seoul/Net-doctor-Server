from pathlib import Path
import importlib.util,json
B=Path(__file__).resolve().parents[1]/'verification-engine'
spec=importlib.util.spec_from_file_location('audit_readonly_rules',B/'rule_engine.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cases={'all_empty':{},'only_dns_success':{'dns':{'system_ms':0}},'only_tcp_packet_count_zero':{'tcp':{'captured_packets':0}},'all_null':{'dns':{'system_ms':None},'tcp':{'retransmission_pct':None}}}
out={k:m.diagnose(v,str(B/'rules.yaml')) for k,v in cases.items()}
assert out['all_empty']['triggered_rules']==['INSUFFICIENT_DATA']
assert out['only_dns_success']['severity']=='normal' and out['only_dns_success']['triggered_rules']==[]
assert out['only_tcp_packet_count_zero']['severity']=='normal' and out['only_tcp_packet_count_zero']['triggered_rules']==[]
(Path(__file__).parent/'rule_counterexamples.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print('4 Rule counterexample cases saved')
