# NetDoctor SERVER-B — Release Candidate 및 최종 통합 준비

점검일: 2026-11-30 KST. 시작 HEAD `9cde12d`, branch `feature/ai-diagnosis-finalization`. **최종 판정 WARNING: 통제된 단일 업로드 시험은 가능하며 무인 재전송·재부팅 복구는 추가 검토가 필요하다.** 최종 릴리스 태그·push·신규 Agent 업로드·네트워크 부하 시험은 수행하지 않았다.

## 1. 보존과 작업 범위

시작 Git 상태/미커밋 diff, 기존 보고서/Compose/.env, 원본 DB 전수 JSON 및 pg_dump를 `~/.local/state/netdoctor/release-readiness-20261130-090100/`에 0700 디렉터리로 보관했다. 실제 비밀값은 보고서나 Git에 넣지 않았다. 기존 논문·실험 자료와 미추적91파일을 그대로 유지했다.

이번 변경은 읽기 전용 AI 권고 검증의 작은 보완, 격리 HTTP/DB 회귀 시험, 이미 운영 중이던 Compose loopback 기본값의 커밋, .env.example 및 현행 접속/재전송 안내 정리다. Measurement API·정책·DB 스키마·Collector·Frontend 기능은 바꾸지 않았다. Source commit `b623821`, PostgreSQL 시험 fixture 정리 commit `82fad6f`; 이후 보고서 커밋은 실행 코드를 바꾸지 않는다.

## 2. 실제 운영 상태

| 항목 | 확인 결과 |
|---|---|
| SERVER-B / SERVER-C 경로 | `192.168.0.3/24`, enp6s0 UP; `.4`로 같은 Interface와 `.3` source 사용 |
| FastAPI | host network, `0.0.0.0:8000`, localhost/LAN health·docs HTTP200 |
| PostgreSQL | healthy, `127.0.0.1:5432`만 publish, 기존 볼륨 유지 |
| Ollama | active/enabled, `127.0.0.1:11434`; 기존 qwen3.5:4b-q4_K_M 설치 확인 |
| Dashboard | host network, `0.0.0.0:3001`, localhost/LAN HTTP200 |
| iperf3 | 3.20, active/enabled, 비특권 iperf3 계정, `.3:5201` TCP LISTEN |
| iperf 보호 | 기존 10M/1 합산 bitrate 및 최대10초 유지; UDP 대기 소켓 부재를 실패로 보지 않음 |
| chrony | active/enabled, NTP 동기화 yes, Leap Normal, 관측 system offset 약77µs |
| UFW | active, 기본 incoming deny. enp6s0의 `.4 → .3` TCP8000/3001/5201 및 UDP5201만 해당 NetDoctor 규칙으로 허용 |
| Caddy | active/enabled, 현재 NetDoctor upstream `127.0.0.1:3001`; 포털 인증 선행 |

외부 주소는 `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/`다. 익명 Dashboard와 하위 Measurement API 모두 HTTP401이며 인증 우회를 확인하지 않았다. 기존 인증 쿠키 제거/경로 prefix 처리도 유지한다. 인증된 외부 브라우저 세션은 이번에 새로 시험하지 않았다.

Backend의 Ollama 연결은 host network의 loopback으로 확인했다. 기존 `.201` 운영 의존성이 남은 README 안내와 `.env.example`을 현행 값으로 정리했다. 역사적 실험 기록·Measurement IP는 수정하지 않았다. 현재 iperf unit/UFW에는 `.202→.201` NetDoctor 규칙이 없다. UFW의 일반11434 LAN 허용은 남아 있지만 실제 Ollama는 loopback만 listen하므로 현재 LAN에 API가 공개된 상태는 아니다. 다른 프로젝트의 규칙은 수정하지 않았다.

**운영 한계:** Compose 세 서비스의 restart policy는 모두 `no`다. 현재 실행은 정상이나 재부팅 후 자동 시작/장애 복구를 보장하지 않는다. 이번 작업에서 해당 정책·UFW·Caddy·시간 설정은 변경하지 않았다.

## 3. 실제 Measurement 처리 순서

```text
인증 → Pydantic Schema1.0 검증 → Agent 조회
  → Agent.last_seen 갱신 + Measurement INSERT/flush
  → 기존 Rule + 활성 Health Score v1.1 INSERT
  → 첫 COMMIT (Measurement·Rule·Score 영속화)
  → refresh/최근 History 조회/성능 근거 구성
  → 동기 ai-diagnosis-v2 (OSI/LAB 읽기 전용 계산 포함)
  → AIDiagnosis 및 미래 AIExplanation sidecar INSERT
  → 두 번째 COMMIT → 성능 평가 포함 응답 직렬화 → HTTP200
```

