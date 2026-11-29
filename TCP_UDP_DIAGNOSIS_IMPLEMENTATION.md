# TCP/UDP Performance LAB 진단 및 Dashboard 구현

작성일: 2026-11-29 KST. Branch: `feature/tcp-udp-performance-lab`.

## 1. 목적과 보존

기존 수신 계약 `iperf-summary-v1`을 변경하지 않고 실제 TCP/UDP 실측을 별도 LAB 평가와 UI에 연결한다. 기존 Rule·AI·health-score-v1/v1.1 저장 결과를 수정하거나 다시 생성하지 않는다. 멀티 Agent, Health Score v1.2, 새 부하 시험은 이번 범위에 없다.

복구 지점은 tag `recovery/pre-tcp-udp-performance-20261129T211722`(기준 ca48563), 기존 Backend/Frontend 이미지 태그 `pre-performance-20261129T211722`다. 사용자 미커밋 Compose 변경과 논문 자료는 보존했다. tracked archive·작업 전 diff·ID21~45 행 snapshot은 사용자 전용 경로 `/home/ikeawolf/.local/state/netdoctor/performance-20261129T211722/`에 있다. 비밀정보는 이 문서나 Git에 추가하지 않았다.

## 2. 작업 전 실제 환경 확인

- SERVER-B `192.168.0.3/enp6s0`, SERVER-C `192.168.0.4/enp1s0`.
- PostgreSQL healthy, Backend/Frontend 정상, Ollama `127.0.0.1:11434` 정상. 실제 비저장 AI 호출 성공.
- iperf3 active/running, NRestarts=0, `192.168.0.3:5201`, 기존 합산 `10M/1`, 최대10초 제한 유지.
- Host systemd·UFW·Caddy 설정을 이번 개발에서 수정하지 않았다. Backend와 Frontend 이미지 두 개를 교체하고 Frontend Nginx의 성능 AI 경로 대기 시간만 조정했다.

### Measurement #45 교차 검증

timestamp `2026-11-29T11:39:37.963885Z`. 실제 Agent ID `549dc09b-4438-4e02-ad3b-2e70c4110b95`.

| 값 | PostgreSQL 실측/설정 |
|---|---:|
| TCP target (설정) | 5 Mbps |
| TCP sender | 5.23940103771096 Mbps |
| TCP receiver | 5.2387536084077775 Mbps |
| TCP retransmits | 0 count |
| TCP actual/requested duration | 3.002363 / 3 s |
| UDP target (설정) | 2 Mbps |
| UDP sender | 2.003001122089165 Mbps |
| UDP receiver | 2.0027202182570414 Mbps |
| UDP jitter | 0.021665299997132167 ms |
| UDP loss | 0% |
| UDP lost/total/receiver counter | 0 / 519 / 519 |
| UDP actual/requested duration | 3.001965 / 3 s |
| Datagram | 1448 bytes |
| TCP/UDP status | ok / ok |

API와 DB 비교에서 27필드가 완전히 일치했다. Agent가 제시한 반올림 값과도 절대 오차 1e-6 이내로 일치한다. 위 표는 DB 값이며, 비율은 Server 계산값으로 구분한다.

## 3. 데이터 흐름

```mermaid
flowchart LR
  M[Stored Measurement] --> L[Legacy Rule]
  L --> H[Existing Health Score Guard]
  M --> P[Read-only Performance LAB]
  Y[iperf_rules.yaml] --> P
  P --> API[GET / performance_evaluation]
  API --> UI[Performance UI + grouped History]
  P --> A[Explicit non-storing AI explanation]
```

기존 Rule 목록에 `IPERF_*`를 합치지 않는다. 따라서 신규 성능 상태가 Score Guard에 유입되지 않는다. 측정값은 바뀌지 않으며 표시용 alias fallback도 DB에 쓰지 않는다.

## 4. LAB 정책과 평가 조건

정책 `iperf-lab-v1`, 모드 LAB. `backend/app/iperf_rules.yaml`을 Pydantic으로 검증하고 정규화된 snapshot과 SHA-256을 응답에 포함한다.

