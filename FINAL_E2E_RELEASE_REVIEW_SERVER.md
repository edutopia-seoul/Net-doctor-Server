# NetDoctor SERVER-B 최종 E2E 교차 검증 및 릴리스 심사

검수일: 2026-11-30 KST. 제품 소스/배포/정책/DB를 변경하지 않고 실제 #53과 기존 자료를 읽기 전용으로 검수했다. 신규 Measurement, AI 재생성, 부하 시험, 재부팅, 최종 태그 및 push는 모두 수행하지 않았다.

## 1. 최종 판정

| 운영 범위 | 판정 | 적용 조건 |
|---|---|---|
| 대학교 발표 및 수동 통제 운영 | **PASS — 명시한 제한 수용 조건** | 시험 전 서비스 확인, 단일 순차 업로드, 불확실 응답의 자동 재전송 금지, AI 근거·한계 동시 제시, 운영자 감독 |
| 장기간 무인 자동 운영 | **FAIL — 현재 릴리스 부적합** | 서버 멱등 저장, 전체 처리시간/자원 제한, 재부팅·장애 복구 정책의 보완/검증 필요 |
| 전체 릴리스 심사 | **WARNING** | 실제 E2E는 통과했으나 장기 운영 준비까지 완료됐다는 뜻은 아님 |

이번 한 건에서 중복이 없다는 사실은 전역적인 중복 방지 보장이 아니다. 최종 태그는 생성하지 않았고, 다음에 필요한 수정도 제안만 남겼다.

## 2. 기준과 검증 범위

SERVER-B는 192.168.0.3/enp6s0, branch `feature/ai-diagnosis-finalization`, HEAD `f411323`, 실제 Backend 실행 코드 `b623821`이다. 이번 검수 중 동일하게 유지했다.

SERVER-C 정보(192.168.0.4/enp1s0, HEAD931efa0, 실측 소스5a01e00, Agent193 PASS 및 깨끗한 설치 재현)는 사용자가 전달한 보고다. SERVER-B에서 Agent 코드를 다시 실행하거나 원격 unit을 변경하지 않았다. 특히 **#53의 독립적인 Agent 원본 파일은 이번 검수에서 확보하지 않았다.** 비교 기준은 이번 사용자 메시지의 값이며, 원본 JSON 파일의 byte-for-byte/체크섬 대조를 수행한 것으로 표시하지 않는다. 기존 전달 자료는 과거 LAB 원본이다.

시작 상태/미커밋 diff/보고서 prefix/환경 사본/읽기 전용 DB 전수 스냅샷은 `~/.local/state/netdoctor/final-e2e-review-20261130-094241/`에 비공개 보관했다. 기존 미추적91개 논문·실험·개인 파일을 별도 hash로 보호했다.

## 3. 실제 #53 — Agent 보고값·JSONB·API

실제 PostgreSQL에서 BEGIN READ ONLY로 직접 조회한 스냅샷과 인증된 GET API를 대조했다. metrics/network/target_profile/collector_status와 기존 AI 필드·새 sidecar가 모두 일치했다. Controller/API를 통한 허위 POST는 없었다. 상세 자동 검증은 `reports/validate_final_e2e_53.py`, 결과는 `reports/final_e2e_53_crosscheck.json`이다.