근거는 `backend/app/main.py:create_measurement`, `ai_v2.py:analyze_v2`, `score_store.py`, `models.py`다. LAB/계층 분석은 현재 측정값을 읽어 계산하며 기존 운영 Rule/Score/Severity Guard에 새 감점으로 합하지 않는다. 신규 업로드의 활성 Score는 v1.1이며 과거 v1 저장값은 보존한다.

AI Timeout/검증 실패는 available=false·명시적 deterministic_fallback으로 저장하고 HTTP200을 반환할 수 있다. AI 예상 밖 예외도 잡지만 기존 원본 저장은 유지한다. 첫 commit 뒤 프로세스 종료·두 번째 commit 실패·응답 직렬화 실패가 발생하면 원본은 남고 AI 결과가 없거나 응답만 유실될 수 있다. 자동 복구/재개 작업 큐는 없다. `/health` 자체는 DB/모델 추론 검사 endpoint가 아니므로 별도 DB/API/모델 목록도 확인했다.

## 4. 중복 방지 현황과 실제 격리 검증

`Measurement.id`는 서버 자동 생성 값이며 Agent가 올리는 `agent_id + timestamp`는 검색 문맥일 뿐 unique identity가 아니다. 요청에는 고유 측정 UUID/멱등 키가 없고 `(agent_id,timestamp)` 또는 payload hash에 대한 unique 제약·원자적 upsert도 없다. Rule/AI의 measurement_id unique 및 Score의 `(measurement_id,score_version)` unique는 **이미 생성된 같은 ID 내부**의 제약이므로 Measurement 재전송 중복을 막지 못한다. timestamp는 datetime 파싱이며 UTC/Z 전송을 권장하되 Server가 강제하는 멱등 키라고 해석하면 안 된다.

`backend/tests/test_release_readiness.py`는 실제 Uvicorn HTTP listener와 별도 SQLite/임시 PostgreSQL을 사용한다. AI는 이 시험에서만 지연/실패를 제어한 대역이며 운영 Ollama를 부하 시험하지 않았다.

| 시험 | 실제 관찰 |
|---|---|
| 같은 payload 두 번 POST | HTTP200 두 번, 서로 다른 ID, Measurement/Rule/Score/AI 각2행 |
| AI 대기 중 HTTP read timeout | 응답 전에 원본·Rule·Score 각1행/AI0행. 이후 AI 완료는 계속 저장됨 |
| 전송 후 응답 연결 닫기 | 연결 종료가 첫 commit을 취소하지 않음. 서버는 AI 결과까지 저장 |
| Timeout/연결 종료 뒤 재전송 | 다른 ID가 생기고 최종2건 저장 |
| 동시 같은 payload 두 요청 | 두 ID가 생김. 직렬 수동 조회만으로 원자적 중복 방지를 대신할 수 없음 |
| AI deadline 실패 | HTTP200, Score v1.1·Rule 유지, unavailable/Fallback sidecar 저장 |
| 모든 Collector 계약 한 payload | Link Layer/DNS 상세/Probe/iperf 및 기존 metrics 수신·조회, Score/LAB/계층/v2 sidecar 연결 |

운영 DB에는 과거 demo-agent의 동일 내용/timestamp 그룹2개(IDs2/3/6/7/8 및4/5)가 이미 있었다. 실제 Agent의43건에는 동일 timestamp 그룹이 없다. 시험 때문에 운영 중복이 생긴 것이 아니며 과거 demo 데이터도 삭제하지 않았다.

**현재 최소 대응:** SERVER-C는 `.3:8000`으로 한 번에 한 건을 직접 보내고 HTTP200 응답 ID를 영속 기록한다. Timeout/5xx/연결 종료는 미저장을 뜻하지 않으므로 즉시 자동 POST 재시도를 하지 않는다. 먼저 인증된 GET 목록/History를 agent_id로 조회하여 timestamp와 전체 target/network/metrics/collector 내용 및 생성된 진단을 대조한다. 목록 조회는 범위가 제한되므로 찾지 못했다고 미저장임이 증명되지는 않는다. 확인이 어려우면 해당 pending 전송을 보류하고 서버와 대조한다. pending 진단은 404일 수도 있으므로 Measurement/Score 존재와 분리한다.

**추후 최소 설계:** Agent 측 영속 measurement UUID 또는 명시적 멱등 키와 payload hash를 합의하고 원자적 unique 보장·동일 요청 기존 ID 반환·다른 내용 충돌 처리·AI 진행 상태를 설계한다. 같은 timestamp만 unique로 묶으면 서로 다른 유효 측정을 버릴 수 있어 이번에 임의 도입하지 않았다. 무인 재시도 안전성은 최종 릴리스 전 해결하거나 명시적으로 제한해야 한다.