| Rule | 후보 기준 | 공통/추가 조건 |
|---|---|---|
| IPERF_TCP_THROUGHPUT_BELOW_TARGET | receiver/target <0.90 | TCP ok, target>0, 실제시간≥5초 |
| IPERF_TCP_RETRANSMITS_ELEVATED | cutoff null, 비활성 | count를 관측값으로 표시; 절대 횟수만으로 장애 판정 안함 |
| IPERF_UDP_PACKET_LOSS_HIGH | receiver loss >3%, lost≥3 | UDP ok, 실제시간≥5초, total≥500 |
| IPERF_UDP_JITTER_HIGH | receiver jitter >20 ms | UDP 표본 gate + datagram 설정 |
| IPERF_UDP_THROUGHPUT_BELOW_TARGET | receiver/target <0.90 | target>0, UDP 표본 gate |

대상/포트/Client version/계약/방향을 확인하고 단일 stream profile만 평가한다. 목표 미상은 Sender 값으로 보충하지 않는다. receiver가 target을 약간 초과해도 자르거나 이상값으로 판정하지 않는다.

5초·500 packets·손실3%·지터20ms·비율0.90은 기존 설계 문서의 후보를 유지했다. 조건당3회·3초 실험 및 #45에 맞춰 값을 사후 조정하지 않았다. **현재 #45는 수집 성공이지만 최소시간 미달로 LOW_SAMPLE/short_test이며 전체 성능 평가 INSUFFICIENT_DATA다.** TCP 수신/목표 비율은 약1.047751, UDP는 약1.001360이다.

### 상태와 중복 경고

- NO_VIOLATION: 자료가 충족된 이번 시험에서 기준 위반 미관측. 일반 정상 성능의 확증이 아니다.
- DEGRADED: 자료가 충족된 LAB 후보 기준의 성능 저하 관측.
- LOW_SAMPLE / INSUFFICIENT_DATA: 시간·packet·실측값 부족. 정상/장애로 강제 분류하지 않는다.
- UNKNOWN_CONFIGURATION: 목표 또는 시험 설정/상태 불명. 해당 Rule만 평가 보류.
- SKIPPED: 미실행, TEST_ERROR: 오류/timeout. 0Mbps 또는 100% 손실로 합성하지 않는다.
- POLICY_DISABLED: TCP 재전송 높음 cutoff 미확정.
- SUPPRESSED_DUPLICATE: 동일 UDP 시험에서 손실+처리량 미달이 동시에 발생하면 손실이 주 경고이고 처리량은 UDP_DELIVERY 그룹의 보조 근거다. 값과 기준을 삭제하지 않는다.

각 Rule 응답은 code/state/value/unit/threshold/evidence/missing_fields/reason/recommendation/cause_group을 포함한다. TCP count와 TShark %는 독립 값이다.

## 5. API 및 저장 정책

기존 인증 `X-NetDoctor-Key`와 Agent POST 계약은 유지한다.

- GET `/api/v1/measurements/{id}/performance`: 현재 LAB 정책에 의한 읽기 전용 평가.
- 기존 Measurement·Diagnosis·History 응답의 `performance_evaluation`: 같은 평가 객체를 추가한다.
- POST `/api/v1/measurements/{id}/performance-analysis`: 저장된 실측값의 명시적 비저장 Ollama 설명. `available`, `stored=false`, `policy_version`, `model`, `analysis`, `error`를 반환한다. 기존 AI 행을 수정하지 않는다.

기존 설계의 nullable DB 평가 열은 이번에 추가하지 않았다. 이번 요청은 기존 진단을 보존하며 읽기 전용 평가를 요구하므로, DDL·backfill 없이 `computed_on_read=true`와 정책 snapshot/hash로 현재 평가임을 명확히 한다. 과거 당시 진단으로 표현하지 않는다. 정책을 향후 변경하면 조회 평가도 달라질 수 있으므로 저장 당시 평가가 필요한 후속 단계에는 별도 immutable 결과 보관이 필요하다.

신규 정상 업로드에서는 기존 AI 단일 호출에 분리된 성능 context가 추가된다. 별도 추가 AI 호출이나 기존 AI 행 재처리는 없다.

## 6. AI 오류 방지

- `configured_parameters`, `observed_metrics`, `derived_values`, `rule_evaluations`를 구분해서 전달한다.
- Target/requested duration/streams/version/datagram/status는 실측 사실 목록에 넣지 않는다. 실제 시간·sender/receiver·count·jitter/loss만 allowlist로 만든다. receiver alias를 중복 표기하지 않는다.
- 모델이 생성한 measured_facts/primary_cause/rule_findings는 신뢰하지 않고 서버의 실측/Rule 결과로 재구성한다.
- 기존 숫자·IP 생성 차단을 유지하고 성능 context에서는 최대 대역폭·장애 위치 단정 문구를 추가로 제한한다. 가설은 불확실성이 표현된 별도 hypotheses에만 둔다.
- 성능 전용 AI의 severity/primary cause는 서버 평가에 연결하고 short/partial 자료는 confidence LOW, 영향 미확정, 반복 측정 권고로 제한한다.
- Ollama 실패 시 available=false이며 LAB 규칙 결과와 실측값은 유지된다. 정규식과 프롬프트만으로 모든 의미적 오류를 완전히 차단한다고 주장하지 않는다.