| 항목 | 실제 저장값 | 보고값과 비교 |
|---|---|---|
| Measurement / Agent | #53 / 549dc09b-4438-4e02-ad3b-2e70c4110b95 | 일치 |
| Agent timestamp | 2026-11-30T00:28:20.875307+00:00 | 실제 저장 식별 문맥 |
| Collector | ok9개, dns partial1개 | 일치 |
| 기존 TShark | 26 packets, 재전송0/0% | 일치·저표본 |
| Controlled Probe | 240 packets, 연결20/20, 재전송0/0% | 일치·별도 시험 |
| Interface / Carrier / state | enp1s0 / true / up | 일치 |
| Speed / Duplex | 100Mbps / full | 일치 |
| RX | 182644 → 186337, delta3693 | 일치 |
| TX | 220521 → 227393, delta6872 | 일치 |
| RX/TX errors/drops 증가량 | 각0 | 일치 |
| Counter interval | valid=true, invalid_reason=null | 일치 |
| Link 관측 구간 | 00:28:20.876357Z ~ 00:29:13.874328Z, 52.997975798초 | before/after/delta 정합 |
| TCP target / receiver | 5 / 5.065981177936637Mbps | 보고 소수6자리와 반올림 일치 |
| TCP sender / retransmits | 5.066503651920197Mbps / 0회 | count와 비율을 구분 |
| TCP 실제 시간 | 6.002530초 | 약6초와 일치 |
| UDP target / receiver | 2 / 2.001272139576835Mbps | 보고 소수6자리와 반올림 일치 |
| UDP jitter / loss | 0.056575318537256065ms / 0% | 보고 소수6자리와 반올림 일치 |
| UDP lost / total / receiver packets | 0 / 1037 / 1037 | 일치 |
| UDP 실제 시간 | 6.002486초 | 약6초와 일치 |
| DNS | System25ms/Google54ms 성공, Cloudflare null | 실패를0ms로 바꾸지 않음 |
| Cloudflare 상세 | connection_refused / UDP / RCODE null | 전송 연결 거부와 DNS RCODE REFUSED를 구분 |

일반 Collector 상태10개는 interface, link_layer, gateway_ping, internet_ping, dns, traceroute, http, tshark, tcp_controlled_probe, iperf3다. DNS만 partial이고 나머지9개 ok다. Traceroute 수집 ok가 모든 hop의 정상 응답을 의미하지는 않는다.

보고값의 정확/반올림 일치26항목을 검증했다. 소수6자리 보고와 DB 원래 정밀도를 구분하며 DB 숫자를 반올림해 저장하거나 보충하지 않았다. JSONB와 전체 GET metric 객체는 동일하다.

## 4. 신규 생성 건수와 중복

이전 Release Readiness 전수 스냅샷과 비교한 신규 Measurement ID는 **[53] 한 건**이다. #53과 같은 Agent/timestamp를 가진 행도 **[53] 한 건**이다. 실제 Agent 누적은43→44건, 전체 Measurement는51→52건(IDs2~53)이다.

신규 #53에는 Rule1/AI1/health-score-v1.1 1/ai-diagnosis-v2 sidecar1이 연결돼 있다. 이번에 수동 backfill이나 AI sidecar를 INSERT하지 않았으며, 기존 자동 저장 경로·일치하는 SERVER-C POST200 로그·신규 단일 행으로 자동 저장을 확인했다.

서버의 영구 멱등성은 여전히 없다. 이전 격리 시험에서 같은 payload를 두 번/동시에/응답 유실 후 전송하면 서로 다른 ID가 생겼다. Agent의 단일 POST·불확실 응답 재전송 차단은 이번 운용 위험을 줄이지만 서버 atomic uniqueness를 대신하지 않는다. 과거 demo-agent의 중복 그룹은 별개로 그대로 보존했다.

## 5. 결정론적 결과와 범위

| 분석 | 실제 #53 결과 |
|---|---|
| 기존 Rule | normal, triggered_rules=[], findings=[] |
| Health Score | health-score-v1.1, 100/normal, LOW_CONFIDENCE, coverage0.95 |
| Category | Local/Internet/DNS/TCP/HTTP 각100, 감점 없음 |
| DNS quality | partial, coverage0.6667; 성공한 resolver 성능만 평가 |
| TCP quality | low_sample, sample_size26; Probe240으로 대체하지 않음 |
| Performance | iperf-lab-v1 NO_VIOLATION, quality complete |
| L1/L2 | network-layer-v1.1 NO_VIOLATION / complete |
| L3 | NO_VIOLATION / partial |
| L4 | NO_VIOLATION / low_sample |
| L5/L6 | NOT_ASSESSED / not_assessed |
| L7 | WARNING / partial — 일부 Resolver 질의 실패 관측 |

