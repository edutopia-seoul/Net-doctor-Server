# NetDoctor Server 최종 프로젝트 문서

## 승인된 릴리스

**v3.0.0-demo — 대학교 발표·시연 및 수동 통제 운영에 한정한 조건부 릴리스.** 장기간 무인 자동 운영은 지원 범위에서 제외한다. 최종 검증 기준은 #53, 제품 코드 b623821, 검증 HEAD f411323이다. 이후 최종 커밋은 문서/발표 자료만 포함하며 실제 커밋은 annotated tag의 `git rev-parse v3.0.0-demo^{commit}`로 식별한다. 원격 push는 이번에 하지 않는다.

릴리스 태그 v3.0.0-demo는 제출/배포 식별자다. 기존 OpenAPI info.version은0.2.1, Measurement schema_version은1.0이며 제품 코드를 동결해 이 식별자를 임의 변경하지 않았다. 사용자가 v1.0이라고 부르는 과거 Score의 실제 정책 문자열은 health-score-v1이다.

## 목적과 구현

실제 Agent 측정값을 중앙 서버에 보존하고, 정량 Rule·점수·LAB/OSI 관측·Local LLM 설명을 분리해 네트워크 상태를 이해하도록 한다. 실측을 생성하는 AI나 자동 복구 도구가 아니다. 구현·실측 검증된 범위는 Agent 등록/수신 인증·JSONB 저장·YAML Rule·Score v1/v1.1 보존·TCP/UDP 상세 계약·DNS 상세/독립 TCP Probe·L1L2 counter·LAB/계층 분석·AI v2 저장 및 Fallback·React History다.

```mermaid
flowchart LR
  A[SERVER-C Python Agent] -->|Schema1.0 + API key| B[FastAPI :8000]
  B --> D[(PostgreSQL JSONB)]
  B --> R[YAML Rule Engine]
  R --> S[Health Score v1.1]
  S --> C[첫 commit: 측정·Rule·Score]
  C --> E[실측·판정·한계 evidence context]
  D --> L[LAB / OSI 읽기 전용 엔진]
  L --> E
  E --> O[Host Ollama loopback]
  O --> V[AI 출력 검사 / 명시적 Fallback]
  V --> X[AI + v2 sidecar commit]
  D --> F[React/Nginx :3001]
  X --> F
```

Backend/Frontend는 Linux host network, PostgreSQL은 loopback5432 publish, Ollama는 Host loopback11434다. Host iperf3는 .3:5201의 비특권 systemd 서비스이며 .4 source만 필요한 TCP/UDP를 허용한다. Caddy는 포털 인증 뒤 Frontend를 연결하며 이 최종 패키지에 실제 인증 설정/비밀값은 넣지 않는다.

## 현재 실행 환경

| 소프트웨어 | 실제 확인 버전 |
|---|---|
| Ubuntu | 26.04.1 LTS (Resolute Raccoon) |
| Backend Python | 3.12.16 |
| fastapi | 0.116.1 |
| uvicorn | 0.35.0 |
| sqlalchemy | 2.0.43 |
| psycopg | 3.2.9 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.10.1 |
| PyYAML | 6.0.2 |
| httpx | 0.28.1 |
| pytest | 8.4.2 |
| PostgreSQL | 16.14 |
| react | 19.3.0 |
| react-dom | 19.3.0 |
| vite | 8.4.0 |
| tailwindcss | 4.3.3 |
| @visx/shape | 4.0.1-alpha.0 |
| motion | 13.4.4 |
| Ollama | 0.32.1 |
| iperf3 | iperf 3.20 (cJSON 1.7.15) |
| Nginx | nginx version: nginx/1.31.10 |
| Docker / Compose | Docker version 29.1.3, build 29.1.3-0ubuntu4.1 / Docker Compose version 2.40.3+ds1-0ubuntu1 |

Frontend builder Node22.23.5와 깨끗한 설치 재현은 직전 release-readiness 검증 기록이다. 이번에는 운영 환경을 재설치하거나 모델을 바꾸지 않았다. 상세 버전은 [릴리스 당시 버전 기록](../release/archive/v3.0.0-demo/final_release_versions.json)에 있다.

## API와 저장