## 7. Dashboard

기존 Binance 테마·다크/라이트·연결 키·Agent 선택·Refresh·점수 정책·측정 상세·기존 AI 화면을 유지한다.

- Overview: TCP/UDP 상태와 요약 실측 비교.
- 측정 상세 및 새 TCP/UDP 성능 메뉴: Target/Sender/Receiver 비교, count·시간·stream·지터·loss·packet counters, 정책과 부족 항목, LAB Rule 근거.
- 비저장 AI 설명 버튼, loading/error/fallback 상태.
- 이력: 기존 7개 차트 외에 TCP/UDP receiver 처리량·UDP jitter/loss 4개 차트.
- 이력은 대상/포트/목표/방향/인터페이스/IP/요청시간/stream/datagram/Client version이 같은 묶음을 선택해 표시한다. 같아도 시간에 따른 환경 변화까지 동일함을 보장하지 않는다고 안내한다.
- 오류·skipped·null은 미측정, 실측 0만 숫자0으로 표시한다. 결측은 차트에서 제외하고 연결선/결측 설명을 제공한다.
- #43 TCP성공/UDP실패와 #45 양쪽성공/짧은시험을 별개 상태로 표시한다.

## 8. 변경 파일

| 파일 | 역할 |
|---|---|
| backend/app/performance.py | LAB 정책 검증·독립 평가·구조화 응답 |
| backend/app/iperf_rules.yaml | 버전·평가 gate·후보 기준 |
| backend/app/main.py, schemas.py | 읽기 전용 API와 additive 응답, 기존 POST AI context |
| backend/app/ai.py | 분리된 성능 입력·관측 allowlist·비저장 설명 |
| backend/tests/test_performance.py | 독립 평가·경계·품질·AI·읽기 전용 회귀 |
| backend/tests/test_throughput_schema.py | Stage1 제한 대신 실제관측 확장/설정제외 검증 |
| frontend/src/components/dashboard/PerformancePanel.jsx | 요약·상세·LAB 근거·AI 상태 |
| frontend/src/components/dashboard/PerformanceHistory.jsx | 조건별4개 차트 |
| frontend/src/lib/performance.js, performance.test.js | 미측정/실패 변환·조건 그룹·검증 |
| frontend/src/lib/api.js, main.jsx, styles.css | API 버튼·메뉴·기존 화면 연결·반응형 |
| frontend/nginx.conf | 성능 AI 경로에만 proxy_read_timeout150초 적용 |
| frontend/tests/browser_smoke.py | 실제 #43/#45·AI·기존 화면 회귀 |
| reports/performance_45_evaluation.json | 실제 #45 읽기 전용 평가 artifact |

## 9. 검증

- Host 격리 SQLite Backend: 174 passed (기존147 + 신규27).
- 새 Backend 이미지에서 network none/격리 SQLite: 174 passed.
- Frontend: 7 passed (기존4 + 신규3). Production build 성공.
- 기존3개 deprecation 경고와 약570kB JS chunk 경고는 남는다. 의존성을 추가하거나 기존 정책을 변경하지 않았다.
- 실제 인증 GET으로 #45의 27필드가 DB와 정확히 일치하며 #43 PARTIAL, #44 SKIPPED, #45 INSUFFICIENT_DATA임을 확인했다.
- ID21~45의 Measurement25행·Rule25행·AI25행·Score45행을 작업 전후 canonical JSON으로 비교하여 **완전 동일**함을 확인했다. SHA-256 `8329e81dfb181a317f45bdb8e457587f4d11564759e9605c17bc52b084ca2f1e`.
- 실제 Firefox: #43/#45, 기존점수정책·4개사실/추론영역·이력11개차트·Refresh·Loading/Error/Empty·밝은테마·390/1024/1600px에서 문서 가로넘침 없음, 수집된 JavaScript 오류 없음.
- 수정 후 실제 비저장 AI는 31.4초에 성공했고 LOW 신뢰도로 짧은 시험의 한계를 설명했다. 최종 재검증도 성공했으며 실제 응답의 실측 facts12개를 #45 원본과 전수 대조하여 전부 일치했다. Target/Sender/Receiver/계산값을 혼동하거나 null을 손실값으로 만든 항목은 없다.
- 최종 상태: Backend/Frontend HTTP200, PostgreSQL healthy, Measurement전체44건·최신45, iperf3 active/running·NRestarts0. 신규 AI endpoint 미인증 요청401. 실제 배포 Backend5개 변경 소스는 로컬 파일과 byte단위로 일치한다.

