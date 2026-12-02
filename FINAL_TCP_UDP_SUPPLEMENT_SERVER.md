# NetDoctor SERVER-B TCP/UDP 최종 보완 검증

검증일: 2026-11-30 KST. 운영 구현 기준: `2529591`, `iperf-lab-v1`. 검증 목적은 보완 실측에 대한 정책 일관성과 UDP jitter 양성 사례의 확인이다. 정책·운영 코드·DB 변경이나 새로운 부하 시험은 하지 않았다.

## 1. 최종 판정

**WARNING — LAB Rule 양성 검증·전송·데이터 보존은 통과했으며, AI의 독립적인 설명과 일반화에는 한계가 남는다.**

- 신규15세트가 모두 성공했고 시간/packet/계약 조건을 충족했다.
- 전체 격리28세트: 완전 성공27, 기존 JITTER-03 부분 성공1. 원래 미실행12세트는 모두 수행됐으며 과거 실패를 성공으로 덮어쓰지 않았다.
- JITTER_HIGH3건에서 실제 엔진의 UDP jitter Rule이3/3 발동했다. TCP 목표 미달도3건 함께 관측됐다.
- 현재28세트의140개 Rule 상태가 실제 측정값·고정 경계·실행 상태와 일치했다. 이를 범용 진단 정확도100%로 해석하지 않는다.
- Listener 수명 관리가 달라졌으므로 기존/보완 세션의 성능 평균은 분리했다. 전체 표본/Rule 수는 중복 없는28세트로 집계한다.
- AI 대표1건은 비저장 호출에 성공하고12개 사실이 정확했지만, 모델의 미완성 가설은 제거됐으며 최종 자유 서술은 일반적인 Server fallback이었다.

## 2. 전송과 무결성

프로젝트 루트 `/home/ikeawolf/net-proj-server/NetDoctor-Server`를 확인했다. 승인된 비밀번호 파일을 SSH 파일 디스크립터로 전달했고, 기존 known_hosts와 `StrictHostKeyChecking=yes`를 사용했다. SSH/UFW/known_hosts 설정을 바꾸거나 비밀번호/API Key를 출력하지 않았다.

신규 디렉터리를0700으로 생성한 후 데이터셋과 별도 보고서를 각각 SCP로 복사했다. 기존 경로를 덮어쓰지 않았다. 이 경로는 기존 로컬 Git 제외 규칙의 적용을 받는다.

```text
reports/final_tcp_udp_validation/supplement_2026-11-30/
├─ final_tcp_udp_supplement_2026-11-30/
└─ FINAL_TCP_UDP_SUPPLEMENT_AGENT.md
```

| 항목 | 실제 결과 |
|---|---|
| 전송 파일 | 528개(데이터셋527 + 별도 보고서1) |
| 새 SHA256SUMS | 서로 다른526항목 전부 일치 |
| 새 manifest SHA-256 | `2f31c8f38c8eaa7e3839dd5851a6d3d75d903270c51fca0c0be51f92623e5c4a` |
| 별도 보고서 B/C SHA-256 | `20e90e1ab7ae318c563b43c1e81db7104066f57b8089ab5c086564e201030611`로 일치 |
| 기존 원본 manifest | 254항목 전부 재검증 통과 |
| 원본 iperf JSON 수치 대조 | 이전/보완28세트에서575개 통과 |
| Agent 통계 대조 | 새 세션72행 + Agent 합산 참고72행 =144행의 n/평균/표본SD/min/max 일치 |

raw JSON/로그에는 iperf cookie가 있을 수 있어 입력 원본은 비공개로 보존했다. 발표 자료에는 선별한 실제 지표만 사용한다. 전달된 Agent runner나 집계 코드는 실행하지 않았다.

## 3. 고정된 LAB 정책

정책 snapshot은 이전 자료, 새 자료의 reference snapshot, 현재 Server 설정에서 일치한다.