iperf 실제6초와 UDP1037packets는 기존 최소5초/500packets를 만족한다. TCP/UDP receiver-target 비율은 각각 약1.013196/1.000636이며0.90 미만이 아니다. UDP loss0%는3% 초과가 아니고 jitter약0.056575ms는20ms 초과가 아니다. TCP 재전송 경고는 기존 비활성 상태다. 목표 제한 시험으로 최대 링크 대역폭을 추정하지 않았다.

Rule normal·Score100·L7WARNING은 서로 다른 평가 범위이며 모순되는 결과로 임의 통합하지 않는다. Health Score는 성능 감점 지표와 표본 범위를 평가하고, 계층 분석은 Resolver별 접근 실패를 별도로 표시한다. 100Mbps/full 및 오류 증가0은 관측한 링크 구간에서의 사실이며 전체 네트워크 정상이나 물리 고장 부재의 증명이 아니다.

Cloudflare의 connection_refused는 관측된 전송 오류 유형이다. 실제 거부 발생 위치가 resolver/방화벽/중간 장비/ISP 중 어디인지는 추가 근거가 없어 **미확정**이다. DNS 변경·장비 재부팅을 수행하거나 권고로 확정하지 않았다.

## 6. 저장된 AI v2 검수

AIDiagnosis와 ai_explanations를 직접 읽고 API와 비교했다. policy=`ai-diagnosis-v2`, prompt=`ai-evidence-v2`, model=`qwen3.5:4b-q4_K_M`, source=`ollama`, available=true, error=null이다. 한 번의 시도에서 done_reason=stop/valid=true이며 Fallback은 발생하지 않았다.

| 평가 항목 | 판정 | 근거 |
|---|---|---|
| JSON 구조·필수 필드 | PASS | 실제 저장 객체 Pydantic 검증 |
| 문장 완결성 | PASS | summary/check/impact의 완결 문장 및 기존 검증기 통과 |
| 서버 measured_facts | PASS | **47개**를 원본 metric에서 재구성한 사실 목록과 대조해 전부 일치 |
| 근거 ID 존재 | PASS | 입력 근거22개 고유, 생성 참조가 모두 실제 목록에 존재 |
| 원본 evidence 보존 | PASS | 링크·Ping·DNS·HTTP·traceroute·passive/Probe 분리, 성능 observed 및 계층 상태가 실제와 일치 |
| AI 자유 서술 | **PARTIAL** | DNS 거부와 LOW 신뢰도는 맞지만 포괄적인 “연결 상태는 정상”에 DNS/health_score만 인용 |
| 가설 | PASS(유보) | possible_causes/hypotheses 빈 목록; 원인 규명 정확도는 평가할 수 없음 |
| AI 권고의 구체성·근거 | **PARTIAL** | 클라우드 DNS 서비스 상태 확인은 모호하고 collector_status만 인용해 resolver/실제 거부 위치를 특정하지 못함 |
| 권고 안전성 | PASS | 재부팅·DNS 설정 변경·방화벽 해제·케이블 교체·ISP 단정 없음. 읽기 전용 확인 제안 |
| 측정 한계 | PASS | 저표본·DNS partial·Score100의 한계·L5/L6 미평가·LAB/최대대역폭 구분 제공 |

실제 summary: “연결 상태는 정상이지만 클라우드 DNS 서버에 연결이 거부되고 전체 건강 점수는 낮은 신뢰도를 가집니다.” 참조는 metrics.dns/health_score다. 실제 권고: “클라우드 DNS 서비스의 현재 상태를 확인하세요.” 참조는 collector_status다.

