# NetDoctor SERVER-B 최종 TCP/UDP 실측 진단 검증

분석일: **2026-11-30 KST**. 실험일: 2026-11-29 KST. 검증 대상 구현: `2529591`, 정책 `iperf-lab-v1`.

## 1. 결론과 검증 범위

**최종 판정: WARNING.** 전달 자료의 무결성, 유선 기준선5건, 격리13세트의 실제 Rule 평가, 통계 재계산, 데이터 보존 및 실제 Dashboard 동작은 통과했다. 그러나 격리 표본은 조건별2~3건, UDP 실패1건, 미실행12세트이며 AI 자유 서술의 범위·완결성에 문제가 남아 있다. 따라서 일반적인 장애 진단 정확도나 생산 환경 적용의 검증 완료로 해석하지 않는다.

- 실제 유선 Measurement ID46~50: 운영 PostgreSQL의 실제 Agent 자료.
- 격리 실험: 계획25세트 중13세트 시도, 완전 성공12/부분 성공1. UDP 실패는 JITTER-03이다.
- 미실행12세트는 관측/평균/탐지 분모에서 제외했다. CSV에는 NOT_EXECUTED 상태로만 별도 기록했다.
- 격리 자료를 운영 DB에 삽입하지 않았다. 기존 Measurement/Rule/AI/Score와 모든 정책을 변경하지 않았다.
- 신규 부하 시험·장애 주입·서비스 재시작·Agent 코드 변경은 하지 않았다. 비저장 AI 설명6회와 읽기 전용 UI/API/DB 검증만 수행했다.

## 2. 자료 출처·전송·체크섬

### 원본 경로

- SERVER-C: `ikeawolf@192.168.0.4:/home/ikeawolf/NetDoctor-Agent/data/experiments/final_tcp_udp_validation_2026-11-29/`
- SERVER-B: `reports/final_tcp_udp_validation/final_tcp_udp_validation_2026-11-29/`
- Agent 보고서: `reports/final_tcp_udp_validation/FINAL_TCP_UDP_VALIDATION_AGENT.md`
- 별도 비공개 분석 보관: `/home/ikeawolf/.local/state/netdoctor/final-tcp-udp-validation-20261130/`

SSH 비밀번호 인증을 승인된 파일 디스크립터로 사용했고 키/비밀번호를 출력하지 않았다. SSH 보안 설정이나 UFW는 바꾸지 않았다. 원본 iperf JSON에 세션 cookie가 있을 수 있어 원본256개는0700 디렉터리 및 로컬 `.git/info/exclude`로 보호했다. 보고서와 CSV에는 cookie를 복사하지 않았다.

| 검증 항목 | 실제 결과 |
|---|---|
| 전달 파일 | 256개: 데이터셋255개 + 별도 Agent 보고서1개 |
| SHA256SUMS | 서로 다른254항목 전부 통과; manifest 자신은 목록에 포함하지 않음 |
| manifest SHA-256 | `d30f8508f4e8c1d63345baf3e2d6bbf510b7525ba06466214b549a251bfcdd88` |
| Agent 보고서 B/C SHA-256 | `04952f61d0a1ac5611229c76f32997937826980afeb7aa6e73025b110ac2a73a`로 일치 |
| all_experiments.csv ↔ measurements.json | 계획30행의 제공된 모든 필드 대조 통과 |
| 조건 통계 재계산 | condition_statistics.csv 105행의 n/평균/표본SD/min/max/미실행 수 전부 일치 |
| raw iperf ↔ 상세 계약 | 성공 protocol의 실제 JSON 경로365개 수치 대조 통과 |

독립 검증기는 Agent의 runner/summarize 스크립트를 실행하지 않았다. 파일은 자료로만 읽고 Server의 기존 Python 엔진을 호출했다. 상세 검증 기록은 `reports/final_tcp_udp_validation_evidence.json`, `final_tcp_udp_statistics_checks.json`에 있다.

## 3. 정책 고정과 평가 방법

