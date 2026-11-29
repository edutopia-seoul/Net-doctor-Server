# NetDoctor OSI/TCP-IP 계층별 관측 분석

작성일: 2026-11-30 KST. Branch: `feature/network-layer-diagnosis`.
정책 버전: **network-layer-v1**. 기존 API/Rule/AI/Health Score 및 iperf-lab-v1을 보존한 읽기 전용 기능이다.

## 1. 조사·보존 및 변경 범위

소스 `schemas.py`, `models.py`, `main.py`, `rule_engine.py`, `performance.py`, 기존 Score YAML과 실제 PostgreSQL snapshot을 조사했다. 시작 시 최신 실제 Measurement는 #51이며 전체 Measurement50/Rule50/AI50/Score51/Agent3이었다.

사전 Git diff/status, 기존 Report/측정 품질 보고서/Compose 사본, 기존 미추적 파일 hash, 전체 DB 및 정책 hash는 `~/.local/state/netdoctor/network-layers-20261130-014242/`에 보존했다. DB snapshot SHA-256은 `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403`이다. 이전 Compose·논문·실험·#51 검증의 미커밋 변경은 이번 구현과 분리한다.

변경은 새 계층 엔진, 인증된 GET API, Dashboard 메뉴와 테스트·문서에 한정한다. Measurement 수신 Schema/저장 파이프라인, Rule/Score/Guard/AI Prompt 및 iperf-lab-v1 YAML은 수정하지 않는다. 새 점수·계층별 AI·부하 시험을 구현하지 않는다.

## 2. 실제 저장 지표 조사

| 지표 | 실제 경로/상태 | 활용 및 한계 |
|---|---|---|
| Interface 이름 | `measurements.network.default_interface` | 참고 정보이며 UP/Carrier 근거가 아님 |
| Interface 상태/Carrier/Duplex | Measurement Schema 및 실제 행에 없음 | L1 평가 불가 |
| Link Speed | Agent `metadata.interfaces[].link_speed_mbps`에 등록 시점 100Mbps | 현재/과거 Measurement에 대입하지 않음 |
| errors/drops | Measurement에 없음 | L2 평가 불가; 이름/100Mbps로 정상 판정하지 않음 |
| IP/Gateway/DNS 주소 | `network.local_ip/gateway/dns_servers` | L3 문맥, 실제 Ping 평가를 대신하지 않음 |
| RTT/ICMP Loss | `metrics.gateway_ping`, `metrics.internet_ping` | L3 관련 실측과 저장 Rule 매핑 |
| Traceroute | `metrics.traceroute.{hops,hop_count,latency_jump_hop,latency_jump_ms}` | 경로 Probe 결과; timeout을 장애/실제 장비 수로 해석하지 않음 |
| 기존 TCP | `metrics.tcp`의 캡처/재전송/ACK/RST/Zero Window | L4 기존 TShark 관측. iperf3와 다른 분모/표본 |
| 통제 TCP Probe | `metrics.tcp.controlled_probe` | 대상·시간·연결·TCP 통계를 별도 scope로 표시 |
| iperf3 TCP/UDP | `metrics.throughput` 및 기존 LAB 평가 | Sender/Receiver/Target/재전송/UDP 손실·지터를 구분; 실패값 마스킹 재사용 |
| DNS | `metrics.dns`의 시간, `query_success`, `resolver_results` | Resolver별 L7 관측. 과거 필드 부재와 실제 질의 실패 구분 |
| HTTP/TLS/TTFB | `metrics.http` | L7 요청 영향 및 시간 구성; 전체 L6 정상의 증거가 아님 |
| 전체 Routing Table | 없음 | Gateway/Traceroute만으로 경로 설정 전체를 복원하지 않음 |

현재 #51의 12개 Traceroute 항목 중 다수가 timeout이다. `hop_count=12`를 12대 라우터 도달이나 L3 장애로 해석하지 않는다.

