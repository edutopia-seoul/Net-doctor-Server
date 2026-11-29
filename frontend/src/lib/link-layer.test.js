import assert from 'node:assert/strict';
import test from 'node:test';
import { carrierText, counterText, intervalText } from './link-layer.js';

test('missing counters and carrier never become measured zero or link down', () => {
  assert.equal(counterText(0), '0');
  assert.equal(counterText(null), '미측정');
  assert.equal(carrierText(null), '미측정');
  assert.match(carrierText(false), /false/);
  assert.match(carrierText(true), /true/);
});

test('invalid and unknown intervals are distinct and cannot imply valid zero deltas', () => {
  assert.equal(intervalText(true), '유효 구간');
  assert.match(intervalText(false), /무효 구간/);
  assert.match(intervalText(null), /미확인/);
});

test('unsafe integer counters are not presented as exact rounded numbers', () => {
  assert.equal(counterText(Number.MAX_SAFE_INTEGER), '9,007,199,254,740,991');
  assert.match(counterText(2 ** 64 - 1), /원문 확인/);
  assert.match(counterText(NaN), /원문 확인/);
});
