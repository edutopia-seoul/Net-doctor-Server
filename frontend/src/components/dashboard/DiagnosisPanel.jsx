import { confidenceNames, factText, findingText, recommendationText, ruleName, severityNames } from '@/lib/presentation';
import Icon from './Icon';

function EvidenceList({ items, render = value => value, empty = '표시할 항목이 없습니다.' }) {
  return items?.length
    ? <ul className="evidence-list">{items.map((item, index) => <li key={index}>{render(item)}</li>)}</ul>
    : <p className="muted">{empty}</p>;
}

export default function DiagnosisPanel({ diagnosis, measurementId, compact = false, onOpen }) {
  const rule = diagnosis?.rule_diagnosis;
  const ai = diagnosis?.ai_diagnosis;
  if (compact) return <section className="panel diagnosis-brief">
    <div className="panel-heading"><div><p className="eyebrow">규칙 탐지 → AI 설명</p><h3>진단 브리핑</h3></div><Icon name="diagnosis" /></div>
    <div className="brief-status"><span className={`state-badge ${rule?.severity || 'unknown'}`}>{rule ? severityNames[rule.severity] || rule.severity : '진단 대기'}</span><span>{rule ? `${rule.triggered_rules.length}개 규칙 발동` : '규칙 결과 없음'}</span></div>
    <h4>{ai?.available ? ai.primary_cause : !rule ? '아직 진단 결과가 없습니다' : rule.triggered_rules.length ? rule.triggered_rules.map(ruleName).join(' · ') : '수집된 지표에서 규칙 경보 없음'}</h4>
    <div className="brief-evidence"><span className="field-label">규칙 근거</span><EvidenceList items={rule?.findings?.slice(0, 2)} render={findingText} empty={rule ? '발동된 규칙이 없습니다' : '진단 처리 후 표시됩니다'} /></div>
    <div className="brief-evidence"><span className="field-label">{ai?.available ? '권장 조치 · AI 제안' : 'AI 분석 상태'}</span>{ai?.available
      ? <EvidenceList items={ai.recommendations?.slice(0, 2)} render={recommendationText} />
      : <p className="muted">{diagnosis ? 'AI 분석을 사용할 수 없습니다. 규칙 진단은 계속 제공됩니다.' : '아직 AI 진단 결과가 없습니다.'}</p>}</div>
    <div className="brief-footer"><span>AI 신뢰도 · {ai?.available ? confidenceNames[ai.confidence] || ai.confidence || '미제공' : '분석 불가'}</span>{onOpen && <button className="text-button" onClick={onOpen}>분석 전체 보기 <Icon name="arrow" /></button>}</div>
  </section>;
  return <section className="panel diagnosis-panel">
    <div className="panel-heading">
      <div><p className="eyebrow">규칙 탐지 → AI 설명</p><h3>AI 네트워크 진단</h3><p className="muted">{measurementId ? `측정 #${measurementId}` : '측정 선택 전'} · AI의 가설은 실측 사실이 아닙니다</p></div>
      <span className={`state-badge ${rule?.severity || 'unknown'}`}>{rule ? severityNames[rule.severity] || rule.severity : '진단 대기'}</span>
    </div>
    {!diagnosis && <div className="empty-state">아직 진단 결과가 없습니다. 측정이 처리 중이거나 등록되지 않았습니다.</div>}
    {diagnosis && <>
      <div className="diagnosis-summary">
        <div><span className="field-label">관측된 문제 · 규칙 기반</span><strong>{ai?.available ? ai.primary_cause : rule?.triggered_rules?.map(ruleName).join(', ') || '규칙 진단 결과를 확인하세요.'}</strong></div>
        <div><span className="field-label">AI 신뢰도</span><strong>{ai?.available ? confidenceNames[ai.confidence] || ai.confidence || '—' : '분석 불가'}</strong></div>
      </div>
      {!ai?.available && <div className="notice">AI 분석을 사용할 수 없습니다. 규칙 기반 진단은 계속 제공됩니다.</div>}
      <div className="evidence-grid">
        <div className="evidence-block measured"><span className="evidence-kind">01 / Measured facts</span><h4>실측 사실</h4><EvidenceList items={ai?.measured_facts} render={factText} /></div>
        <div className="evidence-block rule"><span className="evidence-kind">02 / Rule findings</span><h4>규칙 판단 근거</h4><EvidenceList items={rule?.findings} render={findingText} empty="발동된 규칙이 없습니다." /></div>
        <div className="evidence-block hypothesis"><span className="evidence-kind">03 / AI hypotheses</span><h4>가능한 원인 · AI 가설</h4><EvidenceList items={ai?.available ? ai.hypotheses : []} /></div>
        <div className="evidence-block recommendation"><span className="evidence-kind">04 / Recommendations</span><h4>권장 조치 · AI 제안</h4><EvidenceList items={ai?.recommendations} render={recommendationText} /></div>
      </div>
      {ai?.available && <div className="diagnosis-extra">
        <div><span className="field-label">예상 영향</span><p>{ai.impact || '제공된 측정값만으로 판단하기 어렵습니다.'}</p></div>
        <div><span className="field-label">추가 확인</span><EvidenceList items={ai.additional_checks} /></div>
      </div>}
    </>}
  </section>;
}
