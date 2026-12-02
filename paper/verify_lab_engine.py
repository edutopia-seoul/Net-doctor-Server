"""Replay included frozen iperf-lab-v1. Requires pydantic/PyYAML; no DB/HTTP/AI calls."""
from pathlib import Path
import sys,json,csv,math
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'verification-engine'))
from performance import evaluate_performance

def number(x):return None if x in (None,'','null') else float(x)
def main():
 data=ROOT/'paper-data/inputs';expected={(r['label'],r['code']):r for r in csv.DictReader((data/'tcp_udp_full_campaign_rule_evaluation.csv').open())};results=[];count=0
 for name in ['original_diagnostic_inputs.json','supplement_diagnostic_inputs.json']:
  for r in json.loads((data/name).read_text())['isolated_lab']:
   result=evaluate_performance({'target_profile':r['target_profile'],'metrics':{'throughput':r['throughput']}},None).model_dump(mode='json')
   for protocol in ['tcp','udp']:
    for rule in result[protocol]['rules']:
     old=expected[r['record_id'],rule['code']]
     assert rule['state']==old['state'],(r['record_id'],rule['code'])
     for a,b in [(rule['value'],number(old['value'])),(rule['threshold']['value'],number(old['threshold']))]:
      assert a is None and b is None or a is not None and b is not None and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8)
     count+=1
   results.append({'label':r['record_id'],'evaluation':result})
 assert len(results)==28 and count==140
 out=ROOT/'paper-data/derived';out.mkdir(parents=True,exist_ok=True)
 (out/'actual_engine_replay.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
 print('PASS: 28 sets / 140 states, values and thresholds match archived evaluation')
if __name__=='__main__':main()