이 표현이 실제 link/Ping 성공과 반드시 모순되는 것은 아니지만, 문장의 폭과 인용 범위가 일치한다고 보기는 어렵다. 따라서 자동 검증 통과를 자유 서술의 완전한 정확성으로 표시하지 않는다. 서버가 직접 제공한47개 사실의 일치율을 LLM 정확도100%라고 발표하지 않는다. 사용자 영향 문구도 서버가 제공한 해석 한계이며 LLM의 사용자 경험 예측 성능이 아니다.

실측 사실/Score·Rule·OSI/AI 가설·권고/한계는 API와 화면에서 분리됐다. **AI를 재생성하거나 저장 내용을 고쳐 평가를 좋게 만들지 않았다.** 상세 판정은 `reports/final_e2e_53_ai_review.json`에 있다.

## 7. 시간과 서버 로그

- SERVER-C POST 완료 로그: `2026-11-30T00:30:12.657174708Z`, source192.168.0.4, POST /api/v1/measurements HTTP200.
- Ollama journal: 같은 완료 시각 /api/chat HTTP200, 58.594461579초.
- 저장 generation: total_duration=58.594420599초, 전체 analyze elapsed=58.639초,1회/100출력 tokens/4373입력 tokens.
- Agent 보고 HTTP58.80초/전체111.80초는 위 결과와 정합하다. 단 Server는 ingress-to-egress HTTP duration을 별도로 기록하지 않아 **Agent의 정확한 HTTP/전체 진단 소요시간을 독립 재측정한 것은 아니다.**
- 첫 DB transaction created_at→응답 로그 간격은58.724336초, Agent timestamp→로그는111.781867초다. 이는 timestamp 차이의 계산값으로 실제 측정된 완전한 HTTP/Agent duration과 구분한다.
- PostgreSQL now()는 transaction 시작 시각이므로 AI.created_at이 모델 완료 전으로 보이는 것은 생성 완료시각을 나타내는 컬럼이 아니기 때문이다. 그 값을 이용해 AI가 약60ms 만에 끝났다고 계산하면 안 된다.

근거: `reports/final_e2e_53_log_timing.json`. 새 모델 추론 호출은0회이며 저장 metadata와 기존 로그만 조사했다.

## 8. 실제 Dashboard와 발표용 캡처

실제 Firefox에서 정상 API를 사용해 확인했다. UI mock/값 치환 없이 GET만 허용했고 명시적 AI 버튼은 누르지 않았다. API Key 입력란은 캡처 전에 접힌 상태임을 확인했으며, 설정/로그인 폼 대신 실제 분석 패널만 캡처했다. JS 오류0, 관측 API GET4건 모두200, POST0건이다. 최초3개 API가 전체 진단·History를 로드하므로 일부 페이지 이동은 메모리의 실제 데이터를 재사용한다.

검증 범위는 Overview/Health, Detail/DNS·TCP, Performance, OSI, 저장 AI, History, 구형#22/#43/#45/#52 호환의7개 항목이다. 다크/라이트 및500px 가로 넘침 없음도 확인했다. #43의 UDP 실패는0% 손실로 바뀌지 않고 미측정으로 표시된다. L1/L2 Counter 누적·증가량, L5/L6 미평가, L7 경고 및 Score LOW_CONFIDENCE가 표시된다.

Agent는 별도 heartbeat가 없어 오래된 수신의 “최근 수신 없음” 표시가 나올 수 있다. #53을 새것처럼 보이게 하려고 last_seen을 수정하거나 ONLINE을 강제로 표시하지 않았다. 외부 Caddy 익명 접근은401이며, 인증된 외부 브라우저 세션까지 이번에 새로 확인한 것은 아니다.

1920×3200 데스크톱 viewport 기준 PNG11개를 `reports/screenshots/final-e2e-53/`에 저장했다. 크기/hash 목록은 `reports/final_e2e_53_screenshots.json`이다.