정책 snapshot/hash가 SERVER-C의 기록과 현재 Server에서 정확히 일치한다.

- 버전: `iperf-lab-v1`, 모드 LAB/Preview.
- 정책 hash: `6226a99a068e35162bfbb94e5c52764083f02771d226a14ccac4fa389a03cd1f`.
- YAML 파일 SHA-256: `4f21ee69fc8665fce7fa1befdcb6aa81ef605f58e3559c1f5ceb369efd68cbf0`.
- TCP/UDP receiver/target <0.90.
- UDP receiver loss >3% 및 lost≥3.
- UDP receiver jitter >20ms.
- 실제 receiver 집계 시간≥5초, UDP 손실률 분모≥500 packets.
- 단일 stream, 계약/대상/포트/Client version/방향 확인.
- TCP 재전송 높음 경고는 POLICY_DISABLED. count를 TShark 재전송률로 바꾸지 않는다.

`app.performance.evaluate_performance`에 실제 target_profile과 throughput만 전달했다. 격리 실험에서 측정하지 않은 Gateway/DNS/HTTP를 생성하지 않았다. YAML·Weight·Severity Guard·AI Prompt·실험값을 변경하거나 과거 진단을 덮어쓰지 않았다.

평가 A는 **설정 장애 조건에서 실제 경고가 나왔는가**, 평가 B는 **그 Measurement의 실제 지표와 정해진 Rule이 일치하는가**다. 두 평가를 섞은 단일 정확도는 계산하지 않았다.

## 4. 실제 유선 기준선 ID46~50

SERVER-C는 enp1s0/192.168.0.4, SERVER-B는 enp6s0/192.168.0.3:5201이다. 자료 기록상 물리 링크는100Mbps Full Duplex다. 송신 목표 TCP5/UDP2Mbps는 최대 링크 속도의 측정이 아니다. 시험은 각각6초,1stream, TCP→UDP 순차다.

| ID | TCP Receiver Mbps | UDP Receiver Mbps | UDP jitter ms | UDP lost/total | LAB | Health v1.1 |
|---:|---:|---:|---:|---|---|---:|
|46|5.066031|2.001313|0.028935|0/1037|NO_VIOLATION|100.00|
|47|5.066098|2.001307|0.021364|0/1037|NO_VIOLATION|100.00|
|48|5.066052|2.001298|0.184385|0/1037|NO_VIOLATION|95.12|
|49|5.065996|2.001351|0.088531|0/1037|NO_VIOLATION|100.00|
|50|5.065833|2.001469|0.078551|0/1037|NO_VIOLATION|100.00|

TCP 재전송 count는 모두 0, UDP loss도 실측 0%다. 실제 TCP 시간은 6.002391~6.002705초, UDP는 6.001897~6.002409초이며 모두 충분하다. 5건의 performance 품질은 complete다. 저장 Rule은 normal이며 신규 성능 경고도 없다.

Health Score v1.1은5건 모두 존재하고 Measurement와 Score의 created_at 차이는0초다. 현재 자동 생성 경로와 부합하며 이번 검증에서는 backfill을 하지 않았다. 기존 TShark 저표본 등으로 Health Data Quality가 low_confidence인 것과 iperf 성능 자료의 complete는 별개다.

### 원문 대조의 중요한 예외

**TCP/UDP 상세27필드는5건 모두 Agent 원문과 DB에서 완전히 일치한다.** agent_id/timestamp 및 선언된 Pydantic Schema 직렬화 결과도 일치한다.

다만 Agent 원문에는 기존 DNS Schema에 없는 `metrics.dns.query_success`가5건 모두 추가되어 있으며 DB에는 없다. 기존 nested Pydantic 기본 extra 처리에서 제외된다. 따라서 **전체 원문 JSON이 byte/field단위로 완전히 저장됐다고 보고하지 않는다.** 이 차이를 `final_wired_baseline.csv`의 `agent_payload_metrics_exact=false`, `tcp_udp_27_fields_exact=true`, `declared_schema_serialization_match=true`, `dropped_extra_fields`로 남겼다. 기존 코드/Schema를 변경하거나 DB에 이 값을 사후 보충하지 않았다.