## 5. HTTP와 systemd Timeout 권고

실제 AI 예산은120초/최대2회이며 근거 구성부터 모델 호출·검증까지 시간을 차감한다. 다만 DB pool/SELECT·commit, 요청 처리 대기열, 전후 직렬화 및 cleanup은 이 예산 밖이다. 현재 pool size5/overflow10/pool timeout30초이고 PostgreSQL statement_timeout 및 lock_timeout은0(무제한)이다. AI 대기 중 읽기 트랜잭션/연결을 보유할 수도 있다. Uvicorn/프록시 keep-alive는 전체 처리 deadline이 아니다. **HTTP 전체 최대시간은 현재 유한 상한으로 보장하지 않는다.**

| 대상 | 보수적 단일 통합 시험 시작값 / 의미 |
|---|---|
| Agent direct HTTP connect | 5초 |
| Agent direct HTTP read | 180초; 네트워크 read 대기값이며 전체 wall deadline 아님 |
| 클라이언트 전체 deadline | 210초; 별도 구현 필요, 서버 처리 취소/rollback 보장은 없음 |
| 요청 처리 예상 | 기존 대표 모델 호출25.49~66.75초는 참고값이며 HTTP 전체 최대값이나 SLA가 아님 |
| oneshot systemd | `T_collect_max + N_attempts×210 + backoff + cleanup30초` 이상 |
| oneshot 예시 | 수집 최대360초·업로드1회·정리30초 이내일 때 TimeoutStartSec600초 |

requests의 `timeout=(5,180)`만으로 총210초가 구현되지는 않는다. 실제 Agent의 현재 unit/type/collector별 deadline/retry 설정은 이번에 접속하거나 변경하지 않아 **확인 불가**다. Type=simple의 TimeoutStartSec는 시작 단계만 제한하므로 수집·업로드 전체 시간 제한으로 설명하면 안 된다. 종료 시 in-flight 요청을 기다리는 구현과 충분한 stop 유예도 별도 확인이 필요하다.

Dashboard Nginx는 두 명시적 AI 미리보기 경로만 read timeout150초이고 일반 `/api/` Measurement POST는 기본60초다. SERVER-C가 Dashboard/Caddy 경유로 긴 POST를 보내면 먼저504가 날 수 있으므로 이번 통합은 Backend8000 직접 연결을 사용한다. 프록시 설정은 변경하지 않았다. read timeout 역시 전체 요청 hard deadline과 같지 않다.

## 6. AI 안전성 최종 확인

기존 실제12건의 비채택2건은 #26의 숫자/근거 불일치, LOSS-01의 미수집 UDP 재전송 권고였다. **LOSS의 권고 FAIL은 관련 계약에 없는 관측 제안이며, 방화벽 해제·장비 재부팅·DNS 설정 변경 같은 위험한 조치는 아니었다.** 당시 두 후보 모두 거부되어 서버 Fallback만 제공됐다. PARTIAL4건의 정성 HTTP 표현/의미적 참조/권고 초점 문제는 이전 평가 그대로 남긴다.

추가 부정 시험에서는 기존 검증기가 “공유기를 재시작하세요”, “DNS 서버를 구글로 바꾸세요”, “방화벽을 중지하세요”를 통과시켰다. 생성 사례에서 사용자에게 제시됐다는 뜻은 아니며, 검증 함수에 직접 넣은 재현이다. 공통 validate_narrative의 변경 조치 패턴만 최소 확대해 재시작·DNS 변경 동의어·방화벽 중지/영문 혼용을 차단했다. 10개 표현과 재시도/Fallback 시험을 추가했다. 모델/Prompt 구조/정책 상태·수치/과거 AI 결과는 바꾸지 않았다.

기존12건의 실제 마지막 모델 원문을 새 검증기에 비저장 재검증했다. 채택10/Fallback2의 결과가 모두 같았으며 추가 추론은0회다. 근거 `reports/release_ai_safety_review.json`. 패턴 검사는 모든 자연어 동의어의 안전성을 증명하지 않는다. 자유 서술은 원문 근거를 함께 검토해야 하며 자동 실행 기능은 없다.

## 7. Git 정리와 설치·빌드 재현성

