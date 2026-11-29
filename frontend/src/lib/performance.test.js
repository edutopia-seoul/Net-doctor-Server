import test from 'node:test';
import assert from 'node:assert/strict';
import { performanceGroups, throughputValue } from './performance.js';

const row = (id, fields = {}) => ({ id, timestamp: `2026-11-29T10:00:${id}Z`,
  target_profile: { iperf_host: '192.168.0.3', iperf_port: 5201 }, network: { default_interface: 'enp1s0' },
  metrics: { throughput: { tcp_target_mbps: 5, tcp_test_status: 'ok', tcp_receiver_mbps: 5.2,
    udp_target_mbps: 2, udp_test_status: 'ok', udp_receiver_mbps: 2.001, udp_loss_pct: 0, ...fields } } });

test('failed UDP stays unmeasured while TCP success remains; real zero loss stays zero', () => {
  const failure = row(43, { udp_test_status: 'error', udp_receiver_mbps: null, udp_loss_pct: null });
  assert.equal(throughputValue(failure, 'udp', 'receiver_mbps'), null);
  assert.equal(throughputValue(failure, 'tcp', 'receiver_mbps'), 5.2);
  assert.equal(throughputValue(row(45), 'udp', 'loss_pct'), 0);
  assert.equal(throughputValue(row(44, { udp_test_status: 'skipped', udp_loss_pct: 0 }), 'udp', 'loss_pct'), null);
});

test('history separates targets, rates, interface and settings rather than blending conditions', () => {
  const a = row(43), b = row(45), c = row(46, { udp_target_mbps: 4 });
  assert.equal(performanceGroups([a, b]).length, 1);
  assert.equal(performanceGroups([a, b, c]).length, 2);
  assert.equal(performanceGroups([a, { ...b, target_profile: { iperf_host: 'old-host' } }]).length, 2);
  assert.equal(performanceGroups([a, { ...b, network: { default_interface: 'wlp1s0' } }]).length, 2);
  assert.equal(performanceGroups([a, row(45, { udp_datagram_bytes: 1200 })]).length, 2);
});

test('legacy aliases remain visible without inventing missing target metadata', () => {
  const old = row(42, { tcp_receiver_mbps: null, tcp_mbps: 5.236, tcp_target_mbps: null });
  assert.equal(throughputValue(old, 'tcp', 'receiver_mbps'), 5.236);
  assert.equal(performanceGroups([old])[0].conditions.tcp_target, null);
  assert.equal(performanceGroups([]).length, 0);
});
