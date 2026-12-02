// Standalone presentation from audited data, using the project's installed visx.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const output = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(output, '../frontend/package.json'));
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const { scaleBand, scaleLinear } = require('@visx/scale');
const { Bar, LinePath } = require('@visx/shape');
const h = React.createElement;
const data = JSON.parse(fs.readFileSync(path.join(output, 'final_tcp_udp_lab_summary.json'))).filter(r => r.scope === 'isolated_veth');
const evidence = JSON.parse(fs.readFileSync(path.join(output, 'final_tcp_udp_validation_evidence.json')));
const svg = children => renderToStaticMarkup(h('svg', { xmlns: 'http://www.w3.org/2000/svg', viewBox:'0 0 660 350', role:'img' }, ...children));
const text = (x,y,value,props={}) => h('text',{x,y,fontSize:12,fill:'#526173',...props},value);
const line = (x1,y1,x2,y2,props={}) => h('line',{x1,y1,x2,y2,stroke:'#dce1e6',...props});
function chart(metric, title, unit, threshold=null) {
  const x=scaleBand({domain:data.map(d=>d.condition),range:[64,635],padding:.4});
  const max=Math.max(threshold||0,...data.map(d=>(d[metric+'_mean']||0)+(d[metric+'_sample_sd']||0)))*1.22 || 1;
  const y=scaleLinear({domain:[0,max],range:[285,40],nice:true});
  const children=[text(22,22,`${title} (${unit})`,{fontSize:16,fill:'#17212d',fontWeight:600})];
  for(const tick of y.ticks(5)) children.push(line(64,y(tick),635,y(tick)),text(54,y(tick)+4,Number(tick.toFixed(2)),{textAnchor:'end'}));
  for(const d of data) {
    const mean=d[metric+'_mean'],sd=d[metric+'_sample_sd']||0,cx=x(d.condition)+x.bandwidth()/2;
    children.push(h(Bar,{x:x(d.condition),y:y(mean),width:x.bandwidth(),height:y(0)-y(mean),fill:'#426b8f'}));
    children.push(line(cx,y(Math.max(0,mean-sd)),cx,y(mean+sd),{stroke:'#17212d'}),line(cx-5,y(mean+sd),cx+5,y(mean+sd),{stroke:'#17212d'}));
    children.push(text(cx,y(mean+sd)-9,mean.toFixed(3),{textAnchor:'middle',fill:'#17212d'}),text(cx,308,d.condition,{textAnchor:'middle'}),text(cx,327,`n=${d[metric+'_n']}`,{textAnchor:'middle'}));
  }
  if(threshold!==null) children.push(line(64,y(threshold),635,y(threshold),{stroke:'#a46419',strokeDasharray:'6 4'}),text(635,y(threshold)-6,`LAB ${threshold} ${unit}`,{textAnchor:'end',fill:'#92580e'}));
  const result=svg(children);
  fs.writeFileSync(path.join(output,`${metric}.svg`),result);
  return result;
}
const intervalsFile=path.join(output,'final_tcp_udp_tcp_intervals.csv');
const rows=fs.readFileSync(intervalsFile,'utf8').trim().split(/\r?\n/).map(l=>l.split(','));
const columns=rows.shift();
const intervals=rows.map(r=>Object.fromEntries(columns.map((k,i)=>[k,r[i]]))).filter(r=>r.scope==='isolated_veth'&&r.label.startsWith('JITTER-'));
const x=scaleLinear({domain:[0,6.1],range:[64,635]});
const y=scaleLinear({domain:[0,5.5],range:[285,40]});
const parts=[text(22,22,'JITTER · TCP Sender interval rate (Mbps)',{fontSize:16,fill:'#17212d',fontWeight:600})];
for(const tick of y.ticks(5)) parts.push(line(64,y(tick),635,y(tick)),text(54,y(tick)+4,tick,{textAnchor:'end'}));
for(const tick of x.ticks(6)) parts.push(text(x(tick),308,tick,{textAnchor:'middle'}));
parts.push(text(350,335,'Interval center (seconds)',{textAnchor:'middle'}),line(64,y(5),635,y(5),{stroke:'#a46419',strokeDasharray:'6 4'}),text(635,y(5)-6,'Configured TCP target 5 Mbps',{textAnchor:'end'}));
['JITTER-01','JITTER-02','JITTER-03'].forEach((label,i)=>{
  const color=['#426b8f','#a46419','#527c56'][i], values=intervals.filter(r=>r.label===label);
  parts.push(h(LinePath,{data:values,x:d=>x((+d.start_s + +d.end_s)/2),y:d=>y(+d.sender_mbps),stroke:color,strokeWidth:2,fill:'none'}));
  parts.push(text(85+i*170,58,label,{fill:color}));
});
const jitter=svg(parts); fs.writeFileSync(path.join(output,'jitter_tcp_sender_intervals.svg'),jitter);
const graphs=[chart('tcp_receiver_mbps','TCP Receiver','Mbps',4.5),chart('udp_loss_pct','UDP Receiver Loss','%',3),chart('udp_jitter_ms','UDP Receiver Jitter','ms',20),chart('tcp_retransmits','TCP Sender retransmits · cutoff disabled','count')];
const table=data.map(d=>`<tr><td>${d.condition}</td><td>${d.attempted}/5</td><td>${d.complete} / ${d.partial}</td><td>${d.degraded_sets}</td><td>${d.no_violation_sets}</td><td>${d.not_executed}</td></tr>`).join('');
const rules=evidence.evaluations.filter(e=>e.scope==='isolated_veth').map(e=>`<tr><td>${e.label}</td><td>${e.evaluation.status}</td><td>${e.evaluation.tcp.execution_status} / ${e.evaluation.udp.execution_status}</td><td>${[...e.evaluation.tcp.rules,...e.evaluation.udp.rules].filter(r=>r.state==='DEGRADED').map(r=>r.code).join('<br>')||'기준 위반 미관측'}</td></tr>`).join('');
fs.writeFileSync(path.join(output,'final_tcp_udp_presentation.html'),`<!doctype html><html lang="ko"><meta charset="utf-8"><title>NetDoctor 최종 TCP/UDP 검증</title><style>body{margin:36px auto;max-width:1440px;padding:0 24px;font:15px/1.6 system-ui,'Noto Sans CJK KR',sans-serif;color:#17212d;background:#f4f6f8}h1{font-size:30px}h2{font-size:21px}small,p{color:#526173}section{background:white;border:1px solid #dce1e6;padding:24px;margin:20px 0;border-radius:6px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}svg{width:100%;background:white}table{width:100%;border-collapse:collapse;font-size:13px}td,th{border-bottom:1px solid #dce1e6;padding:10px;text-align:left}code{color:#92580e}.wide{overflow-x:auto}@media(max-width:900px){.grid{grid-template-columns:1fr}}@media print{body{margin:0;background:white}section{break-inside:avoid}}</style><h1>NetDoctor — 최종 TCP/UDP 실측 진단 검증</h1><p>격리 veth 실험 · 운영 DB 미삽입 · 실제 유선 기준선과 분리한 발표용 자료 · iperf-lab-v1 고정</p><section><h2>확보된 표본을 기준으로 평가</h2><p>25세트 계획 / 13세트 시도 / 12세트 완전 성공 / 1세트 부분 성공 / 12세트 미실행. 미실행은 정상·미탐이 아닙니다. 그래프는 평균 ± 표본 SD이며 신뢰구간이 아닙니다.</p><table><tr><th>조건</th><th>시도/계획</th><th>완전/부분 성공</th><th>저하 관측</th><th>기준 위반 미관측</th><th>미실행</th></tr>${table}</table></section><section><h2>관측 지표와 LAB 기준</h2><div class="grid">${graphs.join('')}</div><p>TCP 목표 5Mbps, UDP 목표 2Mbps. UDP JITTER의 n=2는 실패한 1건을 제외한 값입니다. TCP count 경고는 비활성입니다. DELAY는 현재 직접 지연 Rule의 대상이 아닙니다.</p></section><section><h2>JITTER의 처리량 변화</h2>${jitter}<p>이 그림은 Sender interval 처리량입니다. Receiver 평균과 혼동하지 않습니다. 작은 cwnd·RTT·재정렬 이벤트는 원본에서 관측되었으나, 원인 단독 입증은 아닙니다. sender egress netem/TSQ/큐 상호작용과 짧은 동일 커널 실험의 한계가 있습니다.</p></section><section class="wide"><h2>실제 엔진 결과 · protocol별 성공/실패 분리</h2><table><tr><th>실험</th><th>종합</th><th>TCP / UDP</th><th>발동 Rule</th></tr>${rules}</table></section><p>원본 checksum254개 검증 · 통계105행 재계산 · 원본 세부365개 비교. 상세 근거: <a href="../docs/validation/FINAL_TCP_UDP_VALIDATION_SERVER.md">FINAL_TCP_UDP_VALIDATION_SERVER.md</a></p></html>`);
console.log('Generated 5 standalone SVG charts and offline presentation HTML using installed visx.');
