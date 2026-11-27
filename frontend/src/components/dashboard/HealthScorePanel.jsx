import { useState } from 'react';
import { formatNumber, isNumber } from '@/lib/dashboard';
import { causeGroupName, groupScoreCauses, metricName, severityNames } from '@/lib/presentation';
import Icon from './Icon';

const names = { local: '로컬 네트워크', internet: '인터넷', dns: 'DNS', tcp: 'TCP', http: 'HTTP' };
const qualityNames = { complete: '측정 범위 충족', partial: '부분 측정', low_sample: '작은 표본 · 낮은 신뢰도', low_confidence: '표본 신뢰도 제한', unavailable: '계산 불가' };
const label = score => isNumber(score) ? formatNumber(score) : '계산 불가';

export default function HealthScorePanel({ measurement, compact = false }) {
  const [selected, setSelected] = useState(null);
  const [expanded, setExpanded] = useState(!compact);
  const health = measurement?.health_score;
  if (!health) return <section className="panel health-panel"><h3>Network Health Score</h3><p className="muted">이 측정의 점수가 아직 계산되지 않았습니다. 기존 측정값과 규칙 진단은 계속 확인할 수 있습니다.</p></section>;
  const overall = health.overall;
  const status = overall.status || overall.severity;
  const base = overall.base_severity || overall.severity;
  const guarded = health.score_version === 'health-score-v1.1';
  const groupedCauses = groupScoreCauses(health.top_causes);
  const active = selected || health.top_causes[0]?.category || 'local';
  const category = health.categories[active];

  return <section className={`panel health-panel ${compact ? 'compact-health' : ''}`} aria-label="네트워크 점수와 감점 근거">
    <div className="panel-heading"><div><p className="eyebrow">실측 기반 · Rule-based quality</p><h3>네트워크 품질</h3></div><span className="score-version">{health.score_version} · #{measurement.id}</span></div>
    <div className="health-overall">
      <div className="health-readout"><span className="field-label">종합 품질 점수 / Health score</span><div className={`overall-number ${base}`}><strong>{label(overall.score)}</strong>{overall.available && <span>/ 100</span>}</div></div>
      <div className="health-status"><span className="field-label">장애 상태 / Status</span><span className={`state-badge ${status}`}>{severityNames[status] || '확인 불가'} · {status.toUpperCase()}</span><p>{guarded ? '영역 품질과 규칙 경보를 반영' : 'v1 · 점수만으로 판단한 상태'}</p><small>점수 기준 {base.toUpperCase()}</small></div>
      <div className="health-quality"><span className="field-label">측정 신뢰도 / Data quality</span><strong>{qualityNames[overall.quality]}</strong><p>측정 범위 <b>{formatNumber(overall.coverage * 100, '%')}</b></p><small>{overall.quality.toUpperCase()}</small></div>
    </div>
    {overall.guard_reason && <p className="guard-reason"><Icon name="shield" /> 상태 보호 근거: {overall.guard_reason}</p>}
    <div className="category-score-grid">
      {Object.keys(names).map(name => { const item = health.categories[name]; return <button key={name} className={`category-score ${active === name ? 'active' : ''}`} aria-pressed={active === name} onClick={() => { setSelected(name); setExpanded(true); }}>
        <span>{names[name]}</span><strong>{label(item.score)}{item.available && <small> / 100</small>}</strong>
        {item.available && <progress max="100" value={item.score} aria-label={`${names[name]} 점수`} />}
        <span className={`status-text ${item.severity === 'normal' ? 'good' : item.severity}`}>{severityNames[item.severity] || '확인 불가'} · {qualityNames[item.quality]}</span>
        <small>측정 범위 {formatNumber(item.coverage * 100, '%')}{item.sample_size != null ? ` · 표본 ${item.sample_size}개` : ''}</small>
      </button>; })}
    </div>
    <details className="health-explanation" open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary><span><Icon name="measurement" /> 왜 이 점수인가요? <small>감점 근거 · 측정 범위 · 정책</small></span><Icon name="chevron" /></summary>
    <div className="score-trace-grid">
      <div className="score-causes"><h4>전체 점수 감소의 설명 그룹</h4>{groupedCauses.length ? groupedCauses.map(group => <div className="cause-group" key={group.name}><h5>{group.name}<span>전체 −{formatNumber(group.points)}</span></h5><ul>{group.effects.map((cause, index) => <li key={index}><button onClick={() => setSelected(cause.category)}><span>{names[cause.category]} · {metricName(cause.metric)}<small>실측 {formatNumber(cause.value, ` ${cause.unit}`)} · 영역 감점 −{formatNumber(cause.points)}</small></span><b>−{formatNumber(cause.weighted_points)}<small>전체 반영 점수</small></b></button></li>)}</ul></div>) : <p className="muted">{overall.available ? '유효한 측정값에서 감점 조건이 확인되지 않았습니다.' : '전체 점수를 계산할 근거가 부족합니다.'}</p>}<p className="score-formula">연관될 수 있는 관측 효과를 묶은 설명입니다. 동일 원인이나 독립 장애의 개수를 확정하지 않습니다. 감점은 각 영역의 실측 품질에 반영됩니다.</p></div>
      <div className="score-breakdown"><h4>{names[active]}: 왜 {label(category.score)}{category.available ? '점' : ''}인가?</h4>
        {category.available && <p className="score-equation">100 − {formatNumber(category.deductions.reduce((sum, item) => sum + item.points, 0))} = {label(category.score)}</p>}
        <p className="score-note">측정 범위 {formatNumber(category.coverage * 100, '%')} · {qualityNames[category.quality]}{category.sample_size != null ? ` · 표본 ${category.sample_size}개` : ''}</p>
        {active === 'dns' && <p className="score-note">DNS 점수는 측정에 성공한 Resolver의 응답 성능만 평가합니다. 전체 Resolver의 정상 동작을 보장하지 않습니다.</p>}
        {category.deductions.length ? <ul className="deduction-list">{category.deductions.map(item => <li key={item.metric}><b>−{formatNumber(item.points)}</b><div><strong>{metricName(item.metric)} · {formatNumber(item.value, ` ${item.unit}`)}</strong><small>{item.calculation === 'linear' ? `선형 감점 구간 ${formatNumber(item.range_start)}~${formatNumber(item.range_end, ` ${item.unit}`)}` : `기준 ${item.operator === 'gt' ? '>' : '≥'} ${formatNumber(item.threshold, ` ${item.unit}`)}`}{item.assessed_points !== item.points ? ` · 평가 감점 ${formatNumber(item.assessed_points)}, 0점 하한 적용` : ''}</small><small>{causeGroupName(item.cause_group)} · {item.cause_group || 'UNSPECIFIED'}</small><code>{item.metric}</code></div></li>)}</ul> : <p className="muted">{category.available ? '수집된 지표에서 감점 조건이 없습니다.' : '유효한 성능 지표가 없어 100점으로 대체하지 않습니다.'}</p>}
        {category.notes.map((note, index) => <p className="score-note" key={index}>{note}</p>)}
        <details className="score-evidence"><summary>실측 근거 · 가중치 {formatNumber(health.weights[active] * 100, '%')}</summary><dl>{Object.entries(category.evidence).map(([metric, value]) => <div key={metric}><dt>{metricName(metric)}</dt><dd>{formatNumber(value, metric.endsWith('_ms') ? ' ms' : metric.endsWith('_pct') ? '%' : '')}</dd></div>)}</dl>{category.missing_metrics.length > 0 && <p>미수집/유효하지 않음: {category.missing_metrics.map(metricName).join(', ')}</p>}</details>
      </div>
    </div>
    <div className="health-notes">{overall.notes.map((note, index) => <p key={index}>{note}</p>)}<p>{guarded ? '점수는 품질의 가중 평균이며, 최종 상태는 관측 장애를 고려한 판정입니다.' : 'v1은 Severity Guard를 적용하지 않은 기존 저장 결과입니다. 규칙 경보는 별도로 확인하세요.'}</p></div>
    </details>
  </section>;
}