모든 /api/v1/*는 X-NetDoctor-Key header 인증을 사용한다. 키를 URL·번들·스크린샷·Git에 넣지 않는다. 기존 Measurement schema_version1.0과 Optional metrics 확장을 유지한다.

| Method | 경로 | 역할 |
|---|---|---|
| GET | /health, /docs, /openapi.json | 상태·Swagger·공개계약. health만으로 DB/추론 성공을 뜻하지 않음 |
| POST | /api/v1/agents/register | 기존 Agent 등록/metadata·last_seen 갱신 |
| GET | /api/v1/agents, /api/v1/agents/{agent_id} | Agent 조회 |
| POST | /api/v1/measurements | Schema1.0 수신·저장·Rule/Score·동기 AI |
| GET | /api/v1/measurements, /api/v1/measurements/{id} | 목록/상세, 기존 null/부분 성공 보존 |
| GET | /api/v1/diagnoses, /api/v1/diagnoses/{id} | 저장 Rule/AI 및 새 sidecar 조회 |
| GET | /api/v1/measurements/{id}/health-score | 저장 정책 버전별 점수 |
| GET | /api/v1/agents/{agent_id}/history | timestamp 순 History |
| GET | /api/v1/measurements/{id}/performance | iperf-lab-v1 읽기 전용 평가 |
| GET | /api/v1/measurements/{id}/network-layers?policy_version=network-layer-v1.1 | L1/L2를 포함한 계층별 읽기 전용 분석 |
| POST | /api/v1/measurements/{id}/ai-analysis, /performance-analysis | 명시적 비저장 AI 설명. 동결 시연에서는 호출하지 않고 저장 #53 사용 |

network-layers의 query 생략 기본은 기존 network-layer-v1이며, v1.1 또는 Dashboard의 기본 선택을 명시해서 비교한다. 과거 측정에 새 링크/Probe/Resolver 값을 보충하지 않는다.

| 테이블 | 용도 |
|---|---|
| agents | 안정 agent_id, hostname/OS/version, last_seen, Interface/capability metadata |
| measurements | 서버 ID, Agent timestamp, target_profile/network/metrics/collector_status JSONB |
| rule_diagnoses | 측정별 severity/findings/triggered_rules |
| health_scores | measurement_id+score_version unique, 결과/감점/가중치/정책 snapshot·hash |
| ai_diagnoses | 기존 호환 AI 필드, available/error/model, measured_facts/가설/권고 |
| ai_explanations | 미래 업로드의 versioned v2 explanation JSONB; #53에서1행 자동 저장 |

측정·Rule·활성 Score를 먼저 commit하고 동기 AI 후 AI/sidecar를 두 번째 commit한다. AI 실패는 기존 측정 저장을 rollback하지 않는다. 단 응답 유실은 미저장이 아니며 서버는 멱등 재전송을 보장하지 않는다. LAB/OSI는 저장 원본에서 읽기 전용 계산하고 기존 Rule/Score/Guard를 수정하지 않는다.

## 알고리즘

Rule은 YAML 경계와 실제 측정 evidence로 여러 경고를 생성한다. Score는 5개 영역의 설명 가능한 감점과 유효 가중 평균이며 AI가 결정하지 않는다. v1.1은 일부 metric의 선형 감점, severity guard, coverage/low-sample·cause group을 제공한다. LAB은 목표 대비 receiver·지터·손실을 시험 자격과 함께 평가한다. OSI는 관측 계층과 실제 장애 위치를 분리한다. 상세 수식·threshold·순서는 release/presentation_server/ALGORITHM_EXPLANATION.md에 있다.

AI v2는 실측/설정/서버 계산/Rule/Score/LAB/계층/한계에 evidence_id를 붙이고 JSON Schema 출력·참조·문장·숫자·과대해석·위험 권고를 검사한다. 내부6필드 설명을 서버가 호환 필드와 explanation으로 조립한다. max2회/총AI120초/context8192/output420이며 실패는 available=false/source=deterministic_fallback으로 구분한다. 서버 facts·impact와 LLM 자유 서술 평가를 혼합하지 않는다.

## 검증 결과

Backend384/Frontend19 PASS. #53은9 Collector ok+DNS partial1, L1/L2 정상 관측, TShark26/Probe240·20연결성공, TCP5.065981Mbps/UDP2.001272Mbps·jitter0.056575ms·loss0%다. Score100/LOW_CONFIDENCE와L7WARNING을 동시에 보존했다. 새 AI는 실제 Ollama로58.639초/1시도, facts47개 일치지만 자유 서술/권고는 PARTIAL이다. 독립 Agent 원본은 직접 대조하지 않았으며 사용자 보고와 DB/API를 비교했다.

첫4조건20건, 정책 비교20건, 유선5건, 격리28세트 및 Rule140행을 원본·DB와 재대조했다. Listener 차이가 있는 두 세션의 통계는 분리한다. 140/140을 일반 정확도로 주장하지 않는다. 발표 자료와 출처·스크린샷 색인은 release/presentation_server/에 있다.

## 운영과 한계

설치는 SERVER_INSTALLATION_GUIDE.md, 시연·중지·백업은 SERVER_OPERATION_GUIDE.md, 지원 제외와 제한은 KNOWN_LIMITATIONS.md를 따른다. 멱등 저장/서버 전체 deadline/자동 복구 미구현을 수용하는 수동 운영만 승인됐다. 기존 데이터와 원본은 보존하며 최종 패키지는 DB dump·.env·개인 논문/Notebook·패킷 payload·모델 파일을 포함하지 않는다.