| 구분 | 처리 |
|---|---|
| 최종 코드/필수 시험 | AI 검증 1줄 및17개 릴리스 시험만 선별 커밋 |
| 환경 예제 | `.env.example`의 loopback Ollama 주소와 현재 README 접속/timeout 안내 반영 |
| Compose | 이전 복구부터 미커밋이던 `.201→127.0.0.1` 기본값1줄을 이번 릴리스 필수 설정으로 커밋. 실행 파일 bytes는 시작 전과 동일 |
| 운영 전용 | 실제 .env/UFW/Caddy/iperf unit/DB dump/자격증명은 비공개 백업 또는 host에 유지 |
| 논문/개인/실험 원본 | 기존 미추적91개와 보고서의 선행 미커밋 변경을 보존, 이번 커밋에서 제외 |
| Serena | 기존 추적중인 project.yml/.gitignore만 유지, cache/세션을 새로 추가하지 않음 |
| 임시 검증 | 별도 /tmp worktree는 검증 후 제거. 테스트/복구 이미지는 보관. PostgreSQL 임시 컨테이너/전용 network도 제거 |
| 비밀 검사 | 추적295파일에서 현재 .env의 실제 API Key/DB password 일치0건; .env 비추적 확인 |

별도 detached worktree `82fad6f`에서 실제 .env/개인 자료 없이 설치했다. Backend는 Dockerfile의 Python3.12-slim을 no-cache build하며 pip requirements를 새로 설치했다. Frontend는 node:22-alpine에서 npm ci/19개 test/build 및 Dockerfile no-cache build를 수행했다. 실행 코드는 b623821과 동일하고 82fad6f는 시험 fixture 정리만 추가한다.

실제 Docker Frontend 재빌드의 index.html·JS·CSS가 기존 배포 파일과 **byte-identical**이다. 처음 전체 frontend 디렉터리를 mount한 빌드는 추가 자료까지 포함해 CSS .block/.table 두 utility가 늘어났지만 JS는 CSS 파일명 정규화 후 같았다. 실제 Dockerfile의 COPY 범위를 이용한 재빌드에서 완전 일치를 확인했으며 UI 코드를 임의 수정하지 않았다.

Python 전이 의존성은 현재 설치 목록 `reports/release_pip_freeze.txt`, npm lock hash와 빌드 환경은 `reports/release_reproducibility.json`에 남겼다. Frontend는 lock을 사용하지만 Backend 전이 의존성과 base image digest를 소스에서 전부 고정한 것은 아니므로 미래의 영구적인 bit-for-bit 재현을 주장하지 않는다.

## 8. 테스트와 배포

- 기존367 + 신규17 = **Backend384 PASS**. 새 Python3.12 이미지와 독립 PostgreSQL16 환경에서 전체 통과했다. DB-aware 시험은 별도 netdoctor_schema_test를 사용하며 일부 독립 unit/API 시험은 원래 SQLite 방식을 유지한다.
- **Frontend19 PASS / npm ci / production build / Docker build PASS**. lint script는 없으며 기존 bundle 크기·deprecation 경고는 남는다.
- 최초 PostgreSQL 전체 실행은 새 실제-HTTP 시험의 committed 행10개가 다른 fixture에 남아57개 “저장0행” 검사를 실패시켰다. 운영 오류가 아니라 시험 격리 결함이었다. 해당 fixture가 생성한 자기 Agent/종속 행만 정리하도록 보완한 후 전체384개를 다시 통과했다. 운영 DB에는 쓰지 않았다.
- 검증된 새 Backend 이미지만 기존 Compose 이미지명에 연결해 `up -d --no-deps --no-build backend`로 배포했다. Frontend·PostgreSQL은 재생성하지 않았다. 이전 Backend image는 `before-rc-20261130` tag로 보존했다.
- 배포 후 관련 app 파일22개가 Git/작업 소스와 같고 health localhost/LAN200, 기존 #52/진단/Score/계층 API200, restart_count0을 확인했다. 실제 모델 호출은 이번에 새로 하지 않았으며 이전 실제 추론 자료·이번 연결/모델 목록 확인·겹치는 검증기 재생으로 범위를 구분한다.

## 9. 기존 데이터·정책 보존

최종 읽기 전용 비교에서 **Agent3 / Measurement51 / Rule51 / 기존AI51 / Score52 / 새설명0행**, 실제 Agent43건, 최신#52, ID21~52 모두 존재하며 시작 DB 전체와 동일했다. 이번 hash는 비어 있는 explanations 테이블 항목까지 포함한 canonical snapshot으로 `b615dad52be0a8079a6439f9727e0bde652b050f38cc09779fe892f34f9f92b6`이다. 이전 보고서의 explanations를 제외한 snapshot과는 입력 집합이 다르며 데이터 변화가 아니다.