## 3. 계층 엔진 및 상태

`backend/app/network_layers.py`의 `analyze_network_layers()`가 DB의 Measurement와 **저장된 Rule 결과**를 입력받는다. 저장 Rule이 없을 때 과거 결과를 현재 Threshold로 재생성하지 않고 `rule_source=unavailable`로 알린다. 기존 `evaluate_performance()`를 그대로 호출해 현재 LAB 결과를 별도로 제공한다.

각 계층 출력: layer_number/name, tcp_ip_layer, assessment_status, data_quality, assessment_basis, observed_evidence(path/value/unit/scope), related_rule_codes, limitations, recommended_checks.

| 계층 | TCP/IP | 평가 방침 |
|---|---|---|
| L1 Physical | Network Access | 측정 시점 링크 지표 없음 → INSUFFICIENT_DATA |
| L2 Data Link | Network Access | 오류/drop 지표 없음 → INSUFFICIENT_DATA |
| L3 Network | Internet | IP/Gateway 문맥 + ICMP/경로 지표 + 기존 L3 Rule |
| L4 Transport | Transport | 기존 TCP Rule 범위의 상태; Probe/iperf는 독립 근거와 LAB 평가로 표시 |
| L5 Session | Application | 독립 측정/정책 없음 → NOT_ASSESSED |
| L6 Presentation | Application | 독립 측정/정책 없음 → NOT_ASSESSED |
| L7 Application | Application | DNS Resolver 결과·HTTP 응답·저장 DNS/TTFB Rule |

상태 의미:

- `NO_VIOLATION`: **평가된 범위**에서 위반 미관측. 해당 계층 전체 정상이나 장애 부재가 아님.
- `WARNING`: 해당 계층에 관련된 기존 Rule 또는 실제 DNS 질의 실패/기존 HTTP 오류 기준 관측.
- `CRITICAL`: 저장된 `GATEWAY_UNREACHABLE`/`INTERNET_UNREACHABLE`의 기존 심각 경보를 L3에 연결. ICMP 차단 가능성은 남으며 실제 장비 장애 위치는 미확정.
- `INSUFFICIENT_DATA`: 지표/저장 Rule/유효한 수집 결과 부족.
- `NOT_ASSESSED`: 독립적인 측정·판정 정책이 없어 미평가.

data_quality는 complete/partial/low_sample/unavailable/not_assessed이다. Traceroute timeout·DNS 일부 결측·Collector partial은 품질 제한으로 기록한다. Collector error/timeout/skipped는 가짜 0%/0Mbps 또는 정상 결과로 바꾸지 않는다. 기존 수집값이 남아 있어도 실패 Collector를 근거로 정상 판정을 만들지 않는다.

## 4. 기존 기준 재사용 및 운영/LAB 분리

- L3: LOCAL/EXTERNAL_HIGH_LATENCY, LOCAL/EXTERNAL_PACKET_LOSS, GATEWAY/INTERNET_UNREACHABLE을 저장 결과 그대로 연결한다.
- L4: 기존 `TCP_RETRANSMISSION_HIGH`만 운영 Rule에 연결한다. 기존 TShark 표본 기준은 현재 `health-score-v1.1.tcp_min_packets=50`을 **읽기만** 한다. 통제 Probe 236개를 기존 30개에 더하거나 기존 low_sample을 해제하지 않는다.
- Probe에는 별도 재전송 높음 Threshold를 추가하지 않았다. 20/20 연결 성공과 0% 재전송은 시험 범위의 실측으로 표시하며 계층 전체 정상의 증거로 확대하지 않는다.
- L7: 저장 `DNS_DELAY`/`HTTP_SERVER_RESPONSE_DELAY`를 연결한다. DNS timeout/connection_refused/dns_error/no_answer는 실제 질의 실패로 표시하되 generic error/skipped는 수집 실패/미실행으로 구분한다. Cloudflare 단독 실패로 전체 DNS 장애를 판정하지 않는다.
- HTTP 오류 응답 경계는 기존 Score YAML의 `http.status_code` 첫 band **400**을 읽어 재사용한다. 새 수치 기준·점수 감점·Guard 입력을 만들지 않는다. Server 응답 오류는 실제 장애 위치 확정이 아니다.
- L4 운영 상태와 `lab_evaluation`은 **별도**다. LAB의 DEGRADED/LOW_SAMPLE/TEST_ERROR/SKIPPED/UNKNOWN_CONFIGURATION/POLICY_DISABLED를 기존 엔진 그대로 유지한다. LAB 경고로 운영 계층 상태나 Health Score를 강제 변경하지 않는다.
- 기존 LAB 정책: Receiver/Target<0.90, UDP loss>3% 및 lost≥3, jitter>20ms, 실제 시간≥5초, UDP≥500 packets, 단일 stream, TCP 재전송 경보 비활성. 변경 없음.

