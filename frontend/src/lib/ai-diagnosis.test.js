import test from 'node:test';
import assert from 'node:assert/strict';
import { aiSource, evidenceValue, explanationLayers } from './ai-diagnosis.js';

test('fallback is explicitly server evidence, never an Ollama success', () => {
  assert.match(aiSource({ source: 'deterministic_fallback' }, false), /서버.*Fallback/);
  assert.match(aiSource({ source: 'ollama' }, true), /Ollama/);
  assert.match(aiSource(null, false), /사용 불가/);
});

test('legacy output has no invented layer states and preserves unassessed layers', () => {
  assert.deepEqual(explanationLayers(null), []);
  const layers = [{ layer_number: 5, assessment_status: 'NOT_ASSESSED' }];
  assert.equal(explanationLayers({ affected_layers: layers })[0].assessment_status, 'NOT_ASSESSED');
  assert.equal(explanationLayers({ affected_layers: layers })[0].affected, false);
});

test('evidence retains false and zero; missing and unsafe integer values are honest', () => {
  assert.match(evidenceValue(null), /미측정/);
  const text = evidenceValue({ latency: 0, carrier: false, missing: null, counter: 18446744073709551615 });
  assert.match(text, /"latency": 0/);
  assert.match(text, /"carrier": false/);
  assert.match(text, /"missing": null/);
  assert.match(text, /큰 정수/);
});