- 버전 `iperf-lab-v1`, hash `6226a99a068e35162bfbb94e5c52764083f02771d226a14ccac4fa389a03cd1f`.
- YAML 파일 SHA-256 `4f21ee69fc8665fce7fa1befdcb6aa81ef605f58e3559c1f5ceb369efd68cbf0`.
- Receiver/Target<0.90, UDP loss>3% 및 lost≥3, UDP jitter>20ms.
- 실제 receiver 기간≥5초, UDP total≥500, 단일 stream, 계약/대상/방향/Client version 확인.
- TCP 재전송 경고 POLICY_DISABLED 유지. count를 TShark %로 바꾸지 않았다.

평가에는 기존 `app.performance.evaluate_performance`를 사용했다. 입력은 실제 target_profile과 throughput뿐이며 격리에서 측정하지 않은 Gateway/DNS/HTTP를 만들지 않았다. 운영 DB에 격리 자료를 넣거나 Health Score에 LAB Rule을 유입하지 않았다.

## 4. 실험 환경·도구 비교 및 통계 통합 판단

두 세션은 같은 SERVER-C/격리 veth peer198.18.0.1→198.18.0.2:5201, iperf3 3.20, TCP5/UDP2Mbps, 각6초,1stream, agent_to_target 조건이다. 실제 shaping 명령과 Client 명령을5개 기존 조건의 모든 해당 기록에서 대조하여 일치했다. 성공한 시험은 Datagram1448bytes 등 설정도 일치한다. 기존 JITTER-03의 실패 UDP에서 불명인 datagram 설정은 추정 보충하지 않았다.

| 항목 | 기존 세션 | 보완 세션 | 처리 |
|---|---|---|---|
| NORMAL/DELAY/JITTER/LOSS/BANDWIDTH shaping | 동일 | 동일 | 설정 일치 확인 |
| Client 명령/목표/요청시간/stream | 동일 | 동일 | 설정 일치 확인 |
| Listener | 지속 실행 | protocol별 `-1` one-off | 실행 환경 차이 |
| 준비/종료 | 기존 방식 | LISTEN 조회·정상 종료 wait | 실행 환경 차이 |
| Listener 보호 옵션 | 기존 Lab 실행기 | `--server-bitrate-limit 10M`, `--server-max-duration 10` 명시 | 도구/설정 차이 |
| Listener 로그 | DEVNULL | stdout/stderr/명령/시각/exit 보존 | 관측 가능성 차이 |
| JITTER_HIGH | 없음 | 사전 고정 delay100ms jitter50ms | 기존 JITTER와 별도 조건 |

**판단:** 네트워크 자극과 Client 조건은 같지만 실행기 수명 관리·서버 옵션까지 동일하지 않다. 따라서 동일 환경에서의 반복 측정으로 단일 평균을 합산하지 않는다. 조건별 전체 성공 수와 Rule 수는 집계하되 성능 평균/SD/n은 `original_persistent`와 `supplement_oneoff`로 구분한다. 새 세션 내부의 같은 조건만 묶었다. 물리 기준선ID46~50은 별도로 유지한다.

Agent `campaign_statistics.json`의 합산 참고값은 산술적으로 재계산하여 일치 여부만 검증했다. 이 합산값을 환경이 동일한 pooled 결과로 채택하지 않았다. 검증 결과는 `tcp_udp_supplement_evidence.json`에 명시했다.

실행된 Agent 코드 snapshot은 manifest로 보존됐다. `network_lab.executed.py` SHA-256은 `959f005a69b4bf0d9fb97b62311cbda1caf03abf59b7eae07488ad00f29c46e2`, `throughput.executed.py`는 `437217261ff33134d720f85f4178d4c067c232f847befc13b62a3581f2b26c7e`다. Agent 보고서상 HEAD는 기존 bff0ab6이며 개선 코드는 미커밋 상태다. HEAD만으로 실행기 변경을 재현할 수 있다고 주장하지 않는다.

## 5. 전체 표본과 실제 Rule 결과