## 5. 관련성 분석과 설명 중복 방지

관련성 출력은 확정 원인이 아니며 `fault_location=UNDETERMINED`이다.

| 설명 그룹 | 기존 관측 조건 | 해석 범위 |
|---|---|---|
| SHARED_LATENCY | Gateway/Internet 지연 Rule 동시 발생 | 공통 Interface/netem/경로 영향 가능성; ISP 확정 금지. HTTP/DNS 지연 동반 시 같은 그룹에 포함 |
| LOSS_TRANSPORT_ASSOCIATION | Internet loss + 기존 TCP 재전송 Rule | 대상/표본이 달라 동일 원인의 인과관계는 미입증; Gateway 손실도 있으면 함께 묶음 |
| SHARED_PACKET_LOSS | Gateway/Internet loss 동시, 위 TCP 결합 없음 | 공통 구간 영향 가능성만 설명 |
| RESOLVER_ACCESS | Resolver별 실제 질의 실패 | Gateway 기존 경보 부재 여부와 성공 Resolver를 함께 기술; DNS 전체 장애/특정 장비 단정 금지 |
| APPLICATION_IMPACT | DNS/HTTP 지연 동시, SHARED_LATENCY에 이미 묶이지 않음 | 응용 영향이며 하위 경로/서버 영향 배제 금지 |
| LAB_PERFORMANCE | 기존 LAB DEGRADED Rule | 별도 LAB scope; UDP 수신률/손실의 기존 중복 억제 결과 재사용 |

관련성은 새로운 감점이나 독립 장애 개수를 만들지 않는다. 과거 #36의 Internet RTT 약104ms는 저장된 150ms 기준 지연 Rule을 넘지 않았으므로 #26과 같은 동시 지연 그룹을 강제로 부여하지 않는다.

## 6. API 및 저장 정책

`GET /api/v1/measurements/{measurement_id}/network-layers`

- 기존 `X-NetDoctor-Key` 인증 유지. 미인증401/없는 ID404.
- 응답: measurement_id, policy_version, computed_on_read, rule_source, quality_policy, layers[7], correlations, lab_evaluation, limitations.
- quality_policy는 재사용한 표본/HTTP 오류 경계와 출처를 표시한다. LAB의 snapshot/hash/version도 기존 PerformanceOut에 포함된다.
- **SELECT 기반 읽기 전용**. DB migration/신규 테이블/Backfill/저장 분석 행이 없다. 기존 Measurement GET/POST/History/Diagnosis 응답 계약을 바꾸지 않는다.
- 반복 GET은 같은 입력/정책에서 동일 출력이다. 측정 시점 Rule은 저장 결과, LAB는 현재 정책 계산임을 구분한다.

## 7. Dashboard 및 변경 파일

기존 Binance 스타일에 `OSI 계층 분석` 메뉴를 추가한다. Agent의 로드된 실제 History 전체에서 Measurement를 선택하며 기존 표시 범위 20건 밖의 #22 등도 고를 수 있다. 7계층 선택 카드에 숫자/텍스트/색상을 함께 표시한다. L5/L6는 미평가, L1/L2는 데이터 부족이다.

