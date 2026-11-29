import { useState } from 'react';
import { analyzePerformance } from '@/lib/api';
import { formatNumber } from '@/lib/dashboard';
import { performanceStates, executionNames, qualityNames } from '@/lib/performance';
import AIExplanationPanel from './AIExplanationPanel';

const ruleNames = {
  IPERF_TCP_THROUGHPUT_BELOW_TARGET: 'TCP 수신/목표 비율', IPERF_TCP_RETRANSMITS_ELEVATED: 'TCP 재전송 횟수',
  IPERF_UDP_PACKET_LOSS_HIGH: 'UDP 수신 손실률', IPERF_UDP_JITTER_HIGH: 'UDP 수신 지터',
  IPERF_UDP_THROUGHPUT_BELOW_TARGET: 'UDP 수신/목표 비율',
};

function Value({ label, value, unit = '' }) {
  return <div><dt>{label}</dt><dd>{value == null ? '미측정' : formatNumber(value, unit)}</dd></div>;
}

function RateComparison({ configured, observed }) {
  const maximum = Math.max(configured.target_mbps || 0, observed.sender_mbps || 0, observed.receiver_mbps || 0);
  return <div className="rate-comparison" aria-label="목표와 송수신 처리량 비교">
    {[['설정 목표', configured.target_mbps], ['실측 Sender', observed.sender_mbps], ['실측 Receiver', observed.receiver_mbps]].map(([name, value]) =>
      <div key={name}><span>{name}</span><div className="rate-track"><i style={{ width: `${maximum && value != null ? value / maximum * 100 : 0}%` }} /></div><b>{value == null ? '미측정' : formatNumber(value, ' Mbps')}</b></div>)}
  </div>;
}