| 조건 | TCP/UDP 유효 n | 완전/부분 성공 | 경고 관측 세트 | 실제 발동 |
|---|---|---|---:|---|
|NORMAL|5/5|5/0|0|없음|
|DELAY100ms|5/5|5/0|0|없음: 직접 고정 지연 Rule 없음|
|JITTER50±20ms|5/4|4/1|5|TCP 목표 미달5건|
|LOSS5%|5/5|5/0|5|UDP 손실5건|
|BANDWIDTH3Mbps|5/5|5/0|5|TCP 목표 미달5건|
|JITTER_HIGH100±50ms|3/3|3/0|3|TCP 목표 미달3건 + UDP jitter3건|

전체28세트에5개 Rule을 실행한140행의 상태는 DEGRADED21 / NO_VIOLATION88 / POLICY_DISABLED28 / TEST_ERROR3이다. TEST_ERROR3은 과거 UDP 실패1건의 Rule3개이며 신규 실패가 아니다. 신규15세트에는75개 Rule 중 DEGRADED14 / NO_VIOLATION46 / POLICY_DISABLED15가 있다. 평가 조건 미달/신규 오류는 없다.

최종 분석에서 미실행은0세트지만, 과거 보고서와 입력의 ‘당시12세트 미실행’ 기록을 수정하지 않았다. 원래25세트는 완전 성공24·부분 성공1이며 여기에 JITTER_HIGH3세트가 추가된 것이다. 물리 유선5건은28세트에 섞지 않았다.

LOSS의 UDP 목표 대비 수신은0.90 이상이므로 UDP throughput 미달과 손실 경고의 중복 억제 양성 조합은 여전히 없다. JITTER_HIGH의 두 경고는 TCP 수신비율과 UDP 지터라는 별도 관측이다. 새로운 Score 감점으로 처리하지 않는다.

## 6. 세션별 조건 통계

평균±표본SD(n−1), 유효 n을 사용했다. null/실패는0으로 바꾸지 않는다. 전체 min/max/누락 수는 CSV에 보존했다.

### 보완 세션의 실제 평균±SD

| 조건 | TCP Receiver Mbps | UDP Receiver Mbps | UDP jitter ms | UDP loss % | TCP/UDP n |
|---|---:|---:|---:|---:|---|
|NORMAL|5.066096±0.000224|2.001498±0.000174|0.011061±0.001695|0±0|2/2|
|DELAY|4.982940±0.000067|1.968523±0.000023|0.062111±0.003975|0±0|2/2|
|JITTER|0.865252±0.242260|1.984061±0.002927|13.739279±0.572747|0.096432±0|2/2|
|LOSS|5.066041±0.000086|1.899748±0.007361|0.011557±0.001491|5.078753±0.365086|3/3|
|BANDWIDTH|2.727408±0.146727|2.000865±0.000907|0.013442±0.003919|0±0|3/3|
|JITTER_HIGH|0.344491±0.001655|1.967092±0.003093|31.636503±3.560690|0.321440±0.111350|3/3|

### 도구 변경 전후 평균 비교(합산하지 않음)

| 조건 | 기존 TCP / UDP Mbps | 보완 TCP / UDP Mbps | 해석 |
|---|---|---|---|
|NORMAL|5.066102 / 2.001390|5.066096 / 2.001498|목표 근처 결과 유지|
|DELAY|4.982872 / 1.968536|4.982940 / 1.968523|현재 Rule 기준 내; 지연 부재의 증거 아님|
|JITTER|0.807224 / 1.981914|0.865252 / 1.984061|낮은 TCP 처리량 지속; n/변동 차이 있음|
|LOSS|5.066062 / 1.882670|5.066041 / 1.899748|TCP 목표 근처, UDP 손실 관측 유지|
|BANDWIDTH|2.812654 / 2.001347|2.727408 / 2.000865|TCP 목표 미달 지속|

LOSS의 TCP retransmits 평균은176.5(n2)→97.333333(n3), BANDWIDTH TCP 평균은2.812654→2.727408Mbps로 달랐다. 이를 실행기 개선의 성능 향상/저하 효과로 단정하지 않는다. 표본 수·무작위 손실·시간·Listener 조건이 같지 않고 대조 실험이 아니기 때문이다. 이번에는 유의성이나 개선율을 산출하지 않았다.

