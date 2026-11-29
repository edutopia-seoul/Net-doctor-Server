import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import MetricCard from '@/components/dashboard/MetricCard';
import TimeSeriesPanel from '@/components/dashboard/TimeSeriesPanel';
import DiagnosisPanel from '@/components/dashboard/DiagnosisPanel';
import MeasurementTable from '@/components/dashboard/MeasurementTable';
import HealthScorePanel from '@/components/dashboard/HealthScorePanel';
import PerformancePanel from '@/components/dashboard/PerformancePanel';
import PerformanceHistory from '@/components/dashboard/PerformanceHistory';
import MeasurementQualityPanel from '@/components/dashboard/MeasurementQualityPanel';
import NetworkLayerPanel from '@/components/dashboard/NetworkLayerPanel';
import Icon from '@/components/dashboard/Icon';
import { getAgents, getDiagnosis, getDiagnoses, getHistory } from '@/lib/api';
import { formatTime, isRecentContact, metricStatus, metricValue, previousChange } from '@/lib/dashboard';
import { collectorText, findingText, ruleName, severityNames } from '@/lib/presentation';
import './tailwind.css';
import './styles.css';

const pages = ['개요', '측정 상세', 'AI 진단', '이력', 'TCP/UDP 성능', 'OSI 계층 분석'];
const pageInfo = {
  '개요': { icon: 'overview', title: '네트워크 관제', subtitle: '실제 측정으로 상태를 확인하고, 진단의 근거까지 추적하세요' },
  '측정 상세': { icon: 'measurement', title: '측정 데이터', subtitle: '측정값, 수집기 상태, 점수 감소 원인을 함께 확인합니다' },
  'AI 진단': { icon: 'diagnosis', title: '장애 원인을 읽다', subtitle: '실측 사실과 규칙 판단을 바탕으로 AI의 설명을 살펴보세요' },
  '이력': { icon: 'history', title: '시간으로 보는 네트워크', subtitle: '저장된 품질 점수와 지표의 변화, 측정 기록을 비교합니다' },
  'TCP/UDP 성능': { icon: 'network', title: '끝단 간 성능을 관측하다', subtitle: '송신 목표와 실제 수신 결과를 구분하고, LAB 기준으로 평가합니다' },
  'OSI 계층 분석': { icon: 'network', title: '관측을 계층으로 연결하다', subtitle: '측정 근거와 해석 범위를 구분하고, 함께 관측된 변화를 살펴봅니다' },
};
const chartSpecs = [
  { title: '인터넷 RTT', description: '외부 대상의 평균 왕복 지연 · 낮을수록 빠른 응답', metric: 'internet_ping.avg_rtt_ms', unit: ' ms', color: 'var(--chart-1)' },
  { title: '게이트웨이 RTT', description: '로컬 네트워크 첫 구간의 왕복 지연', metric: 'gateway_ping.avg_rtt_ms', unit: ' ms', color: 'var(--chart-2)' },
  { title: '패킷 손실률', description: '인터넷 Ping 응답의 손실 비율', metric: 'internet_ping.packet_loss_pct', unit: '%', color: 'var(--chart-3)', area: true },
  { title: 'DNS 응답 시간', description: '시스템 Resolver · 결측은 0으로 대체하지 않음', metric: 'dns.system_ms', unit: ' ms', color: 'var(--chart-2)' },
  { title: 'HTTP 첫 응답 시간', description: 'TTFB · 네트워크와 서버 양쪽의 영향 포함', metric: 'http.ttfb_ms', unit: ' ms', color: 'var(--chart-2)' },
  { title: 'TCP 재전송률', description: 'TShark 캡처 기준 · iperf 재전송 횟수와 구분', metric: 'tcp.retransmission_pct', unit: '%', color: 'var(--chart-3)' },
];
const metricSpecs = [
  { label: '게이트웨이 RTT', path: 'gateway_ping.avg_rtt_ms', unit: ' ms', codes: ['GATEWAY_UNREACHABLE', 'LOCAL_HIGH_LATENCY'] },
  { label: '인터넷 RTT', path: 'internet_ping.avg_rtt_ms', unit: ' ms', codes: ['INTERNET_UNREACHABLE', 'EXTERNAL_HIGH_LATENCY'] },
  { label: '패킷 손실률', path: 'internet_ping.packet_loss_pct', unit: '%', codes: ['INTERNET_UNREACHABLE', 'EXTERNAL_PACKET_LOSS'] },
  { label: '시스템 DNS', path: 'dns.system_ms', unit: ' ms', codes: ['DNS_DELAY'] },
  { label: 'HTTP TTFB', path: 'http.ttfb_ms', unit: ' ms', codes: ['HTTP_SERVER_RESPONSE_DELAY'] },
  { label: 'TCP 재전송률', path: 'tcp.retransmission_pct', unit: '%', codes: ['TCP_RETRANSMISSION_HIGH'] },
];

