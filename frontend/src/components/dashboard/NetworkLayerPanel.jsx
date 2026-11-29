import { useEffect, useState } from 'react';
import { getNetworkLayers } from '@/lib/api';
import { layerStatuses, layerQualities, layerTone, layerValue, layerEvidenceGroups } from '@/lib/network-layers';
import { performanceStates, qualityNames } from '@/lib/performance';
import { ruleName } from '@/lib/presentation';
import LinkLayerDetails from './LinkLayerDetails';

export default function NetworkLayerPanel({ measurement, apiKey }) {
  const [data, setData] = useState(null);
  const [state, setState] = useState('loading');
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(7);
  const [revision, setRevision] = useState(0);
  const [policyVersion, setPolicyVersion] = useState('network-layer-v1.1');
  useEffect(() => {
    if (!measurement || !apiKey) return;
    let active = true;
    setState('loading'); setError(''); setData(null);
    getNetworkLayers(apiKey, measurement.id, policyVersion).then(result => {
      if (active) { setData(result); setState('ready'); }
    }).catch(cause => { if (active) { setError(cause.message); setState('error'); } });
    return () => { active = false; };
  }, [measurement, apiKey, revision, policyVersion]);
  if (!measurement) return <section className="panel network-layers"><div className="empty-state">계층 분석할 측정 기록이 없습니다.</div></section>;
  const layer = data?.layers.find(item => item.layer_number === selected);
  const lab = data?.lab_evaluation;
  const showLink = data?.policy_version === 'network-layer-v1.1' && [1, 2].includes(selected);
  const evidence = layer?.observed_evidence.filter(item => !showLink || !['link_sample', 'physical_link', 'link_counters'].includes(item.scope)) || [];
  return <section className="network-layers" aria-label="OSI 계층별 관측 분석">
    <div className="panel layer-intro"><div className="panel-heading"><div><p className="eyebrow">Network Layer Analysis · 결정론적 분석</p><h3>관측 계층에서 근거를 읽다</h3><p className="muted">측정 #{measurement.id} · {data?.policy_version || policyVersion} · 저장 데이터 읽기 전용</p></div>
      <label className="select-control">계층 정책<select aria-label="계층 분석 정책" value={policyVersion} onChange={event => setPolicyVersion(event.target.value)}><option value="network-layer-v1.1">v1.1 · L1/L2 실측</option><option value="network-layer-v1">v1 · 기존 분석</option></select></label>
      <button className="button secondary" onClick={() => setRevision(n => n + 1)} disabled={state === 'loading'}>분석 다시 조회</button></div>
      <p>관측 지표가 관련된 계층과 실제 장애 위치는 다릅니다. 아래 결과는 AI 추론과 별도이며 기존 Health Score와 경보를 변경하지 않습니다.</p>
    </div>
    {state === 'loading' && <div className="loading-banner" role="status">저장된 측정값과 Rule을 계층에 연결하고 있습니다…</div>}
    {state === 'error' && <div className="error-banner" role="alert">{error}<button onClick={() => setRevision(n => n + 1)}>다시 시도</button></div>}
    {data && <>
      <div className="layer-layout"><div className="layer-stack" role="group" aria-label="OSI 계층 선택">{[...data.layers].reverse().map(item => <button key={item.layer_number}
        className={`panel layer-select ${selected === item.layer_number ? 'active' : ''}`} data-layer={item.layer_number} aria-pressed={selected === item.layer_number} onClick={() => setSelected(item.layer_number)}>
        <span className="layer-number">L{item.layer_number}</span><span className="layer-label"><strong>{item.layer_name}</strong><small>TCP/IP · {item.tcp_ip_layer}</small><span className={`state-badge ${layerTone(item.assessment_status)}`}>{layerStatuses[item.assessment_status]}</span><small>자료 품질 · {layerQualities[item.data_quality]}</small></span>
      </button>)}</div>
      {layer && <article className="panel layer-detail" aria-label={`L${layer.layer_number} 판단 근거`}>
        <div className="panel-heading"><div><p className="eyebrow">L{layer.layer_number} / {layer.tcp_ip_layer}</p><h3>{layer.layer_name}</h3></div><span className={`state-badge ${layerTone(layer.assessment_status)}`}>{layerStatuses[layer.assessment_status]}</span></div>
        <p className="muted">자료 품질: {layerQualities[layer.data_quality]} · 기존 Rule: {layer.related_rule_codes.length ? layer.related_rule_codes.map(ruleName).join(', ') : '연결된 경보 없음'}</p>
        {layer.assessment_basis.map((text, i) => <p key={i}>{text}</p>)}
        <h4>실제 관측 근거</h4>
        {showLink && <LinkLayerDetails link={data.link_layer} layerNumber={selected} />}
        {!layer.observed_evidence.length && <p className="muted">독립적으로 평가할 측정값이 없습니다. 정상 상태로 표시하지 않습니다.</p>}
        {layerEvidenceGroups(evidence).map(group => <details key={group.scope} className="layer-evidence" open={['passive_tcp', 'controlled_probe', 'dns_resolvers', 'icmp_path'].includes(group.scope)}>
          <summary>{group.name} · {group.items.length}개 항목</summary><dl>{group.items.map(item => <div key={item.path}><dt>{item.path}</dt><dd>{typeof item.value === 'object' && item.value !== null
            ? <details><summary>구조화된 원문 보기</summary><pre>{layerValue(item.value)}</pre></details> : layerValue(item.value, item.unit)}</dd></div>)}</dl>
        </details>)}
        <h4>해석 범위와 한계</h4><ul>{layer.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
        {!!layer.recommended_checks.length && <><h4>추가 점검 권고</h4><ul>{layer.recommended_checks.map((text, i) => <li key={i}>{text}</li>)}</ul></>}
      </article>}</div>
      <section className="panel layer-correlations"><p className="eyebrow">Observed associations · 원인 확정이 아님</p><h3>함께 관측된 변화</h3>
        {!data.correlations.length && <p className="muted">현재 정책의 동시 관측 조건에 해당하는 관련성이 없습니다. 전체 정상이나 원인 부재를 의미하지 않습니다.</p>}
        {data.correlations.map(item => <article key={item.code}><div className="panel-heading"><h4>{item.title}</h4><span className="state-badge unknown">{item.scope === 'LAB' ? 'LAB · 운영 경보와 별도' : '관측 관련성'} · 위치 미확정</span></div><p>{item.interpretation}</p><small>관련 계층 {item.layers.map(n => `L${n}`).join(' / ')} · {item.related_rule_codes.map(ruleName).join(', ') || 'Resolver 상태 근거'}</small><details><summary>근거 경로</summary><ul>{item.evidence_paths.map(path => <li key={path}><code>{path}</code></li>)}</ul></details></article>)}
      </section>
      <section className="panel layer-lab"><div className="panel-heading"><div><p className="eyebrow">L4 · LAB Preview / {lab.policy_version}</p><h3>성능 시험 평가 · 운영 계층 상태와 분리</h3></div><span className={`state-badge ${lab.status === 'DEGRADED' ? 'warning' : 'unknown'}`}>{performanceStates[lab.status] || lab.status}</span></div>
        <p className="muted">자료 품질: {qualityNames[lab.quality] || lab.quality} · TCP 재전송 경보 비활성 · 기존 Score / Severity Guard에 반영하지 않음</p>
        {['tcp', 'udp'].map(p => <details className="layer-evidence" key={p}><summary>{p.toUpperCase()} · {qualityNames[lab[p].quality] || lab[p].quality}</summary>{lab[p].rules.map(rule => <div className="layer-lab-rule" key={rule.code}><code>{rule.code}</code><p>{performanceStates[rule.state] || rule.state} · {rule.reason}</p><p>평가값 {layerValue(rule.value, rule.unit)} · 기준 {rule.threshold.value == null ? '비활성' : `${rule.threshold.operator} ${rule.threshold.value}`} · 설명 그룹 {rule.cause_group}</p></div>)}</details>)}
      </section>
      <div className="notice layer-limitations">{data.limitations.map((text, i) => <p key={i}>{text}</p>)}</div>
    </>}
  </section>;
}