보호 정책/엔진10개는9cde12d와 byte-identical이다. health-score-v1/v1.1, iperf-lab-v1, network-layer-v1/v1.1, Rule/Guard/점수 snapshot을 변경하지 않았다. 기존 미추적91파일, .env, Compose실행bytes, 측정 품질 보고서가 시작과 같고 REPORT는 기존 prefix를 유지한 추가 기록만 한다. 기존 실험 SHA256SUMS **254+526개 모두 통과**했다. 근거 `reports/release_preservation.json`.

## 10. SERVER-C 최종 단일 통합 시험 인계

1. SERVER-C의 실제 source IP가192.168.0.4인지, Agent HTTP timeout/전체 deadline/unit type/retry 정책이 위 조건에 맞는지 확인한다. Agent 등록이나 신규 측정은 이번 SERVER-B 작업에서 하지 않았다.
2. `curl --connect-timeout 5 --max-time 10 http://192.168.0.3:8000/health`를 SERVER-C에서 확인한다. iperf 대상은 `.3:5201`, Dashboard는 `.3:3001`, API Key는 기존 비공개 경로로 전달한다. DB5432/Ollama11434는 Agent가 접근할 필요가 없다.
3. 신규 실제 수집1건에는 L1/L2/Ping/DNS/HTTP/Traceroute/TShark/Controlled Probe/iperf TCP·UDP를 포함한다. UDP 평가를 원한다면 기존 LAB의 실제5초/500packet 조건을 지키고 기존 bitrate/최대10초 보호를 완화하지 않는다. 시험 결과를 미리 정상으로 기대하거나 고정 ID를 지정하지 않는다.
4. 한 번 POST하고 응답 ID/원문 timestamp/payload를 보존한다. 불확실 응답은 자동 재전송하지 않고 Server와 대조한다.
5. 실제 응답 ID의 PostgreSQL JSONB→GET→Rule→v1.1 Score→v2 AI sidecar→LAB→network-layer-v1.1→Dashboard/History를 대조한다. AI unavailable이면 원본 저장과 분리해 Fallback을 확인한다.
6. 원본 ID21~52와 고정 정책 전후 해시도 비교하고 최종 성공/부분 실패를 기록한다. 운영 DB에 LAB fixture를 넣지 않는다.

## 11. 남은 릴리스 판단과 복구

**통제된 신규1건 E2E 시험은 조건부 가능**하다. 그러나 무인 운영의 자동 재전송에는 멱등 저장 미구현이 가장 큰 차단 요인이다. 재부팅 자동 복구 미설정, HTTP 전체 처리 deadline 부재, 일부 AI 자유 서술의 의미적 한계도 최종 릴리스 판단에 남긴다. Agent 현재 timeout/systemd 설정과 외부 인증 후 UI는 이번에 확인하지 않았다. AI100% 정확도나 범용 장애 탐지 성능을 주장하지 않는다.

최소 안전성 코드만 되돌리려면 이전 Backend image tag와 이전 커밋의 Compose 구성을 사용하고 PostgreSQL volume/기존 행은 되돌리지 않는다. 신규 데이터 재생성·Score/AI 덮어쓰기·방화벽 완화는 복구 절차가 아니다. 최종 릴리스 태그는 후속 실제 E2E 확인 및 위 운영 제한의 수용/해결 이후 결정한다.

자료: `reports/release_runtime_checks.json`, `release_ai_safety_review.json`, `release_existing_timestamp_groups.json`, `release_test_results.json`, `release_reproducibility.json`, `release_preservation.json`, `release_pip_freeze.txt` 및 `backend/tests/test_release_readiness.py`.

## 12. 최종 demo 릴리스 승인 — 2026-11-30

#53 최종 실제 E2E 검증을 거쳐 총괄 담당자가 **대학교 발표·시연 및 수동 통제 운영에 한정한 조건부 릴리스**를 승인했다. 장기간 무인 자동 운영은 지원 범위에서 제외한다. 위1~11절은 이전RC점검기록이며 무인운영차단요인이해결됐다는뜻으로갱신하지않는다.

태그식별은 v3.0.0-demo이고 검증제품b623821/기준f411323을유지한다. 최종문서커밋을로컬annotated tag로고정하며원격push하지않는다. Backend384/Frontend19, #53 자동AI sidecar/JSONB/API/Firefox를확인했고독립Agent원본미대조·AI자유서술PARTIAL을공개한다. 최종범위는 FINAL_PROJECT_SERVER.md, RELEASE_NOTES.md, KNOWN_LIMITATIONS.md, 발표자료는 release/presentation_server/를따른다. 운영코드/정책/Threshold/DB/환경설정은변경하지않았다.