### 실제 발생 문제와 해결

초기 React text-node 분리 때문에 XPath `text()`가 측정 ID를 찾지 못해 `normalize-space(.)`로 수정했다. 첫 비저장 AI는 Ollama가79초 뒤 응답했지만 Nginx의60초 대기를 초과했다. 성능 AI endpoint에만150초 timeout을 적용하고, 중복 context를 제거하고, 성능 전용 입력과 Pydantic narrative Schema(각문장32자·배열1개)를 사용했다. Backend의 기존120초 Ollama timeout/fallback은 유지한다. 최종 #45 AI primary는 수집 성공과 평가 자료 부족을 명시적으로 구분하며 실패로 오해할 표현을 피한다.

## 10. 화면 캡처와 한계

캡처 경로 `reports/screenshots/tcp-udp-performance/`:

- `dashboard-binance-overview.png`: 기존 관제 + 성능 요약.
- `dashboard-binance-diagnosis.png`: 기존 사실/규칙/가설/권고.
- `performance-43-partial.png`: TCP 성공/UDP 실패·미측정.
- `performance-45-success.png`: 실제 상세 실측·LAB 평가 보류.
- `performance-45-ai.png`: 비저장 Local LLM 설명.
- `performance-45-ai-response.json`: 실제 비저장 AI 결과와 서버가 구성한 사실 목록(인증정보 없음).
- `performance-history.png`: 같은 시험 조건의4개 성능 차트.
- `dashboard-binance-mobile.png`: 390px 성능 화면.

새 유선 환경의 5~10초 반복/정상 baseline/hold-out 검증이 남는다. 짧은 성공 실측은 연동 성공의 근거이고, 일반 장애 탐지 성능을 확정한 결과가 아니다. TCP 재전송 cutoff, 운영 경보 적용, 새 Score 정책은 후속 작업이다. 이번에는 신규 실측·장애주입·가짜 운영 Measurement 업로드를 하지 않았다.

완료 판정: **PASS — LAB/Preview 구현·배포 기준**. 실제 3초 자료만으로 운영 성능 정상/장애 기준을 확정하지 않는다. 외부 Caddy 인증 후 브라우저 검증은 이번 단계에서 하지 않았으며 LAN의 실제 Firefox에서 검증했다.

## 11. 운영 및 복구

실행한 핵심 명령: 격리 pytest, npm test/build, `docker compose build backend frontend`, `docker compose up -d --no-deps backend frontend`, 실제 GET/Firefox 검증. PostgreSQL·Ollama·iperf3·Caddy·UFW 설정은 변경하지 않았다.

문제 시 보존 이미지 `netdoctor-server-backend:pre-performance-20261129T211722` 및 Frontend 동일 태그를 각각 현재 서비스 이미지 이름으로 재태그하고 `docker compose up -d --no-deps backend frontend`로 되돌릴 수 있다. DB restore/삭제는 필요하지 않다. 소스 변경은 이번 feature commit으로 추적하고 사용자 미커밋 Compose/논문 자료는 따로 보존한다.

## 12. 근거 자료

로컬 계약: `TCP_UDP_API_CONTRACT.md`(27필드/UDP 분모 정정), `TCP_UDP_DIAGNOSIS_DESIGN.md`(후보 gate/Rule/중복/AI 구분), `SERVER_RELOCATION_RECOVERY.md`.

공식 문서: [ESnet iperf3 invocation](https://software.es.net/iperf/invoking.html), [ESnet FAQ](https://software.es.net/iperf/faq.html). 현재 웹 문서 버전은3.22.1이고 운영 바이너리는3.20이다. 실제 Server 옵션은 설치된3.20과 unit을 기준으로 확인했다. 제한 송신률과 sender/receiver 역할 구분에 참고했으며, 이 문서가 NetDoctor 후보 Threshold의 공인 근거인 것은 아니다.
