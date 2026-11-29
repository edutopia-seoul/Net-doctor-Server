import { isNumber } from './dashboard.js';

export const performanceStates = {
  NO_VIOLATION: 'LAB 기준 위반 미관측', DEGRADED: '성능 저하 관측',
  INSUFFICIENT_DATA: '데이터 부족 · 평가 보류', UNKNOWN_CONFIGURATION: '시험 설정 불명',
  LOW_SAMPLE: '표본 부족 · 평가 보류', SKIPPED: '미실행', TEST_ERROR: '측정 실패',
  PARTIAL: '부분 성공', POLICY_DISABLED: '기준 미확정 · 판정 비활성',
  SUPPRESSED_DUPLICATE: '손실 경고의 보조 근거',
};
export const executionNames = { ok: '수집 성공', error: '측정 실패', timeout: '시간 초과', skipped: '미실행', unknown: '상태 불명', not_measured: '미측정' };
export const qualityNames = { complete: '평가 자료 충족', partial: '부분 자료', short_test: '짧은 시험', low_sample: '패킷 표본 부족', unavailable: '유효 자료 없음' };

export function throughputValue(measurement, protocol, field) {
  const t = measurement?.metrics?.throughput;
  if (['error', 'timeout', 'skipped'].includes(t?.[`${protocol}_test_status`])) return null;
  const value = t?.[`${protocol}_${field}`] ?? (field === 'receiver_mbps' ? t?.[`${protocol}_mbps`] : null);
  return isNumber(value) ? value : null;
}

export function performanceGroups(measurements) {
  const groups = new Map();
  for (const row of [...measurements].sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp))) {
    const t = row.metrics?.throughput;
    if (!t || !['tcp', 'udp'].some(p => throughputValue(row, p, 'receiver_mbps') !== null)) continue;
    // Only configured conditions define a comparison group; actual duration may vary slightly.
    const conditions = {
      target: row.target_profile?.iperf_host ?? null, port: row.target_profile?.iperf_port ?? null,
      interface: row.network?.default_interface ?? null, local_ip: row.network?.local_ip ?? null,
      direction: t.test_direction ?? null, version: t.iperf_version ?? null,
      tcp_target: t.tcp_target_mbps ?? null, udp_target: t.udp_target_mbps ?? null,
      tcp_duration: t.tcp_requested_duration_seconds ?? null, udp_duration: t.udp_requested_duration_seconds ?? null,
      tcp_streams: t.tcp_streams ?? null, udp_streams: t.udp_streams ?? null, datagram_bytes: t.udp_datagram_bytes ?? null,
    };
    const id = JSON.stringify(conditions);
    if (!groups.has(id)) groups.set(id, { id, conditions, measurements: [] });
    // Failed/skipped protocol samples stay null even in a mixed-success measurement.
    const normalized = { ...row, metrics: { ...row.metrics, throughput: { ...t } } };
    for (const [p, field] of [['tcp', 'receiver_mbps'], ['udp', 'receiver_mbps'], ['udp', 'jitter_ms'], ['udp', 'loss_pct']]) {
      normalized.metrics.throughput[`${p}_${field}`] = throughputValue(row, p, field);
    }
    groups.get(id).measurements.push(normalized);
  }
  return [...groups.values()];
}
