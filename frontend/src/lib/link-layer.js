import { formatNumber } from './dashboard.js';

export const counterNames = { rx_packets: 'RX Packets', tx_packets: 'TX Packets', rx_errors: 'RX Errors', tx_errors: 'TX Errors', rx_dropped: 'RX Drops', tx_dropped: 'TX Drops' };
export const linkStatuses = { ok: '수집 완료', partial: '부분 수집', error: '수집 실패', skipped: '미실행' };
export const carrierText = value => value === true ? '감지됨 · true' : value === false ? '감지되지 않음 · false' : '미측정';
export const intervalText = value => value === true ? '유효 구간' : value === false ? '무효 구간 · 증가량 미평가' : '구간 유효성 미확인';
export function counterText(value) {
  if (value == null) return '미측정';
  return Number.isSafeInteger(value) && value >= 0 ? formatNumber(value) : '정밀 표시 범위 초과 · 원문 확인';
}
