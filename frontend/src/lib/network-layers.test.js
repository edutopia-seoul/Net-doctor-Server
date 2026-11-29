import assert from 'node:assert/strict';
import test from 'node:test';
import { layerStatuses, layerTone, layerValue, layerEvidenceGroups } from './network-layers.js';

test('unassessed and insufficient layers remain unknown, never green', () => {
  for (const state of ['NOT_ASSESSED', 'INSUFFICIENT_DATA', undefined]) assert.equal(layerTone(state), 'unknown');
  assert.equal(layerStatuses.NOT_ASSESSED, '미평가');
  assert.equal(layerTone('WARNING'), 'warning');
  assert.equal(layerTone('CRITICAL'), 'critical');
  assert.equal(layerTone('NO_VIOLATION'), 'normal');
});

test('layer evidence preserves zero, false, null and structured DNS errors', () => {
  assert.equal(layerValue(0, 'ms'), '0 ms');
  assert.equal(layerValue(false), 'false');
  assert.equal(layerValue(null), '미측정');
  assert.equal(layerValue(NaN), '측정 없음');
  assert.match(layerValue({ cloudflare: { status: 'connection_refused', rcode: null } }), /connection_refused/);
  assert.match(layerValue({ rcode: null }), /null/);
});

test('passive TCP, controlled probe and iperf remain separate evidence groups', () => {
  const rows = [
    { scope: 'passive_tcp', path: 'metrics.tcp.captured_packets', value: 30 },
    { scope: 'controlled_probe', path: 'metrics.tcp.controlled_probe.captured_packets', value: 236 },
    { scope: 'iperf_tcp', path: 'metrics.throughput.tcp_retransmits', value: 0 },
  ];
  const groups = layerEvidenceGroups(rows);
  assert.equal(groups.length, 3);
  assert.deepEqual(groups.map(g => g.items[0].value), [30, 236, 0]);
  assert.deepEqual(layerEvidenceGroups(), []);
});
