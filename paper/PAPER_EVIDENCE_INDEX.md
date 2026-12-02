# 연구 주장과 근거 대응

자료 기준일 2026-11-30. `PAPER_DATA_PROVENANCE.csv`의 `B/`는 `/home/ikeawolf/NetDoctor-B-Final/`, `C/`는 알려진 해시의 `NetDoctor-C-Final.zip` 최상위 폴더를 뜻한다. 출처 해시와 포함 복사본의 상대 경로를 함께 기록했다. 보고서 설명보다 실제 정책·CSV·JSON과 소스의 의미를 우선했다.

## 확인한 릴리스

| 대상 | 근거 |
|---|---|
| B 최종 문서 commit | 5d2f4ae3fbd2b83514492ec99d1b76706a10d3ad |
| B 배포 제품 코드 | b6238213d219c77a71ccda3d25903dc0a4b2f834 |
| B branch/tag | feature/ai-diagnosis-finalization / v3.0.0-demo |
| C 최종 제출 commit | 149889656fa3d57d2fa120163b016c182d7c0163 |
| C 최종 실측 소스 | 5a01e001e9c6a374f97f700b6d22a8eb96f4cff5 |
| B ZIP SHA-256 | 55984ac81a311afadb019e2fd0f4dac059c9b4f9d40d0be02d0365f67ebc7a48 |
| C ZIP SHA-256 | 06658dcb92361bd3ab30ee0934b3ac7c04f99a30b41781e732abf525cb47452b |

두 ZIP의 CRC 및 최상위 내부 SHA256SUMS B436개/C1177개를 실제 검증했다. 원래 출처 경로를 가리키는 과거 원본 manifest와 비식별 공유본 manifest의 역할은 다르다.

## 핵심 주장별 근거

| 본문 | 주장·결과 | 포함 근거 및 확인 방법 |
|---|---|---|
| III–IV | 실제 Collector·계약·JSONB 처리 경계 | B/01_Source_Code/backend/app의 schema/router/model 및 C/01_Source_Code/netdoctor 실제 소스 검토; SOURCE_EVIDENCE_SHA256SUMS.json |
| IV | L1/L2 시작·종료·유효 delta | inputs/agent_measurement_52.json, agent_measurement_53.json; derived/counter_table.tex의 원래 차분 6개 재검산 |
| IV/V | 누락·실패·성공0 구분 | 위 JSON과 schema validation, DNS/controlled-probe 계약 및 B/02_Technical_Documents/MEASUREMENT_QUALITY_SERVER.md |
| V | v1/v1.1 점수와 가중치·선형 anchor·Guard | policies/health_score.yaml, health_score_v1_1.yaml 및 B scoring 소스; inputs/health_score_v1_vs_v1_1.csv, derived/score_means.csv |
| V | 고정 LAB 평가 조건과 운영 Score 분리 | policies/iperf_rules.yaml, verification-engine/performance.py; 기존 함수 메모리 실행 |
| V | 계층 관련 지표·L5/L6 미평가 | inputs/agent_53_network_layers_v1_1.json, osi_v1_historical_cases.csv, B network_layer 소스·보고서 |
| VI | evidence/구조/완결성·권고 검사·Fallback | B AI 모듈과 AI_DIAGNOSIS_FINALIZATION.md, SERVER_RELEASE_READINESS.md, FINAL_END_TO_END_SERVER.md |
| VII | 격리 구조·실험 조건·안전장치 | C NETWORK_LAB_GUIDE.md, 최종 및 보완 실험 보고서, namespace/tc 스크립트; 초기13/보완15 metadata |
| VIII-A | 초기20개 RTT/손실/TTFB/TCP 통계 | inputs/four_condition_measurements.csv, four_condition_statistics.csv; valid n/mean/SD/min/max 재계산 |
| VIII-B | Score v1/v1.1 비교 | inputs/health_score_v1_vs_v1_1.csv; condition별 5건 평균 재계산 |
| VIII-C | Wi-Fi12의 3초 성능 | inputs/wifi_measurements.csv, wifi_condition_summary.csv; 조건별 n3 평균·SD 재계산 |
| VIII-D | 유선46–50의 6초·1037packet·LAB 결과 | inputs/wired_baseline_46_50.csv 및 B/C 검증 보고서; 원래 query_success 유실은 전 필드 일치 주장에서 제외 |
| VIII-E | 격리28세트·27완전/1부분 | inputs/tcp_udp_lab_28_measurements.csv와 agent_lab_28.csv 교차 대조; 초기/보완 별도 stats |
| VIII-E/F | 55개 성공 protocol summary와 UDP오류1 | inputs/raw_iperf/{original,supplement}/, diagnostic_inputs JSON; sender/receiver/duration/jitter/loss/count 비교 |
| VIII-F | 140개 Rule 상태·값·기준 일관성 | inputs/tcp_udp_full_campaign_rule_evaluation.csv; verify_lab_engine.py, derived/actual_engine_replay.json |
| VIII-F | JITTER_HIGH3건 >20ms | inputs/udp_jitter_positive_cases.csv 및 lab28/raw; derived/jitter_positive.csv |
| VIII-G | 수동 TCP 표본과 Probe는 다른 범위 | inputs/agent_measurement_51.json, _52.json, _53.json; derived/quality_table.tex |
| VIII-H | AI12건 채택·서술·권고·시간 | inputs/ai_v2_representative_evaluation.csv, ai_before_after_comparison.csv; 원래 내부 평가 그대로 집계 |
| IX | #53 실측과 DB/API 보고·AI 자동저장 | inputs/agent_measurement_53.json, agent_53_get_measurement.json, agent_53_diagnosis.json; 원래 보고서+이번 비식별 후속 대조 |
| IX | 서버 사실47개·Ollama58.639초 | inputs/agent_53_ai_grounding_verification.json, diagnosis/timing; 실측 사실과 자유 서술 평가 분리 |
| IX | Dashboard와 테스트596기록 | figures/53-overview.png 및 부록 PNG2장; B/C 최종 E2E 보고서의 기존 검증 기록 |
| X–XI | 수동시연 지원·무인운영 제외 | inputs/release_scope_risk_matrix.csv, B/C KNOWN_LIMITATIONS.md 및 최종 릴리스 문서 |

