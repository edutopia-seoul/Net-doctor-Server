// Presentation-only artifact from audited data; no operational UI or data changes.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
const root=path.dirname(fileURLToPath(import.meta.url));
const require=createRequire(path.join(root,'../frontend/package.json'));
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {scaleBand,scaleLinear}=require('@visx/scale');
const {Bar}=require('@visx/shape');
const evidence=JSON.parse(fs.readFileSync(path.join(root,'tcp_udp_supplement_evidence.json')));
const high=evidence.evaluations.filter(r=>r.condition==='JITTER_HIGH');
const h=React.createElement;
const x=scaleBand({domain:high.map(r=>r.label),range:[85,835],padding:.55});
const y=scaleLinear({domain:[0,42],range:[340,65]});
const text=(x,y,value,props={})=>h('text',{x,y,fontSize:14,fill:'#526173',...props},value);
const line=(x1,y1,x2,y2,props={})=>h('line',{x1,y1,x2,y2,stroke:'#dce1e6',...props});
const children=[text(30,30,'JITTER_HIGH · UDP Receiver jitter (ms)',{fontSize:22,fill:'#17212d',fontWeight:600})];
for(const tick of [0,10,20,30,40])children.push(line(85,y(tick),835,y(tick)),text(72,y(tick)+5,tick,{textAnchor:'end'}));
for(const r of high){
 const v=r.evaluation.udp.observed.jitter_ms,c=x(r.label)+x.bandwidth()/2;
 children.push(h(Bar,{x:x(r.label),y:y(v),width:x.bandwidth(),height:y(0)-y(v),fill:'#426b8f'}),text(c,y(v)-12,v.toFixed(6),{textAnchor:'middle',fill:'#17212d'}),text(c,370,r.label,{textAnchor:'middle'}));
}
children.push(line(85,y(20),835,y(20),{stroke:'#a46419',strokeWidth:2,strokeDasharray:'7 5'}),text(835,y(20)-8,'LAB > 20 ms',{textAnchor:'end',fill:'#92580e'}),text(450,405,'3 observed tests · each >=5 s, UDP >=500 packets · fixed iperf-lab-v1',{textAnchor:'middle'}));
const svg=renderToStaticMarkup(h('svg',{xmlns:'http://www.w3.org/2000/svg',viewBox:'0 0 900 430',role:'img'},...children));
fs.writeFileSync(path.join(root,'tcp_udp_jitter_high_positive.svg'),svg);
const countRows=evidence.counts.map(r=>`<tr><td>${r.condition}</td><td>${r.tcp_ok}/${r.udp_ok}</td><td>${r.complete}/${r.partial}</td><td>${r.degraded_sets}</td></tr>`).join('');
const pairs=[['NORMAL','5.066102 / 2.001390','5.066096 / 2.001498'],['DELAY','4.982872 / 1.968536','4.982940 / 1.968523'],['JITTER','0.807224 / 1.981914','0.865252 / 1.984061'],['LOSS','5.066062 / 1.882670','5.066041 / 1.899748'],['BANDWIDTH','2.812654 / 2.001347','2.727408 / 2.000865']];
// Values are checked against the independently generated statistics CSV before rendering.
const data=fs.readFileSync(path.join(root,'tcp_udp_full_campaign_statistics.csv'),'utf8').trim().split(/\r?\n/).map(l=>l.split(','));
const columns=data.shift(),rows=data.map(r=>Object.fromEntries(columns.map((k,i)=>[k,r[i]])));
for(const [condition,old,newer]of pairs){
 for(const [session,value]of [['original_persistent',old],['supplement_oneoff',newer]]){
  const expected=['tcp_receiver_mbps','udp_receiver_mbps'].map(metric=>Number(rows.find(r=>r.session===session&&r.condition===condition&&r.metric===metric).mean).toFixed(6)).join(' / ');
  if(expected!==value)throw Error(`Presentation data mismatch: ${condition} ${session}`);
 }
}
const statsRows=pairs.map(r=>`<tr>${r.map(v=>`<td>${v}</td>`).join('')}</tr>`).join('');
fs.writeFileSync(path.join(root,'tcp_udp_supplement_presentation.html'),`<!doctype html><html lang="ko"><meta charset="utf-8"><title>NetDoctor TCP/UDP 보완 검증</title><style>body{max-width:1280px;margin:36px auto;padding:0 24px;font:16px/1.6 system-ui,'Noto Sans CJK KR',sans-serif;background:#f4f6f8;color:#17212d}section{padding:24px;border:1px solid #dce1e6;background:white;margin:20px 0}h1{font-size:30px}h2{font-size:21px}p,small{color:#526173}svg{width:100%;max-height:550px}table{border-collapse:collapse;width:100%}th,td{padding:10px;border-bottom:1px solid #dce1e6;text-align:left}</style><h1>NetDoctor — TCP/UDP 보완 실험 최종 검증</h1><p>격리 veth 실제 데이터 · 고정 iperf-lab-v1 · 운영 DB 미삽입 · 유선 기준선 5건은 별도</p><section><h2>UDP Jitter 양성 사례 3/3 확인</h2>${svg}<p>모든 사례에서 IPERF_UDP_JITTER_HIGH 발동. TCP 수신/목표 미달도 함께 관측됐습니다. 이 3건의 일치는 범용 진단 정확도 100%를 의미하지 않습니다.</p></section><section><h2>총 28세트 — 완전 성공 27 / 부분 성공 1</h2><table><tr><th>조건</th><th>TCP/UDP 성공 n</th><th>완전/부분 성공</th><th>성능 저하 관측 세트</th></tr>${countRows}</table><p>기존 JITTER-03 UDP 실패를 그대로 보존했습니다. TCP 재전송 경고는 비활성입니다. DELAY 직접 탐지는 현 정책 범위 밖입니다.</p></section><section><h2>도구 변경 전후 평균을 분리</h2><p>각 셀은 TCP/UDP Receiver 평균 Mbps입니다. Shaping·Client 명령은 같지만 Listener 수명 관리와 서버 제한이 달라 동일 실행 환경으로 합산하지 않았습니다. 세션별 표본 SD와 n은 CSV에 있습니다.</p><table><tr><th>조건</th><th>기존 지속 Listener</th><th>보완 protocol별 one-off</th></tr>${statsRows}</table><p>차이는 기술 통계이며 도구 변경의 성능 개선 효과로 인과 해석하지 않습니다.</p></section><p>상세: <a href="../docs/validation/FINAL_TCP_UDP_SUPPLEMENT_SERVER.md">FINAL_TCP_UDP_SUPPLEMENT_SERVER.md</a> · 원본 528파일 / SHA256SUMS 526항목 검증</p></html>`);
console.log('Generated supplement presentation and JITTER_HIGH SVG from audited values.');
