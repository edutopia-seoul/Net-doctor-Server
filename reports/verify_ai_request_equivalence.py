"""Replay actual saved Ollama responses only after proving request equivalence."""
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

from app import ai_v2

root = Path(__file__).resolve().parents[1]
base_commit = sys.argv[2] if len(sys.argv) > 2 else 'a89cfbb'
selected = set(sys.argv[3:])
original = subprocess.check_output(['git', 'show', base_commit + ':backend/app/ai_v2.py'], text=True)
previous = ModuleType('app.ai_v2_before_focus'); previous.__package__ = 'app'
exec(compile(original, '<preserved-ai-source>', 'exec'), previous.__dict__)
current = (root / 'backend/app/ai_v2.py').read_text()
function = lambda source: next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'validate_narrative')
validator_identical = ast.dump(function(original)) == ast.dump(function(current))
assert previous.SYSTEM_PROMPT_V2 == ai_v2.SYSTEM_PROMPT_V2
snapshot = json.loads(Path(sys.argv[1]).read_text())
artifact = root / 'reports/ai_finalization_evaluation.json'
data = json.loads(artifact.read_text())
fingerprint = hashlib.sha256(b''.join((root / p).read_bytes() for p in ['backend/app/ai_v2.py', 'backend/app/ai_evidence.py', 'backend/app/config.py'])).hexdigest()
proof = []

def replay(module, raw, rule, replies):
    captured = []
    values = iter(replies)
    original_chat = module._chat
    def receive(payload, seconds):
        captured.append(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':')))
        return next(values)
    module._chat = receive
    try:
        result, error = module.analyze_v2(raw, rule, [])
        return captured, result, error
    finally:
        module._chat = original_chat

for row in data['cases']:
    physical = row['label'].startswith('Measurement-')
    if (selected and row['label'] not in selected) or (not selected and not physical):
        continue
    mid = int(row['label'].split('-')[1]) if physical else None
    if physical:
        raw = next(x for x in snapshot['measurements'] if x['id'] == mid)
        rule = next(x for x in snapshot['rules'] if x['measurement_id'] == mid)
        rule = {k: rule[k] for k in ('severity', 'triggered_rules', 'findings')}
        score = next(x['result'] for x in snapshot['scores'] if x['measurement_id'] == mid and x['score_version'] == 'health-score-v1.1')
        raw = raw | {'health_score': score}
    else:
        source = json.loads((root / row['source']).read_text())
        record = next(x for x in source['isolated_lab'] if x['record_id'] == row['label'])
        raw = {'metrics': {'throughput': record['throughput']}, 'target_profile': record['target_profile'], 'analysis_scope': 'isolated_namespace'}
        rule = {'severity': 'normal', 'triggered_rules': [], 'findings': [], 'available': False}
    before, _, old_error = replay(previous, raw, rule, row['raw_responses'])
    after, output, error = replay(ai_v2, raw, rule, row['raw_responses'])
    assert before == after and old_error == error
    entry = {'measurement_id': mid, 'label': row['label'], 'generation_source_commit': base_commit, 'all_attempt_payloads_equal': True, 'validator_source_identical': validator_identical, 'validation_outcome_unchanged': old_error == error,
             'request_sha256': [hashlib.sha256(v.encode()).hexdigest() for v in after], 'new_llm_calls': 0}
    proof.append(entry)
    row['revalidation'] = entry | {'validated_implementation_hash': fingerprint}
    if row['after']['explanation']['source'] == 'deterministic_fallback':
        # The revised server fallback is derived from the same real evidence.
        generation = row['after']['explanation']['generation']
        generation['replay_validation_seconds'] = output.explanation['generation']['elapsed_seconds']
        generation['saved_response_replay'] = True
        row['after'] = output.model_dump()
        row['after']['explanation']['generation'] = generation
kind = 'lab' if selected else 'physical'
data[kind + '_payload_equivalence'] = proof
artifact.write_text(json.dumps(data, ensure_ascii=False, indent=2))
(root / f'reports/ai_{kind}_payload_equivalence.json').write_text(json.dumps(proof, indent=2))
print(json.dumps({'cases': len(proof), 'all_payloads_equal': True, 'new_llm_calls': 0}))
