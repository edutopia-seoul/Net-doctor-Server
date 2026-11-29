import { formatNumber, isNumber } from './dashboard.js';

export const resolverNames = { system: '시스템 DNS', google: 'Google DNS', cloudflare: 'Cloudflare DNS' };
const dnsStates = { ok: '질의 성공', timeout: '응답 시간 초과', connection_refused: '전송 연결 거부', dns_error: 'DNS 응답 오류', no_answer: '응답 레코드 없음', error: '질의 오류', skipped: '실행 생략' };
export const probeStates = { ok: '시험 완료', partial: '부분 완료', error: '시험 실패', skipped: '실행 생략' };

export function resolverRows(dns) {
  return Object.entries(resolverNames).map(([key, name]) => {
    const result = dns?.resolver_results?.[key];
    const success = dns?.query_success?.[key];
    const time = dns?.[`${key}_ms`];
    const state = result?.status ? dnsStates[result.status] || '상태 불명'
      : success === true ? '질의 성공 · 상세 상태 미제공'
        : success === false ? '질의 실패 · 오류 유형 미제공'
          : isNumber(time) ? '응답시간만 제공 · 상태 미제공' : '미측정';
    return { key, name, state, time: isNumber(time) ? formatNumber(time, ' ms') : '미측정',
      rcode: result?.rcode ?? '확인되지 않음',
      transport: result?.transport && result.transport !== 'unknown' ? result.transport.toUpperCase() : '확인되지 않음' };
  });
}

export function sampleDescription(count) {
  if (!isNumber(count)) return '표본 수 미측정';
  return count < 50 ? '작은 표본 · 50 packets 미만' : '기준 표본 수 충족 · 통계적 신뢰성 확증 아님';
}