Cloudflare DNS 값은 실제 null, collector는 partial로 유지된다. null을0으로 대체하지 않았다.

### ID48 점수 감소는 TCP/UDP 오탐이 아님

HTTP TTFB 실측790.435ms에 대해 기존 v1.1의400~800ms 선형 감점이24.4022점 발생했고 HTTP weight0.20에 의한 전체 감점4.8804점으로95.12가 저장됐다. 기존 HTTP Rule800ms 초과는 아니므로 warning이 없고 최종 Health 상태도normal이다. 이는 동일한 threshold 경고와 점진적 품질 점수의 역할 차이이며 임의 수정하지 않았다.

## 5. 격리 설계와 확보 표본

격리 peer는198.18.0.1/30→198.18.0.2/30, namespace/veth이며 외부 bridge/NAT/default route가 없는 별도 환경이다. sender egress인 nd-client에 shaping했다. 5조건을 반복 번호별 교차 순서로 수행했고 JITTER-03 UDP 실패 후 중단했다. TCP/UDP 요청시간은 각6초, 목표5/2Mbps다.

| 조건 | 실제 qdisc 조건 | TCP 성공 n | UDP 성공 n | 완전/부분 성공 | 미실행 |
|---|---|---:|---:|---|---:|
|NORMAL|장애 미주입|3|3|3/0|2|
|DELAY|netem delay100ms|3|3|3/0|2|
|JITTER|netem delay50ms 20ms, limit1000|3|2|2/1|2|
|LOSS|netem loss5%|2|2|2/0|3|
|BANDWIDTH|TBF3Mbps, burst16kb, child netem limit100|2|2|2/0|3|

성공 TCP 실제 시간은6.002360~6.338159초(n13), 성공 UDP는6.002114~6.102537초(n12), UDP total은모두1037이다. 성공 결과는 모두 평가 조건을 충족한다. 실패 UDP1건은 시간·packet·수신값을 채워 넣지 않았다.

BANDWIDTH에서 TCP목표5Mbps는 shaper3Mbps보다 높고 UDP목표2Mbps는 낮다. 따라서 UDP 처리량 미달이 필수 기대값은 아니다. TBF와 child netem 결합의 latency 인수를 전체 큐 지연의 확정 상한으로 간주하지 않는다.

## 6. 실제 엔진 발동 결과

| 조건 | 평가 A: 경고 관측/시도 | 실제 발동 Rule | 평가 B: 지표/정책 일치 | 설명 |
|---|---|---|---|---|
|격리 NORMAL|0/3|없음|일치|유효 지표의 기준 위반 없음|
|DELAY|0/3|없음|일치|직접 RTT/고정 지연 Rule이 없음; 비율도0.90 이상|
|JITTER|3/3|IPERF_TCP_THROUGHPUT_BELOW_TARGET|일치|TCP비율0.138451~0.173025; UDP는2건만 성공|
|LOSS|2/2|IPERF_UDP_PACKET_LOSS_HIGH|일치|UDP loss5.785921~6.075217%; UDP비율은0.90 이상|
|BANDWIDTH|2/2|IPERF_TCP_THROUGHPUT_BELOW_TARGET|일치|TCP비율0.562491~0.562570|

설정 장애10세트 중7세트에서 저하 경고가 관측됐다는 기술은 가능하지만, 이를70% 진단 정확도로 부르지 않는다. DELAY는 현 정책의 직접 탐지 범위 밖이고 JITTER-03의 UDP는 실패했기 때문이다. 지원하는 관측 기준을 넘은 TCP5건/UDP손실2건은 모두 해당 Rule과 일치했다. 실제 양성 UDP jitter>20ms 표본은 없으므로 이 Rule의 양성 탐지 성능은 검증되지 않았다.

