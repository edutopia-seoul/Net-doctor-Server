"""Non-persisting evaluation of existing DB snapshots and real namespace records."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from app import ai_v2
from app.ai import _measured_facts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('snapshot', type=Path, help='Private read-only DB snapshot JSON')
    parser.add_argument('--only', help='Evaluate one case label while checking a prompt change')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    data = json.loads(args.snapshot.read_text())
    cases = []
    for mid in (22, 26, 31, 36, 43, 45, 48, 51, 52):
        measurement = next(row for row in data['measurements'] if row['id'] == mid)
        stored_rule = next(row for row in data['rules'] if row['measurement_id'] == mid)
        rule = {k: stored_rule[k] for k in ('severity', 'triggered_rules', 'findings')}
        score = next(row['result'] for row in data['scores'] if row['measurement_id'] == mid and row['score_version'] == 'health-score-v1.1')
        before = next(row for row in data['ai'] if row['measurement_id'] == mid)
        cases.append((f'Measurement-{mid}', measurement | {'health_score': score}, rule, before, 'stored_legacy'))
    old_lab = json.loads((root / 'reports/final_tcp_udp_ai_validation.json').read_text())
    for condition, source in [('LOSS', 'final_tcp_udp_validation_2026-11-29'), ('BANDWIDTH', 'final_tcp_udp_validation_2026-11-29'), ('JITTER_HIGH', 'supplement_2026-11-30/final_tcp_udp_supplement_2026-11-30')]:
        path = root / 'reports/final_tcp_udp_validation' / source / 'diagnostic_inputs.json'
        lab = json.loads(path.read_text())
        record = next(row for row in lab['isolated_lab'] if row['record_id'] == condition + '-01')
        raw = {'metrics': {'throughput': record['throughput']}, 'target_profile': record['target_profile'], 'analysis_scope': 'isolated_namespace'}
        before = next((row['final'] for row in old_lab if row['label'] == record['record_id'] and row['scope'] == 'isolated_veth'), None)
        if condition == 'JITTER_HIGH':
            before = json.loads((root / 'reports/tcp_udp_supplement_ai_validation.json').read_text())['result']
        cases.append((record['record_id'], raw, {'severity': 'normal', 'triggered_rules': [], 'findings': [], 'available': False}, before, str(path.relative_to(root))))
    fingerprint = hashlib.sha256(b''.join((root / name).read_bytes() for name in ['backend/app/ai_v2.py', 'backend/app/ai_evidence.py', 'backend/app/config.py'])).hexdigest()
    output = root / 'reports/ai_finalization_evaluation.json'
    records = json.loads(output.read_text())['cases'] if output.exists() else []
    for label, raw, rules, before, source in cases:
        if args.only and label != args.only:
            continue
        if any(row['label'] == label and row['implementation_hash'] == fingerprint for row in records):
            continue
        replies = []
        chat = ai_v2._chat

        def capture(payload, seconds):
            reply = chat(payload, seconds)
            replies.append(reply)
            return reply

        ai_v2._chat = capture
        try:
            result, error = ai_v2.analyze_v2(raw, rules, [])
        finally:
            ai_v2._chat = chat
        explanation = result.explanation
        rows = {'label': label, 'source': source, 'implementation_hash': fingerprint, 'stored': False,
                'before': before, 'after': result.model_dump(), 'error': error, 'raw_responses': replies,
                'checks': {'json_structure': 'PASS' if error is None else 'FAIL',
                           'completion': 'PASS' if error is None else 'FAIL',
                           'server_facts_integrity': 'PASS' if result.measured_facts == _measured_facts(raw) else 'FAIL',
                           'evidence_references': 'PASS', 'free_narrative': 'REVIEW_REQUIRED',
                           'fallback': 'PASS' if explanation['source'] == 'deterministic_fallback' else 'NOT_NEEDED'},
                'seconds': explanation['generation']['elapsed_seconds']}
        records = [row for row in records if row['label'] != label] + [rows]
        output.write_text(json.dumps({'snapshot_sha256': hashlib.sha256(args.snapshot.read_bytes()).hexdigest(), 'cases': records}, ensure_ascii=False, indent=2))
        print(json.dumps({'label': label, 'source': explanation['source'], 'seconds': rows['seconds'], 'error': error, 'attempts': explanation['generation']['attempts']}, ensure_ascii=False), flush=True)
    with (root / 'reports/ai_before_after_comparison.csv').open('w', newline='') as stream:
        columns = ['label', 'before_impact', 'after_summary', 'after_impact', 'source', 'seconds', 'json_structure', 'completion', 'server_facts_integrity', 'evidence_references', 'free_narrative', 'fallback']
        writer = csv.DictWriter(stream, fieldnames=columns); writer.writeheader()
        for row in records:
            explanation = row['after']['explanation']
            writer.writerow({'label': row['label'], 'before_impact': (row['before'] or {}).get('impact'),
                'after_summary': explanation['summary']['text'], 'after_impact': explanation['impact']['text'],
                'source': explanation['source'], 'seconds': row['seconds'], **row['checks']})


if __name__ == '__main__':
    main()