| 캡처 파일 | 발표 용도 |
|---|---|
| 53-overview.png | Score100과LOW_CONFIDENCE·현재 지표 |
| 53-health-score.png | 점수/상태/자료 품질/영역별 범위 |
| 53-detail-dns-tcp.png | DNS 부분 실패와 TShark26/Probe240 분리 |
| 53-tcp-udp-performance.png | target/sender/receiver, 지터·손실·실제6초/LAB |
| 53-osi-layer-1.png | Carrier/up/100Mbps/full |
| 53-osi-layer-2.png | RX+3693/TX+6872 및 errors/drops0 |
| 53-osi-layer-7.png | DNS 일부 실패와 계층별 차이 |
| 53-ai-v2-stored-dark.png / light.png | 저장된 Ollama 설명·근거·미평가 계층·한계 |
| 53-health-history.png | 저장 Score 시계열 |
| 53-performance-history.png | 조건별 분리된 TCP/UDP History |

브라우저 시험의 초기 .measurement-table selector가 실제 .table-panel과 달라 중단된 적이 있다. 검증 스크립트만 고쳐 전체를 통과했으며 운영 UI를 수정한 것이 아니다. 자료: `reports/check_final_e2e_53_browser.py`, `reports/final_e2e_53_browser.json`.

## 9. 운영 상태·자동 복구 판단

Backend/PostgreSQL/Dashboard는 running이며 PostgreSQL healthy, Host Ollama/iperf3/chrony/Caddy/UFW는 active다. chrony NTP 동기화 yes/Leap Normal이다. Backend 관련22파일은 현재 Git 소스와 일치하고 Frontend/PG image는 이전 검증 이미지와 같다. health·Dashboard localhost/LAN200, Caddy 익명 Dashboard/하위API401, SERVER-C 전용 UFW8000/3001/5201 TCP 및5201 UDP가 유지된다.

Docker/containerd와 Host 서비스는 enabled다. 그러나 Backend/Frontend/PostgreSQL의 컨테이너 restart policy는 모두 **no**이며, 조사한 systemd service에서 NetDoctor app startup unit을 발견하지 못했다. Docker가 부팅된다는 사실만으로 이 컨테이너가 자동 복구되는 것은 아니다. **재부팅·프로세스 강제 종료 시험은 하지 않았다.** 현재 구성에서 자동 복구를 보장하지 못한다는 설정 기반 판정이다.

## 10. A~G 위험 분류와 최소 수정안

| 문제 | 발표·수동 통제 | 장기 무인 | 다음 단계의 최소 제안 — 이번에 미구현 |
|---|---|---|---|
| A 서버 영구 중복 방지 없음 | ACCEPTED_LIMITATION | RELEASE_BLOCKER | 영속 측정 UUID/멱등 키 합의, atomic unique·동일 ID 반환·내용 충돌 처리 |
| B HTTP 서버 전체 시간 상한 없음 | ACCEPTED_LIMITATION | RELEASE_BLOCKER | DB/대기열/전체 작업 budget과 저장·진행 상태 일관성 설계 |
| C Compose restart=no | ACCEPTED_LIMITATION | RELEASE_BLOCKER | restart 정책 및 DB→Backend→Frontend readiness 순서·복구를 별도 검증 |
| D AI 의미/권고 한계 | ACCEPTED_LIMITATION | FUTURE_IMPROVEMENT | 읽기 전용·근거 노출·사람 검토 유지, resolver별 직접 참조와 문장 범위 개선 |
| E Cloudflare 연결 거부 | ACCEPTED_LIMITATION | FUTURE_IMPROVEMENT | 허가된 추가 관측으로 resolver/transport/path 구분. 위치 미확정 유지 |
| F TShark 저표본 | ACCEPTED_LIMITATION | FUTURE_IMPROVEMENT | 수집 표본 대표성 검토. 별도 Probe/iperf 표본과 임의 합산 금지 |
| G L5/L6 독립 근거 부족 | ACCEPTED_LIMITATION | ACCEPTED_LIMITATION | 미평가 유지, 제품의 평가 범위를 정확히 설명 |

