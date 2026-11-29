import { layerStatuses, layerQualities } from '@/lib/network-layers';
import { aiSource, evidenceValue, explanationLayers } from '@/lib/ai-diagnosis';

function Grounded({ item }) {
  return <div className="grounded-text"><p>{item.text}</p><small>관련 근거 · {item.evidence_ids.join(' · ')}</small></div>;
}

export default function AIExplanationPanel({ response }) {
  const explanation = response?.analysis?.explanation;
  if (!explanation) return <div className="notice" role="status">AI 설명을 사용할 수 없습니다. 기존 규칙·계층 분석·Health Score는 계속 제공됩니다.</div>;
  return <section className="ai-v2-result" aria-label="근거 기반 AI 진단">
    <div className="panel-heading"><div><p className="eyebrow">{explanation.policy_version} · {explanation.prompt_version}</p><h3>근거에 연결한 종합 진단</h3></div><span className={`state-badge ${response.available ? 'normal' : 'warning'}`}>{aiSource(explanation, response.available)}</span></div>
    <p className="muted">{response.stored ? '이 측정 당시 저장된 버전의 AI 설명입니다.' : '이 결과는 저장하지 않는 미리보기입니다.'} 기존 AI 결과와 정책·점수를 변경하지 않습니다.</p>
    <h4>종합 진단 요약</h4><Grounded item={explanation.summary} />
    <h4>관측된 OSI 계층 · 실제 장애 위치는 미확정</h4>
    <div className="ai-layer-statuses">{explanationLayers(explanation).map(layer => <div key={layer.layer_number} className={layer.affected ? 'ai-layer affected' : 'ai-layer'}>
      <strong>L{layer.layer_number} · {layer.layer_name}</strong><span>{layerStatuses[layer.assessment_status] || layer.assessment_status}</span><small>자료 품질 · {layerQualities[layer.data_quality] || layer.data_quality}</small>
    </div>)}</div>
    <div className="evidence-grid">
      <div className="evidence-block hypothesis"><h4>가능한 원인 · AI 가설</h4>{explanation.possible_causes.length
        ? explanation.possible_causes.map((item, i) => <Grounded key={i} item={item} />)
        : <p className="muted">검증된 원인 가설이 없습니다. 원인 부재나 전체 정상이라는 뜻은 아닙니다.</p>}</div>
      <div className="evidence-block recommendation"><h4>권장 추가 점검 · {response.available ? 'AI 제안' : '서버 안내'}</h4>{explanation.recommended_checks.map((item, i) => <Grounded key={i} item={item} />)}</div>
    </div>
    <h4>사용자 영향 · 서버가 명시한 해석 한계</h4><Grounded item={explanation.impact} />
    <h4>실제 관측 사실 및 결정론적 판단 · 서버 구성</h4><p className="muted">수치는 서버 원본에서 제공하며 AI가 생성하지 않습니다. null은 미측정입니다. configured는 시험 설정, observed는 실측, derived는 서버 계산입니다.</p>
    <div className="ai-evidence-sources">{explanation.observed_findings.map(item => <details key={item.evidence_id}><summary><code>{item.evidence_id}</code><span>{item.kind}</span></summary><pre>{evidenceValue(item.value)}</pre></details>)}</div>
    <h4>측정 한계</h4><ul className="evidence-list">{explanation.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
    <p className="muted">구조·근거 참조 검증이 자유 서술의 모든 해석을 보장하지는 않습니다. 원본 근거와 함께 검토하세요.</p>
    <p className="muted">설명 신뢰도 · {explanation.confidence} · 응답 {explanation.generation.elapsed_seconds}초 · 시도 {explanation.generation.attempts.length}회 · {explanation.source === 'ollama' ? 'Ollama 생성 후 구조·근거 검증' : '모델 응답을 검증하지 못해 결정론적 안내 제공'}</p>
  </section>;
}