선택 계층의 근거를 path·실제 값·단위·scope별로 표시한다. 기존 TShark/통제 Probe/iperf3 실측/시험 설정/수집 상태를 분리하고 DNS 중첩 원문도 펼칠 수 있다. 관련 관측 그룹과 추가 점검을 표시하며 LAB는 별도 패널에서 기준·상태·품질을 제공한다. AI 분석 메뉴와 구분하고 새 LLM 호출은 하지 않는다.

Loading/Error/재시도/측정 없음 상태를 제공한다. 새 조회 메뉴 외 기존 개요·상세·AI·Score 버전·History·Performance와 인증을 유지한다.

주요 파일:

- `backend/app/network_layers.py`: 모델/결정론적 계층·관련성 엔진.
- `backend/app/main.py`: 인증된 읽기 전용 GET route 추가.
- `backend/tests/test_network_layers.py`: 매핑/상태/품질/LAB 분리/비변경/API 검증.
- `frontend/src/components/dashboard/NetworkLayerPanel.jsx`: 선택·근거·관련성·LAB·오류 상태 화면.
- `frontend/src/lib/network-layers.js`, 대응 Node 테스트, `api.js`: 표시 helper/API 호출.
- `frontend/src/main.jsx`, `styles.css`: 메뉴/실제 측정 선택/기존 스타일 반응형 배치.

## 8. 대표 실제 Measurement 사전 읽기 전용 평가

공통: L1/L2 INSUFFICIENT_DATA, L5/L6 NOT_ASSESSED. 아래는 실제 DB의 저장 Rule/metrics를 입력한 결과이며 예상값에 맞춘 Threshold 변경은 없다.

| ID | L3 | L4 운영 | L7 | LAB | 관련 관측 |
|---|---|---|---|---|---|
| 22 | NO_VIOLATION | NO_VIOLATION/low_sample | NO_VIOLATION/partial | INSUFFICIENT_DATA | 해당 없음 |
| 26 | WARNING | NO_VIOLATION/low_sample | WARNING | INSUFFICIENT_DATA | SHARED_LATENCY |
| 31 | WARNING | WARNING/low_sample | NO_VIOLATION/partial | INSUFFICIENT_DATA | LOSS_TRANSPORT_ASSOCIATION |
| 36 | WARNING | NO_VIOLATION/low_sample | NO_VIOLATION/partial | INSUFFICIENT_DATA | SHARED_PACKET_LOSS |
| 43 | NO_VIOLATION | NO_VIOLATION/low_sample | NO_VIOLATION/partial | PARTIAL | UDP 시험 실패는 운영 손실 경보가 아님 |
| 45 | NO_VIOLATION | NO_VIOLATION/low_sample | NO_VIOLATION/partial | INSUFFICIENT_DATA | 시험 시간/표본 부족 |
| 46~50 | NO_VIOLATION | NO_VIOLATION/low_sample | NO_VIOLATION/partial | NO_VIOLATION | 유선 기준선; 전체 계층 정상 확증은 아님 |
| 51 | NO_VIOLATION | NO_VIOLATION/low_sample | WARNING/partial | SKIPPED | RESOLVER_ACCESS |

#51: 기존 TShark30과 Probe236/연결20/20/재전송0%는 독립이다. DNS62/63ms 성공과 Cloudflare connection_refused/null time/null RCODE는 별개다. 계층 L7 WARNING은 Health Score100/LOW_CONFIDENCE와 모순이 아니라 평가 범위가 다른 결과다. 기존 저장 Rule normal과 AI 결과도 바꾸지 않는다.

원문 분석 결과는 `reports/network_layer_representatives.json`에 저장했다. 배포 API 및 실제 브라우저 최종 대조 결과는 12절에 기록했다.

