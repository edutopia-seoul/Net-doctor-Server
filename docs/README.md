# NetDoctor 문서 안내

처음 보는 분은 [프로젝트 개요](FINAL_PROJECT_SERVER.md) → [설치 가이드](operations/SERVER_INSTALLATION_GUIDE.md) → [운영 가이드](operations/SERVER_OPERATION_GUIDE.md) 순서로 읽으면 됩니다. 최종 지원 범위는 대학 프로젝트 발표·시연 및 수동 통제 운영입니다.

## API 계약

| 문서 | 내용 |
|---|---|
| [TCP/UDP 계약](api/TCP_UDP_API_CONTRACT.md) | `iperf-summary-v1`, Sender/Receiver 구분, 부분 성공, Validation |
| [L1/L2 계약](api/LINK_LAYER_API_CONTRACT.md) | `link-layer-v1`, 인터페이스 상태와 Counter 구간 |
| [DNS·TCP 측정 품질](api/MEASUREMENT_QUALITY_SERVER.md) | Resolver 결과, query_success, Controlled Probe 및 실측 교차 검증 |

## 기능과 알고리즘

| 문서 | 내용 |
|---|---|
| [Health Score 사용 가이드](features/HEALTH_SCORE_GUIDE.md) | Score·Status·Quality, 가중치, 감점, 결측, API, Backfill |
| [Health Score v1 설계](features/health_score_design.md) | 단계형 감점과 저장 정책의 최초 설계 |
| [Health Score v1.1 설계](features/health_score_v1_1_design.md) | 선형 보간, Severity Guard, Cause Group, Hash 정규화 |
| [TCP/UDP 진단 설계](features/TCP_UDP_DIAGNOSIS_DESIGN.md) | 데이터 계약과 Rule 후보의 설계 근거 |
| [TCP/UDP 진단 구현](features/TCP_UDP_DIAGNOSIS_IMPLEMENTATION.md) | `iperf-lab-v1`, 평가 조건, API와 화면 |
| [OSI 계층 분석](features/NETWORK_LAYER_DIAGNOSIS_SERVER.md) | `network-layer-v1.1`, L1/L2 계측과 계층별 관측 근거 |
| [AI 최종 안정화](features/AI_DIAGNOSIS_FINALIZATION.md) | `ai-diagnosis-v2`, Evidence, 출력 검증과 Fallback |

## 설치와 운영

- [설치 및 빌드](operations/SERVER_INSTALLATION_GUIDE.md)
- [수동 운영·백업·복구](operations/SERVER_OPERATION_GUIDE.md)
- [iperf3 구축 기록](operations/IPERF3_SERVER_SETUP.md)
- [운영 설정 예제](../ops/README.md)

## 검증 결과

- [최종 End-to-End 및 릴리스 심사](validation/FINAL_E2E_RELEASE_REVIEW_SERVER.md): Measurement #53과 지원 운영 범위
- [TCP/UDP 최초 실측 검증](validation/FINAL_TCP_UDP_VALIDATION_SERVER.md): 13세트 시점의 결과
- [TCP/UDP 최종 보완 검증](validation/FINAL_TCP_UDP_SUPPLEMENT_SERVER.md): 전체 28세트와 JITTER_HIGH
- [통합 준비·재현성 검증](validation/SERVER_RELEASE_READINESS.md)
- [대표 AI 사례](validation/ai_representative_cases.md)
- [CSV·JSON·스크린샷과 재현 스크립트](../reports/README.md)

## 릴리스와 제출 자료

- [릴리스 노트](release/RELEASE_NOTES.md), [기술적 한계](release/KNOWN_LIMITATIONS.md)
- [논문 PDF·LaTeX·독립 수치 검증](../paper/README.md)
- [발표 PPTX·CSV·스크린샷](../release/README.md)
- [v3.0.0-demo 당시의 패키지 기록](../release/archive/v3.0.0-demo/README.md)
- [프론트엔드 디자인 자료](../frontend/docs/README.md)

## 과거 이력

- [전체 개발·검증 보고서](history/REPORT_SERVER.md)
- [서버 이전 점검](history/PROJECT_RELOCATION_AUDIT_SERVER.md), [이전 후 복구](history/SERVER_RELOCATION_RECOVERY.md)
- [iperf3 도입 전 점검](history/IPERF3_SERVER_AUDIT.md)
- [홈 디렉터리 정리 기록](history/LOCAL_FILE_ORGANIZATION.md)
- [초기 실험 원문](../reports/historical/README.md)

2026-12-03에 루트와 reports/의 Markdown 문서를 용도별로 옮겼습니다. 과거 보고서의 날짜·IP·테스트 수·경로·Git 상태는 당시 기록입니다. 현재 위치는 이 색인을 따르고, 릴리스 당시 파일 목록과 SHA-256을 현재 폴더의 목록으로 해석하지 않습니다. 논문과 발표 자료는 자체 경로와 재현 구조를 유지합니다.

## 정리 검증 — 2026-12-03

- Backend 384개, Frontend 19개 테스트 통과. Backend는 운영 DB 대신 격리 SQLite를 사용했습니다.
- 상대 경로 링크와 분석 스크립트의 문서 참조를 수정하고, 논문 223개 체크섬 및 별도 복사본의 독립 수치 검증을 통과했습니다.
- 제품 코드·정책·실험 자료 등 558개 파일의 해시가 작업 전과 같으며 최종 PDF·PPTX도 변경하지 않았습니다.
- 기존 미추적 6개 파일은 운영 예제와 과거 패키지 메타데이터로 구분해 추적합니다. 실제 비밀 환경값 및 대표 인증정보 패턴 검사에서 탐지된 항목은 없었습니다.
- 서비스 재시작·배포·운영 DB 변경·새 실험·AI 호출은 수행하지 않았습니다. 제품 재빌드와 브라우저 검증은 이번 문서 정리 범위에 포함하지 않았습니다.
