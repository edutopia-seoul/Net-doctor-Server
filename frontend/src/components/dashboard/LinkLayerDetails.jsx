import { carrierText, counterNames, counterText, intervalText, linkStatuses } from '@/lib/link-layer';
import { layerValue } from '@/lib/network-layers';

export default function LinkLayerDetails({ link, layerNumber }) {
  if (!link) return <div className="notice">이 측정에는 link-layer-v1 데이터가 없습니다. 과거 Interface 등록 정보를 실측으로 보충하지 않습니다.</div>;
  return <section className="link-layer-details" aria-label="링크 계층 실측 상세">
    <div className="panel-heading"><h4>L{layerNumber} 링크 실측 · {link.interface ?? 'Interface 미확인'}</h4><span className="state-badge unknown">{linkStatuses[link.status] || link.status}</span></div>
    <dl className="performance-values">
      <div><dt>Carrier</dt><dd>{carrierText(link.carrier)}</dd></div>
      <div><dt>Operstate</dt><dd>{link.operstate ?? '미측정'}</dd></div>
      <div><dt>협상된 Link Speed</dt><dd>{layerValue(link.speed_mbps, 'Mbps')}</dd></div>
      <div><dt>Duplex</dt><dd>{link.duplex ?? '미측정'}</dd></div>
      <div><dt>관측 시작</dt><dd>{link.sample_started_at ?? '미측정'}</dd></div>
      <div><dt>관측 종료</dt><dd>{link.sample_finished_at ?? '미측정'}</dd></div>
      <div><dt>관측 시간</dt><dd>{layerValue(link.duration_seconds, 's')}</dd></div>
      <div><dt>계약 버전</dt><dd>{link.contract_version}</dd></div>
    </dl>
    <p className="link-interval">{intervalText(link.counter_interval_valid)}{link.counter_invalid_reason && ` · 사유: ${link.counter_invalid_reason}`}</p>
    <div className="link-counter-scroll"><table><caption>누적 Counter와 해당 측정 구간 증가량 · 단위 packets</caption><thead><tr><th scope="col">지표</th><th scope="col">시작 누적값</th><th scope="col">종료 누적값</th><th scope="col">구간 증가량</th></tr></thead>
      <tbody>{Object.entries(counterNames).map(([field, name]) => <tr key={field}><th scope="row">{name}</th><td>{counterText(link.counters_before?.[field])}</td><td>{counterText(link.counters_after?.[field])}</td><td>{counterText(link.counter_interval_valid === true ? link.counters_delta?.[field] : null)}</td></tr>)}</tbody></table></div>
    <p className="muted">누적 오류는 과거 기록입니다. 유효 구간의 증가량만 평가하며, 결측은 0이 아닙니다. Counter 증가는 케이블 손상이나 장애 위치 확정이 아닙니다. 큰 Counter는 JavaScript 안전 정수 범위를 넘으면 숫자로 단정해 표시하지 않습니다.</p>
  </section>;
}