## 9. 테스트 및 현재 확인 상태

- Backend 기존231 + 신규39 = **270 PASS**, 격리 SQLite 및 실제 배포 Python3.12 이미지에서 모두 통과. 새 API SQL 추적은 SELECT와 테스트 fixture의 savepoint/rollback만 허용하며 DML/DDL 없음 및 기존 Measurement/Rule/AI/Score 동일성을 검증했다.
- Frontend 기존10 + 신규3 = **13 PASS**, Vite production build 성공.
- 새 상태 매핑, null/0/false, 부분/실패 Collector, 실제 질의 실패와 수집 오류, TCP 표본 분리, LAB 위반/보류/실패/미실행, 관련성 그룹화, Score v1/v1.1 불변, 인증/404/기존 API 호환을 검증했다.
- 초기 API 테스트가 fixture의 SAVEPOINT까지 쓰기로 오인했다. 테스트에서 SELECT 및 트랜잭션 제어만 허용하도록 바로잡았고 원본 비교도 유지했다. 기존 deprecation/500kB 초과 bundle 경고는 범위 밖으로 남긴다.
- 실제 배포 API와 canonical DB snapshot의 수치/상태는 일치했으나 JSONB key 순서 때문에 evidence 배열 순서가 달랐다. 경로순으로 정렬하고 key 순서 독립성 테스트를 추가했다. 수정한 Backend 이미지를 재검증·재배포했으며 Threshold/관측값/상태 기준은 변경하지 않았다.

## 10. SERVER-C 추가 수집 제안 — 아직 계약 미구현

아래는 L1/L2 평가를 위해 필요한 **향후 Optional 계약 초안**이다. 이번 API Schema에 추가하지 않았으며 그대로 보내도 저장된다고 가정하면 안 된다. 양쪽 계약 구현을 별도로 승인·검증한 뒤 전송해야 한다.

| 제안 필드 | 자료형/단위 | 필요한 이유 |
|---|---|---|
| `metrics.interface.name` | string | 그 측정의 실제 Interface |
| `metrics.interface.operstate` | up/down/dormant/unknown 또는 null | 같은 시점의 상태; 수집 오류와 down 구분 |
| `metrics.interface.carrier` | boolean 또는 null | 물리 Carrier 관측 |
| `metrics.interface.link_speed_mbps` | 양수 number 또는 null / Mbps | 등록 시점 정보와 분리한 실제 속도 |
| `metrics.interface.duplex` | full/half/unknown 또는 null | 실제 링크 협상 관측 |
| `metrics.interface.counters_before.rx_errors/tx_errors/rx_dropped/tx_dropped` | 비음수 integer 또는 null / packets | 구간 시작 netdev 카운터 |
| `metrics.interface.counters_after.rx_errors/tx_errors/rx_dropped/tx_dropped` | 비음수 integer 또는 null / packets | 구간 끝 카운터; 누적값을 현재 장애로 오인하지 않기 위함 |
| `metrics.interface.counter_interval_seconds` | 양수 number 또는 null / s | 증가량의 관측 구간 |

Interface 교체/재시작/카운터 초기화도 구분해야 하며 단순 errors/drops>0만으로 물리 케이블 장애를 확정하면 안 된다. 전체 Routing Table 수집은 후속 선택 작업이며 이번 엔진은 IP/Gateway/Traceroute 범위만 사용한다. 패킷 Payload 또는 Raw PCAP 전송은 필요 없다.

## 11. 운영·복구 및 한계

기존 Backend/Frontend 이미지에 `before-network-layers-20261130` 태그를 남겼다. 배포는 Backend/Frontend만 `docker compose up -d --no-deps backend frontend`로 수행하며 PostgreSQL·Ollama·iperf3·UFW·Caddy는 변경하지 않는다. 문제가 생기면 해당 두 이미지와 이번 코드만 되돌리며 DB 데이터를 복원하거나 덮어쓰지 않는다.

