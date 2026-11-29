import { formatNumber } from './dashboard.js';

export const layerStatuses = {
  NO_VIOLATION: '평가 범위 내 위반 미관측', WARNING: '품질 저하 관측', CRITICAL: '기존 정책의 심각 경보',
  INSUFFICIENT_DATA: '데이터 부족', NOT_ASSESSED: '미평가',
};
export const layerQualities = { complete: '평가 자료 충족', partial: '부분 자료', low_sample: '작은 표본', unavailable: '평가 자료 부족', not_assessed: '미평가' };
export const layerTone = status => status === 'WARNING' ? 'warning' : status === 'CRITICAL' ? 'critical' : status === 'NO_VIOLATION' ? 'normal' : 'unknown';
export const scopeNames = { context_only: '참고 정보 · 상태 판정에 사용하지 않음', network_context: 'IP / Gateway',
  icmp_path: 'ICMP / 경로 관측', passive_tcp: '기존 TShark 표본', controlled_probe: '별도 통제 Probe',
  iperf_tcp: 'iperf3 TCP 실측', iperf_udp: 'iperf3 UDP 실측', test_configuration: '시험 설정 · 실측과 구분',
  collection: '수집 / 시험 실행 상태', dns_resolvers: 'Resolver별 DNS 관측', http_application: 'HTTP 관측' };

export function layerValue(value, unit = '') {
  if (value == null) return '미측정';
  if (typeof value === 'number') return formatNumber(value, unit ? ` ${unit}` : '');
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  return typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value);
}

export function layerEvidenceGroups(evidence = []) {
  const groups = new Map();
  for (const item of evidence) {
    if (!groups.has(item.scope)) groups.set(item.scope, []);
    groups.get(item.scope).push(item);
  }
  return [...groups].map(([scope, items]) => ({ scope, name: scopeNames[scope] || scope, items }));
}