function Charts({ measurements, skipPrimary = false }) {
  return <div className="chart-grid">{chartSpecs.slice(skipPrimary ? 1 : 0).map(spec =>
    <TimeSeriesPanel key={spec.metric} measurements={measurements} {...spec} />
  )}</div>;
}

function App() {
  const [key, setKey] = useState(() => sessionStorage.getItem('netdoctor-key') || '');
  const [page, setPage] = useState('개요');
  const [agents, setAgents] = useState([]);
  const [agentId, setAgentId] = useState('');
  const [diagnoses, setDiagnoses] = useState([]);
  const [history, setHistory] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [limit, setLimit] = useState(20);
  const [scoreVersion, setScoreVersion] = useState('health-score-v1.1');
  const [state, setState] = useState('idle');
  const [error, setError] = useState('');
  const [theme, setTheme] = useState(() => localStorage.getItem('netdoctor-theme') || 'dark');
  const [settingsOpen, setSettingsOpen] = useState(() => !sessionStorage.getItem('netdoctor-key'));

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem('netdoctor-theme', theme);
  }, [theme]);

  async function load(nextKey = key, requestedAgent = agentId, requestedVersion = scoreVersion) {
    if (!nextKey) return;
    setState('loading');
    setError('');
    try {
      const [agentRows, diagnosisRows] = await Promise.all([getAgents(nextKey), getDiagnoses(nextKey, requestedVersion)]);
      const activeId = agentRows.some(agent => agent.agent_id === requestedAgent)
        ? requestedAgent : agentRows[0]?.agent_id || '';
      const measurementRows = activeId ? await getHistory(nextKey, activeId, requestedVersion) : [];
      setAgents(agentRows);
      setDiagnoses(diagnosisRows);
      setAgentId(activeId);
      setScoreVersion(requestedVersion);
      setHistory(measurementRows);
      setSelectedId(current => measurementRows.some(row => row.id === current) ? current : measurementRows.at(-1)?.id ?? null);
      sessionStorage.setItem('netdoctor-key', nextKey);
      setState('ready');
      setSettingsOpen(false);
    } catch (cause) {
      setError(cause.message);
      setState('error');
      setSettingsOpen(true);
    }
  }

  useEffect(() => { if (key) load(key); }, []);

  async function chooseMeasurement(id, nextPage = '측정 상세') {
    setSelectedId(id);
    setPage(nextPage);
    if (diagnoses.some(item => item.measurement.id === id)) return;
    try {
      const detail = await getDiagnosis(key, id, scoreVersion);
      setDiagnoses(current => [detail, ...current.filter(item => item.measurement.id !== id)]);
    } catch (cause) {
      if (cause.status !== 404) setError(cause.message);
    }
  }

  const diagnosesById = useMemo(
    () => Object.fromEntries(diagnoses.map(item => [item.measurement.id, item])),
    [diagnoses],
  );
  const visibleHistory = history.slice(-limit);
  const latest = history.at(-1);
  const latestDiagnosis = latest && diagnosesById[latest.id];
  const currentRule = latestDiagnosis?.rule_diagnosis;
  const activeAgent = agents.find(agent => agent.agent_id === agentId);
  const selectedMeasurement = history.find(row => row.id === selectedId) || latest;
  const selectedDiagnosis = selectedMeasurement && diagnosesById[selectedMeasurement.id];
  const selectedRule = selectedDiagnosis?.rule_diagnosis;
  const recentContact = isRecentContact(activeAgent?.last_seen);
  const interfaceName = latest?.network?.default_interface || activeAgent?.metadata?.interfaces?.[0]?.name || '—';

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Icon name="network" /></span><div><strong>NetDoctor<span className="brand-period">.</span></strong><small>Network observability</small></div></div>
      <p className="side-label">워크스페이스</p>
      <nav aria-label="대시보드 메뉴">{pages.map((item, index) =>
        <button key={item} className={page === item ? 'active' : ''} aria-current={page === item ? 'page' : undefined} onClick={() => setPage(item)}>
          <Icon name={pageInfo[item].icon} /><span>{item}</span><span className="nav-index">0{index + 1}</span>
        </button>
      )}</nav>
      <div className="sidebar-bottom"><Icon name="shield" /><span className="side-label">근거를 남기는 진단</span><p>실측에서 시작해<br />원인까지 추적합니다</p><div className="pipeline-labels"><span>측정</span><Icon name="chevron" /><span>규칙</span><Icon name="chevron" /><span>AI</span></div><small>AI 가설은 측정 사실이 아닙니다</small></div>
    </aside>

    <main className="workspace">
      <header className="topbar">
        <div className="breadcrumb"><span>NetDoctor</span><Icon name="chevron" /><strong>{page}</strong></div>
        <div className="top-actions">
          <button className="button secondary theme-toggle" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label={theme === 'dark' ? '밝은 테마로 전환' : '어두운 테마로 전환'}><Icon name={theme === 'dark' ? 'sun' : 'moon'} /><span>{theme === 'dark' ? '밝게' : '어둡게'}</span></button>
          <button className="button primary" onClick={() => load()} disabled={!key || state === 'loading'}><Icon name="refresh" />{state === 'loading' ? '불러오는 중' : '새로고침'}</button>
        </div>
      </header>
      <div className="page-heading"><div><p className="eyebrow">측정 → 규칙 → AI / {page}</p><h1>{pageInfo[page].title}</h1><p className="subtitle">{pageInfo[page].subtitle}</p></div><span className="measurement-stamp">{selectedMeasurement && page !== '개요' ? `선택 측정 #${selectedMeasurement.id}` : latest ? `최신 측정 #${latest.id}` : '아직 측정 없음'}</span></div>

      <details className="connection-settings" open={settingsOpen} onToggle={event => setSettingsOpen(event.currentTarget.open)}>
        <summary><span><Icon name="settings" /> 연결 설정 <small>{state === 'ready' ? 'API 연결됨 · 키는 이 세션에만 보관' : 'API 키 · Agent · 표시 범위 · 점수 정책'}</small></span><Icon name="chevron" /></summary>
      <div className="control-bar">
        <form className="key-form" onSubmit={event => { event.preventDefault(); load(key); }}>
          <label htmlFor="api-key">API 키</label>
          <input id="api-key" type="password" autoComplete="off" value={key} onChange={event => setKey(event.target.value)} placeholder="연결 키 입력" required />
          <button className="button secondary" type="submit">연결</button>
        </form>
        <label className="select-control">Agent
          <select value={agentId} onChange={event => load(key, event.target.value)} disabled={!agents.length || state === 'loading'}>
            {!agents.length && <option value="">Agent 없음</option>}
            {agents.map(agent => <option key={agent.agent_id} value={agent.agent_id}>{agent.hostname}</option>)}
          </select>
        </label>
        <label className="select-control">표시 범위
          <select value={limit} onChange={event => setLimit(Number(event.target.value))}>
            {[20, 50, 100].map(value => <option value={value} key={value}>최근 {value}건</option>)}
          </select>
        </label>
        <label className="select-control">점수 정책
          <select value={scoreVersion} onChange={event => load(key, agentId, event.target.value)} disabled={!key || state === 'loading'}>
            <option value="health-score-v1.1">v1.1 · 상태 보호</option>
            <option value="health-score-v1">v1 · 기존 저장 결과</option>
          </select>
        </label>
      </div>
      </details>

      {error && <div className="error-banner" role="alert">{error} {history.length > 0 && '현재 보이는 값은 마지막으로 불러온 데이터입니다.'}<button onClick={() => load()}>다시 시도</button></div>}
      {state === 'loading' && <div className="loading-banner" role="status">측정값과 진단을 불러오는 중입니다…</div>}
      {state === 'idle' && <div className="welcome-state"><span className="welcome-mark"><Icon name="network" /></span><p className="eyebrow">관측할 준비가 되었습니다</p><h2>네트워크의 상태를,<br />측정된 사실로 확인하세요</h2><p>연결 설정에 API 키를 입력하면 실제 Agent의 측정값과 진단이 표시됩니다</p><div className="welcome-flow"><span>실제 측정</span><Icon name="arrow" /><span>규칙 기반 판단</span><Icon name="arrow" /><span>AI 종합 설명</span></div><small>가상 데이터 없이 · 측정 실패는 미측정으로 · 판단에는 근거를 함께</small></div>}
      {state === 'ready' && !agents.length && <div className="empty-state">등록된 Agent가 없습니다.</div>}

      {activeAgent && <>
        <section className="agent-strip">
          <div className="agent-identity"><span className="agent-symbol"><Icon name="network" /></span><div><span className="field-label">관측 Agent</span><strong>{activeAgent.hostname}</strong></div></div>
          <div className="agent-interface"><span className="field-label">인터페이스 / OS</span><strong>{interfaceName}</strong><small>{activeAgent.os}</small></div>
          <div><span className="field-label">마지막 수신</span><strong>{formatTime(activeAgent.last_seen)}</strong><small>마지막 수신 기준 · 별도 heartbeat 없음</small></div>
          <span className={`agent-state ${recentContact ? 'recent' : 'stale'}`}><i />{recentContact ? '최근 5분 내 수신' : '최근 수신 없음'}</span>
        </section>

        {page === '개요' && <>
          <div className="overview-hero">
            <HealthScorePanel key={`${latest?.id}-${scoreVersion}`} measurement={latest} compact />
            <TimeSeriesPanel measurements={visibleHistory} {...chartSpecs[0]} featured />
          </div>
          <div className="kpi-grid">
            {metricSpecs.map(spec => <MetricCard key={spec.path} label={spec.label} value={metricValue(latest, spec.path)} unit={spec.unit}
              change={previousChange(history, spec.path)} status={metricStatus(currentRule, metricValue(latest, spec.path), spec.codes)} />)}
          </div>
          <div className="section-title"><div><span className="section-index">01</span><h2>관측 결과를 진단으로</h2></div><span>기준: 최신 측정 #{latest?.id ?? '—'}</span></div>
          <DiagnosisPanel diagnosis={latestDiagnosis} measurementId={latest?.id} compact onOpen={() => { setSelectedId(latest?.id); setPage('AI 진단'); window.scrollTo(0, 0); }} />
          <PerformancePanel key={`overview-${latest?.id}`} measurement={latest} compact />
          <div className="section-title"><div><span className="section-index">02</span><h2>계층별 네트워크 추이</h2></div><span>Gateway · DNS · HTTP · TCP</span></div>
          <Charts measurements={visibleHistory} skipPrimary />
          <div className="section-title"><div><span className="section-index">03</span><h2>측정 기록에서 상세 분석으로</h2></div></div>
          <MeasurementTable measurements={visibleHistory} diagnosesById={diagnosesById} selectedId={selectedId} onSelect={chooseMeasurement} />
        </>}

        {page === '측정 상세' && <>
          <div className="section-title"><div><span className="section-index">01</span><h2>측정 #{selectedMeasurement?.id ?? '—'} 분석</h2></div><span>{selectedMeasurement ? formatTime(selectedMeasurement.timestamp) : '측정 없음'}</span></div>
          {!selectedMeasurement ? <div className="empty-state">측정 기록이 없습니다.</div> : <>
            <HealthScorePanel key={`${selectedMeasurement.id}-${scoreVersion}`} measurement={selectedMeasurement} />
            <PerformancePanel key={`detail-${selectedMeasurement.id}`} measurement={selectedMeasurement} apiKey={key} />
            <section className="panel detail-intro"><div><span className="field-label">인터페이스</span><strong>{selectedMeasurement.network?.default_interface || '측정 없음'}</strong></div><div><span className="field-label">Gateway</span><strong>{selectedMeasurement.network?.gateway || '측정 없음'}</strong></div><div><span className="field-label">Internet 대상</span><strong>{selectedMeasurement.target_profile?.internet_host || '측정 없음'}</strong></div><div><span className="field-label">HTTP 대상</span><strong>{selectedMeasurement.target_profile?.http_url || '측정 없음'}</strong></div></section>
            <div className="kpi-grid detail-kpis">{metricSpecs.map(spec => <MetricCard key={spec.path} label={spec.label}
              value={metricValue(selectedMeasurement, spec.path)} unit={spec.unit} change={null}
              status={metricStatus(selectedRule, metricValue(selectedMeasurement, spec.path), spec.codes)} note="Agent 실측값" />)}</div>
            <div className="detail-grid">
              <section className="panel"><p className="eyebrow">데이터 수집 / Collectors</p><h3>수집기 상태</h3>{selectedMeasurement.collector_status?.length
                ? <ul className="collector-list">{selectedMeasurement.collector_status.map((item, index) => <li key={index}>{collectorText(item)}</li>)}</ul>
                : <p className="muted">수집기 상태가 없습니다.</p>}</section>
              <section className="panel"><p className="eyebrow">측정값 기반 / Rule engine</p><h3>규칙 판단 근거</h3>{selectedRule?.findings?.length
                ? <ul className="evidence-list">{selectedRule.findings.map((item, index) => <li key={index}>{findingText(item)}</li>)}</ul>
                : <p className="muted">{selectedRule ? '발동된 규칙이 없습니다.' : '진단이 아직 생성되지 않았습니다.'}</p>}
                <div className="rule-tags">{selectedRule?.triggered_rules?.map(code => <span key={code}>{ruleName(code)}</span>)}</div></section>
            </div>
            <MeasurementQualityPanel measurement={selectedMeasurement} />
            <MeasurementTable measurements={visibleHistory} diagnosesById={diagnosesById} selectedId={selectedId} onSelect={chooseMeasurement} />
          </>}
        </>}

        {page === 'AI 진단' && <>
          <div className="section-title"><div><span className="section-index">01</span><h2>사실과 추론을 구분하는 진단</h2></div><span>측정 #{selectedMeasurement?.id ?? '—'}</span></div>
          <DiagnosisPanel key={`ai-${selectedMeasurement?.id}`} diagnosis={selectedDiagnosis} measurementId={selectedMeasurement?.id} apiKey={key} />
        </>}

        {page === '이력' && <>
          <div className="section-title"><div><span className="section-index">01</span><h2>품질 점수의 변화</h2></div><span>시간순 · 최근 {visibleHistory.length}건</span></div>
          <TimeSeriesPanel measurements={visibleHistory} title="Network Health Score" description={`${scoreVersion} · 저장된 점수만 표시 · 미계산 측정 제외`} metric="health_score.overall.score" unit=" 점" color="var(--chart-1)" featured />
          <div className="section-title"><div><span className="section-index">02</span><h2>지표별 측정 이력</h2></div></div>
          <Charts measurements={visibleHistory} />
          <PerformanceHistory measurements={visibleHistory} />
          <MeasurementTable measurements={visibleHistory} diagnosesById={diagnosesById} selectedId={selectedId} onSelect={chooseMeasurement} />
        </>}
        {page === 'TCP/UDP 성능' && <>
          <PerformancePanel key={`performance-${selectedMeasurement?.id}`} measurement={selectedMeasurement} apiKey={key} />
          <PerformanceHistory measurements={visibleHistory} />
          <MeasurementTable measurements={visibleHistory} diagnosesById={diagnosesById} selectedId={selectedId} onSelect={chooseMeasurement} />
        </>}
        {page === 'OSI 계층 분석' && <>
          <div className="section-title"><h2>OSI / TCP-IP 관측 지도</h2><label className="select-control">분석할 측정
            <select aria-label="계층 분석 Measurement" value={selectedMeasurement?.id ?? ''} onChange={event => chooseMeasurement(Number(event.target.value), 'OSI 계층 분석')}>
              {!history.length && <option value="">측정 없음</option>}
              {[...history].reverse().map(row => <option key={row.id} value={row.id}>#{row.id} · {formatTime(row.timestamp)}</option>)}
            </select></label></div>
          <NetworkLayerPanel key={`layers-${selectedMeasurement?.id}`} measurement={selectedMeasurement} apiKey={key} />
        </>}
      </>}
      <footer><span className="footer-brand">NetDoctor.</span><span>실측 데이터 → 규칙 판단 → AI 가설 <span className="footer-divider">/</span> 모든 진단은 측정 근거에서 시작합니다</span></footer>
    </main>
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