`tcp_udp_full_campaign_statistics.csv`에는11개 condition/session 집단×12지표=132행이 있다. 같은 세션의 실제 동일 조건에서만 평균·SD를 계산했다. 전체 표본 수는 별도 `tcp_udp_full_campaign_counts.csv`의6행에 기록했다.

## 7. JITTER_HIGH 양성 검증

JITTER_HIGH는 실행 전에 delay100ms/jitter50ms로 정한 별도 조건이다. iperf-lab-v1의20ms 기준은 변경하지 않았다.

| 사례 | UDP jitter ms | UDP total | Rule | TCP Receiver Mbps |
|---|---:|---:|---|---:|
|JITTER_HIGH-01|28.804832738516748|1037|IPERF_UDP_JITTER_HIGH = DEGRADED|0.346396965|
|JITTER_HIGH-02|35.633955695726875|1037|IPERF_UDP_JITTER_HIGH = DEGRADED|0.343412758|
|JITTER_HIGH-03|30.470721024818136|1037|IPERF_UDP_JITTER_HIGH = DEGRADED|0.343662959|

평균31.636503ms, 표본SD3.560690ms(n3)다. 세 시험의 실제시간≥5초와 표본≥500을 확인했다. 신호가 기준을 초과한3건에서 모두 양성이지만, 이는 제한된 실험의 관측 일치이며 범용 감도/정확도100%가 아니다. 기존 JITTER의20ms 이하 표본과 혼합하지 않았다. 최대 링크 용량이나 특정 장비 장애도 추정하지 않았다.

## 8. 신규 로그와 과거 오류

신규15세트의 TCP/UDP Listener/Client30쌍을 확인했다.

- LISTEN 준비 이벤트가 Client 시작보다 앞선다.
- 각 Client 및 Listener exit code0, JSON error 없음, aborted=false다.
- TCP Listener 종료를 확인한 뒤 UDP Listener가 시작된다. 두 protocol 사이에 새 고정 sleep을 넣은 것으로 해석하지 않는다.
- Listener 보호 옵션10M/10초가 실제 명령에 있다. 이것은 격리 Listener 옵션이며 SERVER-B Host 서비스를 바꾼 것이 아니다.
- Listener 및 Client stderr는30쌍 모두 빈 문자열이다.
- qdisc before/applied/after-tcp/after-udp/restored 파일과 cleanup 오류 없음이 확인된다.
- 고의 Client 오류 등 precheck는 실제15세트의 실패 표본으로 포함하지 않았다.

새 기록은 이번 시험의 정상 수명 관리와 복구를 확인하는 근거다. 과거 JITTER-03의 Listener 출력은 없고, #43은 다른 시점/대상의 실패이므로 근본 원인은 계속 **미확정**이다. 새 방식이 성공했다는 사실만으로 과거 실패가 세션 정리 지연 때문이었다고 확정하지 않는다.

## 9. 비저장 AI 검증

JITTER_HIGH-01을 사전에 정한 첫 대표 사례로1회 호출했다. 모델은기존 `qwen3.5:4b-q4_K_M`이며 Prompt/Schema/필터를 변경하지 않았다. 호출26.490초, available=true, stored=false다. 더 좋은 결과를 얻기 위한 재시도나 기존 AI 재작성은 하지 않았다.

| 평가 항목 | 실제 판정 |
|---|---|
| 실측 사실 | Server가 구성한12개 facts 모두 실제 원문과 일치 |
| Rule/primary cause | TCP 목표 미달 + UDP jitter 높음의두 코드를 근거로 구성, 일치 |
| 수치/단위 혼동 | Target을Receiver로, count를%로 바꾸거나없는손실을 생성한 항목 없음 |
| 독립 원인 설명 | PARTIAL: 모델의 대역폭 관련 가설이 미완성이라 기존 필터에서 제거됨 |
| 권고 적합성 | PARTIAL: 재측정/장비 확인이라는 일반 Server fallback이며 jitter 특화 안내 아님 |
| 문장 완결성 | 최종 표시 문장은완결됨. 모델 원문의32자 미완성 가설은제거됨 |