원인 위치 추론은 제한적이다. 표본당 측정 대상/시점이 다르며 과거 Rule Threshold snapshot, L1/L2/세션 독립 계측, 전체 route가 없다. LAB의 짧은 통제 실험과 기존 AI 문장 잘림/Cloudflare UDP 거부 원인 미확정은 이번 기능이 해결한 문제가 아니다. 계층 AI 종합 설명 및 문장 안정화는 다음 단계로 남긴다.

## 12. 실제 배포 및 최종 검증

- Backend/Frontend를 build 후 `--no-deps`로 배포했다. 정렬 수정 후 Backend만 추가 배포했고 PostgreSQL·Ollama·iperf3·방화벽·Caddy 설정/프로세스는 변경하지 않았다.
- 실제 `/openapi.json`에 인증된 계층 GET과 응답 모델이 존재한다. `/health`200, 무인증401, 없는 ID404를 확인했다. 기존 인증 Header 및 API 경로를 유지한다.
- 대표 **12건** #22/#26/#31/#36/#43/#45/#46~50/#51의 배포 API가 DB snapshot을 입력한 엔진 계산과 **전체 응답 일치**했다. 반복 GET도 동일하며 기존 Measurement/Diagnosis/Score/AI GET 값은 보존됐다.
- Firefox에서 실제 데이터만으로 12개 Measurement 선택과 L1~7 상태, L5/L6 미평가, #51 DNS 실패 및 Probe236/기존30 분리, 기존 LAB의 #43 실패/#45 평가 보류/#46~50 위반 미관측을 확인했다.
- UI 내부에서 GET503 1회를 의도적으로 시뮬레이션해 Error/재시도를 검증했다. 서버 오류나 데이터 교체를 일으킨 것이 아니다. Loading, 테마 전환, 실제 500px 가로 넘침 없음, 기존 개요/측정 상세/AI/History/Performance도 확인했다. JS 오류0, 모든 요청 GET이며 신규 업로드·LLM 분석·부하 시험은 0회다.
- 근거 JSON: `reports/network_layer_representatives.json`, `reports/network_layer_validation.json`, `reports/network_layer_browser.json`.
- 발표용 84행 CSV: `reports/network_layer_summary.csv` (12 Measurement × 7계층). Severity와 Data Quality/LAB 상태는 별도 열이다.
- 캡처: `reports/screenshots/network-layers/`의 #26 L3, #31 L4, #51 L7/L4/대체 테마/500px. 이전 측정 품질/실험 캡처를 덮어쓰지 않는다.
- 최종 조회 전후 DB 전체 hash는 사전과 같은 `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403`이다. Measurement50/Rule50/AI50/Score51/Agent3 및 기존 ID21~51의 모든 저장 행이 그대로다. 정책/기존 미추적 논문·실험 파일 hash, 기존 Compose와 측정 품질 보고서도 동일하며 REPORT는 append-only로 검증했다.
- localhost/LAN `.3:8000/health`와 Dashboard3001은 HTTP200이다. 배포 Backend `main.py`/`network_layers.py` hash도 작업 소스와 일치한다. 상세 검증 시각과 실제 Docker image ID는 `reports/network_layer_validation.json`에 남겼다.

기능 구현·대표 실측·회귀 판정 **PASS**. 남은 L1/L2 관측 부족, 과거 Rule 기준 snapshot 부재, 실제 장애 위치 미확정, AI 문장 잘림 등은 후속 작업으로 남는다. 계층 분석의 목적은 새로운 원인을 확정하거나 점수를 낮추는 것이 아니라 현재 확보된 사실과 기존 판정을 계층별로 추적 가능하게 하는 것이다.

## 13. L1/L2 Optional 계측 확장 — network-layer-v1.1