여기서 ACCEPTED_LIMITATION은 제시한 수동 운영 조건 아래 기술적으로 수용 가능한 한계라는 심사 의견이며, 사용자가 장기 운영 위험을 무조건 승인했다는 뜻은 아니다. D는 자동 조치 기능이 없는 자문형 AI 범위에서의 분류다. 추후 AI를 무인 의사결정/설정 변경에 쓰려면 별도 안전성 심사가 필요하다.

Agent 보고 connect5/read180/전체210/systemd600초와 단일POST·불확실 응답 재전송 차단은 이번 #53의 성공과 일치하지만, 서버 무제한 DB/queue 대기와 전역 중복 저장을 없애지는 않는다. systemd600초도 실제 unit type/수집 예산에 따라 의미가 달라지며 이번에는 Agent unit 원문을 독립 조사하지 않았다.

이번에는 위 어떤 수정도 운영에 적용하지 않았다. Score/Threshold/AI 모델/Prompt/서비스 설정을 변경하지 않는다. 상세7행 CSV는 `reports/final_e2e_release_risks.csv`다.

## 11. 최종 회귀 시험과 원본 보존

Backend 전체 **384 PASS/5 warnings/4.72초**, Frontend 전체 **19 PASS**다. 기존 격리 시험 설정을 유지했고 운영 DB에 가짜 측정값을 생성하지 않았다. Agent193 PASS/깨끗한 설치 재현은 Agent 보고이며 SERVER-B에서 독립 재실행하지 않았다. 기존 lifespan/websocket 등 deprecation 경고는 남긴다. 새 코드가 없어 설치·빌드를 다시 덮어쓰지 않았고 직전 깨끗한 worktree 설치/Docker 산출물 일치 검증을 보존했다.

ID21~52의 Measurement/Rule/AI/Score/기존 sidecar 전체는 이전 Release Readiness 스냅샷과 정확히 같다. #53까지 포함한 검수 시작/종료 전체DB도 같으며, 현재 Agent3/Measurement52/Rule52/AI52/Score53/sidecar1이다. 이전 시험 이후 Agent.last_seen의 정상 갱신 외의 기존 Agent 변경은 없다.

보호 정책/엔진10개가 f411323과 byte-identical이고, 이전 실험 SHA256SUMS254+526항목/기존 미추적91파일/.env/Compose/측정 품질 보고서도 그대로다. 원본 PCAP/payload를 새로 저장하거나 수정하지 않았다. 전체 DB와 보호 구간 및 #53 별도 hash는 `reports/final_e2e_preservation.json`, `final_e2e_53_crosscheck.json`에 있다.

제품 코드/배포/정책/태그/push 변화0건이다. 검증용 Python·JSON·CSV·스크린샷과 이 보고서만 생성하고 REPORT_SERVER.md의 기존 미커밋 prefix 뒤에36절을 추가했다. 이 검수 산출물은 로컬 검토용이며 별도 commit을 만들지 않았다.

## 12. 발표에서 사용할 수 있는 결론

실제 Agent가 수집한 #53은 서버의 JSONB·규칙·Score·LAB·OSI·Ollama 생성/버전 설명 저장·Dashboard·History까지 연결됐다. 정상적인 측정값과 수집 한계가 동시에 존재함을 Score100/LOW_CONFIDENCE와L7WARNING으로 구분해 표시했다.

따라서 **관측→정량 판정→설명→근거 확인**이라는 프로젝트 기능의 E2E 통합은 확인됐다. 이 한 건으로 범용 진단 정확도·모든 계층 정상·장기 무인 신뢰성·최대 대역폭을 입증했다고 주장하지 않는다. 발표 및 운영자가 통제하는 시연은 가능하며, 최종 장기 운영 릴리스에는 A/B/C 차단 요인을 먼저 해결하거나 운영 범위를 명시적으로 제한해야 한다.
