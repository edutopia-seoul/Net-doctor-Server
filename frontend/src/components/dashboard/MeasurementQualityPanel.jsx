import { formatNumber } from '@/lib/dashboard';
import { resolverRows, sampleDescription, probeStates } from '@/lib/measurement-quality';

function CaptureValues({ data }) {
  return <dl className="performance-values">
    {[['캡처 TCP 패킷', 'captured_packets', ' packets'], ['재전송 패킷', 'retransmissions', ' packets'],
      ['캡처 기준 재전송률', 'retransmission_pct', '%'], ['Duplicate ACK', 'duplicate_ack', ' packets'],
      ['RST', 'rst', ' packets'], ['Zero Window', 'zero_window', ' packets']].map(([label, key, unit]) =>
      <div key={key}><dt>{label}</dt><dd>{data?.[key] == null ? '미측정' : formatNumber(data[key], unit)}</dd></div>)}
  </dl>;
}

export default function MeasurementQualityPanel({ measurement }) {
  const tcp = measurement?.metrics?.tcp;
  const probe = tcp?.controlled_probe;
  return <section className="panel measurement-quality" aria-label="DNS 및 TCP 측정 품질">
    <div className="panel-heading"><div><p className="eyebrow">Measurement Quality</p><h3>DNS Resolver와 TCP 표본의 범위</h3></div><span className="state-badge">실측 상세 · 점수 정책과 별도</span></div>
    <h4>Resolver별 DNS 질의 결과</h4>
    <div className="quality-resolvers">{resolverRows(measurement?.metrics?.dns).map(row => <article className="protocol-card" key={row.key} data-resolver={row.key}>
      <h5>{row.name}</h5><p className="quality-result">{row.state}</p><strong>{row.time}</strong>
      <dl><div><dt>DNS 응답 코드 · RCODE</dt><dd>{row.rcode}</dd></div><div><dt>전송 방식</dt><dd>{row.transport}</dd></div></dl>
    </article>)}</div>
    <p className="muted">전송 연결 거부와 DNS 응답 코드 REFUSED는 다른 결과입니다. Cloudflare 단독 실패로 DNS 전체 장애를 판단하지 않습니다.</p>
    <div className="performance-protocols quality-captures">
      <article className="protocol-card" data-capture="passive"><h4>기존 TShark 관측</h4><p className="muted">기존 수집 범위의 TCP 캡처 · 기존 Score가 참조하는 표본</p>
        <p className="quality-sample">{sampleDescription(tcp?.captured_packets)}</p><CaptureValues data={tcp} />
      </article>
      <article className="protocol-card" data-capture="controlled"><div className="panel-heading"><h4>통제된 TCP Probe</h4><span className="state-badge">{probeStates[probe?.status] || '미측정'}</span></div>
        <p className="muted">별도 연결 시험 · 기존 TShark 및 iperf3 재전송과 합산하지 않음</p>
        <p className="quality-sample">{sampleDescription(probe?.captured_packets)}</p>
        <dl className="performance-values"><div><dt>시험 대상</dt><dd>{probe?.target ?? '미측정'}</dd></div>
          <div><dt>실제 시험 시간</dt><dd>{probe?.duration_seconds == null ? '미측정' : formatNumber(probe.duration_seconds, ' s')}</dd></div>
          <div><dt>성공 / 요청 연결</dt><dd>{probe?.successful_connections ?? '미측정'} / {probe?.requested_connections ?? '미측정'}</dd></div></dl>
        <CaptureValues data={probe} />
      </article>
    </div>
    <div className="notice">재전송률은 각 캡처의 TCP 패킷 수를 분모로 계산한 통계이며 실제 네트워크 패킷 손실률이 아닙니다. 표본 50개 이상도 대표성이나 통계적 신뢰성을 보장하지 않습니다. 새 Probe는 기존 Health Score와 자료 품질 판정에 반영되지 않습니다.</div>
  </section>;
}
