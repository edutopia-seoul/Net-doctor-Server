"""Separate model schema/reference checks, human prose review and server facts."""
import csv
import hashlib
import json
import re
import statistics
from pathlib import Path

from app.ai_evidence import NarrativeDraft

root = Path(__file__).resolve().parents[1]
data = json.loads((root / 'reports/ai_finalization_evaluation.json').read_text())
reviews = json.loads((root / 'reports/ai_narrative_review.json').read_text())['cases']
fingerprint = hashlib.sha256(b''.join((root / p).read_bytes() for p in ['backend/app/ai_v2.py', 'backend/app/ai_evidence.py', 'backend/app/config.py'])).hexdigest()
assert len(data['cases']) == 12 and len({row['label'] for row in data['cases']}) == 12
rows = []
for case in data['cases']:
    assert case['implementation_hash'] == fingerprint or case.get('revalidation', {}).get('validated_implementation_hash') == fingerprint
    explanation = case['after']['explanation']
    review = reviews[case['label']]
    known = {e['evidence_id'] for e in explanation['observed_findings']}
    draft = None
    if case['raw_responses']:
        try:
            draft = NarrativeDraft.model_validate_json(case['raw_responses'][-1]['message']['content'])
        except ValueError:
            pass
    refs = [] if draft is None else draft.summary_evidence_ids + draft.possible_cause_evidence_ids + draft.check_evidence_ids
    texts = [] if draft is None else [draft.summary, draft.recommended_check] + ([draft.possible_cause] if draft.possible_cause else [])
    complete = bool(draft and case['raw_responses'][-1].get('done_reason') == 'stop' and all(re.search(r'(?:다|요|까)[.!?。]$', text.strip()) for text in texts))
    row = {'label': case['label'], 'source': explanation['source'], 'seconds': case['seconds'],
           'model_json_structure': 'PASS' if draft else 'FAIL', 'model_sentence_completion': 'PASS' if complete else 'FAIL',
           'model_reference_ids': 'PASS' if draft and all(ref in known for ref in refs) else 'FAIL',
           'model_facts': review['facts'], 'model_causes': review['causes'], 'model_checks': review['checks'],
           'server_facts_integrity': case['checks']['server_facts_integrity'],
           'server_limitations_display': 'PASS' if explanation['limitations'] else 'FAIL',
           'fallback': 'PASS' if explanation['source'] == 'deterministic_fallback' else 'NOT_NEEDED',
           'notes': review['notes']}
    rows.append(row)
    case['checks'] = row | {'free_narrative': 'PASS' if all(review[k] == 'PASS' for k in ['facts','causes','checks']) else 'PARTIAL'}

with (root / 'reports/ai_validation_results.csv').open('w', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n"); writer.writeheader(); writer.writerows(rows)
with (root / 'reports/ai_before_after_comparison.csv').open('w', newline='') as stream:
    fields = ['label','before_impact','after_summary','after_check','after_source','seconds','model_facts','model_checks','notes']
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n"); writer.writeheader()
    for case, reviewed in zip(data['cases'], rows):
        e = case['after']['explanation']
        writer.writerow({'label':case['label'],'before_impact':(case['before'] or {}).get('impact'),
                         'after_summary':e['summary']['text'],'after_check':' / '.join(c['text'] for c in e['recommended_checks']),
                         'after_source':e['source'],'seconds':case['seconds'],'model_facts':reviewed['model_facts'],
                         'model_checks':reviewed['model_checks'],'notes':reviewed['notes']})
summary = {'cases':len(rows),'validated_ollama':sum(r['source']=='ollama' for r in rows),
           'deterministic_fallback':sum(r['source']=='deterministic_fallback' for r in rows),
           'json_structure_pass':sum(r['model_json_structure']=='PASS' for r in rows),
           'sentence_completion_pass':sum(r['model_sentence_completion']=='PASS' for r in rows),
           'reference_id_pass':sum(r['model_reference_ids']=='PASS' for r in rows),
           'model_facts_pass':sum(r['model_facts']=='PASS' for r in rows),
           'model_checks_pass':sum(r['model_checks']=='PASS' for r in rows),
           'model_checks_fail':sum(r['model_checks']=='FAIL' for r in rows),
           'seconds_min':min(r['seconds'] for r in rows),'seconds_max':max(r['seconds'] for r in rows),
           'seconds_mean':round(statistics.mean(r['seconds'] for r in rows),3),
           'seconds_median':round(statistics.median(r['seconds'] for r in rows),3),
           'interpretation':'Counts on these selected cases only; server facts, server impact and fallback are not independent LLM accuracy.',
           'final_verdict':'WARNING: bounded grounded pipeline verified; free prose usefulness/semantic coverage remain partial.'}
data['summary'] = summary
(root / 'reports/ai_finalization_evaluation.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
(root / 'reports/ai_finalization_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
lines=['# 실제 대표 AI 사례 — 비저장 분석','', '서버 수치/impact와 AI 자유 서술은 별도이며 기존 DB를 변경하지 않았다.','']
for case in data['cases']:
    e=case['after']['explanation']; lines.extend([f"## {case['label']}",'',f"출처: {e['source']} · 실제 호출 {case['seconds']}초",'',e['summary']['text'],'',
        '원인 가설: '+(' / '.join(x['text'] for x in e['possible_causes']) or '제시하지 않음'),'',
        '추가 점검: '+' / '.join(x['text'] for x in e['recommended_checks']),'',reviews[case['label']]['notes'],''])
(root / 'docs/validation/ai_representative_cases.md').write_text('\n'.join(lines))
print(json.dumps(summary,ensure_ascii=False))