모델 원문은 severity/confidence/미완성 가설만 반환했다. impact/recommendation은 모델 설명이 아닌 Server 기본값이다. 따라서 ‘LLM이 원인을 상세히 설명했다’고 보고하지 않는다. 사실12개 일치는 grounding 검증이며 LLM 자체 정확도100%도 아니다. 최종 출력은 신중하지만 설명 유용성에는 여전히 한계가 있다. raw와 최종 출력은 `tcp_udp_supplement_ai_validation.json`, 수동 평가는 `tcp_udp_supplement_ai_review.json`에 분리했다.

## 10. 데이터·기능·테스트 보존

운영 DB는 읽기 전용 snapshot으로 전후 비교했다. 검증 전후 Agent3/Measurement49(최신50)/Rule49/AI49/Score50(v1 20,v1.1 30)이 같다. 전체 canonical JSON의 SHA-256은 `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb`로 유지된다.

기존 raw254항목, 이전 CSV/JSON/PNG/보고서 원본, #43/#45, ID46~50의 물리 기준선을 보존했다. `REPORT_SERVER.md`에는 새 절만 추가한다. 과거 누적 보고서 hash가 append로 바뀌는 것과 원본 실험값 변경을 혼동하지 않는다. 기존 Compose 미커밋 변경과 논문 자료는 그대로다.

운영 Backend/Frontend/정책/테스트는 commit2529591 대비 변경없다. 격리 SQLite에서 Backend174 PASS, Frontend7 PASS를 다시 확인했다. Agent109/109 PASS는 전달된 tests.json의 값을 검증한 것이며 SERVER-C에서 다시 실행한 것은 아니다. 운영 DB를 테스트 DB로 사용하지 않았다. 서비스·SSH·방화벽·모델·Health Score 정책을 바꾸지 않았다.

## 11. 산출물

- `reports/tcp_udp_full_campaign_counts.csv`: 전체28세트의 조건별 protocol 성공/완전·부분/Rule 집계.
- `reports/tcp_udp_full_campaign_statistics.csv`: 세션을 분리한 평균·표본SD·min/max·유효n/누락n,132행.
- `reports/tcp_udp_full_campaign_rule_evaluation.csv`: 전체140Rule 평가, 실제값/경계/상태/설명 그룹.
- `reports/tcp_udp_supplement_listener_checks.csv`: 신규30개 protocol의 준비·종료·stderr·품질 검증.
- `reports/tcp_udp_supplement_evidence.json`: checksum/원본 수치/통계144행/정책/비교 가능성/실제 평가.
- `reports/tcp_udp_supplement_ai_validation.json`, `tcp_udp_supplement_ai_review.json`: 실제 비저장 AI와 검토.
- `reports/tcp_udp_jitter_high_positive.svg`, `tcp_udp_supplement_presentation.html`: 양성3건과 세션별 결과 발표 자료.
- `reports/screenshots/tcp-udp-supplement/`: 발표 HTML 및 양성 차트 PNG.

재현(운영 DB 쓰기/부하 시험 없음):

```bash
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 .venv/bin/python reports/validate_tcp_udp_supplement.py
node reports/render_tcp_udp_supplement.mjs
```

`--ai`는 실제 비저장 Ollama1회를 추가 호출하므로 통계 재현에는 필요하지 않다. 코드/정책은 변경하지 않고 자료를 읽어 평가하는 분석용 스크립트다.

## 12. 남은 기술적 한계

1. LAB 후보 기준은 소수 표본의 조건부 검증이며 다른 경로·목표 전송률·장비로 일반화하지 않는다.
2. Listener 수명 관리 변경과 함께 로그/보호 옵션도 바뀌어 원인 변수를 분리한 성능 비교가 아니다.
3. 고정 DELAY는 직접 탐지 대상이 아니며 TCP retransmits 경고는 비활성이다.
4. 기존 #43/JITTER-03 원인은 미확정이다. 새 성공은 과거 원인 증명이 아니다.
5. 동일 UDP에서 loss+비율 동시 위반의 실측 중복 억제 양성은 여전히 없다.
6. AI는 숫자 grounding과 Rule 설명 연결은 확인됐지만 독립 설명·권고 품질은 추가 검토가 필요하다. 이번 작업에서 수정하지 않았다.
