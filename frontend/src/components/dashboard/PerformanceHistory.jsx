import { useMemo, useState } from 'react';
import { performanceGroups } from '@/lib/performance';
import TimeSeriesPanel from './TimeSeriesPanel';

export default function PerformanceHistory({ measurements }) {
  const groups = useMemo(() => performanceGroups(measurements), [measurements]);
  const [selected, setSelected] = useState('');
  const group = groups.find(item => item.id === selected) || groups.at(-1);
  return <section className="performance-history">
    <div className="section-title"><div><h2>TCP/UDP 시험 이력</h2></div><span>서로 다른 목표·대상·환경은 구분합니다</span></div>
    {!group ? <div className="empty-state">표시할 TCP/UDP 실측값이 없습니다.</div> : <>
      <label className="performance-filter">비교할 시험 조건<select value={group.id} onChange={event => setSelected(event.target.value)}>{groups.map((item, i) => <option key={item.id} value={item.id}>조건 {i + 1} · {item.conditions.target || '대상 불명'} · TCP {item.conditions.tcp_target ?? '?'} / UDP {item.conditions.udp_target ?? '?'} Mbps · {item.measurements.length}건</option>)}</select></label>
      <p className="muted">{group.conditions.interface || '인터페이스 불명'} · {group.conditions.local_ip || 'IP 불명'} · {group.conditions.direction || '방향 불명'} · 요청 시간 TCP {group.conditions.tcp_duration ?? '?'} / UDP {group.conditions.udp_duration ?? '?'} s · streams {group.conditions.tcp_streams ?? '?'} / {group.conditions.udp_streams ?? '?'} · Datagram {group.conditions.datagram_bytes ?? '?'} bytes · {group.conditions.version || '버전 불명'}</p>
      <p className="muted">설정이 일치해도 다른 시점의 환경이 동일함을 보장하지 않습니다. 실패·결측값은 제외하며 0으로 대체하지 않습니다.</p>
      <div className="chart-grid">{[
        ['TCP Receiver 처리량', 'tcp_receiver_mbps', ' Mbps'], ['UDP Receiver 처리량', 'udp_receiver_mbps', ' Mbps'],
        ['UDP Receiver 지터', 'udp_jitter_ms', ' ms'], ['UDP Receiver 손실률', 'udp_loss_pct', '%'],
      ].map(([title, field, unit]) => <TimeSeriesPanel key={field} title={title} description={`조건별 실측 · ${group.conditions.target || '대상 불명'}`} measurements={group.measurements} metric={`throughput.${field}`} unit={unit} />)}</div>
    </>}
  </section>;
}