export default function PerformancePanel({ measurement, apiKey, compact = false }) {
  const [ai, setAI] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const evaluation = measurement?.performance_evaluation;
  async function explain() {
    setLoading(true); setError('');
    try { setAI(await analyzePerformance(apiKey, measurement.id)); }
    catch (cause) { setError(cause.message); }
    finally { setLoading(false); }
  }
  return <section className="panel performance-panel" aria-label="TCP UDP 성능 평가">
    <div className="panel-heading"><div><p className="eyebrow">TCP / UDP Performance · LAB Preview</p><h3>제한 송신률 시험 · 성능 관측</h3><p className="muted">측정 #{measurement?.id ?? '—'} · 기존 Health Score와 별도 평가 · 최대 대역폭 시험이 아닙니다</p></div>
      <span className={`state-badge ${evaluation?.status === 'DEGRADED' ? 'warning' : 'unknown'}`}>{performanceStates[evaluation?.status] || '평가 없음'}</span></div>
    {!evaluation ? <div className="empty-state">성능 평가 데이터가 없습니다.</div> : <>
      <p className="performance-context">{measurement.target_profile?.iperf_host || '대상 미설정'}:{measurement.target_profile?.iperf_port ?? '포트 불명'} · {evaluation.tcp.configured.direction === 'agent_to_target' ? 'Agent → 대상' : '방향 불명'} · {evaluation.policy_version} · 자료 품질: {qualityNames[evaluation.quality]}</p>
      <div className="performance-protocols">{['tcp', 'udp'].map(p => {
        const data = evaluation[p], o = data.observed, c = data.configured;
        return <article key={p} className="protocol-card" data-protocol={p}>
          <div className="panel-heading"><h4>{p.toUpperCase()}</h4><span className="state-badge">{executionNames[data.execution_status] || data.execution_status}</span></div>
          <p className="muted">{qualityNames[data.quality] || data.quality} · {c.iperf_version || '버전 불명'} · streams {c.streams ?? '미설정'}</p>
          <RateComparison configured={c} observed={o} />
          <dl className="performance-values">
            <Value label="수신/목표 · 계산 비율" value={data.derived.receiver_target_ratio == null ? null : data.derived.receiver_target_ratio * 100} unit="%" />
            <Value label="실제 시간" value={o.duration_seconds} unit=" s" />
            <Value label="요청 시간 · 설정" value={c.requested_duration_seconds} unit=" s" />
            {p === 'tcp' ? <Value label="iperf 재전송 · TShark % 아님" value={o.retransmits} unit=" 회" /> : <>
              <Value label="Receiver 지터" value={o.jitter_ms} unit=" ms" />
              <Value label="Receiver 손실률" value={o.loss_pct} unit="%" />
              <div><dt>Lost / Total · 손실률 분모</dt><dd>{o.lost_packets == null || o.total_packets == null ? '미측정' : `${o.lost_packets} / ${o.total_packets}`}</dd></div>
              <Value label="Receiver packet counter" value={o.receiver_packets} unit=" packets" />
              <Value label="Datagram · 설정" value={c.datagram_bytes} unit=" bytes" />
            </>}
          </dl>
          {!compact && <div className="performance-rules">{data.rules.map(rule => <details key={rule.code} open={rule.state === 'DEGRADED'}>
            <summary><span>{ruleNames[rule.code]}</span><span>{performanceStates[rule.state] || rule.state}</span></summary>
            <p>{rule.reason}</p><code>{rule.code}</code>
            <p>평가값: {rule.value == null ? '미측정' : formatNumber(rule.value, ` ${rule.unit}`)} · 기준: {rule.threshold.value == null ? '비활성' : `${rule.threshold.operator} ${rule.threshold.value} ${rule.unit}`}</p>
            <p>설명 그룹: {rule.cause_group} · 인과 확정이 아닙니다</p>
            {!!rule.missing_fields.length && <p>부족 항목: {rule.missing_fields.join(', ')}</p>}
            <p>{rule.recommendation}</p>
          </details>)}</div>}
        </article>;
      })}</div>
      <div className="notice">최소 {evaluation.policy_snapshot.min_duration_seconds}초 · UDP {evaluation.policy_snapshot.min_udp_packets} packets가 평가 조건입니다. 짧은 시험의 0% 손실은 정상 성능의 확증이 아닙니다. 재전송 높음 기준은 아직 미확정입니다.</div>
      {!compact && <>
        <details className="performance-policy"><summary>정책·평가 근거 보기</summary><code>{evaluation.policy_hash}</code><pre>{JSON.stringify(evaluation.policy_snapshot, null, 2)}</pre><p>현재 정책으로 읽기 전용 계산 · 당시 저장 진단과 구별합니다.</p></details>
        <div className="performance-ai"><h4>AI 성능 설명 · 비저장</h4><p className="muted">명시적으로 요청할 때만 Local LLM을 호출합니다. 기존 AI 결과를 덮어쓰지 않습니다.</p>
          <button className="button secondary performance-ai-button" onClick={explain} disabled={!apiKey || loading}>{loading ? 'AI 분석 중…' : 'AI 성능 설명 요청'}</button>
          {loading && <p role="status">Ollama 응답을 기다리고 있습니다.</p>}
          {error && <p role="alert">{error} · LAB 규칙 평가는 계속 제공됩니다.</p>}
          {ai && !ai.available && <p className="notice">AI 분석을 사용할 수 없습니다. LAB 규칙 평가는 계속 제공됩니다.</p>}
          {ai?.analysis?.explanation && <AIExplanationPanel response={ai} />}
          {ai?.available && !ai.analysis.explanation && <div className="performance-ai-result"><strong>{ai.analysis.primary_cause}</strong><p>신뢰도 {ai.analysis.confidence} · {ai.model}</p>
            <details><summary>실측 사실 · 서버 검증</summary><ul>{ai.analysis.measured_facts.map((fact, i) => <li key={i}>{fact}</li>)}</ul></details>
            <h5>가설 · 확정 원인이 아닙니다</h5><ul>{ai.analysis.hypotheses.map((text, i) => <li key={i}>{text}</li>)}</ul>
            <h5>권장 조치</h5><ul>{ai.analysis.recommendations.map((text, i) => <li key={i}>{text}</li>)}</ul><p>{ai.analysis.impact}</p>
            <h5>추가 점검</h5><ul>{ai.analysis.additional_checks.map((text, i) => <li key={i}>{text}</li>)}</ul>
          </div>}
        </div>
      </>}
    </>}
  </section>;
}