## 초기 논문 작업 기록

기존 PDF SHA-256: `7b2fffefbebcbf909c3e2db896be94c2555f8545fb1ccec2e03847aa3c5c88de`.

접근 가능한 과거 Codex JSONL에서 2026-10-08의 요청·분석·최종 빌드·완료 기록을 선별 확인했다. 경로는 기존 준비 조사 보고서의 rollout 식별자 `01a0e6ba-4374-71d1-ba72-eb63e985cc32`이며, 관련 줄은 5397, 5426, 5483, 5718, 5746, 5782이다. 실제 시작/빌드/완료 내용만 이용했고 개인 세션 전체를 논문 패키지로 복사하지 않았다. 기록 파일명의 날짜와 내부 이벤트 날짜는 다를 수 있다.

## 검증 범위의 경계

이번 작업은 보존된 B/C 공유 자료와 제출 소스의 재분석이다. 운영 DB 재조회, 새 브라우저 측정, LLM 재생성, 새 테스트596개 실행, 부하·장애 실험은 수행하지 않았다. #53 identity는 비식별 상태이며 주요 측정·구성·collector·시각의 동등성을 확인했다. 원래 독립 Agent 원본 파일을 확보하지 못했던 B 검수의 범위는 소급 변경하지 않는다. 스크린샷은 기존 검증 자료를 재사용했다.

## v5 교정의 추가 근거

- V-A의 부분 결측 설명은 B/01_Source_Code/backend/app/rule_engine.py의 diagnose와 main.py 호출 경로를 기준으로 정정했다. rule_counterexamples.json은 완전 결측과 DNS0만 존재하는 부분 결측을 구분한다.
- IV-D의 Probe 성공은 C/01_Source_Code/netdoctor/collectors/tcp_probe.py의 request_health 및 successful_connections 집계를 기준으로 TCP 연결+HTTP 200으로 정의했다. #53 실제 target은 paper-data/inputs/agent_measurement_53.json과 대조했다.
- IV-B의 정확한 무효 사유 필드는 B/01_Source_Code/backend/app/link_layer.py의 counter_invalid_reason이다.
- netem의 TSQ와 수신측 ingress 설명은 기존 문헌 netem의 공식 매뉴얼 LIMITATIONS 절을 2026-11-30에 재열람했다: https://man7.org/linux/man-pages/man8/tc-netem.8.html . 실제 TSQ 원인을 입증한 실험은 아니다.
- VIII-H의 평가 단위·제외 범위는 B/03_Experiment_Data/shareable_json의 원평가 기록에 근거하며 독립 평가자나 사전 rubric을 새로 가정하지 않았다.
- 현재 독립 산술 비교: verify_paper_evidence.py 및 paper-data/verification/numeric_summary.json. 직전 코드 반례·상태 순서·초기 Rule 재평가 기록도 같은 하위 폴더에 구분하여 보관했다.
- v4 보존195개 파일 및 PDF 해시와 데이터·정책·그림 불변 확인: paper-data/V5_PRESERVATION_CHECK.json. PDF 검수: paper-data/PDF_QA_MACHINE.json.

## 현재 작업 경로 — 2026-12-03

최종 v5의 현재 위치는 NetDoctor-Server/paper/이다. 이전 절의 홈 디렉터리와 임시 경로는 2026-11-30 검증 당시의 출처 기록이다. 논문·측정 데이터의 기준일은 변경하지 않았다. 원자료와 제품 릴리스 패키지는 유지하며, 구버전 논문 폴더의 현재 정리 상태는 PAPER_LOCAL_ORGANIZATION.md를 따른다.

## 제출 패키지 정리 및 동결 소스 — 2026-12-03

사용자 지시로 홈의 B/C 제출 ZIP과 B 해제 폴더를 휴지통으로 옮겼다. 기존 B/C 출처·해시는 자료를 분석한 당시의 기록으로 유지한다. 현재 재현에 필요한 Rule·YAML·Guard 소스는 verification-engine/에 원형 보존했고 v3.0.0-demo 태그와 일치한다. review/의4개 스크립트는 포함 자료의 상대 경로로 작동하며 과거 홈 경로나 ZIP을 필요로 하지 않는다. 실제 Agent 측정·실험 원자료·논문 수치는 변경하지 않았다. 발표 PPTX와 과거 TXT의 현재 위치는 ../reports/LOCAL_FILE_ORGANIZATION.md를 따른다.
