import assert from 'node:assert/strict';
import test from 'node:test';
import { resolverRows, sampleDescription } from './measurement-quality.js';

test('DNS preserves successful zero and missing values with honest legacy states', () => {
  const rows = resolverRows({ system_ms: 0, google_ms: 5, cloudflare_ms: null,
    query_success: { system: true, cloudflare: false } });
  assert.equal(rows[0].time, '0 ms');
  assert.match(rows[0].state, /질의 성공/);
  assert.match(rows[1].state, /상태 미제공/);
  assert.match(rows[2].state, /오류 유형 미제공/);
  assert.equal(rows[2].time, '미측정');
  assert.ok(resolverRows(null).every(row => row.state === '미측정'));
});

test('DNS transport refusal is different from the REFUSED response code', () => {
  const rows = resolverRows({ resolver_results: {
    system: { status: 'dns_error', rcode: 'REFUSED', transport: 'udp' },
    google: { status: 'connection_refused', rcode: null, transport: 'tcp' },
    cloudflare: { status: 'timeout', transport: 'unknown' },
  } });
  assert.equal(rows[0].state, 'DNS 응답 오류');
  assert.equal(rows[0].rcode, 'REFUSED');
  assert.equal(rows[1].state, '전송 연결 거부');
  assert.equal(rows[1].transport, 'TCP');
  assert.equal(rows[1].rcode, '확인되지 않음');
  assert.equal(rows[2].state, '응답 시간 초과');
});

test('sample boundary is a display rule and never promises statistical confidence', () => {
  assert.equal(sampleDescription(null), '표본 수 미측정');
  assert.equal(sampleDescription(NaN), '표본 수 미측정');
  assert.match(sampleDescription(0), /작은 표본/);
  assert.match(sampleDescription(49), /작은 표본/);
  assert.match(sampleDescription(50), /통계적 신뢰성 확증 아님/);
});