2026-11-30, 앞선 10절의 `metrics.interface` 초안을 이번의 **metrics.link_layer/link-layer-v1** 계약으로 확정했다. 실제 계약은 `LINK_LAYER_API_CONTRACT.md`가 기준이며 이전 초안의 필드명을 전송하면 안 된다. 신규 Optional 모델은 Carrier/operstate/speed/duplex 및 전후·구간 Counter와 유효성·시각을 기존 JSONB에 저장한다. 구형 데이터를 보충하지 않는다.

기존 `backend/app/network_layers.py` v1 소스와 해석은 변경하지 않았다. 새 `network_layers_v1_1.py`가 기존 분석을 호출하고 **L1/L2만 교체**한다. 기존 route의 기본값은 계속 v1이며 `?policy_version=network-layer-v1.1`로 새 분석을 요청한다. 새 Dashboard 기본 선택은 v1.1이고 v1 선택도 가능하다. L3~L7/관련성/LAB·L5/L6 미평가는 그대로다.

- L1: 실제 Carrier false/down은 WARNING 관측, Carrier true+up이면 평가 범위 내 위반 미관측. 100Mbps/half duplex만으로 경고를 만들지 않고 full duplex/속도만으로 정상 판정하지 않는다. 결측은 미측정/부분 자료로 남는다.
- L2: 유효한 동일 구간의 errors/drops 증가를 추가 점검 필요로 표시한다. 누적 오류만으로 현재 장애를 판단하지 않는다. Counter 감소/reset/불일치 시간·Interface 미확인 등 무효 구간은 delta 전체 null이며 수집된 시작/종료 값은 보존한다. 유효 구간의 제공된 delta만 정확한 차이인지 검증한다.
- Counter 증가는 netdev 관측이며 케이블 손상/손실률/원인 위치를 확정하지 않는다. 유효한 지표가 부족하면 INSUFFICIENT_DATA다. 기본 Interface와 다른 Interface를 경로 상태에 대입하지 않는다.
- 신규 링크 값은 기존 Rule/AI 입력에서 제외하고 Score·Guard·iperf 정책은 변경하지 않는다. 새 계층 상태가 기존 점수에 감점을 추가하지 않는다.

Backend332 PASS/Frontend16 PASS 및 신규62개의 별도 PostgreSQL JSONB 테스트가 통과했다. 실제 배포 OpenAPI와 대표12건의 과거 v1 전체 응답 일치, v1.1의 L3~L7/LAB 불변을 확인했다. Backend/Frontend만 배포했다. 브라우저에서 #51 링크 미측정과 버전 선택·기존화면, **명시적으로 Fixture인** 정상/증가/reset/down/미지원 Counter 표를 확인했다. 실제 Agent 링크 값이 생긴 것으로 주장하지 않는다.

주요 추가 파일은 `backend/app/link_layer.py`, `network_layers_v1_1.py`, `backend/tests/test_link_layer.py`, `fixtures/link_layer_full.json`, `frontend/src/components/dashboard/LinkLayerDetails.jsx`, `frontend/src/lib/link-layer.js`/테스트, `frontend/tests/browser_link_layer.py`다. Schema/main/API client/계층 화면을 최소 확장했다. 계약·운영·검증은 `LINK_LAYER_API_CONTRACT.md`, 증거·캡처는 `reports/link_layer_*` 및 `reports/screenshots/link-layer/`에 기록한다.

**수신 준비 PASS**, 실제 SERVER-C 계약 구현 후 실측 통합 검증은 다음 단계다. 기존 v1 결과·DB·미커밋 연구자료는 보존하고 AI 확장/새 Score/추가 부하는 수행하지 않았다.

최종 DB 전체hash는 이전과 같은 `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403`이며 Measurement50/Rule50/AI50/Score51/Agent3이 유지됐다. v1 엔진/기존정책 hash와 배포 소스 일치·LAN/localhost health/UI200도 확인했다. 별도 계약 문서9절과 검증 JSON에 실제 확인 결과를 남겼다.