UDP JITTER 실측 최대17.025369ms는20ms 이하이므로 JITTER_HIGH 미발동은 일관된다. netem의 설정 variation20ms와 iperf receiver jitter20ms는 같은 측정량이 아니다. LOSS에서 UDP receiver/target 평균0.941335는0.90 이상이므로 loss Rule만 발동한다. 따라서 실측에서 중복 억제 SUPPRESSED_DUPLICATE가 발생한 사례는0건이며, 이 기능의 실제 양성 조합 검증을 완료했다고 주장하지 않는다.

### Rule 상태 집계

- 실제18자료(유선5+격리13)×5Rule =90행.
- NO_VIOLATION62행, DEGRADED7행, POLICY_DISABLED18행, TEST_ERROR3행.
- TEST_ERROR3행은 UDP실패1건에 대해 UDP Rule3개가 미평가된 것이다. 실패 시험3건이 아니다.
- LOW_SAMPLE/설정불명/추가 실측 누락에 따른 보류는 격리 실험의 성공한 25 protocol에서는 0건.
- 미실행12세트×5Rule=60행은 별도 NOT_EXECUTED로 기록했으며 위90행과 탐지/평균 분모에 포함하지 않았다.
- 실제90행의 상태가 고정 경계·자료 품질·실행 상태와 전부 일치했다. 이는 **해당 자료에 대한 정책 일관성**이며 범용 장애 진단 정확도가 아니다.

`final_tcp_udp_rule_evaluation.csv`는 Rule 코드·실측·단위·기준·상태·근거·설명그룹을 모두 포함한다. JITTER-03 종합 상태는 TCP 저하 우선순위로 DEGRADED이고 자료 품질은partial이며 UDP Rule은 TEST_ERROR로 분리된다.

## 7. 통계 재계산

평균과 표본표준편차(SD, n−1)를 사용한다. 실패/null은 유효 n에서 제외하고0으로 대체하지 않았다. 아래는 평균±표본SD이며 유의성 검정/신뢰구간은 제시하지 않는다.

| scope / 조건 | TCP Receiver Mbps | TCP 재송 count | UDP Receiver Mbps | UDP jitter ms | UDP loss % | TCP/UDP n |
|---|---:|---:|---:|---:|---:|---|
|유선 NORMAL|5.066002±0.000101|0±0|2.001347±0.000071|0.080353±0.065223|0±0|5/5|
|격리 NORMAL|5.066102±0.000035|0±0|2.001390±0.000006|0.012139±0.004810|0±0|3/3|
|DELAY|4.982872±0.000087|0±0|1.968536±0.000069|0.072559±0.010194|0±0|3/3|
|JITTER|0.807224±0.099568|0.666667±0.577350|1.981914±0.001853|15.228053±2.541789|0.144648±0.204563|3/2|
|LOSS|5.066062±0.000002|176.500000±10.606602|1.882670±0.004095|0.011948±0.002110|5.930569±0.204563|2/2|
|BANDWIDTH|2.812654±0.000280|0±0|2.001347±0.000018|0.010708±0.000760|0±0|2/2|

105행 통계의 mean/sampleSD/min/max/valid_n/missing_n/not_executed_n이 Agent CSV와 재계산 결과에서 모두 일치했다. 격리 JITTER 평균 TCP0.807224Mbps는3건 모두를 사용한 것이며 UDP실패 때문에 성공한 TCP를 제외하지 않았다. 범위/유효n 등 전체 값은 `final_tcp_udp_lab_summary.csv`에 있다.

## 8. JITTER TCP 처리량 감소 원본 분석

| 자료 | Sender Mbps | Receiver Mbps | 재송 count | max snd_cwnd bytes | mean RTT ms | reorder events |
|---|---:|---:|---:|---:|---:|---:|
|NORMAL-01 비교|5.066299|5.066120|0|238920|0.075|0|
|JITTER-01|1.048196|0.865124|1|8688|55.639|84|
|JITTER-02|0.698815|0.692254|0|5792|54.290|80|
|JITTER-03|1.048410|0.864295|1|7240|55.724|74|

관측 사실:

1. Receiver만 작게 보이는 현상이 아니라 Sender도 목표5Mbps를 크게 밑돈다.
2. JITTER의6개 sender interval 중0Mbps인 구간이 각각1/2/1개 있다. 이는 해당 interval의 송신량 관측이며100% 패킷 손실로 해석하지 않는다.
3. 혼잡 윈도는 비교 NORMAL보다 작고 RTT 및 재정렬 이벤트가 함께 관측된다. 재전송 횟수 자체는1/0/1로 작다. 따라서 재송 횟수만으로 현상을 설명하지 않는다.
4. 실제 receiver 기간은각6.060266/6.058913/6.066077초로 충분하며 TCP exit는모두0이다. 단순 조기 종료나5초 gate 미달이 아니다.
5. netem은client egress에50±20ms로 적용됐다. qdisc-applied의0 packet/drop은 시험 전 상태이므로 시험 중drop이0이었다는 증거가 아니다.

해석: 지연 변동·재정렬·작은 혼잡 윈도 및 sender-egress netem/TSQ/큐 상호작용이 처리량 감소에 관여했을 **가능성**이 있다. Linux netem 매뉴얼은 TSQ와 실제적인 TCP 평가를 위한 receiver ingress 배치에 주의를 준다. 이번 동일 커널 veth 결과를 실제 유선 장비나 ISP 문제로 일반화할 수 없다. 이 관계를 분리하는 ingress/egress 비교·패킷 시퀀스·세부 TCP 추적이 없으므로 단일 원인은 **미확정**이다. [tc-netem 공식 매뉴얼](https://man7.org/linux/man-pages/man8/tc-netem.8.html)

iperf3 3.20 소스에서 cwnd는bytes, RTT는microseconds이고 reorder는Linux TCP_INFO의reord_seen 이벤트 수다. 이 값을 손실률이나 재정렬된 packet 수로 바꾸지 않았다. mean_rtt는iperf가 수집한RTT 표본의 요약이다. [iperf3 3.20 TCP_INFO 구현](https://github.com/esnet/iperf/blob/3.20/src/tcp_info.c), [RTT 집계 구현](https://github.com/esnet/iperf/blob/3.20/src/iperf_api.c)

interval 원본 대조값은 `final_tcp_udp_tcp_intervals.csv`, sender 요약은 `final_tcp_udp_tcp_diagnostics.json`, 그림은 `jitter_tcp_sender_intervals.svg`에 있다.

## 9. JITTER-03 UDP 실패

- TCP는exit0, Receiver0.8642949965851077Mbps로 성공했다.
- TCP 종료22:10:50.249587 KST → UDP 시작22:10:50.252157 KST.
- UDP는약0.090536초 만에exit1.
- 실제 오류: `unable to receive control message - port may not be available, the other side may have stopped running, etc.: Connection reset by peer`.
- stderr는빈 문자열. UDP receiver/jitter/loss/count/duration 실측은null.

확인된 장애는 **UDP 시험을 위한 TCP 제어 연결 오류**다. UDP 데이터 경로의100% 손실이나0Mbps 관측이 아니다. 실제 대상은198.18.0.2의 격리listener이고 SERVER-B의192.168.0.3이 아니다. 따라서 이 오류를 SERVER-B UFW·물리 LAN·기존 #43과 같은 원인으로 단정하지 않는다.

Agent의 해당 commit `bff0ab6adc64a2bfc485f3f15eb3fbcd1100dd9b`의 `scripts/network_lab.py:149`는 listener stdout/stderr를DEVNULL로 보낸다. 서버측 종료 이유·busy·세션 정리·제어 패킷 순서 등을 구분할 로그가 없다. 원인은 **미확정**이다. 재시도/sleep 추가/정책 변경/부하 시험 없이 기록만 분석했다. 다음 별도 실험 전 listener 로그 확보가 우선이다.

## 10. 실제 비저장 AI 검증

모델 `qwen3.5:4b-q4_K_M`, 기존 Prompt/Structured Output/필터 그대로 사용했다. 물리NORMAL-01, 격리DELAY-01/JITTER-01/LOSS-01/BANDWIDTH-01/JITTER-03의6건을 직렬로 호출했고 모두성공했다. 소요20.262~33.912초. 운영AI행을 갱신하지 않았다.

### 실측 사실 정확성

완전 성공 대표5건×12facts + 부분 성공1건×TCP4facts =64개가 실제 입력과 정확히 일치했다. 설정target/requested time을실측으로 넣거나 sender/receiver를 교환한 항목은 없다. UDP실패의값을0/100%로 생성한 항목도없다.

단, measured_facts/primary_cause/rule_findings는 **Server가실측과Rule에서 구성하는 필드**다. 64/64일치는 grounding 경로 검증이며 LLM자체의100% 정확도/0% hallucination률이 아니다. 모델원문과최종서버출력을 모두 `final_tcp_udp_ai_validation.json`에 분리보관했다.

### 자유 서술 적합성 수동 검토

| 대표 | 판정 | 실제 확인 |
|---|---|---|
|유선 NORMAL-01|PARTIAL|‘네트워크 상태가 정상적으로 작동’ 및 HIGH를 전체 품질 확증으로 읽으면 범위 초과|
|DELAY-01|PARTIAL|고정지연은 미평가인데 전체 네트워크 정상으로 표현; 지연 부재를 입증한 것은 아님|
|JITTER-01|PARTIAL|TCP목표미달은설명하나 impact가‘부정적 영향을 줄’로끝나미완성|
|LOSS-01|YES|최종영향/반복측정권고가UDP손실관측에부합; 미완성라우팅가설은Server필터가제거|
|BANDWIDTH-01|PARTIAL|impact‘느린 속’,권고‘확인하’로끝나는미완성문장|
|JITTER-03|PARTIAL|UDP실패값비생성/LOW는적절. ‘정책 적용으로 인해 확인’이라는미완성가설은경고비활성과실측재송1건을혼동할소지|

코드의32자 제한은 JSON Schema위반은막지만 완결된 문장을 보장하지 않는다. 이 자료에서 최종반환값의 미완성항목은3개대표/4개필드에서 확인된다. 명시적 라우터/ISP 확정이나 최대 링크 용량 단정은 최종결과에 없었으나, 범위가 넓은정상표현과설명완성도는개선필요다. `final_tcp_udp_ai_review.json`에 기준과사례별판정을 기록했다. 현재요청은검증이므로AI코드를고치거나기존결과를다시작성하지않았다.

## 11. Dashboard 및 발표 자료

실제Firefox/productionDashboard `http://127.0.0.1:3001/`에서기존API키인증으로검증했다. 키입력영역은접고촬영했다.

- ID46~50: 실측·수집성공·NO_VIOLATION·0/1037 표시 확인.
- #43: TCP성공/UDP실패·미측정 표시 유지.
- #45: 양쪽수집성공·3초short_test 평가보류 표시 유지.
- #50: 저장AI의사실/규칙/가설/권고4개영역 정상.
- History: 기존7개+성능4개차트, 동일6초/5·2Mbps/인터페이스/방향조건의5개실측점확인.
- 수집된JavaScript오류0, API오류banner없음. 브라우저에서Measurement등록/AI버튼추가호출은하지않았다.

`reports/screenshots/final-tcp-udp/`의8개PNG:

- `measurement-46-performance.png`, `measurement-48-performance.png`, `measurement-50-performance.png`
- `measurement-43-performance.png`, `measurement-45-performance.png`
- `measurement-50-stored-ai.png`, `wired-history-46-50.png`
- `isolated-presentation.png`

격리결과는운영Dashboard에가짜Measurement를주입하지않고 별도 `reports/final_tcp_udp_presentation.html`과SVG5개로시각화했다. 기존설치visx를사용했고 패키지를추가하지않았다. HTML은격리veth/표본수/부분성공/미실행을표시하며막대오차범위는표본SD다. TCPinterval그림은Sender값임을명시했다. 화면검토시기존지터차트의작은축눈금이소수1자리반올림으로일부중복표시되는한계도확인했으나 실제값/tooltip/CSV는변경하지않았다.

## 12. 데이터·정책·회귀 보존

검증전후전체Agent/Measurement/Rule/AI/Score행을canonical JSON으로비교했다.

- Measurement49건(최신50), Rule49건, AI49건, Agent3건, Score50건(v1 20 + v1.1 30).
- 전후SHA-256 동일: `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb`.
- ID21~45를 포함한 기존 행과 새 유선 5건은 변경되지 않았다. 격리 13건의 업로드는 0회다.
- Backend/Frontend/모든 정책/기존 테스트는 commit 2529591 대비 변경하지 않았다.
- 기존 사용자 Compose 미커밋 변경과 논문 자료를 보존했다. pull/reset/checkout/merge/push를 수행하지 않았다.
- 격리 SQLite Backend **174 PASS**, Frontend **7 PASS**. 기존 3개 deprecation 경고만 있다.
- 검증기 자체도 checksum/통계/원본값/DB 직렬화/고정 정책 일관성 assert를 통과했다.

보존근거는 `reports/final_tcp_udp_preservation.json`이며 DB snapshot원본은사용자전용비공개경로에있다. 운영DB를테스트DB로사용하지않았다.

## 13. 산출물·재현

필수CSV:

- `reports/final_tcp_udp_lab_summary.csv`: scope/condition별 시도·완전/부분 성공·미실행·실측 평균/SD/min/max/valid n.
- `reports/final_tcp_udp_rule_evaluation.csv`: 실제 90 Rule 평가 행 + 별도 NOT_EXECUTED 60행.
- `reports/final_wired_baseline.csv`: ID46~50 상세 27필드·직렬화/원문 비교·Health/저장 AI 검증.

추가 자료: `final_tcp_udp_tcp_intervals.csv`, 진단/AI/통계/보존 JSON, 발표 HTML/SVG, 실제 화면 PNG.

재현명령(실측/운영DB쓰기없음):

```bash
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 .venv/bin/python reports/validate_final_tcp_udp.py \
  --source reports/final_tcp_udp_validation/final_tcp_udp_validation_2026-11-29 \
  --database /home/ikeawolf/.local/state/netdoctor/final-tcp-udp-validation-20261130/db-before.json
node reports/render_final_tcp_udp.mjs
uv run --offline --with selenium python reports/check_final_tcp_udp_browser.py
```

`--ai`를추가하면 실제Ollama비저장호출6회를다시수행하므로일반통계재현에는사용하지않는다. 현재AI원문검증은이미완료했으며반복추론으로좋은출력을선택하지않았다. 입력원본/정책/DB결과는변경하지않는다.

## 14. 후속 작업과 발표용 결론

현재13세트로도실측·정책일관성분석은완료했다. 남은12세트미실행을이유로전체분석을보류하지않았다. 다만발표에서는다음을구분해야한다.

1. 완료: 유선 정상 5건의 E2E 동작, 실제 격리 TCP 목표 미달 5건·UDP 손실 2건의 Rule 일치, 비저장 AI/화면/데이터 보존.
2. 미확정: JITTER 처리량 저하의 단일 원인, JITTER-03 listener 종료/제어 실패 원인, 일반 장애 탐지율.
3. 미검증: UDP jitter>20ms 양성, 동일 UDP loss+ratio 동시 위반의 실측 중복 억제, 더 긴 시험·다른 경로 일반화.
4. 개선 필요: AI 정상 표현의 scope 제한·문장 완결성, DNS query_success의 계약 처리 명시, 작은 지터 축 표시.
5. 추가 실험은 listener 로그 확보 후 별도 승인된 계획에서 반복/baseline·배치 비교를 수행한다. 이번에 기준을 변경하거나 실험을 재실행하지 않았다.

발표요약: **기존Rule을고정해도실제관측치에근거한TCP목표미달·UDP손실탐지가가능했다. 고정지연과표본/실행오류는같은장애정답으로강제하지않았고, AI의숫자grounding과자유서술품질을독립평가했다.**
