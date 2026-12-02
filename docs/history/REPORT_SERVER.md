# NetDoctor Server 개발 보고서

초기 작성: 2026-09-28 · 최종 갱신/검증: 2026-10-04 (Asia/Seoul). 초기 자동화 테스트의 Fixture와19~24절의 실제 Agent 데이터를 구별한다. v2/v2.1 점수 검증은 실제 Measurement ID21~40만 사용했다. v2.1 정책과 운영 배포 검증은24절, 기존 Bklit 개편 기록은25절에 보존한다.

## 1. 담당 역할

별도 Ubuntu Agent가 전송하는 Measurement JSON을 인증·검증·저장하고, Rule Engine을 먼저 실행한 뒤 Ollama AI 분석을 저장한다. 조회 API와 React Dashboard를 제공한다.

## 2. 초기 시스템 환경

| 항목 | 조사 결과 |
| --- | --- |
| OS | Ubuntu 26.04.1 LTS. 지시서의 24.04와 실제 설치 버전이 다름 |
| CPU / RAM | Intel Core i7-9700 8 cores / 15 GiB, swap 4 GiB |
| GPU | GeForce GTX 1650. `nvidia-smi`는 NVML driver/library mismatch로 실패 |
| Docker / Compose | Docker 29.1.3 / Compose 2.40.3 |
| 언어 도구 | Host Python 3.14.4, backend image Python 3.12, Node.js 22.22.1 |
| 기존 포트 | 3000은 LivLab UI가 사용. 8000·3001·5432는 초기 미사용 |
| 기존 Container | LivLab, KBAI, Minecraft 관련 Container가 실행 중. 변경하지 않음 |
| PostgreSQL / Ollama | Host PostgreSQL 없음. Host Ollama 서비스 실행 중 |
| 네트워크 | 서버 사설 IP `192.168.0.201`; Ollama는 이 IP의 11434번에 바인딩 |

## 3. 설치한 소프트웨어

| 이름·버전 | 목적 |
| --- | --- |
| PostgreSQL 16.14 (Docker) | Agent·Measurement·Diagnosis 영속 저장 |
| FastAPI 0.116.1 / SQLAlchemy 2.0.43 / Pydantic 2.x | API·DB·입력/AI 출력 검증 |
| React 19.3.0 / Vite 8.3.1 / Nginx 1.31.6 | Dashboard 빌드와 HTTP 제공 |
| Ollama client 0.32.1 (기존 Host) / `qwen3.5:4b-q4_K_M` | 로컬 AI 분석 |

Ollama는 기존 Host 설치를 재사용한다. GPU 드라이버 문제와 기존 서비스 상태를 고려해 새 Ollama Container는 만들지 않았다.

## 4. 구현 구조

```text
Ubuntu Agent --REST + X-NetDoctor-Key--> FastAPI :8000
                                          |--> PostgreSQL 16 (host 127.0.0.1:5432)
                                          |--> YAML Rule Engine
                                          |--> Host Ollama :11434
React/Nginx :3001 --/api proxy----------> FastAPI
```

Backend와 Frontend Container는 이 호스트에서 Ollama 및 서로에 접근할 수 있도록 host network를 사용한다. PostgreSQL만 Docker bridge에 두고 `127.0.0.1:5432`로 제한했다.

## 5. 생성/수정한 주요 파일

- `docker-compose.yml`: PostgreSQL·Backend·Frontend와 영속 volume.
- `.env.example`, `.env`, `.gitignore`: 설정 예시, 실제 비밀값, Git 제외 규칙.
- `backend/app/main.py`: 등록·측정·진단·이력 API와 AI fallback.
- `backend/app/schemas.py`: Agent/Measurement 요청과 조회 응답 schema.
- `backend/app/models.py`, `db.py`: SQLAlchemy Table과 DB 연결.
- `backend/app/rule_engine.py`, `rules.yaml`: 다중 규칙, threshold, evidence.
- `backend/app/ai.py`: Ollama 호출, JSON/Pydantic 검증, 서버 측 measured facts 고정.
- `frontend/src/main.jsx`, `styles.css`: 4개 Dashboard 화면.
- `backend/tests/`: API·Rule 자동 테스트와 6개 Measurement fixture.

## 6. 실행한 주요 명령어

```bash
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
npm --prefix frontend run build
docker compose restart postgres
```

새 설치 시 `.env.example`을 `.env`로 복사하고 PostgreSQL 비밀번호와 Agent API key를 고유한 무작위 값으로 바꾼다. 현재 배포에는 이미 무작위 값이 설정돼 있으며 보고서에는 기록하지 않는다.

## 7. 설정 변경 사항

작업 위치는 기존 빈 저장소 `/home/ikeawolf/net-proj-server/NetDoctor-Server`다. `/opt` 권한 변경 없이 프로젝트를 격리했다. Caddy, 기존 Docker 서비스, 방화벽, 공유기 설정은 변경하지 않았다. 3000 충돌을 피해 Dashboard는 3001을 사용한다. 기존 호스트 Ollama의 LAN 바인딩과 Docker bridge 연결 문제로 Backend/Frontend를 host network로 실행한다. PostgreSQL은 외부에 공개하지 않는다.

## 8. Database 구조

| Table | 내용 |
| --- | --- |
| `agents` | 안정적 agent_id, hostname, 버전, 최근 수신, interface/capability metadata |
| `measurements` | 수집 시각, target/network, metrics, collector status |
| `rule_diagnoses` | measurement별 severity, 발동 규칙, 근거 값 |
| `ai_diagnoses` | AI 사용 가능 여부, 원인, confidence, 사실·규칙·가설·권고, model |

JSON 필드는 PostgreSQL JSONB이며 `postgres_data` Docker volume에 영속화된다.

## 9. Rule Engine

| Rule | 기준 (`rules.yaml`) |
| --- | --- |
| GATEWAY_UNREACHABLE / INTERNET_UNREACHABLE | 해당 ping loss 100% |
| LOCAL_PACKET_LOSS / EXTERNAL_PACKET_LOSS | 해당 ping loss 3% 이상 |
| LOCAL_HIGH_LATENCY / EXTERNAL_HIGH_LATENCY | gateway RTT 20 ms 초과 / internet RTT 150 ms 초과 |
| DNS_DELAY | DNS 응답 300 ms 초과 |
| TCP_RETRANSMISSION_HIGH | 재전송률 5% 이상 |
| HTTP_SERVER_RESPONSE_DELAY | TTFB 800 ms 초과 |
| INSUFFICIENT_DATA | 사용 가능한 주요 측정값이 없음 |

여러 규칙을 동시에 발동할 수 있다. 각 finding에 판단에 사용한 실제 수치를 기록한다.

## 10. AI 구성

- 모델: Host Ollama의 `qwen3.5:4b-q4_K_M`.
- 입력: 현재 구조화 Measurement, Rule Engine 결과, 최근 최대 4개 이전 측정의 주요 metrics.
- Prompt: 측정값 발명 금지, 사실·Rule finding·가설 구분, 근거 부족 시 추가 측정 요구. 사용자용 서술은 한글로 요청하고 JSON 키·enum·측정 수치는 변경하지 않는다. 실제 통합에서 traceroute timeout 오인과 출력 잘림이 발견되어 AI 입력은 hop 배열을 제외한 요약으로 줄이고, 서술의 숫자·IP 오인과 DNS 지연 오판을 금지했다.
- 출력: JSON format + Pydantic schema. Severity는 normal/warning/critical, confidence는 LOW/MEDIUM/HIGH만 허용.
- Qwen의 thinking 지연을 줄이기 위해 `think=false`, `num_predict=320`, timeout 120초 사용.
- 모델이 보낸 `measured_facts`와 `rule_findings`는 저장 직전 서버가 실제 Measurement와 Rule 결과로 덮어쓴다. `primary_cause`도 발동 규칙을 근거로 한 관측 문제로 고정한다. AI 가설은 별도 필드에만 표시하고, 무의미한 목록 항목과 숫자가 들어간 AI 자유 서술 항목은 제외한다.
- AI 연결·시간 초과·잘못된 JSON이 발생해도 Rule Diagnosis를 유지하고 `available=false`를 저장한다.

## 11. API

| Method | Endpoint | 역할 |
| --- | --- | --- |
| GET | `/health` | 서비스 상태 |
| POST | `/api/v1/agents/register` | Agent 등록/갱신 |
| GET | `/api/v1/agents`, `/api/v1/agents/{agent_id}` | Agent 조회 |
| POST | `/api/v1/measurements` | Measurement 저장 → Rule → AI |
| GET | `/api/v1/measurements`, `/api/v1/measurements/{id}` | 측정 조회 |
| GET | `/api/v1/diagnoses`, `/api/v1/diagnoses/{id}` | 진단 조회 |
| GET | `/api/v1/agents/{agent_id}/history` | Agent 시간별 이력 |

`/api/v1/*`에는 `X-NetDoctor-Key`가 필요하다. Swagger는 `/docs`.

## 12. Dashboard

React 한글 탭 4개: 개요(Agent 온라인/오프라인·최신 심각도·주요 지표·최근 진단), 측정 상세(측정값·수집기 상태·규칙 근거), AI 진단(관측 문제·심각도·신뢰도·사실·규칙·가설·영향·권고·추가 확인), 이력(RTT·손실률·DNS·TCP 재전송·HTTP 첫 응답 그래프). 사실과 가설은 다른 제목/영역에 표시한다. API 키는 화면에서 입력하며 JS bundle에 포함하지 않는다. 기존 영문 규칙 코드/근거와 주요 수집기 상태는 화면에서 한글로 표시한다. 새 AI 서술은 프롬프트에서 한글을 요청하며 기존 저장된 AI 자유 서술은 자동 번역하지 않는다. 외부 Caddy 경로는 사용자가 설정한 `https://ikeawolf.duckdns.org:51739/NetDoctorServer/`이다. Caddy 설정은 이 작업에서 변경하지 않았다.

## 13. 테스트

| 목적 | 입력 | 예상 결과 | 실제 결과 |
| --- | --- | --- | --- |
| 인증 | Header 없음/틀린 값 | 401 | 401, 성공 |
| Agent 등록 | demo-agent 정보 | 200 및 저장 | 200, 성공 |
| 정상 측정 | `normal.json` | 저장, Rule 정상 | 성공 |
| 일부 null/Collector 실패 | `gateway_failure.json` | 저장 및 gateway 장애 | 성공 |
| 잘못된 schema | version 2.0 | 422 | 422, 성공 |
| Rule 10종/다중 발동 | 각 fixture와 threshold 입력 | 규칙·근거 일치 | pytest 성공 |
| AI 정상 응답 | Ollama + `dns_delay.json` | 구조화 결과 저장 | measurement #9, `available=true`, MEDIUM |
| AI 근거 고정 | 가짜 measured fact를 내는 mock | 서버가 실제 값으로 교체 | pytest 성공 |
| 한글 AI 응답 | 실제 Ollama + `normal.json` | 구조화된 한글 진단 | `available=true`, 주요 원인 한글, 성공 |
| 정상 결과의 null 서술 | `primary_cause=null`, `impact=null` mock | 한글 기본 문구로 구조화 결과 유지 | pytest 성공 |
| AI 장애 | 연결 거절/timeout 및 mock | Rule 유지, `available=false` | 성공 |
| PostgreSQL 영속성 | Container restart 후 #9 조회 | 기존 데이터 유지 | 200, 성공 |
| DB 백업 | `pg_dump` 출력 스트림 | SQL dump 생성 가능 | 20,307 bytes, 성공 |
| 공개 UI 경계 | Frontend 3001 / API proxy | 200 / 인증 401 | 성공 |
| 한글 UI 배포 | 로컬 HTML/JS 및 외부 Caddy 경로 | 한글 번들 제공, 인증 유지 | 로컬 200·한글 문자열 확인, 외부 무인증 401 |

`PYTHONPATH=backend .venv/bin/pytest -q backend/tests`: **15 passed**. Frontend `npm run build`: 성공. Swagger `/docs`: HTTP 200. 한글 UI는 로컬 정적 자산으로 검증했고, 외부 경로는 Caddy 인증 때문에 무인증 응답 401까지 확인했다. 실제 Agent 최초 통합은 21절, 최종 4종 실험은 22절에 기록했다. 인증 후 브라우저 시각 캡처는 아직 수행하지 않았다.

## 14. 발생한 문제와 해결 과정

1. 초기 local SQLite 검증에서 JSON dict 저장 오류가 발생했다. SQLAlchemy JSON 타입에 PostgreSQL JSONB variant를 적용했다.
2. 초기 Frontend `build` 명령이 개발 서버를 실행했다. `vite build`로 수정했다.
3. 검증용 Uvicorn이 8000 포트를 점유해 첫 Compose 기동이 실패했다. 검증 프로세스 종료 후 재기동했다.
4. Container 내부 Rule 파일 경로가 달라 500이 발생했다. 모듈 위치 기준으로 설정 파일을 찾도록 수정했다.
5. Docker bridge에서 Host Ollama 연결이 timeout이었고 Frontend reverse proxy도 실패했다. Backend/Frontend host network로 조정해 둘 다 200 확인했다.
6. Qwen thinking으로 90초 timeout, 낮은 출력 제한으로 JSON 잘림, 일부 응답의 타입 불일치가 발생했다. thinking 비활성화·출력 길이 조정·문자열 정규화로 실제 AI 저장에 성공했다.
7. 초기 Dashboard key가 JS build에 포함되는 문제가 있었다. 키 입력 방식으로 바꾸고 기존 테스트 DB 비밀번호를 갱신했다. `.env` 권한은 600이다.
8. 한글 AI 요청의 정상 측정 결과에서 Ollama가 `primary_cause`와 `impact`를 `null`로 반환해 Pydantic 검증이 실패했다. 비어 있는 서술에 한글 기본 문구를 적용하고 회귀 테스트를 추가했다. 이후 실제 Ollama에서 한글 구조화 응답을 확인했다.

## 15. 최종 동작 상태

완성: Compose 3서비스 실행, FastAPI health/Swagger, PostgreSQL 저장·재시작 후 유지, Agent/Measurement API, Rule Engine, 실제 Ollama AI, AI fallback, 한글 4개 Dashboard 화면, History API/차트, README/테스트/보고서.

부분 확인: 실제 Agent의 초기 11건(21절)에 이어 4종 실험 20건(ID 21~40)의 DB·Rule·AI·History와 Dashboard 데이터 공급을 검증했다(22절). Dashboard 정적 자산과 API proxy는 HTTP 경계에서 검증했으나 Caddy 인증 후 실제 브라우저 시각 캡처는 미실시. AI 실측 사실은 정확하지만 자유 서술 일부는 근거가 약해 발표 시 한계로 설명한다. 오래된 테스트 Agent의 AI 서술은 영문으로 남을 수 있고 Ollama 동시 요청 과부하 방지는 아직 구현하지 않았다.

미구현: 별도 Ollama Container는 의도적으로 생략하고 기존 Host Ollama를 사용한다.

## 16. 남은 작업

실제 Agent 연결과 Normal/Latency/Loss/Mixed 4종 실험은 완료했다(21~22절). 다음은 발표 전 Dashboard의 인증 후 실제 브라우저 캡처, Agent 측 원시 DNS `0 ms` parser 근거 확인, AI 자유 서술의 근거 부족 사례를 발표에서 명시하는 일이다. LAN 밖에서 사용할 경우 API TLS/접근 제어를 별도 구성해야 한다.

## 17. 발표/PPT용 핵심 내용

- 서버는 Agent 실측 JSON을 저장한 후 규칙과 AI를 순서대로 실행한다.
- 기술: FastAPI, PostgreSQL JSONB, YAML Rule Engine, Ollama Qwen3.5 4B, React.
- Rule Engine은 threshold에 따라 재현 가능한 결과와 수치 근거를 낸다.
- AI는 측정·규칙·이력을 종합해 가설과 해결 권고를 작성한다. 측정 사실은 서버가 원본 값으로 고정한다.
- 대표 시연: 최종 4종 실험 #22(정상), #26(지연), #31(손실), #36(혼합)의 실측값→Rule→AI 흐름. 지연 조건 Internet RTT는 정상 2.827 ms에서 203.120 ms로, 손실 조건 TCP 재전송률은 0%에서 4.292%로 증가했다. AI 장애에도 Rule 결과가 남는다.
- 화면: Overview → Measurement Detail → AI Diagnosis → History.

## 18. 발표용 캡처 목록

1. `docker compose ps` (PostgreSQL healthy 포함)
2. Swagger `/docs`
3. Dashboard Overview
4. Measurement Detail의 수치·Collector 상태·Rule evidence
5. AI Diagnosis의 measured facts/rule findings/hypotheses 구분
6. History 5개 지표 차트
7. DB 저장된 실제 Agent 실험 #22·26·31·36과 AI 결과
8. Ollama 장애 fallback 결과

## 19. 실제 Agent 통합 테스트

이 절은 전송 전 기준치와 대기 상태의 당시 기록이다. 실제 최초 수신 결과는 21절, 최종 4종 장애 실험은 22절에 정리했다.

- 시작 시각: 2026-09-28 17:02 KST. 실제 Agent 전송 대기 중.
- 수신 전 기준치: 기존 테스트용 Agent 2개(`compose-agent`, `demo-agent`), Measurement 8건(최대 ID 9), Rule Diagnosis 8건, AI Diagnosis 8건. 아래 통합 결과에는 이 기록을 포함하지 않는다.
- LAN 접근: `http://192.168.0.201:8000/health` HTTP 200. 등록·측정 API는 키 없는 POST에 401, 인증된 빈 POST에 schema 422로 응답(데이터 저장 없음). Backend는 8000에서 수신하며 PostgreSQL 5432는 `127.0.0.1`에만 바인딩.
- API 키: 프로젝트 루트 `.env`에 설정됨(값 미기록), 파일 권한 600. Agent는 `X-NetDoctor-Key` 헤더 사용.
- Agent ID/등록 정보: 미수신.
- 실제 수신 Measurement 개수: 0건(대기 중). Pending 9건과 신규 측정 1건은 아직 구분·검증 전.
- PostgreSQL 저장 결과: 실제 Agent 기록 미수신.
- Rule Engine / AI 처리 결과: 실제 Agent 기록 미수신.
- Dashboard / History: `http://192.168.0.201:3001/api/v1/agents` 및 `/diagnoses`가 인증된 요청에 HTTP 200으로 응답. 실제 Agent 기록 표시 여부는 미검증.
- Schema/API 문제 및 수정 사항: 실제 전송 전이라 확인된 문제 없음. 서버 코드·네트워크 설정 변경 없음.
- 통합 최종 성공 여부: 미완료(17:06 KST까지 실제 Agent 전송 없음). `iperf3`는 현재 Host에 설치되지 않았고 5201 포트도 열려 있지 않아 2차 실험으로 보류.

## 20. LAN TCP 접근 장애 분석

- 증상: Agent `192.168.0.202`에서 서버 `192.168.0.201` ping 3/3 성공, HTTP TCP 8000·3001은 최초 timeout(Agent 측 보고).
- 서버 주소/라우팅: `enp6s0`에 `192.168.0.201/24`, `192.168.0.202`까지 같은 인터페이스의 직접 경로. 기본 게이트웨이 `192.168.0.1`.
- Listen: `ss -lntp`에서 Backend `0.0.0.0:8000`, Frontend `0.0.0.0:3001`. Uvicorn은 `--host 0.0.0.0`; Nginx는 `listen 3001`.
- Docker: Backend/Frontend는 `network_mode: host`라 별도 Docker Port Publish 항목이 없는 것이 정상. PostgreSQL만 `127.0.0.1:5432->5432/tcp`.
- 서버 자체 테스트: `127.0.0.1:8000/health` HTTP 200, `192.168.0.201:8000/health` HTTP 200, `127.0.0.1:3001/` 및 `192.168.0.201:3001/` HEAD HTTP 200. 네 경우 모두 TCP 연결 성공.
- 방화벽 최초 상태: UFW active, incoming 기본 deny. 8000·3001 허용 규칙은 없었음. nftables의 INPUT 정책도 drop. 이것이 Agent의 TCP timeout 원인으로 확인됨.
- 수정: 기존 `/etc/ufw/user.rules`를 `/etc/ufw/user.rules.netdoctor-2026-09-28.bak`에 백업. `enp6s0`에서 출발지 `192.168.0.202`, 목적지 `192.168.0.201`에 한해 TCP 8000·3001을 허용하는 UFW 규칙 2개 추가. 잠시 사용한 `/24` 허용 규칙은 단일 Agent IP 확인 후 삭제. UFW 전체 비활성화, Docker/애플리케이션 변경, 포트 포워딩은 하지 않음.
- 패킷 관찰: 수정 직후 20초 `tcpdump`에서 Agent 재시도가 없어 0패킷. 이후 nftables 8000 허용 카운터가 3 증가하고 Backend 로그에 `192.168.0.202`의 `GET /health`와 `GET /openapi.json` HTTP 200이 남아 실제 Agent→Server TCP/HTTP 통신을 확인. 3001 허용 카운터는 아직 0으로 Agent 재시도 기록 없음.
- 최종 결과(2026-09-28 17:17 KST): Agent의 Backend 8000 접근은 해결 확인. 이후 3001 허용 카운터에 Agent SYN 1건도 확인했으나 Agent의 HTTP 응답/브라우저 화면은 별도 확인 필요. PostgreSQL 5432·Ollama 11434 규칙과 기존 서비스는 변경하지 않음.

## 21. 실제 Agent End-to-End 통합 검증

- 검증 시각: 2026-09-28 18:27 KST. 실제 Agent ID `549dc09b-4438-4e02-ad3b-2e70c4110b95`만 대상으로 집계했다. 기존 `compose-agent`, `demo-agent`와 테스트 Measurement 8건은 제외했다.
- Agent 등록: hostname `IKEAWOLF-SERVER-C`, OS `Ubuntu 26.04.1 LTS`, 버전 `0.1.0`, 인터페이스 `wlp1s0`(`192.168.0.202`, 보고 링크 속도 527 Mbps), capabilities `ping, traceroute, dns, http, tshark, iperf3, ethtool`. `last_seen`은 2026-09-28 17:51:51 KST. 등록 200 확인; 로그에 등록 422가 1회 있었으나 이후 정상 등록됐고 해당 요청 본문은 보관되지 않아 원인을 단정할 수 없다.
- 수신 수: 실제 Agent Measurement **11건**, DB ID 10~20. 기존 Pending 9건(ID 10~18) + 신규 수동 Measurement 1건 + systemd Measurement 1건(ID 19~20)이다. 따라서 예상보다 1건 많았던 이유는 추가 자동 측정이며 중복 저장이 아니다. DB에는 수동/systemd 출처 필드가 없어 ID 19·20 각각의 실행 방식을 DB만으로 독립 판별하지는 못한다.
- PostgreSQL 저장: 11건 모두 올바른 agent_id로 연결됐고 `timestamp`, `network`, `metrics`, `collector_status`가 저장됐다. Rule Diagnosis 11건, AI Diagnosis 11건. 실제 Agent의 Measurement schema 저장 실패는 확인되지 않았다. Agent 측 개별 POST 응답 기록이 없어 11개 요청 각각의 HTTP 200 수신 여부는 별도 확인 필요.
- 최신 정상 측정: ID 20, Agent timestamp 2026-09-28 17:54:04 KST. 게이트웨이 평균 RTT **2.467 ms**, 손실 **0%**; 인터넷 평균 RTT **15.361 ms**, 손실 **0%**; 시스템 DNS **0 ms**, Google DNS **64 ms**, Cloudflare DNS null(collector `partial`); traceroute는 12개 probe 기록, 첫 홉 외 다수 timeout이며 latency jump 없음; HTTP TTFB **169.541 ms**, 상태 **200**; TCP 재전송률 **0%**. `iperf3`는 미설정으로 `skipped`. 값은 DB의 Agent 전송 JSON과 API 응답에서 일치한다. Agent 컴퓨터의 별도 원본 출력과 독립 대조는 미완료.
- Rule Engine: 실제 11건을 현재 YAML threshold로 재계산해 DB 결과와 **11/11 일치**. 정상 7건, 주의 4건. ID 11·15는 게이트웨이/인터넷 지연, ID 13은 패킷 손실+게이트웨이 지연, ID 16은 패킷 손실+HTTP 첫 응답 지연. 최신 ID 20은 `severity=normal`, `triggered_rules=[]`, `findings=[]`로 정상 상태 오탐 없음. Threshold는 변경하지 않았다.
- AI Diagnosis: 모델 `qwen3.5:4b-q4_K_M`. 최초 일괄 전송에서는 1/11건만 성공하고 6건은 120초 ReadTimeout, 4건은 320토큰 제한 부근의 JSONDecodeError로 Rule fallback됐다. Host Ollama 추론은 약 6 tokens/s로 동시 요청에 취약했다. 프롬프트 출력을 축약하고 AI 입력의 개별 traceroute hop 배열을 제외해 단일 실제 측정의 구조화 응답 시간을 약 30~33초로 줄였다. 실패 건을 **순차 재분석**하고 과도한 기존 서술을 보정한 뒤 **11/11 `available=true`**, Rule/AI severity 불일치 0건. 최신 ID 20은 `normal`, `HIGH`, 주요 관측 문제는 “규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다.”, 영향은 “사용자 영향이 확인되지 않았습니다.”, 권고는 주기적 재측정이다.
- Hallucination 검사: 실제 11건의 `measured_facts`가 저장된 metrics에서만 생성됐음을 **11/11 정확 일치**로 확인했고, `rule_findings`도 Rule Engine 결과와 **11/11 일치**했다. 초기 AI는 traceroute timeout을 경로 고장으로 단정하고, DNS 조회 결과 IP를 DNS 서버 설정처럼 오인하거나 `null`·잘린 JSON 조각을 목록에 넣었다. Prompt를 강화하고 숫자/IP가 들어간 AI 자유 서술 목록과 무의미한 항목을 제거했다. `primary_cause`는 발동 규칙에 근거한 **관측 문제**로 서버에서 고정하며, 불확실한 원인은 `hypotheses`에만 둔다. 기존 실제 Agent의 문제 서술도 수정했다. 이는 AI 가설의 진실을 보증하지는 않으므로 발표에서 가설로 구분한다.
- History/API: 실제 Agent의 `/api/v1/agents/{agent_id}/history`가 11건을 timestamp 오름차순으로 반환하고 다른 Agent 데이터가 섞이지 않았다. 최신 두 건의 Agent timestamp는 서버 `created_at`보다 약 **133초 앞서** 있어 Agent·Server 시계 동기화가 필요하다.
- Dashboard: Frontend `3001`과 `/api/v1/agents`, `/diagnoses`, 실제 Agent history, ID 20 상세는 모두 HTTP 200. 현재 API 정렬에서 실제 Agent가 첫 번째이고 최신 진단은 ID 20이라 개요·측정 상세·AI 진단·이력(11개 점)에 실제 값이 공급된다. `Measured Facts`/`Rule Findings`/`AI Hypotheses`/`Recommendations` 영역은 분리돼 있다. Collector의 `partial`·`skipped`도 한글로 표시한다. 실제 브라우저 시각 캡처는 미실시. 현재 마지막 수신 후 5분이 지나 `offline` 표시이며 발표용 `online` 캡처는 새 Agent 측정 직후 수행해야 한다.
- Schema/API 문제: Measurement 11건은 현재 `schema_version=1.0` 계약으로 저장됐고 중복 저장은 없다. 예상 대비 1건 추가 수신은 systemd Measurement로 설명된다. 등록 422 1회 원인과 Agent 측 각 HTTP 응답은 Agent 로그 확인이 남았다.
- 후속 Normal/Latency/Loss/Mixed: 같은 Agent의 네 실험을 별도 timestamp로 저장·규칙 판정·History 조회할 준비는 됐다. 다만 현재 AI는 동기식이므로 **각 POST 완료 후 다음 측정 전송**이 필요하며, 동시에 여러 건을 밀어 넣으면 Ollama timeout/fallback이 재발할 수 있다. 시나리오 자동 라벨링·4종 비교 화면은 아직 구현하지 않았고 이번 단계에서 추가하지 않았다.
- 최종 판정: 실제 Agent의 수집→API→PostgreSQL→Rule→Ollama→AI→History→Dashboard 데이터 공급은 **성공**. 최초 동시 일괄 전송의 자동 AI 처리와 Agent 측 개별 HTTP 응답/브라우저 시각 검증은 **부분 확인**이며, 순차 전송 및 발표 전 실화면 확인이 필요하다.

## 22. 최종 4종 네트워크 장애 실험

### 22.1 실험 설계

- Server: `IKEAWOLF-SERVER-B` (`192.168.0.201`), Agent: `IKEAWOLF-SERVER-C` (`192.168.0.202`, `wlp1s0`), Agent ID `549dc09b-4438-4e02-ad3b-2e70c4110b95`.
- NORMAL(netem 없음), HIGH_LATENCY(`delay 200 ms`), PACKET_LOSS(`loss 10%`), MIXED(`delay 100 ms + loss 5%`)를 각 5회 측정했다. 설정 장애(configured fault)와 관측 지표(observed evidence)는 별개로 평가한다.
- netem은 Agent `wlp1s0` 전체에 적용됐다. 게이트웨이로 향하는 패킷도 영향을 받으므로 높은 Gateway RTT는 장비 자체 고장의 증명이 아니다. Rule 코드의 `LOCAL_*`/`EXTERNAL_*`은 각각 Gateway/Internet 측정 방향을 가리키며 실제 고장 위치의 확정이 아니다. `HTTP_SERVER_RESPONSE_DELAY`도 높은 HTTP TTFB를 뜻할 뿐 서버 처리 시간만 분리한 진단은 아니다.

### 22.2 분석 대상

- DB ID **21~40만** 사용했다. NORMAL 21~25, HIGH_LATENCY 26~30, PACKET_LOSS 31~35, MIXED 36~40. 기존 개발·Pending·systemd 데이터는 통계에서 제외했다.
- Agent가 제공한 참고 평균과 DB 재계산값은 소수 셋째 자리까지 일치한다. 별도의 Agent 원본 보고서 파일은 Server에서 읽지 않았으므로 이 비교는 **사용자가 제공한 참고값과 DB값의 대조**다.
- 재현: 프로젝트 루트에서 `python3 reports/analyze_final_experiment.py`. 이 스크립트는 PostgreSQL을 SELECT만 하고 원본 Measurement·Rule·AI·Threshold를 수정하지 않는다.

### 22.3 시간 동기화

- 확인 시각: **2026-09-28 21:51 KST**. Server `timedatectl status`: `System clock synchronized: yes`, `NTP service: active`, Asia/Seoul. `chronyc tracking`: `Leap status: Normal`, 시스템 시간 오프셋 약 **+0.000061초**.
- Agent의 실험 전후 동기화 정상은 Agent 측 보고에 근거하며, 이 서버에서 Agent의 현재 시계를 직접 재검사하지 않았다.
- ID 21~40의 Agent 측정 시각은 2026-09-28 **19:32:17~19:56:29 KST**. 각 DB `created_at - timestamp`는 **24.496~29.790초**(평균 26.524초)로 모두 양수다. 수집·전송·진단 사이 지연을 포함하므로 시계 오차 자체로 단정하지 않는다. ID 21~40은 timestamp가 서로 다르고 순서가 증가한다.

### 22.4 데이터 무결성

- ID 21~40 **정확히 20건**, Agent ID 20/20 일치, 고유 timestamp 20개, timestamp+network+metrics+collector_status 기준 완전 중복 **0건**. `network`, `metrics`, `collector_status`, Rule Diagnosis, AI Diagnosis가 각각 **20/20** 존재한다.
- HTTP 상태는 20/20 `200`. Cloudflare 직접 DNS 시간은 20/20 `null`, DNS Collector는 20/20 `partial`; iperf3는 20/20 `skipped`. 실패한 DNS 시간을 0으로 바꾸지 않았다.
- LOSS-03(#33)의 System DNS는 `null`이고 LOSS-04(#34)의 Google DNS도 `null`이다. 따라서 PACKET_LOSS의 System/Google DNS 유효 표본은 각각 **n=4**, Cloudflare는 전 조건 **n=0**이다.
- 여러 System DNS 값은 실제 저장값 `0.0 ms`다. 원시 `dig` 출력이나 Agent parser 로그가 Server DB에 없어서 0의 발생 경위는 독립 검증하지 못했다. 값을 임의로 null·양수로 바꾸지 않았으며, 0 자체로 DNS가 완벽하다고 주장하지 않는다.

### 22.5 NORMAL

- Gateway RTT 평균 **3.388 ms**, Internet RTT **2.827 ms**, Internet Loss **0%**, HTTP TTFB **262.768 ms**, TCP 재전송률 **0%**. 5/5 Rule `normal`, 발동 코드 없음; AI도 5/5 `normal`, `HIGH` confidence.
- DNS partial은 존재하지만 성공한 DNS 시간에서 `DNS_DELAY` 증거는 없다. 이를 정상 네트워크 지표와 분리한다.

### 22.6 HIGH_LATENCY

- Gateway RTT **202.980 ms**, Internet RTT **203.120 ms**. NORMAL 대비 Internet RTT **+200.293 ms, 71.850배**. Internet Loss **0%**, TCP 재전송률 **0%**.
- HTTP TTFB **844.353 ms**: NORMAL 대비 **+581.585 ms, +221.33%, 3.213배**. 5/5 Rule `warning`, AI `warning`/`MEDIUM`.
- `EXTERNAL_HIGH_LATENCY` 및 `LOCAL_HIGH_LATENCY`가 각각 5/5, `HTTP_SERVER_RESPONSE_DELAY`는 4/5. 실제로 첫 Gateway hop부터 지연되어 인터페이스 전체 netem 적용과 양립한다. WAN 또는 원격 HTTP 서버 자체 고장으로 단정할 수 없다.

### 22.7 PACKET_LOSS

- Internet Loss **10.000%**(개별 **10, 20, 10, 10, 0%**), Gateway Loss 평균 **8.000%**. Internet RTT **4.082 ms**. TCP 재전송률 **4.292%**(개별 **8.333, 0, 3.333, 6.667, 3.125%**), NORMAL 대비 **+4.292%p**.
- HTTP TTFB **759.800 ms**: NORMAL 대비 **+497.031 ms, +189.15%, 2.892배**. 손실 실험의 TTFB 표본표준편차는 **870.517 ms**. LOSS-03(#33) **2280.194 ms**가 평균 기준 제곱편차 합계의 **76.26%**를 차지한다. 이 값은 실제 관측값이므로 제외하지 않았다. LOSS-02는 **204.828 ms**처럼 빠른 응답도 있었다.
- Rule은 4/5 `warning`, 1/5 `normal`; AI도 동일. LOSS-05(#35)는 이번 Ping에서 Gateway/Internet Loss가 모두 **0%**, TCP 재전송 **3.125% < 5%**이고 HTTP TTFB **260.206 ms**이므로 Rule 미발동은 해당 Measurement의 증거와 일치한다. 설정상 10% netem을 매 짧은 Ping 표본이 정확히 10%로 관측해야 하는 것은 아니다.

### 22.8 MIXED

- Gateway RTT **103.645 ms**, Internet RTT **103.736 ms**: NORMAL 대비 Internet RTT **+100.909 ms, 36.695배**. Internet Loss **8.000%**(**+8.000%p**), TCP 재전송률 **1.255%**(**+1.255%p**).
- HTTP TTFB **725.824 ms**: NORMAL 대비 **+463.056 ms, +176.22%, 2.762배**. 5/5 Rule `warning`, AI `warning`/`MEDIUM`.
- `LOCAL_HIGH_LATENCY` 5/5, `LOCAL_PACKET_LOSS` 3/5, `EXTERNAL_PACKET_LOSS` 3/5, `HTTP_SERVER_RESPONSE_DELAY` 2/5. 개별 손실·TCP 재전송은 모든 회차에서 동시에 나타나지 않았지만 집계에서 둘 다 증가했다.

### 22.9 통계 분석

모든 평균은 `null`을 제외한 산술평균, SD는 **표본표준편차(n−1)**다. 아래 형식은 **평균 ± SD [최소, 최대]; 유효 n**이다. 단위는 RTT/DNS/TTFB는 ms, 손실/재전송은 %다. 19개 원시 Metric 각각의 평균·표본 SD·최소·최대·유효 n은 [final_experiment_stats.csv](../../reports/final_experiment_stats.csv)에 있다.

| 조건 | Gateway RTT | Internet RTT | Internet Loss | System DNS | HTTP TTFB | TCP 재전송률 |
|---|---|---|---|---|---|---|
| NORMAL | 3.388 ± 1.370 [2.491, 5.633]; 5 | 2.827 ± 0.387 [2.463, 3.484]; 5 | 0.000 ± 0.000 [0, 0]; 5 | 25.400 ± 33.441 [1, 64]; 5 | 262.768 ± 60.118 [197.422, 330.416]; 5 | 0.000 ± 0.000 [0, 0]; 5 |
| HIGH_LATENCY | 202.980 ± 0.259 [202.700, 203.400]; 5 | 203.120 ± 0.363 [202.700, 203.500]; 5 | 0.000 ± 0.000 [0, 0]; 5 | 52.600 ± 117.617 [0, 263]; 5 | 844.353 ± 128.089 [734.644, 1066.528]; 5 | 0.000 ± 0.000 [0, 0]; 5 |
| PACKET_LOSS | 2.726 ± 0.513 [1.989, 3.422]; 5 | 4.082 ± 1.612 [3.192, 6.941]; 5 | 10.000 ± 7.071 [0, 20]; 5 | 15.250 ± 29.837 [0, 60]; **4** | 759.800 ± 870.517 [204.828, 2280.194]; 5 | 4.292 ± 3.266 [0, 8.333]; 5 |
| MIXED | 103.645 ± 1.221 [102.889, 105.778]; 5 | 103.736 ± 0.717 [102.800, 104.556]; 5 | 8.000 ± 8.367 [0, 20]; 5 | 33.000 ± 73.233 [0, 164]; 5 | 725.824 ± 277.367 [504.033, 1069.635]; 5 | 1.255 ± 1.745 [0, 3.571]; 5 |

해석: 지연만 가했을 때 RTT·HTTP TTFB는 함께 크게 늘었지만 TCP 재전송은 관측되지 않았다. 손실 조건에서는 Ping 손실과 일부 TCP 세그먼트 재전송이 관측되고 HTTP TTFB 변동이 커졌다. MIXED에서는 지연·손실·일부 재전송과 HTTP TTFB 증가가 함께 관측됐다. 이는 **이 실험의 상관관계**이며, TTFB 증가분을 RTT·DNS·서버 처리 시간으로 엄밀히 인과 분해한 결과는 아니다. 짧은 TShark 캡처(조건별 평균 약 30~33 패킷) 때문에 재전송률 표본 변동이 클 수 있다.

### 22.10 Rule Engine 평가

현재 `backend/app/rules.yaml` 기준 DB Rule 결과를 실제 저장 Metric으로 재계산한 결과 **20/20 정확히 일치**했다. Threshold는 변경하지 않았다. 아래 관측치의 G/I는 각각 Gateway/Internet의 **RTT/Packet Loss**, T는 HTTP TTFB, R은 TCP 재전송률이다. Evidence Consistent **YES**는 저장 Rule severity·코드·finding 숫자가 재계산 결과와 일치함을 뜻한다. 물리적 고장 위치까지 증명했다는 뜻은 아니다.

| Label (ID) | Observed Evidence: G; I; T; R | Severity | Triggered Rules | Evidence Consistent |
|---|---|---|---|---|
| NORMAL-01 (#21) | 5.633ms/0%; 2.794ms/0%; 330.416ms; 0% | normal | — | YES |
| NORMAL-02 (#22) | 2.512ms/0%; 2.682ms/0%; 298.385ms; 0% | normal | — | YES |
| NORMAL-03 (#23) | 3.776ms/0%; 3.484ms/0%; 197.422ms; 0% | normal | — | YES |
| NORMAL-04 (#24) | 2.491ms/0%; 2.463ms/0%; 286.371ms; 0% | normal | — | YES |
| NORMAL-05 (#25) | 2.528ms/0%; 2.712ms/0%; 201.247ms; 0% | normal | — | YES |
| LATENCY-01 (#26) | 202.900ms/0%; 202.900ms/0%; 809.733ms; 0% | warning | EXTERNAL_HIGH_LATENCY, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| LATENCY-02 (#27) | 202.900ms/0%; 203.500ms/0%; 734.644ms; 0% | warning | EXTERNAL_HIGH_LATENCY, LOCAL_HIGH_LATENCY | YES |
| LATENCY-03 (#28) | 203.000ms/0%; 203.500ms/0%; 1066.528ms; 0% | warning | EXTERNAL_HIGH_LATENCY, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| LATENCY-04 (#29) | 203.400ms/0%; 203.000ms/0%; 804.694ms; 0% | warning | EXTERNAL_HIGH_LATENCY, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| LATENCY-05 (#30) | 202.700ms/0%; 202.700ms/0%; 806.165ms; 0% | warning | EXTERNAL_HIGH_LATENCY, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| LOSS-01 (#31) | 2.865ms/20%; 3.192ms/10%; 690.465ms; 8.333% | warning | LOCAL_PACKET_LOSS, EXTERNAL_PACKET_LOSS, TCP_RETRANSMISSION_HIGH | YES |
| LOSS-02 (#32) | 3.422ms/20%; 3.203ms/20%; 204.828ms; 0% | warning | LOCAL_PACKET_LOSS, EXTERNAL_PACKET_LOSS | YES |
| LOSS-03 (#33) | 2.654ms/0%; 3.361ms/10%; 2280.194ms; 3.333% | warning | EXTERNAL_PACKET_LOSS, HTTP_SERVER_RESPONSE_DELAY | YES |
| LOSS-04 (#34) | 2.698ms/0%; 6.941ms/10%; 363.305ms; 6.667% | warning | EXTERNAL_PACKET_LOSS, TCP_RETRANSMISSION_HIGH | YES |
| LOSS-05 (#35) | 1.989ms/0%; 3.715ms/0%; 260.206ms; 3.125% | normal | — | YES |
| MIXED-01 (#36) | 105.778ms/10%; 104.556ms/10%; 559.636ms; 0% | warning | LOCAL_PACKET_LOSS, EXTERNAL_PACKET_LOSS, LOCAL_HIGH_LATENCY | YES |
| MIXED-02 (#37) | 103.556ms/10%; 102.800ms/0%; 984.275ms; 3.571% | warning | LOCAL_PACKET_LOSS, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| MIXED-03 (#38) | 102.889ms/10%; 103.200ms/0%; 511.540ms; 0% | warning | LOCAL_PACKET_LOSS, LOCAL_HIGH_LATENCY | YES |
| MIXED-04 (#39) | 103.000ms/0%; 104.125ms/20%; 1069.635ms; 2.703% | warning | EXTERNAL_PACKET_LOSS, LOCAL_HIGH_LATENCY, HTTP_SERVER_RESPONSE_DELAY | YES |
| MIXED-05 (#40) | 103.000ms/0%; 104.000ms/10%; 504.033ms; 0% | warning | EXTERNAL_PACKET_LOSS, LOCAL_HIGH_LATENCY | YES |

**평가 A — 설정 조건 탐지:** NORMAL 5/5 정상(오탐 0/5), HIGH_LATENCY 5/5 주의, PACKET_LOSS 4/5 주의, MIXED 5/5 주의. 장애 조건 전체 탐지 **14/15 = 93.3%**. 이는 netem 설정 여부에 대한 집계이며 개별 측정의 사실 오류율이 아니다.

**평가 B — 관측 Evidence 정합성:** **20/20 YES**. LOSS-05의 정상 판정은 관측 손실 0% 및 재전송률 5% 미만과 일치한다. HIGH_LATENCY/MIXED에서 Gateway RTT가 커졌으므로 `LOCAL_HIGH_LATENCY` 발동은 숫자상 타당하다. 코드명에 나타나는 “외부/로컬/서버”를 근본 고장 위치로 단정하지 않는 것이 해석 조건이다.

### 22.11 AI Diagnosis 평가

- 20/20 `available=true`, 모델 20/20 `qwen3.5:4b-q4_K_M`, AI severity와 Rule severity **20/20 일치**. `confidence`는 NORMAL 및 LOSS-05가 `HIGH`, 나머지 주의 사례가 `MEDIUM`; 임의 확률 표기는 없다.
- `primary_cause`는 AI가 자유 생성한 고장 지점이 아니라 Server가 Rule 코드로 구성한 문자열이며 **20/20 Rule과 정확히 일치**한다. 전체 원문 `measured_facts`, `rule_findings`, `hypotheses`, `impact`, `recommendations`, `additional_checks`는 [final_experiment_measurements.csv](../../reports/final_experiment_measurements.csv)에 보존했다.
- 아래 **Evidence Consistent**는 숫자/Rule 정합성에 더해 AI 자유 서술을 수동 검토한 보수적 등급이다. **YES**는 근거 범위 안의 설명 또는 분명한 가설, **PARTIAL**은 핵심 측정·Rule은 맞지만 원인 지역화·DNS 설정 권고·장비 재부팅 등에서 근거가 약함, **NO**는 핵심 측정값의 명백한 모순을 뜻한다. 결과: **YES 4, PARTIAL 16, NO 0**. PARTIAL을 “실측 숫자 환각”으로 세지 않는다.

| Label | AI Severity | AI Primary Cause | Confidence | Evidence Consistent |
|---|---|---|---|---|
| NORMAL-01 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | PARTIAL |
| NORMAL-02 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | PARTIAL |
| NORMAL-03 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | PARTIAL |
| NORMAL-04 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | YES |
| NORMAL-05 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | PARTIAL |
| LATENCY-01 | warning | 관측된 문제: 인터넷 지연, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| LATENCY-02 | warning | 관측된 문제: 인터넷 지연, 게이트웨이 지연 | MEDIUM | PARTIAL |
| LATENCY-03 | warning | 관측된 문제: 인터넷 지연, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| LATENCY-04 | warning | 관측된 문제: 인터넷 지연, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| LATENCY-05 | warning | 관측된 문제: 인터넷 지연, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| LOSS-01 | warning | 관측된 문제: 게이트웨이 구간 패킷 손실, 외부 구간 패킷 손실, TCP 재전송 증가 | MEDIUM | YES |
| LOSS-02 | warning | 관측된 문제: 게이트웨이 구간 패킷 손실, 외부 구간 패킷 손실 | MEDIUM | PARTIAL |
| LOSS-03 | warning | 관측된 문제: 외부 구간 패킷 손실, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| LOSS-04 | warning | 관측된 문제: 외부 구간 패킷 손실, TCP 재전송 증가 | MEDIUM | PARTIAL |
| LOSS-05 | normal | 규칙 기준에서 뚜렷한 장애 징후가 확인되지 않았습니다. | HIGH | YES |
| MIXED-01 | warning | 관측된 문제: 게이트웨이 구간 패킷 손실, 외부 구간 패킷 손실, 게이트웨이 지연 | MEDIUM | PARTIAL |
| MIXED-02 | warning | 관측된 문제: 게이트웨이 구간 패킷 손실, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| MIXED-03 | warning | 관측된 문제: 게이트웨이 구간 패킷 손실, 게이트웨이 지연 | MEDIUM | PARTIAL |
| MIXED-04 | warning | 관측된 문제: 외부 구간 패킷 손실, 게이트웨이 지연, HTTP 서버 응답 지연 | MEDIUM | PARTIAL |
| MIXED-05 | warning | 관측된 문제: 외부 구간 패킷 손실, 게이트웨이 지연 | MEDIUM | YES |

주요 PARTIAL 사유: #21의 근거 없는 DNS 변경 가설; #22의 DNS Collector partial을 “무시 가능”이라 한 권고; #23·25의 DNS 상태 단정; #26~30의 `DNS_DELAY` 없이 반복된 DNS 설정 변경 권고와 #29의 WAN 고장 지역화; #32의 라우터 자체 손실 추정; #33·34의 DNS 서버 변경 권고(추가로 #33 영향 설명에 베트남어 `thất bại`가 혼입); #36의 대역폭 재분배 제안; #37·38의 장비 재부팅 권고; #39의 라우터 혼잡 추정. #24·31·35·40의 가설은 가설 항목에 있고 핵심 영향·권고가 관측값과 대체로 양립하므로 YES로 보았다. 이 평가는 텍스트 품질에 대한 수동 판단이며 숫자 일치 검사의 대체가 아니다.

### 22.12 Hallucination 검사

- 20개 AI 결과의 **모든 `measured_facts` 518개 항목**을 각 ID의 원본 `metrics`에서 구성한 `section.field=value` 집합과 대조했다. Measurement 단위 분류: **EXACT 20건(항목 518/518), ROUNDING_ONLY 0건, NOT_FOUND 0건, MISINTERPRETED 0건**. `rule_findings`도 저장 Rule 결과와 **20/20 정확 일치**.
- 따라서 존재하지 않는 RTT·손실·DNS 시간·Hop 수·TCP 재전송 숫자를 `measured_facts`에 추가하거나 Gateway/Internet 수치를 바꿔 적은 경우는 발견되지 않았다. Cloudflare `null`과 LOSS-03 System DNS `null`은 숫자로 변환되지 않았다. DNS `resolved_ip`는 조회 대상 IP로만 기록되며 설정 DNS 서버로 표시하지 않는다.
- Traceroute 12개 hop은 **12개 probe 항목**이지 12개 라우터가 응답했다는 뜻이 아니다. 20건 모두 첫 Gateway hop만 응답하고 나머지 11개 항목은 timeout이었다. 이번 20건의 AI 자유 서술에서 timeout을 경로 고장으로 단정한 문구는 찾지 못했다. 다만 다른 자유 가설·권고에서 근거 부족 문제가 남아 있어 “AI 전 문장이 검증 완료”로 발표하지 않는다. `measured_facts`의 수치 정확성과 자유 서술의 인과 정확성은 별개다.

### 22.13 Rule Engine + AI 역할

`Measurement → Rule Engine → AI`. Rule Engine은 동일 Threshold를 일관되게 적용하고 발동 숫자를 finding에 남긴다(20/20 재현). AI는 그 사실과 Rule 결과를 바탕으로 영향·추가 확인·사용자용 설명을 만든다(20/20 이용 가능). 하지만 #26~30의 DNS 권고처럼 자유 문장이 근거를 넘어갈 수 있어 AI가 Rule을 대체하거나 실제 장애 원인을 확정하지 않는다. 발표에서는 **실측 사실 → Rule 판단 → 검증되지 않은 AI 가설/권고**를 시각적으로 분리한다.

### 22.14 대표 Measurement

- **NORMAL #22**: Internet RTT 2.682 ms, Loss 0%, TTFB 298.385 ms, Rule 정상. DNS partial을 “무시 가능”이라 한 AI 권고는 캡처에서 그대로 신뢰하지 말고 주석으로 한계를 알린다.
- **LATENCY #26**: Gateway/Internet RTT 모두 202.900 ms, TTFB 809.733 ms, 두 지연 Rule과 HTTP TTFB Rule. 설정 지연이 Gateway에도 나타난다는 점을 설명하기 좋다. AI의 DNS 설정 권고는 근거 부족.
- **LOSS #31**: Internet Loss 10%, Gateway Loss 20%, TCP 재전송률 8.333%, 관련 Rule 3개. 4종 중 손실+재전송을 가장 명확히 보여준다. 재전송률은 조건 평균 4.292%보다 높으므로 대표 예시는 평균값이 아니다.
- **MIXED #36**: Gateway/Internet RTT 약 105/105 ms, 두 방향 Loss 10%, TTFB 559.636 ms, 관련 Rule 3개. 이 단일 표본의 TCP 재전송률은 **0%**이므로 MIXED 평균 재전송률 1.255%와 혼동하지 않는다.
- 제안된 22·26·31·36을 **시각적 대표 사례**로 유지하되 조건 평균을 대표하는 통계 사례로 주장하지 않는다.

### 22.15 PPT 그래프 데이터

- [final_experiment_summary.csv](../../reports/final_experiment_summary.csv): 조건별 평균 Internet RTT(Graph A), Internet Loss(Graph B), HTTP TTFB(Graph C), TCP 재전송률(Graph D), Rule normal/warning/critical 건수(Graph E)와 DNS 유효 n.
- [final_experiment_measurements.csv](../../reports/final_experiment_measurements.csv): ID별 19개 측정 Metric, 원본 `null`, Collector 상태, Rule·AI 필드 및 정확성 플래그.
- [final_experiment_stats.csv](../../reports/final_experiment_stats.csv): 조건×19 Metric의 평균·표본 SD·최소·최대·유효 n. CSV의 `null`은 결측이고 **0과 다르다**.
- 발표용 요약: “NORMAL 평균 Internet RTT는 **2.827 ms**였다. 200 ms 지연 조건에서 RTT는 **203.120 ms**(+200.293 ms), HTTP TTFB는 **3.213배**가 됐다. 10% 손실 조건에서는 Internet Ping 손실 평균 **10.000%**, TCP 재전송률 평균 **4.292%**가 관측됐다. MIXED에서도 RTT **103.736 ms**, Internet Loss **8.000%**, HTTP TTFB **725.824 ms**로 증가했다.”
- PPT 추천 캡처: Overview의 조건별 최신 상태, #22 정상 상세, #26 양 방향 RTT·Rule, #31 손실·재전송, #36 혼합 지표, AI의 사실/규칙/가설/권고 분리, ID21~40 History 그래프. AI의 약한 권고가 표시될 때는 한계 주석을 붙인다.
- 현재 Frontend/API 확인: `192.168.0.201:3001/` HTTP 200, API proxy의 대표 진단 #22·26·31·36 모두 HTTP 200. 최근 진단 20개는 ID 40→21, 해당 Agent History의 마지막 20점은 ID 21→40의 시간 오름차순이다. Frontend 코드는 개요·측정 상세·AI 진단·이력을 이 데이터로 렌더링한다. 마지막 `last_seen` 이후 5분을 넘어 현재 Overview의 Agent 표시는 **오프라인**이 정상이며, 온라인 캡처에는 새로운 실제 Agent 측정이 필요하다. 실제 브라우저 픽셀 렌더링은 이번에 확인하지 못했다.

### 22.16 실험 한계

조건당 **5회**, Agent **1대·네트워크 1곳**이라 일반화가 제한된다. netem이 `wlp1s0` 전체에 적용되어 Gateway와 Internet을 동시에 지연·손실시켰다. 짧은 Ping 표본으로 설정 손실률과 개별 관측 손실률이 다를 수 있다(LOSS-05 0%). TShark 캡처가 짧고 패킷 수가 적어 TCP 재전송률 변동이 크다. Cloudflare DNS Collector는 20건 모두 partial이며 일부 System/Google DNS도 결측이다. System DNS `0 ms`의 raw parser 근거는 Server에서 확인되지 않았다. iperf3 처리량은 측정하지 않았다. TTFB는 네트워크+서버 요인이 섞인 종합 지표다. 후속 실험은 표본·환경 확대, DNS raw 결과 보관, 캡처 구간 확대, iperf3, 구간별 지연 주입으로 보완할 수 있다.

### 22.17 최종 결론

**데이터 파이프라인은 실험 20건 모두 저장→Rule→Ollama AI→History/API 공급까지 성공**했다. 설정 장애 탐지는 14/15(93.3%), 정상 오탐은 0/5이며, Rule 결과는 원본 Metric에 20/20 일치한다. AI 실측 사실과 Rule finding도 20/20 정확하지만 자유 서술 16건은 근거 약한 원인/권고가 포함되어 발표 시 가설과 한계를 명시해야 한다. LOSS-05는 설정상 장애가 있어도 그 회차의 실제 관측값은 정상 범위인 정당한 예외다. Dashboard HTTP/API 데이터 공급은 검증했으나 대표 4건의 **실제 브라우저 시각 캡처는 아직 미실시**했다. 원본 데이터·Threshold·AI 응답은 이 분석에서 변경하지 않았다.

## 23. NetDoctor v2 — Network Health Score (2026-10-03)

### 23.1 기능 목적

실측값에서 정량 품질 점수와 감점 근거를 계산해 `점수 → 원인 → 실제 수치`를 추적한다. AI가 점수를 결정하지 않는다. 이 점수는 NetDoctor 내부의 설명 가능한 진단 보조 지표이며 공식 통신 품질/SLA 지표가 아니다.

작업 시작 시 저장소는 첫 커밋 없이 staged/unstaged 코드가 혼재했다. 기존 코드·보고서·실험 CSV를 첫 커밋 **32a08f5**에 보존하고 **v1.0-mvp** 태그를 만들었다. 작업 브랜치는 **feature/health-score**다. `.env`, DB, PCAP, 모델, node_modules는 포함하지 않았다. v1 Backend/Frontend Docker 이미지에도 `:v1.0-mvp` 보존 태그를 붙였다. DB 백업 `reports/netdoctor-v1-20261003.sql`은 권한600/Git 제외이며 비밀번호·API 키를 보고서에 기록하지 않았다.

### 23.2 Score Architecture

```text
Agent Measurement (v1 schema 유지)
    → Measurement 저장
    → 기존 Rule Engine (rules.yaml 유지)
    → Score Engine (별도 health_score.yaml)
    → health_scores 저장 (snapshot/hash/version/evidence)
    → Ollama (읽기 전용 점수 근거)
    → 기존 AI 구조 저장
    → 기존 REST/History + Score API → Dashboard
```

주요 파일: `backend/app/scoring.py`(순수 계산·설정 검증), `health_score.yaml`(정책), `score_store.py`(버전별 불변 저장), `models.py`/`schemas.py`(DB/API), `tools/backfill_health_scores.py`(범위 검증·Backfill·CSV), `frontend/.../HealthScorePanel.jsx`(점수/근거), 기존 chart/table/API 연결 파일. 새 라이브러리는 설치하지 않고 기존 PyYAML/Pydantic/SQLAlchemy/Bklit와 표준 라이브러리를 사용했다. 구현 전 정책은 `reports/health_score_design.md`에 남겼으며 실험 점수에 맞춰 수정하지 않았다.

### 23.3 Category 정의

| 영역 | 실측 근거 | 해석 |
|---|---|---|
| Local Network | Gateway 평균 RTT/손실 | 첫 구간 방향의 관측 품질. Gateway 장비 고장 확정은 아님 |
| Internet | Internet 평균 RTT/손실 | 해당 측정 목적지에 대한 품질. 모든 Internet 서비스의 품질은 아님 |
| DNS | System/Google/Cloudflare 시간 | 성공한 응답의 성능. Collector availability와 분리 |
| TCP | 재전송%, Duplicate ACK/RST/Zero Window | 짧은 캡처의 관측 품질. 표본 한계 표시 |
| HTTP | Status/TTFB/Total/Connect/TLS | 요청 결과/시간. 서버 자체 처리 시간만 분리하지 않음 |

v1 Measurement에 없는 Link/Interface up/down 상태를 추정하지 않는다. Traceroute timeout/hop 수만으로 품질 감점하지 않는다. HTTP 수집 실패로 실제 응답값이 없으면 원격 서버 장애를 단정하지 않고 미측정으로 처리한다.

### 23.4 Weight

Local **.20**, Internet **.25**, DNS **.15**, TCP **.20**, HTTP **.20**. 도달성/전송 관측에 합계65%, DNS15%, HTTP20%를 배정한다. 환경별 절대 품질 또는 고장 확률을 학습한 가중치는 아니다. 합계1.0/양수/유한값/정확히5개 Category를 Pydantic으로 검증한다.

점수 범위는0~100. severity는 **80 이상 normal / 60 이상 warning / 60 미만 critical**, 계산 불가는 unknown. 기존 Rule severity는 변경하지 않으며 별도 “규칙 경보”로 표시한다. 종합 점수의 normal이 모든 영역의 normal을 보장하지 않는다.

### 23.5 Deduction Rule

| Metric | 구간과 감점 |
|---|---|
| Gateway RTT(ms) | >20:25, >100:40, >200:50, >500:65 |
| Internet RTT(ms) | >150:30, >200:50, >500:65 |
| Gateway/Internet Loss(%) | ≥3:25, ≥5:35, ≥10:45, ≥20:60, ≥50:75, ≥100:100 |
| DNS 응답(ms) | >300:25, >600:40, >1500:60; resolver별 최대1개 |
| TCP 재전송(%) | ≥1:10, ≥5:25, ≥10:40, ≥20:60, ≥50:80, ≥100:100 |
| Duplicate ACK(건) | ≥3:10, ≥10:25; 재전송과 같은 그룹의 최대1개 |
| RST / Zero Window(건) | RST≥1:10, ≥5:25; Zero Window≥1:15, ≥5:30 |
| HTTP status | ≥400:30, ≥500:60 |
| HTTP timing(ms) | TTFB>800:25/>1500:40/>3000:60; Total>2000:25/>4000:40/>8000:60; Connect>500:20/>1500:35; TLS>1000:20/>3000:35 |

각 Metric은 해당 값이 만족하는 가장 큰 구간1개만 선택한다. HTTP 시간은 겹치는 왕복 단계이므로 timing 그룹의 **최대 감점1개**만 적용한다. 독립 그룹 합계는100에서 제한한다. 실제 적용 `points`와 제한 전 `assessed_points`를 함께 저장하고 **100−Σpoints=영역 점수**를 보장한다. Loss100%는 큰 감점부터 적용되어 같은 방향 RTT가 추가 감점되지 않는다. `top_causes.weighted_points = points × 영역 가중치 / 유효 가중치 합`으로 전체 감소분도 추적한다.

감점 객체에 code, 원본 Metric 필드, 실측값/단위, 비교 operator/threshold, 적용 points, reason, group이 들어간다. 동일한 원인에서 RTT·손실·TCP·HTTP가 함께 영향을 받을 수 있지만 인과적으로 동일하다고 임의 병합하지 않는다. 그룹 내 중복 제거와 가중치/영역 상한으로 제한하며 완벽한 인과 모델이라고 주장하지 않는다.

### 23.6 Missing Data 처리

- null/NaN/Infinity/음수/설정 유효 범위 위반/비숫자는 제외한다. 실제0은 유지한다. TCP captured_packets=0이면 다른 필드가0이어도 TCP Score는 null이다.
- 품질 지표가 전혀 없는 영역은 score=null/available=false. Category coverage는 설정된 품질 지표 중 유효 비율이며 collector partial/error는 별도 notes/quality로 표시한다.
- Cloudflare 시간 null만으로 DNS를 감점하지 않는다. 실제20건 DNS Score100은 **성공한 응답에서 지연 경계 미초과**라는 뜻이다. DNS coverage는18건2/3, #33과#34는1/3이다. #33은 System DNS, #34는 Google DNS가 추가로 null이었다. 2026-10-04 검수에서 기존 “19건2/3, #33만1/3”이라는 보고서 집계 오류를 정정했으며 원본과 저장 Score는 수정하지 않았다. 실제 System DNS0ms의 parser 한계도 v1 보고서와 동일하다.
- TCP captured_packets<50 또는 확인 불가는 low_sample/partial이고 표본 수 자체로 감점하지 않는다. 표본은 실제20건에서 모두50 미만이다.
- Overall은 unavailable 영역을 제외해 가중치를 정규화한다. 유효 영역의 원래 가중치 합이0.50 미만이면 Overall=null. Overall coverage는 누락을 포함한 원래 가중치로 계산하므로 높은 점수와 낮은 범위를 구별한다. 실제18건 Overall coverage95%, #33/#34는90%; v1 quality는 모두partial다.

### 23.7 Database

새 테이블 **health_scores**만 추가했다. measurement_id FK, score_version, overall_score/severity, result(JSONB: Category/deduction/evidence/coverage), config_snapshot(JSONB), config_hash(SHA256), created_at을 저장한다. `(measurement_id,score_version)` UNIQUE와 전체 점수 범위 CHECK가 있다. 기존4개 테이블의 실험 행은 수정하지 않았다.

같은 버전은 동일 정책으로 유지하고 YAML 변경 시 score_version을 바꾼다. 기존 버전에 다른 config hash를 덮어쓰는 작업은 시작/Backfill 시 거부한다. 새 버전은 기존 결과를 보존하면서 별도 행으로 추가할 수 있다. 기존 Score는 GET 시 재계산하지 않는다.

### 23.8 API

- 신규 `GET /api/v1/measurements/{id}/health-score`; 동일 X-NetDoctor-Key 인증, Pydantic HealthScoreOut.
- 기존 Measurement 응답에 optional health_score를 추가했다. Diagnosis의 measurement와 Agent History도 동일한 저장 결과를 반환한다. v1 Agent POST 입력/schema_version1.0/기존 Endpoint는 유지한다.
- 미계산 이력은 health_score=null이고 별도 Score API는404다. 신규 측정은 Rule/Score를 AI 전에 저장하므로 Ollama 중단 시에도 조회된다.
- 실제 대표22/26/31/36의 Frontend proxy Score API가 모두200이고 점수와 감점 원본값을 대조했다.

### 23.9 Dashboard

개요와 측정 상세에 전체 점수/텍스트 severity/5개 Category/coverage/partial 상태/표본 한계/감점 상세를 추가했다. 영역 또는 주요 원인 클릭으로 `100−감점=점수`, 실측값, Threshold, 원본 필드까지 확인한다. 기존 KPI·Rule 경보·측정표·AI·테마·Agent 선택·새로고침은 유지한다. Headless Firefox에서 실제20건을 연결해 대표4건과7개 History 그래프(점수+기존6개), 밝은 테마/새로고침을 확인했다. JS 오류0건. 폭500px에서4개탭 모두 문서 가로 넘침이 없었다. Chart resize 갱신을 기다린 뒤 검사했다.

PPT용 실제 캡처: `reports/screenshots/health-score-22.png`, `health-score-26.png`, `health-score-31.png`, `health-score-36.png`. 키 입력은 password 마스킹 상태이고 API 키 값을 저장하지 않았다. 최근 측정/History 표의 미계산값은0이 아닌 “미계산”이다. 기존 자연스플라인의 측정점 사이 overshoot를 피하도록 Line에 단조 보간을 적용했다. 점수/원본 측정값은 바뀌지 않는다.

### 23.10 AI 연동

신규 측정에서 계산된 Overall/Category/주요 감점만 읽기 전용으로 AI 입력에 추가했다. System Prompt는 AI의 점수/가중치/감점 생성·수정·반환을 금지한다. 기존 StructuredAI 출력 필드와 서버 생성 measured_facts/rule_findings/primary_cause는 유지한다. 기존 ID21~40의 AI를 재저장하지 않았다. Mock 응답이 health_score=999를 반환해도 AI 출력 모델에서 제거하고 저장 Score를 대체할 수 없음을 테스트했다. 실제 Ollama 검증 호출은 기존 ID26을 참고하는 **비저장 검증 요청**으로 성공했다: available=true, warning/MEDIUM, Rule 기반 primary_cause 유지, AI 출력에 점수 필드 없음. 기존 저장 AI 행은 호출 후에도 해시가 같다.

### 23.11 기존 20건 Backfill

default dry-run에서 계산20/INSERT0 → `--apply` INSERT20 → 재실행 INSERT0. 범위21~40과 실제 Agent ID를 모두 검증한다. 범위 누락/다른 Agent/동일 버전 정책 충돌은 쓰기 전 거부한다. 기존 Measurement/Rule/AI 전체 행의 SHA256은 작업 전후 **5b070c64cf396fccdb7ddfd749a3fccef4930913cfef04b6cdbe9450339e70ca**로 일치했다.

핵심 명령: `docker compose build backend frontend`; `docker compose up -d --no-deps backend frontend`; `docker compose exec -T backend python -m app.tools.backfill_health_scores --dry-run`/`--apply`. PostgreSQL은 재생성하지 않았고 기존 볼륨을 유지했다. Source CSV는 동일 DB에 연결하는 프로젝트 Python의 `--dry-run --csv reports/health_score_experiment.csv`로 저장된 결과를 내보냈다.

### 23.12 Condition별 Score 결과

각 Condition n=5, 점수 계산 유효 n=5. DNS 측정 coverage와 TCP 표본은 별도 partial이다.

| Condition | Overall | Local | Internet | DNS | TCP | HTTP |
|---|---:|---:|---:|---:|---:|---:|
| NORMAL | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 |
| HIGH_LATENCY | 73.50 | 50.00 | 50.00 | 100.00 | 100.00 | 80.00 |
| PACKET_LOSS | 80.25 | 76.00 | 61.00 | 100.00 | 82.00 | 92.00 |
| MIXED | 75.90 | 33.00 | 70.00 | 100.00 | 94.00 | 90.00 |

대표 사례(Overall / Local / Internet / DNS / TCP / HTTP): **#22:100/100/100/100/100/100**, **#26:72.5/50/50/100/100/75**, **#31:69.75/40/55/100/65/100**, **#36:71.75/15/55/100/100/100**.

해석: NORMAL 5건은 불필요한 성능 감점이 없다(측정 범위의 partial은 유지). LATENCY는 Gateway/Internet 양 방향 RTT에서 각50점 감점, TTFB 경계 초과4건에 HTTP25점 감점이다. LOSS는 Internet 손실로 Internet40~100점, TCP 재전송과 일부 RST로 TCP65~100점이다. #35는 이번 Loss0%이고 재전송3.125%에 따른 TCP10점 감점만 있어 Overall98이다. MIXED는 Gateway 지연과 손실로 Local 평균33까지 낮아지지만 Overall은68~83으로0에 가깝지 않다.

LOSS 평균80.25를 “장애를 모두 놓침” 또는 “모두 정상”으로 취급하지 않는다. 개별 Score는69.75/73/78.75/81.75/98이고 Rule은4warning+1normal이다. #34의 Overall81.75는 Internet55/TCP65의 이상이 다른 영역100과 평균되며 완화된 결과, #35는 Ping에서 손실이 관측되지 않은 정당한 예외다. MIXED #38/#40도 Overall≥80이지만 Local/Internet 감점과 Rule 경보를 계속 표시한다. 평균에 의한 국소 이상 희석을 한계로 공개하며 결과에 맞춰 식을 조정하지 않았다.

PPT 데이터: `reports/health_score_experiment.csv`(20건, 실측ID·Condition·전체Score·주요감점·Coverage·Version/hash), `health_score_summary.csv`(Graph1 Overall 평균, Graph2 Category 평균/n), `health_score_representatives.csv`(Graph3 대표4건). 실험명은 사용자 지정 Mapping을 CSV에만 붙이며 Measurement에는 저장하지 않는다.

### 23.13 테스트

최종 Python 테스트는 **기존15/15 + 신규26/26 = 41/41** 통과. Frontend 기존1+신규1=**2/2**, Vite/Docker build 성공. 기존 API/Rule 테스트 파일은 수정하지 않았다. 별도 lint script는 기존 프로젝트에 없다. 기존 FastAPI on_event/anyio deprecation과 약548kB JS chunk 경고는 기능 실패가 아니다.

| 목적 | 입력 | 예상 | 실제 결과 |
|---|---|---|---|
| v1 회귀 | 기존15개 테스트 | API/auth/Rule/AI/Fallback 유지 | 15/15 성공 |
| 범위/감점 추적 | 정상/지연/손실/혼합/극단값 | 0~100, 100−Σpoints 일치 | 성공 |
| 설정 검증 | 잘못된Weight/구간/Severity | 명확한 ValidationError | 성공 |
| 결측 처리 | DNS/TCP null, NaN, 음수, 전체결측 | null/coverage/partial, 0으로 대체하지 않음 | 성공 |
| 표본/중복 감점 | DNS partial, TCP30/0개, 여러HTTP 시간 | partial/미계산, group 최대1개 | 성공 |
| 신규 업로드/API/AI 장애 | SQLite test DB + 기존JSON + Ollama unavailable | Score 먼저 저장,401/200/404,History/Diagnosis 연결 | 성공 |
| 버전/영속성/Backfill | dry-run/apply/repeat/conflict/new-version | 0/20/0 insert, 충돌 거부, 구버전 보존 | 성공 |
| 실제 DB Backfill/재시작 | 실제ID21~40, PostgreSQL restart | 점수20건 유지, 원본해시 불변 | 성공 |
| AI 읽기 전용 | 가짜모델점수999 + 실제Ollama ID26 비저장 호출 | 모델점수 제거, 실제구조응답 성공 | 성공 |
| Dashboard/History | 실제4개대표,7차트,테마/새로고침/500px | 실측점수·감점 정상표시, JS 오류 없음 | 성공 |

신규 POST는 격리된 테스트 DB에서 검사했으며 운영DB에 Fixture를 추가하지 않았다. 실제 Agent의 다음 신규 업로드에서 v2 Score 자동 저장을 다시 확인할 수 있다. PostgreSQL 재시작 후 actual History는21→40 정렬 및 Score20건을 유지하고 원본 Measurement/Rule/AI 해시는 불변이었다.

### 23.14 문제와 해결

- v1에 Commit이 없었음→검증된 현 상태를 초기Commit/Tag로 명시적으로 보존하고 비밀값을 제외했다.
- 동일 현상의 이중 감점→최대1개의group과 실제 적용 감점을 저장한다.
- dry-run 시 새Table이 없을 가능성→존재 확인과 기존Score relationship 로딩 억제로 Table 생성/쓰기 없이 계산한다.
- PostgreSQL JSONB의 Category key 순서 변화→UI는 Local/Internet/DNS/TCP/HTTP의 고정 표시 순서를 사용한다. 수치·정책은 바꾸지 않는다.
- 기존REPORT23은 Bklit 개편이었음→본문을 남겨24로 이동하고, 요청대로 v2를23에 추가했다.
- 자연스플라인이 점수 측정점 사이에서100초과처럼 보일 가능성→기존Line을 단조 보간으로 그려 범위 밖 overshoot를 방지한다. 측정값/점수/임계값은 그대로다.
- CSV 기본 CRLF가 Git whitespace 검사에 걸림→내보내기 줄 끝을LF로 지정하고 UTF-8 BOM은 유지했다. CSV 숫자와 원본DB값은 바꾸지 않는다.

### 23.15 한계

기본 경계는 환경/목적지에 따라 수동 설정한 값이며 절대 품질이 아니다. 작은 표본/Cloudflare partial/실제 System DNS0ms의 유래 미검증은 v1과 같다. RST는 정상 종료에서도 나타나므로 원인을 단정하는 근거로 쓸 수 없다. 여러 Category가 같은 netem 영향을 받을 수 있다. 국소Critical이어도 Overall 평균이 높아질 수 있어 단일 점수만으로 판단하지 않는다. Link 상태/Traceroute 확정 장애/iperf 점수는 근거 부족으로 도입하지 않았다. 기능 추가 전11건은 미Backfill이므로 점수 미계산으로 표시한다.

### 23.16 향후 개선

환경별 경계의 타당성을 검증하고 표본 수를 늘린다. Score Version을 변경해 비교하고 이전 결과는 보존한다. RST 연결 문맥·interface/link 실측·짧은 capture 개선·DNS raw 결과를 Agent에서 얻었을 때 평가 대상을 확장한다. 국소 장애를 중시하는 critical guard/min-category 표시는 다음 버전의 명시적 정책으로 검토한다. 현재20건을 재라벨/재측정/재AI 저장해 결과를 바꾸지 않는다.

## 24. NetDoctor v2.1 Health Score 정책 개선 (2026-10-04)

### 24.1 v1 검수에서 발견된 문제

가중 평균만으로 상태를 판정하면 일부 영역의 장애가 희석된다. 실제 #38은 Local15/Overall83인데 v1 normal, #34는 Internet Loss10%/TCP 재전송6.667% 및 Rule warning인데 Overall81.75로 v1 normal이었다. 단계형 경계의 큰 점프, 상관 Metric을 독립 장애로 오해할 가능성, 작은 TCP 표본, 단독 RST 감점, snapshot 재로딩 시 숫자 표기 차이도 검토했다.

현재 v1 구현 commit **2452a0e**를 **v2.0-health-score-v1** 태그로 보존하고 **feature/health-score-v1-1**에서 작업했다. 기존 v1.0-mvp 태그는 유지한다. Backend/Frontend 이미지는 `:v2.0-health-score-v1` 태그로 남겼고, 작업 전 DB 백업은 `reports/netdoctor-v2-before-v1-1-20261004.sql`(권한600, Git 제외)에 저장했다. API 키/비밀번호는 보고서·CSV·캡처에 기록하지 않았다.

구체 정책은 실험의 v1.1 점수를 추출하기 전에 `reports/health_score_v1_1_design.md`에 고정했다. 기존 가중치/Rule threshold를 변경하거나 측정값/기존 AI를 결과에 맞게 수정하지 않았다.

### 24.2 Score와 Status 분리

```text
Measurement ──→ Category Scores ──→ Weighted Overall Score ──→ Base Severity
                         │                                      │
                         └──→ Category Guard ────────────────────┤
Stored Rule Diagnosis ───────→ Rule Guard ────────────────────────┤
                                                               ▼
                                                    Final Health Status
Coverage / TCP sample_size ──→ Data Quality (별도)
Score + Status + Quality + Guard/Deduction Evidence ──→ DB / API / Dashboard
```

Score는 전체 품질의 가중 평균, Status는 관측 장애의 상태, Quality는 수집 범위/표본의 해석 한계다. 가중치는 Local20% / Internet25% / DNS15% / TCP20% / HTTP20% 그대로다. Base Severity는 ≥80 normal / ≥60 warning / <60 critical이며 최종 Status는 Guard와 Base 중 심각한 쪽이다. 호환 필드 `overall.severity`는 v1.1의 최종 Status이고 `base_severity`/`status`를 추가했다. 모든 숫자 점수는0~100이며 Guard가 점수를 임의 감액하지 않는다.

### 24.3 Severity Guard

설정 파일 `backend/app/health_score_v1_1.yaml`에서 관리한다.

| 관측 조건 | 최종 상태 최소값 | Guard code |
|---|---|---|
| 유효 Category <40 | warning | critical_category |
| 유효 Category <60, 위 조건 없음 | warning | warning_category |
| 저장 Rule warning | warning | rule_warning |
| 저장 Rule critical | critical | rule_critical |

Guard는 낮은 점수를 수정하거나 기존 Rule을 재작성하지 않는다. Guard threshold를 만족하면 Base가 이미 warning이어도 근거를 기록한다. Rule 없는 운영 저장/Backfill은 거부하여 누락 Rule을 normal로 추측하지 않는다. 순수 계산에서 Rule을 생략한 경우에는 Category Guard만 평가했다는 note가 있다. unavailable Category는 낮은 수치로 대체하지 않는다.

실제 #34는 **Score82.75 / Base NORMAL / Final WARNING**으로 평균 희석을 해결했다. #38은 선형 감점으로 Base 자체가 WARNING(78.73)이 됐지만 Local<40 및 Rule warning Guard도 기록한다. 별도 합성 테스트에서는 Overall>80, Local<40, Rule normal이어도 Final WARNING임을 검증했다.

### 24.4 Piecewise Deduction

기존 v1의 **양수 경계→감점 anchor를 보존**하고 인접 anchor 사이만 선형 보간한다. 감점0 시작점은 첫 v1 경계의 절반, Loss는0%로 정했다. 신규 정책을 기존20건 점수에 fitting하지 않았다. 마지막 anchor 이상은 최대 감점에 포화되며 같은 Metric에 여러 구간을 합산하지 않는다.

| 선형 Metric | 0 감점 시작 | 양수 anchor(값→감점) |
|---|---:|---|
| Gateway RTT(ms) | 10 | 20→25, 100→40, 200→50, 500→65 |
| Internet RTT(ms) | 75 | 150→30, 200→50, 500→65 |
| Gateway / Internet Loss(%) | 0 | 3→25, 5→35, 10→45, 20→60, 50→75, 100→100 |
| TCP retransmission(%) | 0.5 | 1→10, 5→25, 10→40, 20→60, 50→80, 100→100 |
| HTTP TTFB(ms) | 400 | 800→25, 1500→40, 3000→60 |

예: TTFB799ms 감점24.9375, 801ms 감점25.0214로 기존0→25점 점프를 없앴다. Loss0%는 감점0이다. DNS/ACK/RST/Zero Window/HTTP status/Total/Connect/TLS는 단계형을 유지하며, HTTP 시간/TCP 재전송·ACK/DNS resolver 최대1개 그룹과 영역100점 한도도 유지한다. `calculation`, `range_start/end`, `value`, 소수 `points/assessed_points`를 저장해 구간을 설명한다.

### 24.5 Cause Group

감점에 설명용 `cause_group`을 추가했다: RTT=LATENCY, HTTP timing=LATENCY_EFFECT, Ping Loss=PACKET_LOSS, 재전송/ACK/Zero Window=TCP_DEGRADATION. UI에서 LATENCY와 LATENCY_EFFECT를 “지연 관련 관측 효과”, PACKET_LOSS와 TCP_DEGRADATION을 “손실·전송 품질 관측”으로 묶고 모든 효과와 전체 가중 감점을 보여준다. cause_group은 동일 원인의 증명이나 독립 장애 개수가 아니다.

Category 간 상관 감점은 실제 여러 계층의 품질 저하를 나타내므로 숫자 계산에 유지했다. #26의 Gateway/Internet/HTTP 지연이 하나의 netem 영향을 함께 받을 수 있음을 그룹으로 설명하되 감점을 인과 모델로 상쇄하지 않는다. “이중 감점이 완전히 제거됐다”라고 주장하지 않는다.

### 24.6 TCP Low Sample

TCP `sample_size`와 `quality=low_sample`을 별도로 제공한다. YAML 최소50개보다 작은/미확인 표본은 낮은 해석 신뢰도를 표시한다. TCP 점수는 유지하고 Overall TCP 가중치20%도 그대로다. 실험20건은 모두25~40개 캡처로 low_sample이며 Overall은 모두low_confidence다. confidence는 통계 확률이나 AI 신뢰도와 동일한 값이 아니다.

RST1건의 기존10점 감점을 제거했다. **RST≥5**에 추가로 재전송≥5%, Duplicate ACK≥3, Zero Window≥1 중 하나가 있어야25점 감점한다. 반복 RST만 있거나 RST1건과 재전송이 있어도 단독 RST 감점은 없다. RST 관측 자체는 evidence/notes에 남고 정상 종료/서비스 동작에서도 발생할 수 있음을 알린다. 변경 이유는 단일 RST를 장비 장애처럼 과대해석하지 않기 위함이지 특정 실험 점수를 올리기 위함이 아니다.

### 24.7 Coverage / Data Quality

v1의 결측/coverage/가중치 재정규화 정책을 유지한다. null은0ms/100점으로 변환하지 않으며 실제0ms는 그대로 유지한다. unavailable 영역을 제외한 가중치로 Overall을 계산하되 유효 가중치 합<0.50이면 Score=null이다. Coverage는 제외 영역을 포함한 원래 가중치로 계산하여 누락을 숨기지 않는다.

Cloudflare DNS null은20건 모두 존재하고 그 자체로 성능 감점하지 않는다. #33은 System DNS, #34는 Google DNS도 null이다. DNS coverage는18건66.67%, 2건33.33%; Overall coverage는18건95%, 2건90%다. 성공한 Resolver의 응답에 감점 조건이 없으므로 DNS Score100이며 “모든 Resolver 정상”이라는 뜻이 아니다. 실제20건은5영역 모두 계산 가능하므로 가중치 재정규화는 불필요했고 결측 Category 재정규화는 자동화 테스트에서 검증했다.

Overall Quality는 unavailable 우선, 그다음 low_sample Category가 있으면 low_confidence, 결측/Collector 제한만 있으면 partial, 모두 충족하면 complete다. 따라서 실험20건은 low_confidence이며 coverage와 DNS partial도 별도로 표시된다. Quality만으로 장애 Status를 만들어내지 않는다.

### 24.8 Hash Canonicalization

v1.1부터 재귀적으로 key를 정렬하고 정수와 동일한 실수는 정수로 표현한 canonical JSON을 SHA256으로 해시한다. `0`/`0.0`, key 순서 차이는 동일 Hash이며 실제 경계/Weight 변경은 다른 Hash다. 기존 v1은 legacy payload/직렬화를 별도로 유지해 저장 Hash를 바꾸지 않았다.

- v1: `c64ff81ece540b6c0e8433f979e9422c13a40e2260793a62bc995368ab10df18`
- v1.1: `96d12b4a02c4859be65fa65ffb56e1bcda6bd6d60f9098f75c75602380f71ed1`

동일 버전 정책 충돌은 시작/Backfill/저장에서 거부한다. v1의 legacy Hash에 포함되지 않는 신규 Guard/선형/RST 지원/Cause Group 정책을 v1 이름으로 설정하는 것도 검증 단계에서 거부한다. float 표현 정규화는 정책 값 자체의 반올림이 아니다.

### 24.9 DB Versioning

기존 health_scores 테이블/JSONB 및 `(measurement_id,score_version)` UNIQUE를 사용했다. v1행20개 + v1.1행20개를 공존시켰으며 원본 Measurement/Rule/AI/v1 Score 행은 UPDATE/DELETE하지 않았다. v1.1 결과에 Base/Final/Guard/Quality/Cause Group/선형 구간 근거를 저장했다. 기존v1 정책을 재계산한20건의 점수·감점·측정 근거·coverage·정책 Hash가 저장값과 일치함을 확인했다.

Backfill: dry-run20건/INSERT0 → apply20건/INSERT20 → repeat20건/INSERT0. 범위21~40, 실제 Agent ID 및 모든 기존 Rule 존재를 검증한다. CSV 비교 내보내기도 두 버전 저장 결과를 읽고 DB를 변경하지 않는다. 주요 명령:

```bash
docker compose build backend frontend
docker compose up -d --no-deps backend frontend
docker compose exec -T backend python -m app.tools.backfill_health_scores --dry-run
docker compose exec -T backend python -m app.tools.backfill_health_scores --apply
docker compose exec -T backend python -m app.tools.backfill_health_scores \
  --dry-run --comparison-csv /tmp/health_score_v1_vs_v1_1.csv
docker compose cp backend:/tmp/health_score_v1_vs_v1_1.csv reports/health_score_v1_vs_v1_1.csv
```

실험20행 각각을 포함한 테이블 전체 JSON SHA256은 작업 전후 동일했다:

| 보존 대상 | 작업 전후 동일 Hash |
|---|---|
| measurements | 60309182f840e7c9e9569ad65feb13e9e6e0512696a70a6ea01ddd45f1a38ddc |
| rule_diagnoses | 8f84b7d406dda42fe23df0439c2f6df2395e9d64977838c98dcbcaed297efbae |
| ai_diagnoses | f046c20992493872b7202f4ed1ecc069cc31d826c38cbd9ef1a5132a095cade4 |
| health_scores(v1) | 6b2a7d8e0e40df66767f389ad09c3aaaa17090323a278ea3985250c729d734ac |

### 24.10 v1 vs v1.1 비교

아래는 **DB에 저장된 Overall Score**의 조건별 산술평균(n=5), 두 상태 열은 NORMAL/WARNING/CRITICAL 건수다. 원본4종 실험과 기존20개 AI 결과는 변경하지 않았다.

| Condition | v1 평균 | v1.1 평균 | v1 상태 N/W/C | v1.1 최종 상태 N/W/C |
|---|---:|---:|---|---|
| NORMAL | 100.00 | 100.00 | 5/0/0 | 5/0/0 |
| HIGH_LATENCY | 73.50 | 72.35 | 0/5/0 | 0/5/0 |
| PACKET_LOSS | 80.25 | 78.64 | 2/3/0 | 1/4/0 |
| MIXED | 75.90 | 71.38 | 2/3/0 | 0/5/0 |
| 합계 | — | — | 9/11/0 | 6/14/0 |

| Condition | v1.1 Local | Internet | DNS | TCP | HTTP |
|---|---:|---:|---:|---:|---:|
| NORMAL | 100.00 | 100.00 | 100.00 | 100.00 | 100.00 |
| HIGH_LATENCY | 49.85 | 49.84 | 100.00 | 100.00 | 74.59 |
| PACKET_LOSS | 76.00 | 61.00 | 100.00 | 79.66 | 86.29 |
| MIXED | 32.64 | 58.51 | 100.00 | 92.79 | 83.36 |

Score 차이는 연속식 감점이 기존 경계 아래부터 조금씩 반영되고 구간 내부에서도 값에 비례하기 때문이다. RST 단독 감점 제거는 일부 점수를 올린다. Guard는 위 숫자 평균을 바꾸지 않고 Status만 보호한다. #35는 실측Ping Loss0%여서 v1.1도 NORMAL(96.41)이며 설정Loss 조건15건 모두를 탐지했다고 주장하지 않는다. 장애 설정 조건15건 중14건 Warning(93.3%)이고 NORMAL5건 모두Normal이지만, 표본이 적으므로 일반 성능 보장이나 개선 유의성 검정으로 해석하지 않는다.

CSV: `reports/health_score_v1_vs_v1_1.csv`, 실제20행. v1/v1.1 Score·Base/Final Status·5영역·Quality·Coverage·TCP sample·Guard·버전별Hash를 포함한다. 이전 실험/Health Score CSV는 덮어쓰지 않았다.

### 24.11 대표 Measurement 검증

| ID / Condition | v1 Overall·Status | v1.1 Overall | Base → Final | Local / Internet / DNS / TCP / HTTP |
|---|---|---:|---|---|
| 22 NORMAL | 100 NORMAL | 100.00 | NORMAL → NORMAL | 100 / 100 / 100 / 100 / 100 |
| 26 LATENCY | 72.50 WARNING | 72.39 | WARNING → WARNING | 49.855 / 49.855 / 100 / 100 / 74.7914 |
| 31 LOSS | 69.75 WARNING | 66.12 | WARNING → WARNING | 40 / 55 / 100 / 65.001 / 81.8459 |
| 36 MIXED | 71.75 WARNING | 66.68 | WARNING → WARNING | 14.4222 / 43.1776 / 100 / 100 / 90.0228 |
| 38 MIXED | 83 NORMAL | 78.73 | WARNING → WARNING | 14.7111 / 88.72 / 100 / 100 / 93.0287 |
| 34 LOSS | 81.75 NORMAL | 82.75 | NORMAL → WARNING | 100 / 55 / 100 / 69.999 / 100 |

- #22: 성능 감점 없음. DNS 부분 측정과 TCP27개 표본 한계는 유지한다.
- #26: Gateway/Internet RTT202.9ms가 각각50.145점, TTFB809.733ms가25.2086점 감점된다. 동일 지연의 관련 효과를 그룹으로 설명하되 여러 영역의 관측 품질은 모두 반영한다.
- #31: Gateway Loss20%−60, Internet Loss10%−45, TCP8.333%−34.999, TTFB690.465ms−18.1541. RST1은 별도 감점하지 않는다.
- #36: Gateway RTT105.778ms−40.5778+Loss10%−45, Internet RTT104.556ms−11.8224+Loss10%−45, TTFB559.636ms−9.9772. TCP0%는 재전송 감점이 없고 표본27개 제한만 표시한다.
- #38: Local14.7111은 낮지만 숫자 평균78.73을 강제로 더 낮추지 않는다. Local<40 및 기존 Rule warning의 Guard 근거를 표시한다.
- #34: Internet55와 TCP69.999의 감점은 남고 RST1 감점만 제거되어 Overall은81.75→82.75로 올랐다. **Base NORMAL이어도 Final WARNING**이므로 국소 장애 보호가 숫자 점수와 독립적으로 작동한다.

### 24.12 Regression Test

기존41개와 신규23개를 합친 **Backend64/64**가 Host Python3.13과 배포 이미지 Python3.12에서 모두 통과했다. 기존 API/Rule 테스트 파일을 바꾸지 않았다. Frontend **3/3** 및 Vite/Docker build 성공. 새 운영 라이브러리는 추가하지 않았다. Selenium은 `/tmp`의 별도 검증용 venv에만 설치했다. 기존 FastAPI/anyio deprecation3건과 JS551.12kB 청크 크기 경고는 남으며 기능 오류는 아니다. 별도 lint script는 기존에 없다.

| 검증 | 입력/방법 | 실제 결과 |
|---|---|---|
| Guard | Category<40+Overall>80, Rule warning+높은Score, Rule critical | 숫자 불변, Final 상태 보호 성공 |
| 선형 경계 | 6Metric 모든 anchor 직전/정확/직후, 단조/상한, Loss0 | 큰 점프 없음, 범위0~100 성공 |
| TCP/RST | 작은 표본, RST1, 반복RST 단독/지원 근거 | low_sample 표시, 정책별 감점 성공 |
| 결측/coverage | DNS partial, 전체 결측 Category, 가중치 재정규화 | null 안전 처리, Quality 분리 성공 |
| Hash | 숫자 표기/key 순서/정책 변경, v1 재로딩 | canonical 동일/실변경 다름, v1 Hash 유지 |
| DB/Backfill | 두 버전 공존, dry/apply/repeat/conflict, Rule 누락 | 기존 결과 보존, 재실행0INSERT, 충돌/누락 거부 |
| 실제 API | 두 버전의 실험20개 Score 상세와 History 대조 | 20/20 각각 일치, Agent 정확, 시간순 |
| 서비스/인증 | localhost/LAN health, Frontend, Swagger, 무인증API/Caddy | 200/200/200/200, 401/401 |
| 새 업로드/AI fallback | 격리 SQLite + 기존Agent JSON + Ollama unavailable | Rule/Score 먼저 저장, 기존 출력구조와 fallback 유지 |
| 실제 Ollama | #34 Score82.75/StatusWARNING/low_confidence, 비저장호출 | qwen3.5:4b-q4_K_M, available=true, warning/MEDIUM |
| 실제 Dashboard | 실제Agent6사례, v1/v1.1전환, 원인/범위/표본 표시 | Score/Status/Quality 및 근거 정상, JS 오류0 |
| 기존 UI | 개요/상세/AI/이력, 새로고침, 밝은 테마, 폭500px | 기존 기능 유지, 4탭 모두 문서 가로 넘침 없음 |

실제 Ollama 응답의 Primary Cause는 “관측된 문제: 외부 구간 패킷 손실, TCP 재전송 증가”, confidence MEDIUM이었다. measured_facts 집합은 실제기존값과 일치하며 모델 출력에 점수/상태 수정 필드는 없었다. 기존 AI 행을 재저장하지 않았다. JSONB key 순서 때문에 측정 사실의 순서가 달라질 수 있어 동일 내용은 집합으로 비교했다.

Frontend에는 버전 선택과 분리된 Score/Status/Quality, Cause Group, 선형 구간, TCP 표본, DNS coverage 설명을 추가했다. v1 선택 시에는 Guard가 없는 기존 점수 기준 상태임을 별도 문구로 명시한다. 실제 이력에는 점수1개+기존지표6개, 총7차트를 확인했다. 버전 전환은 #34 v1 81.75/NORMAL ↔ v1.1 82.75/WARNING으로 검증했다. 캡처는 `reports/screenshots/health-score-v1-1-{22,26,31,36,38,34}.png`이며 API 키 입력란을 숨겨 촬영했다. Agent의 오래된 last_seen을 ONLINE으로 오인 표시하지 않았다.

작업 재개 시 NetDoctor3컨테이너가 약21시간 중지돼 있었으므로 기존 컨테이너/DB볼륨을 안전하게 다시 시작한 뒤 Backend/Frontend만 빌드·교체했다. 검증 초기에는 운영 이미지에 테스트 디렉터리가 없어 pytest 경로 오류가 났고, 테스트를 임시 잘못된 위치에 복사했을 때 상대 YAML 경로 때문에 실패했다. 운영 코드를 바꾸지 않고 `/app/tests`에 검증용 테스트를 복사해64개 모두 통과했다. Selenium XPath는 React의 분리된 text node를 문자열 전체로 비교하도록 고쳐 화면 검증을 완료했다.

### 24.13 한계

Weight는 학습/통계 최적화 값이 아니며 그대로 유지했다. 선형 onset과 Guard floor는 설정 가능한 내부 품질 정책이지 절대 품질/SLA 기준이 아니다. 여전히 Category 간 상관 감점은 존재하고 Cause Group은 이를 설명할 뿐 인과적으로 제거하지 않는다. 모든 Metric을 연속식으로 바꾼 것은 아니며 Base/Final 상태의 구간형 판단도 남는다.

TCP low_sample은 수치/가중치를 그대로 두고 한계를 표시하는 방식이며 추정 신뢰구간이나 표본별 Weight 조정을 계산하지 않는다. 작은 캡처의 반복 RST 지원 조건도 인과 확증은 아니다. Cloudflare partial, #33/#34 DNS 누락, 실제0ms 출처 미검증, 조건당5회/Agent1대/netem interface 전체 적용/iperf3미사용의 기존 실험 한계는 그대로다. 이번 검증은 저장된 실제20건 기준이며 운영Agent의 새로운 v2.1업로드는 아직 실행하지 않았다. 신규 POST/AI fallback은 격리된 테스트 DB에서 검증했다. 외부 Caddy는401 보호를 확인했지만 로그인 후 외부 브라우저는 따로 검증하지 않았다. LAN 브라우저는 실제 배포로 검증했다.

### 24.14 결론

**Explainable Score + Local fault protection + Smooth deduction + Data quality indication**을 기존 구조 위에 추가했다. NORMAL100점은 유지했고, #34처럼 높은 평균에서 Rule/영역 장애가 묻히는 Status 문제를 보호했다. v1과v1.1 저장 결과/정책/CSV는 공존하며 원본20개 Measurement/Rule/AI/v1 Score의 전체 행은 해시로 보존을 확인했다. README와 비교CSV·캡처를 업데이트하고 실제 운영서비스/API/브라우저/Ollama 및 자동화 테스트를 검증했다.

다음 단계는 실제 Agent의 신규측정1회에서 v1.1 자동 저장을 확인하고, 표본 수/목적지/환경을 늘려 정책의 일반성을 평가하는 것이다. 검증20건에 맞춘 추가 Threshold 조정이나 기존 Rule/AI 재생성은 수행하지 않았다.

## 25. Bklit 기반 Dashboard 개편 (2026-09-28)

- 기존 React 19 + Vite 8 + JavaScript 단일 화면(개요·측정 상세·AI 진단·이력), `sessionStorage` API 키, `/api/v1` 상대 경로와 Nginx 3001 proxy를 확인하고 이 계약을 유지했다. Backend/Agent/DB 및 실험 원본 데이터는 수정하지 않았다.
- 공식 Bklit registry 방식으로 Line Chart, Area Chart, Y Axis와 필요한 의존성만 설치했다. shadcn JavaScript 설정(`tsx:false`), Tailwind v4와 Vite 플러그인, Bklit chart 관련 컴포넌트를 추가했다. 생성된 chart loading label의 잘못된 상대 import와 CSS `var(----chart-*)`를 수정해야 빌드가 통과했다.
- 신규 화면은 Rule severity 기반 상태 배지(임의 Health Score 없음), 7개 KPI, Internet/Gateway RTT·손실·DNS·TTFB·TCP 재전송 6개 차트, 실제 측정 목록, 구조화된 AI 진단으로 구성했다. 숫자·시간·ID 툴팁과 결측 제외 건수를 제공한다. `null`을 0으로 취급하지 않으며 실제 0은 그대로 표시한다. Agent online을 추측하지 않고 마지막 수신 시각과 5분 기준을 명시한다. Backend에 없는 실험 label은 만들지 않았다.
- 검증: `npm test` 1/1 통과(결측 DNS/실제 0% 손실/직전값 변화/Rule 상태), `npm run build` 성공, Docker `npm ci` 및 빌드 성공(의존성 감사 취약점 0건). Vite는 Bklit 포함 JS 약 542.50 kB에 대한 청크 크기 경고를 냈으나 기능 오류는 아니다. 별도 lint 스크립트는 원래 없어서 실행하지 않았다.
- 배포: `docker compose build frontend && docker compose up -d --no-deps frontend`; Backend와 PostgreSQL 컨테이너는 재생성하지 않았다. 배포 후 localhost/LAN의 3001 및 Backend `/health`는 HTTP 200. 외부 Caddy `/NetDoctorServer/`는 비인증 요청에 HTTP 401(기존 보호 유지)이며, Caddy 로그인 후 화면은 별도 재검증 필요하다.
- Headless Firefox에서 실제 Agent `IKEAWOLF-SERVER-C`의 최신 측정 #40, 6개 chart SVG, 4개 탭, AI 진단 표시와 오류 배너 없음 확인. 최근 50건 선택 시 실제 보유 31건 표시, 측정 #22 ID 링크 클릭→상세·AI 진단, 밝은 테마 전환, 새로고침이 모두 동작했다. 기존 22.17의 “브라우저 시각 캡처 미실시”는 **당시 상태**이며, 이번 개편 후 개요 브라우저 캡처를 `/tmp/netdoctor-dashboard-bklit.png`에 생성했다. 발표용 대표 #22·26·31·36 개별 시각 캡처는 아직 별도 확인이 필요하다.

## 26. TCP/UDP 상세 Measurement Schema 구현 — Server 1단계 (2026-10-13)

### 26.1 목적·범위·작업 전 보존

`TCP_UDP_DIAGNOSIS_DESIGN.md`를 먼저 확인하고, 기존 FastAPI/JSONB 계약을 확장하여 TCP/UDP 상세 설정·실측·독립 실행 상태를 수신·검증·저장·조회할 수 있게 했다. **신규 Rule, AI 진단 확장, Health Score 정책, Dashboard, iperf3/UFW는 변경하지 않았다.**

기준 Commit `add4daeb2f34838b0467eae51f47c8dc10fd85cd`의 tracked tree는 clean이었다. 기존 논문·iperf 조사·설계 등의 untracked 자료를 확인하고 삭제/덮어쓰지 않았다. 작업 branch는 `feature/tcp-udp-measurement-schema`다. 원래 Backend 이미지는 `netdoctor-server-backend:pre-tcp-udp-schema-20261013` 태그로 보존했다.

root 전용 백업 경로: `/var/backups/netdoctor-tcp-udp-schema-20261013T222407/`. 프로젝트 자료 archive, PostgreSQL 전체 custom-format dump, UFW 파일, 실제 iperf3 unit을 보관했다. 백업 권한은 0700이며 API 키/비밀번호를 문서나 Git에 기록하지 않았다. DB dump의 table data 목록도 확인했으며 restore/DB 초기화는 수행하지 않았다.

### 26.2 확정 계약·변경 파일

`POST /api/v1/measurements`, 인증 Header `X-NetDoctor-Key`, `schema_version="1.0"`을 유지했다. `metrics.throughput` 기존 네 필드에 신규 23필드, 총 **27 Optional 필드**를 제공하고 `target_profile.iperf_port`를 추가했다. endpoint/DB 열을 새로 만들지 않았다.

| 파일 | 변경 내용 |
|---|---|
| `backend/app/schemas.py` | Optional 상세 필드, strict 수치/Enum, alias/UDP count/부분 상태 정합성 Validation |
| `backend/app/main.py` | 과거 응답의 누락 필드 null adapter, JSON-safe 422, 기존 AI 입력 네 필드 보존 |
| `backend/tests/test_throughput_schema.py` | 기존/신규 요청, 격리 PostgreSQL round-trip, 실패/범위/Regression 테스트 |
| `backend/tests/fixtures/throughput_full.json` | 모든 신규 필드와 다른 Collector를 포함한 명시적 가상 테스트 Fixture |
| `TCP_UDP_API_CONTRACT.md` | SERVER-C 구현용 최종 필드/매핑/단위/범위/예시/배포/복구 계약 |
| `TCP_UDP_DIAGNOSIS_DESIGN.md` | 기존 설계 내용을 변경하지 않고 보존, 이번 구현의 선행 근거 |
| `REPORT_SERVER.md` | 기존 내용을 유지하고 이 섹션 추가 |

TCP: target/sender/receiver Mbps, sender retransmits count, requested/actual duration, streams, protocol status. UDP: target/sender/receiver Mbps, receiver jitter/loss, lost/denominator/receiver packet counts, requested/actual duration, streams/datagram size/status. 공통: 계약 version, C→B direction, aggregate status, Client iperf version. `iperf_host`는 기존 target_profile 필드를 재사용한다.

### 26.3 Validation·부분 성공

- throughput은 실제 유한 JSON 숫자, count는 strict 정수다. 숫자 문자열/bool/소수 count/NaN/Infinity/음수/미정의 throughput 필드를 거부한다. target·duration·stream/datagram 크기는 양수, loss는 0~100, port는 정수 1~65535다.
- protocol Enum: `ok/error/timeout/skipped/unknown`. aggregate: `ok/partial/error/skipped/unknown`. 새 계약 marker는 두 protocol 상태를 요구한다. aggregate 생략 시 계산하고 모순된 상태는 422다.
- `ok`에는 receiver 측정값이 필요하고 실제 0은 허용한다. 실패/timeout/skipped에서는 해당 protocol 실측만 null로 요구하고 알고 있는 시험 설정은 유지한다. 성공한 다른 protocol 값을 삭제하지 않는다.
- Collector의 iperf3 항목이 존재하면 aggregate와 일치해야 한다. 항목 생략은 legacy 호환을 위해 허용한다. 다른 Collector partial은 전체 요청 실패 사유가 아니다.
- legacy `tcp_mbps/udp_mbps`와 신규 receiver는 **동일 수치**여야 한다. 별도 반올림으로 다르면 422다. 신규 receiver만 있는 새 요청은 legacy alias에 동일 값을 채우지만 old alias만 있는 과거 요청/행의 receiver를 추정해 채우지 않는다.
- UDP lost≤total, receiver counter≤total, lost/total과 원문 pct 차이 ≤0.01 percentage point를 검증한다. total 또는 receiver counter=0이면 jitter/loss_pct는 null이다. 이 오차는 Validation 허용량이지 Rule Threshold가 아니다.

### 26.4 UDP 분모의 설계 정정

구현 시 [iperf3 3.20 공식 집계 코드](https://github.com/esnet/iperf/blob/3.20/src/iperf_api.c)를 다시 검토하여 초기 설계의 `udp_total_packets = sum_received.packets` 매핑이 손실률 분모와 항상 같지는 않다는 것을 확인했다. sender count가 있으면 loss percentage 계산에서 이를 우선 사용하지만 receiver counter는 별도로 출력될 수 있다.

따라서 첫 profile(C→B, stream=1, omit=0)에서 `udp_total_packets`는 양의 `sum_sent.packets` 우선, 없으면 receiver counter를 사용하고, **`udp_receiver_packets` Optional 필드를 추가해 원문 receiver counter를 별도로 보존**한다. sender635/receiver615/lost40 사례의 손실률은 40/635와 맞춰 검증하며 40/615로 원문 pct를 바꾸지 않는다. 기존 설계 문서는 당시 기록으로 그대로 두고 최종 계약에 정정 이유·매핑을 명시했다. 구버전/profile은 별도 검증 없이 일반화하지 않는다.

### 26.5 PostgreSQL·조회·기존 데이터 무결성

기존 `measurements.metrics`/`target_profile` JSONB를 재사용하므로 **DB Migration 없음**. 신규 요청의 model serialization 전체를 저장하며 POST/GET/Diagnosis/History 경로에 동일 상세 값이 반환된다. 과거 throughput 객체의 누락 신규 필드는 응답에서만 null을 붙이고 기존 DB 행은 수정하지 않는다. 과거 throughput 자체가 null이면 그대로 유지한다.

ID21~42의 Measurement, Rule Diagnosis, AI Diagnosis, 두 정책의 Health Score와 저장 snapshot을 포함한 전체 행 JSON의 작업 전후 MD5:

```text
51805f0ec58341248be3ec12585a518d
```

**before/after 동일**이다. Measurement22행, v1 Score20행, v1.1 Score22행 그대로이며 없는 과거 Score를 생성하지 않았다. AI/Rule/Score/YAML/DB 모델/Compose/기존 설계의 SHA256도 동일했다. History에서 실제 Agent ID와 ID21~42 존재, timestamp 순서를 확인했다.

실제 ID42 조회값 TCP5.236 Mbps / UDP2.002 Mbps / jitter0.4101799845633257 ms / loss0%는 변함없다. 새 receiver/target/count/status/port는 null이며 과거 시험 설정을 복원했다고 주장하지 않는다.

### 26.6 Rule·AI·Health Score 보존

Rule Engine/YAML, Health Score v1/v1.1 모듈·설정·정책 snapshot, AI 모듈/System Prompt/출력 구조는 변경하지 않았다. 신규 필드는 Rule/Score 계산에 사용하지 않으며 Severity Guard의 Rule도 추가하지 않았다.

기존 AI가 metric 숫자를 measured_facts로 취급하므로 호출부에서 throughput의 **기존 네 필드만** 전달하고 신규 port를 제외했다. 이는 진단 기능 확장이 아니라 신규 target/requested duration/count 등이 기존 AI 사실 목록에 유입되는 것을 막는 하위 호환 조치다. fallback 역시 기존 측정 사실을 유지한다. 새 AI 추론/기존 AI 재생성은 수행하지 않았다.

### 26.7 테스트 결과

Backend 기존64개 + 신규83개 = **147/147 통과**, Host Python3.13/Pydantic2.13.5 및 배포 이미지 Python3.12/Pydantic2.14.1에서 확인했다. Frontend 기존 **3/3 통과**. 기존 테스트 파일을 변경하지 않았다.

신규 DB 테스트는 외부 네트워크/포트가 없는 별도 PostgreSQL16 tmpfs 컨테이너, DB명 `netdoctor_schema_test`, 테스트별 rollback 트랜잭션을 사용했다. pg_typeof(metrics)=jsonb를 실제 확인하고, 요청 → Validation → model_dump → JSONB → DB read → 5개 조회 API의 모든 신규 값/상태/target을 비교했다. 운영 DB에 가상 Measurement를 생성하지 않았고 테스트 종료 후 임시 DB 컨테이너만 제거했다.

| 검증 목적 | 입력·예상 | 실제 결과 |
|---|---|---|
| 기존 Schema1.0 | 신규 필드 없는 기존 fixture, 저장·조회 성공 | PASS |
| 신규 전체 필드 | 신규 27필드+port, JSONB/응답 동일 | PASS |
| 부분 성공 | TCPok/UDPerror, TCPerror/UDPok, timeout 조합 | 성공한 쪽 보존, PASS |
| skipped | 두 protocol skipped, 실측 null | 상태/설정 보존, PASS |
| UDP count·비율 | lost>total, receiver>total, 비율 불일치 | 422, PASS |
| UDP 실제 분모 | sender635/receiver615/lost40 | sender 분모로 정합성 검증, PASS |
| 0개 표본 | total=0 또는 receiver=0, 지터/손실 수치 존재 | 422; null 허용, PASS |
| 수치 범위·자료형 | 음수, loss>100, bool/string/소수 count, 잘못된 Enum | 422 및 저장 없음, PASS |
| 비유한수 | NaN/+Infinity/−Infinity, 6개 대표 필드 | JSON-safe 422, PASS |
| alias | 동일/충돌/신규만/기존만 | 동일값 유지/422/alias 채움/receiver null, PASS |
| 과거 조회 | ID42 형태의 네 필드 JSONB | 응답 새 필드 null, 원본 불변, PASS |
| 기존 Rule | 상세 성능 값 추가 전후 기존 정상 fixture | Rule 결과 동일, PASS |
| Score | 상세 값 추가한 정상 fixture, 기존 v1/v1.1 테스트 | 계산/저장 호환, PASS |
| AI 계약 | 기존 measured_facts/응답/fallback, 신규 설정 제외 | 기존 네 필드만 전달, PASS |
| OpenAPI | Schema properties와 Fixture 필드 집합 비교 | 27필드 + port, PASS |

재현 핵심 명령: `.venv/bin/python -m pytest backend/tests -q`, `npm --prefix frontend test`. PG 검증은 `DATABASE_URL`과 `NETDOCTOR_TEST_DATABASE_URL`을 둘 다 격리 DB로 지정하고 tests를 배포 이미지의 `/app/tests`에 read-only mount해 실행했다. 운영 URL은 사용하지 않는다.

### 26.8 배포·회귀 확인

핵심 명령: `docker compose build backend`, `docker compose up -d --no-deps backend`. 최종 Backend 시작 시각 **2026-10-13 22:57:03 KST**, manifest SHA256 `3ece66d97eaf85f402424983129c08a01260c09aed7e9a36776ff56c9012e1a6`. Frontend/PostgreSQL을 재생성·재시작하지 않았다.

| 실제 운영 검증 | 결과 |
|---|---|
| localhost/LAN Backend `/health` | HTTP200 |
| `/docs`와 `/openapi.json` | HTTP200, 27필드+port 배포 반영 |
| 실제 Agent 조회 | HTTP200 |
| ID42 Measurement/Diagnosis/Health Score | HTTP200 |
| Agent History | HTTP200, ID21~42/시간순 유지 |
| 무인증 Measurement 조회 | HTTP401 유지 |
| Dashboard3001 및 API proxy | HTTP200 |
| PostgreSQL | healthy, 기존 시작 시각 유지 |
| Ollama | active, Backend 설정 URL의 `/api/tags` HTTP200, 기존 선택 모델 존재 |
| UFW와 iperf3 unit | backup 대비 diff 없음 |
| iperf3 실행 | PID3263429, NRestarts0, 192.168.0.201:5201 유지 |

### 26.9 발생 문제·한계·남은 단계

1. 초기 테스트 두 건에서 fixture 비교가 int/float 문자열 정규화와 session 종료 후 expired ORM 접근 때문에 실패했다. expected 입력을 기존 Pydantic 방식으로 정규화하고 id를 먼저 보관하는 테스트 수정으로 해결했다. 운영 DB/정책을 수정하지 않았다.
2. NaN/Infinity를 거부할 때 Validation error에 원문 비유한수가 포함되어 기본 JSON 응답이 실패할 수 있었다. 새 handler는 같은 detail 구조의 JSON-safe422를 반환한다.
3. UDP receiver count와 loss 분모 차이는 공식 코드 확인 후 정정된 계약과 테스트를 추가해 처리했다. 다른 버전/-O/reverse/bidir/다중 stream은 아직 별도 파싱 검증이 필요하다.
4. Docker buildx 미설치로 Compose Bake 경고가 있었지만 기존 builder로 빌드 성공했다. requirements의 기존 transitive 범위 때문에 새 이미지 Pydantic은2.14.1이고 Host는2.13.5다. 두 환경 모두147개 통과했으며 새 의존성/requirements 변경은 하지 않았다.
5. 기존 on_event/anyio 관련 deprecation3건은 남는다. 이번 Schema 작업과 무관한 수명주기 refactor는 수행하지 않았다.
6. Ollama는 기존 LAN IP에 bind되어 localhost11434 probe가 연결되지 않았으나 Backend의 실제 설정 URL `/api/tags`는 정상이다. bind/서비스를 변경하지 않았다.
7. Dashboard 소스·서비스는 변경하지 않았고 HTTP/API proxy 및 기존 테스트를 확인했다. 이번 단계 실제 브라우저 DOM/화면 캡처는 별도로 수행하지 않았다.
8. **서버 1단계 PASS**: 수신·검증·JSONB·조회·보존·배포·문서·테스트 완료. 실제 SERVER-C의 신규 상세27필드 Measurement 전송/원문 대조는 다음 통합 단계다. 그 뒤 설계에 따른 성능 Rule/AI 연동/UI를 단계별로 구현한다. Health Score v1.1은 이번 단계 그대로 유지했다.
9. 최종 commit 시 Git user identity가 설정되어 있지 않아 실패했다. 기존5개 commit에서 확인한 프로젝트 작성자 `NetDoctor Developer <netdoctor@localhost>`를 `git -c user.name=... -c user.email=... commit`의 일회성 옵션으로 재사용했다. 개인 작성자 정보를 추정하거나 전역 Git 설정을 변경하지 않았다. 관련7파일만 commit하고 기존 논문·iperf 운영자료 등은 untracked 상태를 보존했다. Git push는 수행하지 않았다.

계약 문서는 `TCP_UDP_API_CONTRACT.md`, 전체 Fixture는 `backend/tests/fixtures/throughput_full.json`이다. 기존 실험·Score 결과에 맞춰 데이터/Threshold를 사후 수정하지 않았다. 운영 rollback은 보존 Backend 이미지로만 수행하며 상세 Agent 업로드를 먼저 중지/legacy 전환해야 한다. DB restore는 일반 코드 복구에 필요 없고 기존 서비스/UFW를 변경하지 않는다.

## 27. 발표용 Binance 기반 Network Observability Dashboard 개편 (2026-11-27)

### 27.1 기준·범위·보존

사용자가 제공한 `DESIGN-binance.md` 전체와 실제 React 화면·API·Bklit 컴포넌트를 검토한 뒤, 별도 `feature/binance-observability-dashboard` branch에서 Frontend를 개편했다. 기존 branch의 사용자 변경 `docker-compose.yml` 및 논문/iperf 자료는 유지했다. Backend/DB/Rule/AI/Health Score/Caddy/UFW는 수정하지 않았다.

변경 전 소스는 root 전용 `/var/backups/netdoctor-dashboard-20261127T230802/frontend-before.tar.gz`, 기존 운영 이미지는 `netdoctor-server-frontend:pre-binance-20261127`로 보존했다. Frontend만 build/교체했으며 Backend 시작 시각 `2026-11-27T02:22:49.382761243Z`, PostgreSQL 시작 시각 `2026-11-27T02:22:36.8516326Z`는 그대로다.

기존 ID21~43 Measurement/Rule/AI/두 Score 정책과 snapshot을 포함한 전체 행 JSON MD5는 작업 전후 **`d3a23e7139d0ff4329b439ec0c1e82ee`로 동일**하다. 다른 최신 데이터도 이번 작업에서 수정하거나 업로드하지 않았다. 실제 화면은 Agent가 전송한 최신 #44를 표시하며 가상 운영 데이터를 만들지 않았다.

### 27.2 디자인 기준과 적용

Unslop by Damir Sokolovsky (@heydamir), [heydamir/unslop](https://github.com/heydamir/unslop), CC BY4.0을 `.agents/skills/unslop`에 프로젝트 전용으로 설치했다. 원문 credit를 유지했고 전역 스킬/다른 프로젝트는 변경하지 않았다. 다음 턴부터도 사용할 수 있다. 지침과 필수 tokens/signs/refs/visuals 문서를 직접 읽고 참고 화면을 확인했다. 사용자 요청으로 디자인 방향 승인을 받은 상태에서 구현을 진행했다.

디자인 방향은 **정확함·절제·선명함을 갖는 검정·노랑 네트워크 관제 화면**이다. MD의 검정 표면/노랑 강조/표·숫자 위계와 Unslop의 간격→색→아이콘→문구→글자→배치→세부→시각→모션 검수를 결합했다. 두 자료의 굵기/간격/모서리 규칙이 충돌하는 부분은 NetDoctor의 발표 가독성과 기능 보존을 우선했다. Binance 로고·전용 글꼴·거래소 기능·홍보 이미지는 넣지 않았다.

| 주요 파일 | 변경 |
|---|---|
| `frontend/src/main.jsx` | 전체 화면 shell, 한글 제목, 접히는 연결 설정, 주 RTT/점수 병렬 배치, 진단 브리핑 |
| `frontend/src/styles.css` | 검정/노랑 디자인 토큰, 밝은 테마 대비, 카드/표/아이콘/반응형/keyboard focus |
| `components/dashboard/HealthScorePanel.jsx` | 개요 compact 및 감점 펼침, Score/Status/Quality 분리, 상세 근거 유지 |
| `DiagnosisPanel.jsx` | 간결한 브리핑과 전체 AI 진단, 사실/규칙/가설/권고 구분 |
| `TimeSeriesPanel.jsx` | 주/보조 차트 높이, 단위/툴팁/결측 표기, 실제 관측점 연결선 안내 |
| `MetricCard.jsx`, `MeasurementTable.jsx` | 직전 비교 기준, 숫자 정렬/선택/상태/표 접근성 |
| `Icon.jsx` | 일관된 native SVG 아이콘, 새 런타임 패키지 없음 |
| `frontend/src/lib/dashboard.js` 및 테스트 | 기존5분 수신 기준 유지, null/잘못된 시각/미래 시각의 최근 수신 오표시 방지 |
| `frontend/tests/browser_smoke.py` | 실제 브라우저 GET 전용 회귀 검증과 캡처 |
| `frontend/package-lock.json` | 기존 빌드 도구 보안 경고 해결 |
| `frontend/DESIGN_NOTES.md` | 디자인 근거·출처·테스트·운영/복구 방법 |

### 27.3 화면과 기존 기능

개요: Agent·마지막 수신 시각, 큰 Health Score/최종 상태/측정 신뢰도, 5영역 점수, 가장 큰 Internet RTT 차트, 6개 실측 KPI, 규칙/AI 브리핑, 나머지5개 차트, 최근 측정 표. 감점 상세는 개요에서 접혀 있고 영역 클릭 시 펼쳐진다. 상세 화면에서는 원래의 coverage/표본/가중치/감점값/기준/설명 그룹을 확인할 수 있다.

측정 상세/AI 진단/이력의 기존 탭을 유지했다. v1/v1.1 선택과 측정 ID 유지, Agent/최근20·50·100건 필터, 새로고침, 실제 표의 ID→상세 이동, 밝은/어두운 테마, Loading/Error/Empty를 검증했다. API 키는 기존 sessionStorage 정책을 유지하며 연결 뒤 입력 영역을 접는다. 인증 실패 시 다시 펼치고 마지막 성공 데이터가 남아 있으면 stale 안내를 표시한다.

AI 화면은 실측 사실/규칙 근거/AI 가설/권고를 4개 명시적 영역으로 나눈다. 데이터가 없으면 미측정·대기를 표시하며 0이나 정상으로 합성하지 않는다. Health100점과 DNS부분 측정/TCP작은 표본은 함께 보존한다. 녹색/빨간색은 거래 가격 상승·하락이 아니라 실제 NetDoctor 상태 의미로 사용한다. 숫자 Threshold나 판정 로직을 UI에 추가하지 않았다.

### 27.4 검증 결과

- 기존 Frontend3개 + 신규 수신 시각 경계1개 = **4/4 테스트 통과**. 로컬 Vite8.4.0 build 및 Docker `npm ci && npm run build` 성공.
- Firefox/geckodriver 실제 화면에서 API 키 연결, 실제 Agent, 개요6차트/6지표, 감점 펼치기, 이력7차트, 표 상세/수집기, #34 v1↔v1.1 선택·측정 유지, AI4영역, 테마, 새로고침/오류 상태를 확인했다.
- 1600px/1024px 및 실제390px iframe viewport에서 문서 가로 넘침이 없었다. Firefox의 최소 창 폭500px 제한 때문에 모바일은 테스트 안의390px iframe으로 확인했으며 운영 코드에 iframe을 추가하지 않았다.
- Loading/Empty는 브라우저 메모리 안에서만 GET 응답을 지연하거나 빈 목록으로 대체해 검증했다. 실제 측정처럼 저장·캡처하지 않고 운영 DB 쓰기를 하지 않았다. 잘못된 키는 실제401 응답으로 Error/stale 안내를 검사했다.
- 내부 Frontend/정적 JS·CSS/기존 API proxy/Backend health 모두HTTP200. 외부 `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/`는 TLS 검증 성공 및 비인증401로 기존 보호를 유지한다. Caddy 로그인 후 외부 브라우저는 별도 미검증이다.
- Backend/DB 시작 시각과 보호된 데이터 해시, Backend·Rule·AI·Score 코드 SHA256 및 사용자가 수정한 Compose SHA256이 동일했다. Frontend 소스/정적 이미지 외 서비스 설정 변경 없음.

캡처는 `reports/screenshots/dashboard-before-binance.png`, `dashboard-binance-overview.png`, `dashboard-binance-diagnosis.png`, `dashboard-binance-mobile.png`이다. 실제 조회 데이터로 촬영했고 연결 키 입력은 접거나 숨겨 비밀값을 노출하지 않았다. 전후 비교·발표 준비에 사용할 수 있다.

### 27.5 발견 문제와 해결·남은 한계

초기 자동화에서는 차트 ResizeObserver 갱신 전 순간 가로 크기를 검사해 실패했다. 실제 크기가 안정된 후 검사하도록 수정했고, Firefox 최소 창 폭은 실제390px iframe 검증으로 분리했다. 비밀번호 입력 복원에서 WebDriver 키 입력과 React controlled input 차이로 테스트가 실패하여, 오류 상태 검사 후 정상 sessionStorage로 reload해 남은 상태 검사를 수행하도록 테스트를 정리했다. 사용자 데이터나 API 인증 정책을 변경하지 않았다.

빌드에서 기존 Vite/source-map-js의 high 경고2건을 확인했다. 공식 [source-map-js advisory](https://github.com/advisories/GHSA-68fv-2mgg-jv7q) 및 [Vite advisory](https://github.com/advisories/GHSA-rq7h-c2jc-7f22)를 검토한 뒤 같은 Vite8 계열에서 lockfile을 갱신했다. Vite8.3.1→8.4.0, source-map-js1.2.4 및 관련 빌드 의존성으로 업데이트하여 **npm audit0건**을 확인했다. React19.3.0/Bklit 및 API 계약은 유지했고 새 UI 라이브러리는 추가하지 않았다.

약558kB 단일 JS 청크 크기 경고와 Compose의 buildx/Bake fallback 경고는 남는다. Frontend는 production Nginx 정적 배포이며 Vite 개발 서버를 공개하지 않았다. 이번에 번들 전면 분할, heartbeat/자동 새로고침, 실험 라벨, 새로운 Score/AI 정책, 생성 이미지/스토리 영상은 추가하지 않았다.

완료 판정: 발표용 Frontend 전면 개편·기능 보존·빌드·실제 브라우저 회귀·Frontend 단독 배포 완료. 외부 인증 후 최종 사용자 화면은 사용자가 확인하면 된다. 복구는 보존 Frontend 이미지를 재태그하여 `docker compose up -d --no-deps frontend`로 수행하며 DB restore/전체 Compose down은 필요 없다.

## 28. TCP/UDP Performance LAB 진단 및 Dashboard (2026-11-29)

### 28.1 환경 확인·보존

SERVER-B `192.168.0.3/enp6s0`, SERVER-C `.4/enp1s0`. 복구된 Ollama·PostgreSQL·Backend·Dashboard·iperf3 보호정책을 확인했다. branch `feature/tcp-udp-performance-lab`에서 작업했고, 복구 tag `recovery/pre-tcp-udp-performance-20261129T211722`, 기존 이미지 및 사용자 전용 snapshot을 확보했다. 기존 Compose 미커밋 변경/논문 자료를 삭제하거나 commit에 섞지 않았다.

#45의 실제27필드가 PostgreSQL JSONB와 인증 GET에서 정확히 일치한다. TCP target5/sender5.23940103771096/receiver5.2387536084077775 Mbps, 재전송0, 실제3.002363초. UDP target2/sender2.003001122089165/receiver2.0027202182570414 Mbps, jitter0.021665299997132167ms, loss0%, lost/total/receiver counter0/519/519, 실제3.001965초, Datagram1448bytes. 두 protocol ok이며 값이 Agent의 반올림 보고와 일치한다.

### 28.2 독립 LAB 평가

`backend/app/performance.py`와 `iperf_rules.yaml`을 추가했다. 정책 `iperf-lab-v1`: receiver/target<0.90, UDP loss>3% 및 lost≥3, jitter>20ms를 후보로 사용한다. 실제시간≥5초·UDP total≥500·단일stream·대상/방향/계약/Client version 등 설정 확인이 선행된다. 기존 설계의 후보값을 유지했으며 실험값에 맞춰 조정하지 않았다. TCP 재전송은 count만으로 높은 재전송률을 만들지 않고 cutoff null/판정비활성이다.

모든 Rule은 code/state/value/unit/threshold/evidence/missing_fields/reason/recommendation/cause_group을 반환한다. 정상범위 위반 미관측, 성능저하 관측, LOW_SAMPLE, 데이터부족, 설정불명, skipped, 오류를 구분한다. 동일 UDP loss/rate 저하는 UDP_DELIVERY로 묶고 rate를 보조근거로 보존한다. #43은 PARTIAL(TCP ok/UDP error), #44는 SKIPPED, #45는 수집성공이지만 3초 short_test로 INSUFFICIENT_DATA다.

기존 `diagnose`와 Score Guard에는 IPERF Rule을 전달하지 않는다. health-score-v1/v1.1의 공식·설정·저장행은 변경하지 않았다.

### 28.3 API·DB 및 AI

기존 Agent POST/27필드/인증을 유지한다. Measurement/Diagnosis/History 응답에 additive `performance_evaluation`을 제공하고 GET `/api/v1/measurements/{id}/performance`를 추가했다. 현재 정책 snapshot/hash 및 `computed_on_read=true`로 당시 저장 진단과 구분한다. 기존 설계의 DB열 추가 대신 이번에는 읽기 전용 평가를 채택해 migration/backfill/과거 진단 갱신을 피했다. 향후 정책 변경 시 조회 결과가 달라질 수 있다는 한계는 명시한다.

POST `/api/v1/measurements/{id}/performance-analysis`는 명시적 비저장 AI 호출이다. Target·설정, Sender/Receiver실측, 계산비율, LAB평가를 분리해 전달한다. observed allowlist로 설정값·alias 중복을 facts에서 제외하며 서버가 facts/primary/rules를 재구성한다. 기존 AI행은 그대로다. 신규 업로드의 기존 단일 AI호출에는 새 성능 context를 제공한다. 가설은 별도hypotheses에 두고 숫자/최대대역폭/장애위치 단정 문구를 제한한다. 실패하면 available=false, 규칙/실측 표시를 유지한다.

### 28.4 UI

기존 Binance 기반 화면과 인증·테마·점수정책·이력·측정선택을 유지하고 PerformancePanel/PerformanceHistory를 추가했다. Target/Sender/Receiver bar, TCP count/시간, UDP jitter/loss/lost·total·receivercounter, LAB상태·품질·부족항목·근거, 명시적AI버튼을 제공한다. 이력은 기존7개 차트에4개성능차트를 더하되 목표/대상/방향/interface/IP/시간/stream/datagram/version별로 비교한다. 실패와 미실측은 null/미측정이며 실측0만 숫자로 표시한다.

### 28.5 테스트·문제와 해결

격리 SQLite Backend174개(기존147+신규27), Frontend7개(기존4+신규3), production build가 통과했다. 이미지 내부의 독립 network-none 테스트도174개 통과했다. 기준 전후 ID21~45 Measurement25행·Rule25행·AI25행·Score45행은 canonical JSON 완전일치이며 SHA256은 `8329e81dfb181a317f45bdb8e457587f4d11564759e9605c17bc52b084ca2f1e`다.

초기 브라우저 자동화의 React 분리 text-node XPath를 normalize-space(.)로 수정했다. 첫 실제AI 호출에서는 Ollama가약79초 응답했으나 Nginx기본60초를 넘어 브라우저가 실패했다. 성능AI 경로만 proxy_read_timeout150초로 조정하고 입력context중복을 제거하며 Pydantic 기반 짧은 narrative Schema를 적용했다. 기존API/인증/Caddy/UFW는 변경하지 않았다. 수정 후 실제AI는약31초로 성공했고 LOW 신뢰도로 짧은 시험임을 설명했다. Firefox는 #43/#45·점수정책·기존AI·이력11차트·테마·Refresh·오류·로딩·빈상태·390/1024/1600px 가로넘침없음/수집된JS오류없음을 확인했다. 최종 재검증에서는 실제AI의 facts12개도 #45 원본과 전부 일치했다. 결과available=true/stored=false이며 기존AI행은 바뀌지 않았다.

### 28.6 발표 자료·한계

실제 #45 평가 `reports/performance_45_evaluation.json`, #43/#45·AI·반응형 화면은 `reports/screenshots/tcp-udp-performance/`에 저장한다. 상세기준/변경파일/검증/롤백은 `TCP_UDP_DIAGNOSIS_IMPLEMENTATION.md`에 기록했다.

현재 3초 실측은 연동 검증이며 운영 장애 탐지 기준의 검증은 아니다. 반복 유선baseline/충분한 표본/hold-out 검증, TCP 재전송 cutoff 결정, 필요 시 평가 immutable저장이 후속 과제다. 신규 부하시험/장애주입, 멀티Agent, Health Score v1.2는 수행하지 않았다.

최종 판정: LAB/Preview 구현·Backend/Frontend 배포 **PASS**. 전체Measurement44건/최신45, Backend·Dashboard200, PostgreSQLhealthy, iperf3정상·기존보호정책유지, 새AI미인증요청401. 기존ID21~45 보존 지문은 최종 재검증에서도 동일하다. 외부 인증 경로는 별도 사용자 확인이 남는다.

## 29. 최종 TCP/UDP 실측 진단 검증 (2026-11-30)

### 29.1 자료와 검증 기준

SERVER-C의 2026-11-29 실제 유선 기준선 ID46~50 및 격리 veth 실험을 읽기 전용으로 평가했다. 자료는 `reports/final_tcp_udp_validation/`에 256개 파일로 보존했다. SHA256SUMS 254항목 전부 통과했고 manifest 및 별도 Agent 보고서 SHA-256도 B/C에서 일치한다. 원본 cookie 가능성 때문에 0700 디렉터리와 로컬 Git 제외 규칙으로 보호한다.

격리 실험은 계획25세트 중13세트 시도, 12세트 완전 성공·JITTER-03 1세트 부분 성공·12세트 미실행이다. 미실행은 평균/탐지 분모에서 제외했다. 실제 원본365개 수치와 Agent 통계105행을 독립 재계산·대조하여 일치했다. Agent 실행기/집계 스크립트는 실행하지 않았다.

기존 `iperf-lab-v1` snapshot/hash `6226a99a068e35162bfbb94e5c52764083f02771d226a14ccac4fa389a03cd1f`를 고정했다. 비율<0.90, UDP loss>3% 및 lost≥3, jitter>20ms, 실제시간≥5초, UDP total≥500, 단일stream 조건을 변경하지 않았다. TCP 재전송 경고는 비활성이다.

### 29.2 유선 기준선과 원문 비교

5건 모두 TCP/UDP 수집 성공, 실제시간 약6초·UDP total1037로 평가 가능하며 NO_VIOLATION/complete다. TCP 평균5.066002Mbps, UDP 평균2.001347Mbps, UDP 평균지터0.080353ms, 손실0%다. 실제 상세27필드는 Agent 원문·DB·조회 결과에서 일치한다. Health Score v1.1도 자동 생성 경로 및 created_at과 부합하며 100/100/95.12/100/100이다.

전체 원문 동일 여부에는 예외가 있다. Agent가 보낸 `metrics.dns.query_success`는 기존 DNS Schema에 없는 추가 필드여서 DB에 저장되지 않는다. 5건 모두 이 차이를 baseline CSV에 명시했다. 선언된 Schema로 직렬화한 결과 및 TCP/UDP27필드는 일치하며 기존 코드/DB를 수정해 보충하지 않았다. Cloudflare null과 collector partial도 유지했다.

#48의95.12점은 HTTP TTFB790.435ms에 대한 기존 선형 감점의 결과다. HTTP Rule800ms 초과 경고가 아니고 TCP/UDP 오탐도 아니다. 기존 Health Data Quality low_confidence와 성능자료 complete는 평가 범위가 다르다.

### 29.3 실제 엔진 결과와 두 관점의 평가

| 조건 | TCP/UDP 성공 n | 실제 경고 | 비고 |
|---|---|---|---|
|격리 NORMAL|3/3|없음|모든 활성 기준 내|
|DELAY100ms|3/3|없음|현 정책에 직접 RTT/고정지연 Rule 없음|
|JITTER50±20ms|3/2|TCP 목표 미달3건|UDP 지터는13.430737~17.025369ms로20ms 이하|
|LOSS5%|2/2|UDP 손실2건|실제손실5.785921~6.075217%; UDP비율은0.90 이상|
|BANDWIDTH3Mbps|2/2|TCP 목표 미달2건|TCP목표5Mbps, UDP목표2Mbps로 한계 대비 조건이 다름|

실제18자료(유선5+격리13)의90Rule행은 NO_VIOLATION62/DEGRADED7/POLICY_DISABLED18/TEST_ERROR3이다. TEST_ERROR3은 UDP시험1건의 Rule3개이며 실패3건이 아니다. 미실행60Rule행은 NOT_EXECUTED로 별도 표시했다. 실제90행의 고정 정책 일관성은 모두 확인했다. 이를 일반 장애 정확도100%로 부르지 않는다. 설정 장애 대비 관측과 Metric/Rule 일관성을 구분하며 단일 정확도를 산출하지 않았다. UDP jitter 양성 및 실제 중복 경고 억제 양성은 미검증이다.

### 29.4 JITTER와 UDP 실패 분석

JITTER TCP Receiver 평균0.807224Mbps(n3), SD0.099568이다. Sender도0.698815~1.048410Mbps로 감소했고 max cwnd5792~8688bytes, mean RTT54.290~55.724ms, reorder events74~84, retransmits1/0/1이 원본에서 관측된다. 0Mbps sender interval도 각각1/2/1개 있다. sender-egress netem/TSQ/지연변동·재정렬·혼잡 윈도 상호작용은 가능한 해석이나 단일 원인은 입증되지 않았다. 동일 커널 veth 결과를 유선/ISP 장애로 일반화하지 않는다.

JITTER-03은 TCP 성공 후 UDP가 약0.090536초에 exit1/Connection reset by peer로 실패했다. 대상은 격리198.18.0.2의 listener다. UDP 제어 연결 오류는 확인되지만 listener stdout/stderr가 DEVNULL이라 상세 원인은 미확정이다. UDP 실측은 null로 유지했고 0Mbps/100%손실로 바꾸지 않았다. SERVER-B UFW 또는 과거 #43과 같은 원인으로 단정하지 않았다.

### 29.5 AI 검증과 확인된 한계

실제 비저장 AI6건이 모두 성공했다(20.262~33.912초). Server가 구성한 실측 facts64개는 원문과 정확히 일치한다. Target·Sender/Receiver·계산비율을 구분하며 실패 UDP 값은 생성하지 않았다. 이는 LLM 자체 정확도100%나 hallucination0%가 아니라 grounding 경로 검증이다.

자유 서술은 별도 수동 평가했다. NORMAL/DELAY의 포괄적 정상 표현과 HIGH를 범용 품질 확증으로 읽을 위험, JITTER/BANDWIDTH/부분성공 설명의 미완성 문장과 정책 의미 혼동 소지가 남는다. 최종 반환의3개 사례/4개 필드에서 문장 미완결이 확인됐다. LOSS의 최종 영향/권고는 근거에 부합했으나 모델 원문의 미완성 가설은 Server 필터가 제거했다. 현재 검증에서는 Prompt/32자 제한/기존 AI 저장값을 수정하지 않았다.

### 29.6 Dashboard·테스트·보존

실제 Firefox에서 ID46~50 상세, #43 실패/#45 짧은 시험 구분, #50 저장 AI, 동일6초 조건의 History5점과 전체11차트를 확인했다. JavaScript 오류0, 요청 오류banner없음이다. 실측 화면8개 PNG와 별도 격리 발표 HTML/SVG5개를 생성했다. 격리 데이터는 운영Dashboard의 일반 Measurement로 등록하지 않았다.

Backend174 PASS/Frontend7 PASS를 격리 환경에서 확인했고 기존3개deprecation경고만 남았다. 운영 Backend/Frontend/정책/테스트는commit2529591대비 변경없다. Agent3/Measurement49(최신50)/Rule49/AI49/Score50(v1 20,v1.1 30) 전체 전후 hash가 동일하다: `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb`. 기존 Compose 미커밋 변경·논문 자료도 보존했다.

### 29.7 결과 파일·판정

- 상세 보고서: `FINAL_TCP_UDP_VALIDATION_SERVER.md`
- 필수 CSV: `reports/final_tcp_udp_lab_summary.csv`, `reports/final_tcp_udp_rule_evaluation.csv`, `reports/final_wired_baseline.csv`
- 발표: `reports/final_tcp_udp_presentation.html`, `reports/screenshots/final-tcp-udp/`, 처리량·손실·지터·재전송·JITTER interval SVG
- 근거: `reports/final_tcp_udp_validation_evidence.json`, 통계검증/AI원문·수동검토/브라우저/보존/테스트 JSON

최종 판정 **WARNING**: 현재 확보된 실측의 정책 평가·화면·데이터 보존 검증은 완료했다. AI 자유 서술과 작은 표본·미실행·제어 오류 원인은 남은 한계다. 추가 실험은 listener 로그 확보 및 별도 계획에서 수행하며 이번에는 부하 시험·장애 주입·정책 변경을 하지 않았다.

## 30. TCP/UDP 보완 실험 최종 검증 (2026-11-30)

### 30.1 전송·보존

기존 승인된 SERVER-B 측 SSH/SCP 방식과 호스트 키로 SERVER-C의 보완 자료를 가져왔다. 저장 위치는 `reports/final_tcp_udp_validation/supplement_2026-11-30/`이며 기존 파일을 덮어쓰지 않았다. 총528개 파일, 새 SHA256SUMS526항목, 별도 Agent 보고서 B/C 해시가 모두 일치한다. manifest SHA는 `2f31c8f38c8eaa7e3839dd5851a6d3d75d903270c51fca0c0be51f92623e5c4a`, 보고서는 `20e90e1ab7ae318c563b43c1e81db7104066f57b8089ab5c086564e201030611`이다. 원본 cookie 보호를 위한0700/기존 로컬 Git 제외 정책을 유지했다.

기존 manifest254항목을 다시 검증했고 원본 JSON575개 수치도 대조했다. Agent의 새 세션 통계72행과 합산 참고통계72행을 독립 재계산하여 모두 일치했다. Agent 실행기/실험 코드를 다시 실행하지 않았다.

### 30.2 조건 비교와 통계 집계

신규15세트가 모두 성공했다. 기존 미실행12세트는 전부 성공했고 별도 JITTER_HIGH3세트도 성공했다. 전체 격리28세트는 완전 성공27·기존 JITTER-03 부분 성공1이다. 실제 유선 기준선ID46~50은 별도로 유지한다.

shaping·Client 명령, TCP5/UDP2Mbps, 요청6초,1stream, 방향/목적/iperf3버전 등은 대조하여 일치했다. 그러나 Listener는 기존 지속 실행에서 protocol별 one-off로 바뀌었고 준비/종료 확인·로그·서버 보호 옵션도 달라졌다. 동일 실행 환경이라고 가정해 단일 평균을 합산하지 않았다. 전체 표본/Rule 건수는28세트로 집계하고 성능 평균·SD·n은 기존/보완 세션으로 분리했다. Agent의 합산 참고통계는 산술 검증만 했으며 주 결과로 채택하지 않았다.

| 조건 | 보완 TCP/UDP Receiver 평균 Mbps | 보완 UDP jitter 평균 ms | 전체 TCP/UDP 유효 n |
|---|---|---:|---|
|NORMAL|5.066096 / 2.001498|0.011061|5/5|
|DELAY|4.982940 / 1.968523|0.062111|5/5|
|JITTER|0.865252 / 1.984061|13.739279|5/4|
|LOSS|5.066041 / 1.899748|0.011557|5/5|
|BANDWIDTH|2.727408 / 2.000865|0.013442|5/5|
|JITTER_HIGH|0.344491 / 1.967092|31.636503|3/3|

표의 평균은 보완 세션만의 값이며 마지막 열은 두 세션의 표본 수다. 같은 표본으로 오해하지 않도록 상세 CSV는 session 열과 유효n/SD/min/max를 함께 제공한다. LOSS 재전송 평균176.5→97.333333, BANDWIDTH TCP평균2.812654→2.727408 등의 차이는 기술 통계이며 도구 개선의 인과 효과로 단정하지 않는다.

### 30.3 고정 엔진과 양성 Rule

iperf-lab-v1의snapshot/hash와 기준을 유지했다. Receiver/Target<0.90, UDP loss>3% 및lost≥3, jitter>20ms, 실제시간≥5초, UDP표본≥500, 단일stream 조건이다. TCP재전송 경고는 비활성이다. 실제28세트×5개=140Rule행은 DEGRADED21/NO_VIOLATION88/POLICY_DISABLED28/TEST_ERROR3이며 측정·고정정책·실행 상태와 일치했다.

전체 JITTER5건/BANDWIDTH5건에서TCP목표미달, LOSS5건에서UDP손실, JITTER_HIGH3건에서TCP목표미달과UDP지터경고가 각각 발동했다. NORMAL5/DELAY5는 경고가 없으며 DELAY는 직접 지연 탐지 범위가 아니다. TEST_ERROR3행은 기존 JITTER-03 UDP실패1건의 Rule3개이며 신규 실패가 아니다.

JITTER_HIGH의 실제 UDP jitter는28.804832738516748 / 35.633955695726875 / 30.470721024818136ms다. 평균31.636503, 표본SD3.560690(n3)이며 전부 최소 시간/표본을 충족해 `IPERF_UDP_JITTER_HIGH`가3/3 발동했다. 이 조건부 일치를 범용 진단 정확도100%로 표현하지 않는다. 새 세트에 맞춰 Threshold를 변경하지 않았다.

### 30.4 로그·AI

신규15세트의30개 protocol에서 Listener/Client exit0, JSON error없음, Listener 준비 후Client 시작·TCP Listener 정상 종료 후UDP Listener 생성, stderr빈값, qdisc/cleanup기록을 확인했다. 의도한 precheck 오류는 실험 실패 표본에 넣지 않았다. 새 수명 관리의 성공으로 기존 #43/JITTER-03의 원인을 소급 확정하지 않으며 여전히 미확정이다.

JITTER_HIGH-01 대표1건의 실제 비저장 AI가26.490초에 성공했다. Server가 구성한12개facts와 TCP목표미달/UDP지터 Rule 기반 원인은 정확하다. 그러나 모델 원문은 미완성가설만 제공했고 이 가설은 필터가 제거했다. 최종 표시 문장은 완결된Server fallback이며 재측정/장비확인이라는 일반 권고다. 독립 원인 설명·특화 권고는 PARTIAL로 판정했고 기존Prompt/Schema/모델/AI행은 바꾸지 않았다.

### 30.5 회귀·산출물·판정

운영 Backend/Frontend/정책/테스트는commit2529591대비 변경하지 않았다. Backend174 PASS/Frontend7 PASS를 격리 환경에서 재확인했다. Agent109/109 PASS는 전달자료의test기록을 확인한 값이며 C에서 재실행한 것이 아니다. 운영DB 전후전체hash `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb`가 동일하다. 격리자료 업로드0회, 기존Compose미커밋/논문자료 보존, 신규부하시험/서비스·방화벽변경 없음이다.

- 상세: `FINAL_TCP_UDP_SUPPLEMENT_SERVER.md`
- CSV: `reports/tcp_udp_full_campaign_counts.csv`, `tcp_udp_full_campaign_statistics.csv`, `tcp_udp_full_campaign_rule_evaluation.csv`, `tcp_udp_supplement_listener_checks.csv`
- 근거: `reports/tcp_udp_supplement_evidence.json`, AI검증/수동평가/보존JSON
- 발표: `reports/tcp_udp_jitter_high_positive.svg`, `tcp_udp_supplement_presentation.html`, `reports/screenshots/tcp-udp-supplement/`

최종 **WARNING**: UDP jitter양성 Rule검증·전송·보존은 통과했다. AI설명 유용성, 다른환경 일반화, 기존오류 원인, 도구변경에 따른 비교가능성의 한계가 남는다. 과거보고서와실험값은 그대로 두고 이번절에 후속결과를 추가했다.

## 31. TShark 및 DNS 측정 품질 계약·시각화 개선

### 31.1 목적 및 실제 Agent 계약 조사

2026-11-30, `feature/measurement-quality`에서 기존 Schema 1.0을 확장했다. 실제 Agent NORMAL-01~05의 `measurement-original.json` 및 C의 DNS 수집기/parser를 읽기 전용 확인했다. `metrics.dns.query_success`는 system/google/cloudflare를 key로 하는 boolean 객체이며 실제 A 응답 존재 여부였다. 기존 Server 모델에서 필드가 없어 저장 전 제외되고 있었다. 실제 성공한 System DNS 0ms는 보존하며 과거 DB의 결측을 원문으로 소급 보충하지 않는다.

### 31.2 Schema 및 검증

DNS에 query_success와 resolver_results를 Optional로 추가했다. Resolver status는 ok/timeout/connection_refused/dns_error/no_answer/error/skipped, rcode는 실제 응답 문자열 또는 null, transport는 udp/tcp/unknown 또는 null이다. TCP/UDP 연결 거부는 connection_refused와 null RCODE, 실제 DNS REFUSED 응답은 dns_error와 REFUSED로 구분한다. 실패·생략의 응답시간은 null이어야 하며 0ms로 치환하지 않는다. query_success와 상세 status의 모순은 422다. Cloudflare 단독 실패를 전체 장애로 확대하지 않는다.

별도 `metrics.tcp.controlled_probe`는 status/target/duration_seconds/requested_connections/successful_connections/captured_packets/retransmissions/retransmission_pct/duplicate_ack/rst/zero_window를 제공한다. 미측정은 null, duration은 유한 양수, count는 엄격한 비음수 정수, 비율은 유한 0~100이다. 성공 연결≤요청, 각 TCP 이벤트≤캡처 표본, 분모 0일 때 비율 null, 비율과 count의 정합성(0.01 percentage point 이내)을 검증한다. skipped의 관측값은 null이다. 기존 TShark와 iperf3 필드에 합산하거나 덮어쓰지 않는다.

### 31.3 저장·정책·AI 보호

기존 `/api/v1/measurements`와 API Key 인증을 유지한다. 신규 필드는 Pydantic→model_dump→기존 metrics JSONB→GET/Diagnosis/History에 보존된다. DB migration은 없다. 구형 행은 신규 필드 없이 그대로 조회한다.

기존 Rule의 데이터 부족 판정과 AI 입력·최근 DNS history에는 신규 메타데이터를 제외한 사본을 전달한다. Rule/AI Prompt/Health Score v1/v1.1/Severity Guard/iperf-lab-v1 및 YAML은 변경하지 않았다. 새 Probe가 1000 packets이어도 기존 TShark 30 packets의 low_sample·Score·Guard는 그대로임을 검증했다.

### 31.4 Dashboard

측정 상세에 DNS Resolver별 상태/응답시간/실제 RCODE/전송 방식과 기존 TShark 대 통제 Probe의 독립 통계를 추가했다. Probe 대상·시간·성공/요청 연결을 표시한다. 50 미만 작은 표본, 50 이상도 통계적 신뢰성 확증이 아님을 명시한다. 0과 null을 구분하며 통제 재전송률은 캡처 TCP 패킷 기준 통계이지 네트워크 손실률이 아님을 설명한다. 기존 디자인·Performance 메뉴·History·인증을 유지했다.

### 31.5 테스트·배포·데이터 보존

- Backend 기존174+신규57=231 PASS. 격리 SQLite 및 실제 배포 Python3.12 이미지에서 모두 통과.
- 별도 PostgreSQL16 테스트 컨테이너의 품질/Throughput 계약140 PASS. 실제 JSONB 타입 및 POST→DB→GET/History/Diagnosis 동일성 확인 후 테스트 컨테이너 제거. 운영 가짜 Measurement 0건.
- Frontend 기존7+신규3=10 PASS, Vite/Compose build 성공. 기존 큰 JS chunk 및 deprecation 경고는 남아 있다.
- Backend/Frontend만 `--no-deps` 재배포. localhost/LAN health·Dashboard200, 실제 OpenAPI 신규 모델/enum 확인. 기존 ID21/22/26/31/34/36/38/40~50 API 및 실제 Agent History41건 조회 정상.
- Firefox 실제 #43/#45/#46/#50·Performance·History 확인. 신규 상태는 명시적으로 Fixture임을 표시한 브라우저 내부 GET 응답으로 Light/Dark/500px 화면 검증, JS 오류0·운영 POST0. 실제 신규 Agent 전송 성공으로 혼동하지 않는다.
- 운영 DB 전체 hash 전후 `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb` 동일. 최신 #50/Measurement49/Rule49/AI49/Score50/Agent3 보존. 기존 미커밋 Compose·논문·실험 산출물도 보존.

### 31.6 산출물·남은 작업

상세 API 계약·예시·검증·복구: `MEASUREMENT_QUALITY_SERVER.md`. 유효 전체 Fixture: `backend/tests/fixtures/measurement_quality.json`. 검증 JSON: `reports/measurement_quality_validation.json`, `reports/measurement_quality_browser.json`. 캡처: `reports/screenshots/measurement-quality/`.

서버 준비 판정 **PASS**. 다음은 SERVER-C가 이 계약대로 실제 수집·전송한 신규 결과를 원문/JSONB/화면에서 비교하는 것이다. 표본 수 자체의 증가나 DNS 실패 경로의 복구는 아직 Agent 측 작업이며 이번 Server 변경으로 해결했다고 주장하지 않는다. 신규 OSI 분석·멀티 Agent·Score 정책·부하 시험은 수행하지 않았다.

### 31.7 실제 신규 Measurement #51 교차 검증 — 2026-11-30

SERVER-C `549dc09b-4438-4e02-ad3b-2e70c4110b95`, `192.168.0.4/enp1s0`의 최신 실제 **#51**을 검증했다. 측정 시각은 KST 2026-11-30 01:26:01.085495이며 기존 Fixture 검증 이후 실제 원문을 사용했다. C의 `data/validation/measurement_quality_2026-11-30/measurement.json`, Collector 진단·POST/GET 비교·Agent 보고서를 읽기 전용 수집하고 SHA256SUMS 전 항목 통과를 확인했다. 원문 SHA-256은 `0f5fb340d47135dea6dc6732d4168b88c4cbcd6b7b9a334dc91040a4990ea5fa`다.

- **TCP 분리:** 기존 TShark captured_packets30, 통제 Probe236, 성공/요청20/20, Probe16.077734905993566초, 각각 재전송0/0%. Probe 대상은 `http://192.168.0.3:8000/health`, status ok다. 두 표본을 합산하거나 iperf3 수치로 해석하지 않았다. iperf3는 이번 측정에서 skipped이며 실측값 null이다.
- **DNS:** System62ms/Google63ms, query_success true, status ok, rcode NOERROR, UDP. Cloudflare는 query_success false, connection_refused, UDP, 응답시간/rcode null이다. dig stdout의 connection refused/exit9와 대조해 DNS RCODE REFUSED와 구분했다. 거부 발생 위치는 미확정이다. 실제 성공 0ms 처리는 #51의 수치를 바꾸지 않고 과거 #49 원문(true/0ms), DB/API/UI의 0ms 유지로 별도 확인했다.
- **DB/API:** 실제 metrics 타입 jsonb. Agent 원문→Pydantic 직렬화→DB→Measurement GET→Diagnosis의 전체 metrics가 동일하다. 신규 DNS 두 객체, Probe12필드, 기존 TCP6필드 및 network/target/Collector/timestamp를 대조했다. 운영 가짜 행·원본 수정·추가 POST는 없다.
- **Rule/AI/Score:** Rule normal/발동 없음, AI available true/error null/qwen3.5:4b-q4_K_M이며 실측 facts26개 모두 일치. 활성 v1.1 Score가 자동 저장됐고 Overall100/Base·Final NORMAL/Guard 없음이다. TCP sample_size30/low_sample true, Overall LOW_CONFIDENCE가 유지돼 Probe236개로 기존 품질을 올리지 않았다. 메모리 재계산·저장값·policy hash 일치. 과거 v1 및 v1.1 행을 변경하지 않았다.
- **실제 UI/History:** Firefox에서 응답 교체 없이 #51 개요·측정 상세·DNS/Probe·저장 AI·Score·History 및 iperf 미실행 표시 확인. History42건에 #51 포함/시간순. 500px 가로 넘침 없음, JS 오류0, GET만 실행. 캡처는 `reports/screenshots/measurement-quality-real-51/`.
- **회귀/보존:** Backend 격리 SQLite231 PASS/Frontend10 PASS 재확인. 기존 ID21~50의 Measurement30/Rule30/AI30/Score50행이 이전 snapshot과 완전 동일하며 그 이전 행도 보존됐다. 이번 점검 전후 전체 DB와 정책/소스도 동일하다. 현재 Measurement50행/최신51, Rule50, AI50, Score51이다. 기존 Compose·논문·미커밋 변경 유지, 재배포·새 기능·부하시험·추가 AI 호출 없음.

세부 근거는 `MEASUREMENT_QUALITY_SERVER.md` 9절, `reports/measurement_quality_51_crosscheck.json`, `reports/measurement_quality_51_browser.json`이다. Agent132 PASS는 C의 전달된 실행 기록이며 B에서 Agent 테스트를 다시 실행한 값은 아니다.

**교차 검증 PASS, 종합 WARNING**. Cloudflare UDP 거부 원인 미확정과 기존 작은 표본은 남는다. AI의 구조·facts는 정상이나 impact가 `사용자가 웹 페이지 로딩 속도가 느릴 수 있으며, DNS를`로 끝나 문장이 잘렸고, DNS 지연 가능성 가설은 현재 실측/Rule만으로 지지되지 않는다. 설명 품질은 부분 적합으로 기록하고 기존 AI/Prompt를 변경하거나 재생성하지 않았다.

## 32. OSI/TCP-IP 계층별 네트워크 관측 분석 — 2026-11-30

### 32.1 실제 지표 조사·보존

`feature/network-layer-diagnosis`에서 기존 코드/미커밋 Compose/논문/#51 검증과 실험 자료를 보존하고 구현했다. Measurement에는 Interface 이름·IP/Gateway, ICMP RTT/Loss, Traceroute, 기존 TCP, Controlled Probe, iperf3, DNS 상세, HTTP/TTFB가 있다. Carrier/operstate/Duplex/errors/drops는 없으며 Link Speed100Mbps는 Agent 등록 시점 정보뿐이다. 등록 정보를 과거 실측에 대입하지 않는다. 사전 DB/Git/문서/정책 사본은 `~/.local/state/netdoctor/network-layers-20261130-014242/`에 보존했다.

### 32.2 network-layer-v1 엔진

별도 `backend/app/network_layers.py`가 저장된 Rule과 실측을 읽어 계층별 상태/자료 품질/근거 path·value·unit·scope/관련 Rule/한계/추가 점검을 반환한다. L1/L2는 자료 부족, L5/L6는 독립 측정/정책이 없어 미평가다. L3는 IP/Gateway 문맥 및 ICMP/경로, L4는 기존 TCP Rule 범위와 독립 Probe/iperf 근거, L7은 DNS/HTTP다. TLS 시간만으로 L6 전체를 정상 판정하지 않는다.

NO_VIOLATION은 평가한 범위 내 위반 미관측, WARNING은 기존 경보/실제 질의 실패 등 관측, CRITICAL은 저장된 연결 불가 Rule의 심각 경보다. 수집 오류·미실행·결측은 정상/손실100%/0Mbps로 변환하지 않는다. Traceroute timeout을 장비 장애나 실제 Hop 수로 해석하지 않는다. 저장 Rule이 없으면 현재 기준으로 과거 Rule을 새로 만들지 않는다.

Gateway/Internet 지연·HTTP 영향, ICMP손실/TCP재전송, 동시 Gateway/Internet 손실, Resolver별 접근 차이, DNS/HTTP 지연 및 LAB 성능을 관련성 그룹으로 정리한다. 모든 실제 장애 위치는 UNDETERMINED이며 인과 확정/독립 장애 개수/새 감점을 만들지 않는다.

### 32.3 API·UI·정책 경계

인증된 `GET /api/v1/measurements/{id}/network-layers`를 추가했다. 요청 시 SELECT 기반 계산이며 DB migration/새 테이블/Backfill은 없다. 정책 버전 network-layer-v1, 저장 Rule 출처와 기존 LAB snapshot/hash를 반환한다. 기존 Measurement API와 Rule/AI/Score/Guard/iperf-lab-v1을 변경하지 않았다. 표본50과 HTTP오류400 경계는 기존 Score YAML을 읽기만 하며 새 기준을 만들지 않는다.

Binance 스타일의 `OSI 계층 분석` 메뉴에서 로드된 실제 History의 Measurement를 선택하고 7계층 카드를 누르면 근거/품질/제약/추가 점검을 볼 수 있다. 기존 TShark·통제 Probe·iperf3·설정값·수집 상태를 구분한다. LAB 결과는 운영 계층 상태/Health Score와 별도 패널에 표시한다. 기존 AI 진단은 별도 메뉴로 유지하며 새 AI 호출/설명 생성은 하지 않는다.

### 32.4 대표 실제 데이터 결과

공통 L1/L2 INSUFFICIENT_DATA, L5/L6 NOT_ASSESSED다. #22는 평가한 L3/L4/L7에서 위반 미관측, #26은 L3/L7 지연과 SHARED_LATENCY, #31은 L3손실/L4재전송과 LOSS_TRANSPORT_ASSOCIATION, #36은 L3 경보와 SHARED_PACKET_LOSS다. Internet104ms를150ms 초과 Rule로 억지 분류하지 않는다.

#43의 UDP실패는 LAB PARTIAL, #45는 짧은 시험의 INSUFFICIENT_DATA, #46~50은 LAB NO_VIOLATION이다. 모두 기존 TShark는 작은 표본으로 표시한다. #51은 L3위반 미관측, L4위반 미관측/low_sample(기존30), 독립 Probe236/연결20/20/재전송0%, L7WARNING/partial(Cloudflare UDP거부, System62/Google63ms 성공), LAB SKIPPED다. 기존 Score100/LOW_CONFIDENCE·Rule normal·저장 AI는 보존한다.

### 32.5 테스트·배포·검증

Backend 기존231+신규39=**270 PASS**, 격리 SQLite와 배포용 Python3.12 이미지에서 모두 통과. Frontend 기존10+신규3=**13 PASS**, production build 성공. 매핑/결측/수집 오류/위치 미확정/그룹화/LAB분리/Score불변/인증401/없는ID404/읽기 전용 SQL/기존 API를 검증했다.

Backend/Frontend만 build 및 `--no-deps` 배포했다. 실제 OpenAPI/health200/대표12건 API와 DB계산 전체 일치·반복조회 동일성을 확인했다. PostgreSQL·Ollama·iperf3·UFW·Caddy는 변경하지 않았다. JSONB key 순서로 근거 배열이 달라지는 문제는 경로순 정렬과 순서 독립성 테스트로 해결했다. 기존 savepoint를 쓰기로 오인한 테스트도 DML/DDL 없이 트랜잭션 제어만 허용하도록 수정했다.

실제 Firefox에서 12건 선택·L5/L6 미평가·#51 범위 분리·LAB 상태와 기존5개 화면, Loading/Error/Retry, 테마 전환·500px 화면을 확인했다. GET503은 브라우저 안에서만 의도적으로 1회 시뮬레이션한 재시도 검증이다. 실측값 대체/운영 업로드/추가 LLM/부하시험은 없고 JS오류0이다. 기존 deprecation/큰 JS bundle 경고는 남긴다.

최종 DB 전후전체hash `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403`가 동일하다. Measurement50/Rule50/AI50/Score51/Agent3, 기존 ID21~51의 모든 행 및 정책 hash가 그대로이며, 기존 미추적 논문/실험·Compose·측정 품질 보고서도 보존했다. localhost/LAN health·Dashboard200과 배포 소스 hash 일치를 확인했다.

### 32.6 산출물·한계

상세 설계·제약·추가 Agent 계약 초안·복구: `NETWORK_LAYER_DIAGNOSIS_SERVER.md`. 실제12건 응답 `reports/network_layer_representatives.json`, 84행 발표CSV `reports/network_layer_summary.csv`, 검증/브라우저 JSON `reports/network_layer_validation.json`, `reports/network_layer_browser.json`, 캡처 `reports/screenshots/network-layers/`.

기능 판정 **PASS**. L1/L2 향후 수집에 필요한 정확한 `metrics.interface.*` 후보(operstate/carrier/link_speed_mbps/duplex/전후errors·drops/관측 구간)는 별도 보고서에 명시했다. 이번 Schema에는 추가하지 않았으므로 Agent가 이미 지원되는 계약으로 착각해 전송하면 안 된다. L1/L2 계측 부족, 원인 위치·인과관계, 과거 Rule Threshold snapshot 부재, 기존 AI 문장 잘림/Cloudflare 원인 미확정은 남는다. Score v1.2/멀티 Agent/새 장애 주입/계층 AI는 구현하지 않았다.

## 33. L1/L2 Optional 계측 및 network-layer-v1.1 확장 — 2026-11-30

### 33.1 보존 및 계약 확정

`feature/link-layer-measurements`를 기존9975038에서 분기하고 Git/DB/정책·미커밋 Compose/논문/과거 분석 자료를 백업했다. 경로는 `~/.local/state/netdoctor/link-layer-20261130-020210/`다. 기존 Docker 이미지는 `before-link-layer-20261130` 태그로 보존했다. 이전의 미구현 metrics.interface 초안 대신 **metrics.link_layer/link-layer-v1**으로 확정했다.

객체의 contract_version/status는 필수이며 interface, timezone 포함 관측 시작/끝, 양수 duration, carrier/operstate/speed_mbps/duplex, counters_before/after/delta, counter_interval_valid/reason은 nullable이다. Counter 객체는 rx/tx_packets/errors/dropped6개이며 엄격한 비음수 U64 정수 또는 null이다. NaN/Infinity/음수/숫자 문자열/잘못된 Enum을 거부하고 미지원값을0으로 보충하지 않는다. 기존 Measurement Schema1.0/Endpoint/API Key를 유지한다.

### 33.2 Counter 검증

같은 Interface·시간 구간의 유효한 시작/종료가 있을 때만 delta=after-before 정합성을 검사한다. 유효한 delta의 불일치/없는 endpoint는422다. Counter 감소/reset 가능성·무효 시각/구간·Interface 미확인 등은 valid=false와 사유를 남기고 **delta 객체 전체를 null**로 정리한다. 무효/미확인 구간에서 보내온 임의의0이나 양수 delta를 유지하지 않는다. 누적값은 그대로 보존한다. 빠진 delta를 Server가 생성하지 않는다.

시각 차이와 duration의0.01초 오차 허용은 직렬화/시각 정합성 검증이며 성능 장애 기준이 아니다. Server는 Counter 생명주기를 독립적으로 입증할 수 없으므로 Agent가 reset/Interface 교체를 감지하면 명시적으로 무효화해야 한다. error/skipped는 관측값을 null로 보내고 실제0/Carrier false를 수집 실패로 대체하지 않는다.

### 33.3 계층 및 기존 정책 분리

기존 network-layer-v1 소스와 기본 API 응답을 보존했다. 새 `network-layer-v1.1`은 v1을 재사용하고 L1/L2만 확장한다. GET의 policy_version 생략 기본은v1, 명시적v1.1도 지원하며 Dashboard 기본은v1.1/기존v1 선택이 가능하다.

L1은 관측된 Carrier/down을 WARNING, Carrier true+up은 평가 범위 내 위반 미관측으로 표시한다. 100Mbps/half duplex를 장애로 단정하거나 full duplex만으로 정상 판정하지 않는다. L2는 유효 구간의 오류/drop 증가를 점검 필요로 표시하고 누적 과거 오류로 현재 장애를 만들지 않는다. 결측/무효 구간은 미평가한다. Counter 증가의 물리적 원인/장애 위치는 미확정이다.

L3~L7/관련성/LAB와 L5/L6 미평가는 유지된다. 새 링크 객체는 기존 Rule/AI 입력에서 제외하며 Score v1/v1.1·Guard·iperf-lab-v1·AI Prompt를 변경하지 않는다. 새 L1 경고로 기존 점수를 낮추지 않는다.

### 33.4 저장·UI·테스트·배포

기존 metrics JSONB에 새 필드를 보존한다. 별도 PostgreSQL16 테스트 컨테이너에서 신규63개 PASS로 POST→JSONB→GET/History/Diagnosis 및 reset delta null을 확인했고 테스트 컨테이너/전용 볼륨은 제거했다. 운영 DB에 가짜 Measurement는 삽입하지 않았다.

Backend 기존270+신규63=**333 PASS**, 격리 SQLite와 실제 배포 Python3.12 이미지에서 모두 통과했다. Frontend 기존13+신규3=**16 PASS**, production/Compose build 성공. Backend/Frontend만 `--no-deps`로 배포했으며 실제 OpenAPI의 신규 모델/Enum/필드와 버전 선택을 확인했다. 기존 대표12건의 기본/v1 전체 응답이 과거 결과와 동일하고 v1.1의 L3~L7/LAB도 그대로다. 과거 GET에 새 값을 보충하지 않았다.

화면은 Interface/Carrier/속도/Duplex/관측 시간·자료 품질과 Counter 시작 누적/종료 누적/구간 증가량을 구분한다. 미지원/무효는 미측정이며 JS 안전 정수 범위 밖 값은 정확한 숫자처럼 반올림하지 않는다. 실제 Firefox에서 #51 링크 미측정/버전 전환/기존5개 화면, 명시적UI Fixture5종(정상/오류 증가/reset/down/미지원), 테마/500px/JS오류0을 확인했다. Fixture가 실제 Agent 수치인 것처럼 보이지 않게 표기했다.

### 33.5 인계·한계

마지막 검토에서 valid=null이고 duration만 결측인 경우를 실제 무효와 구분하도록 보완했다. 단순 결측은 null을 유지하고, 실제 감소/시각 모순 또는 true 선언의 필수 구간 정보 부족만 false로 정리한다. 전자는 미확인·후자는 무효이며 양쪽 모두 delta는 null이다. 이 회귀 테스트1개를 추가하고 Backend/별도 PostgreSQL/배포 이미지를 재검증했다.

정확한 Agent 계약과 유효 JSON/오류 규칙/정규화/조회 방법은 `LINK_LAYER_API_CONTRACT.md`에 기록했다. 전체 Fixture는 `backend/tests/fixtures/link_layer_full.json`, 근거는 `reports/link_layer_validation.json`, `link_layer_browser.json`, `link_layer_ui_fixtures.json`, 캡처는 `reports/screenshots/link-layer/`다. `NETWORK_LAYER_DIAGNOSIS_SERVER.md`13절도 갱신했다.

**Server 수신·저장·계층 평가·화면 준비 PASS**. #51까지는 새 링크 실측이 없어 실제 SERVER-C가 계약을 구현해 전송한 뒤 원문/DB/API/UI 대조가 필요하다. Counter 증가의 원인 확정과 통계적/부하 성능 검증은 별개다. AI 확장·새 Score·추가 부하 시험은 수행하지 않았다.

최종 운영DB 전후전체hash `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403` 동일, Measurement50/Rule50/AI50/Score51/Agent3 보존을 확인했다. 기존 v1 엔진 및 Rule/AI/Score/LAB 소스·YAML hash, 미커밋 Compose/논문/실험 산출물도 동일하다. 배포 소스 hash와 LAN/localhost health·Dashboard200을 확인했고, 기존 두 보고서는 append-only로 검증했다.

## 34. AI Diagnosis 최종 안정화 — 2026-11-30

### 34.1 실제 #52 및 기존 문제 확인

feature/link-layer-measurements/ee67c4a를 복구 태그 recovery/before-ai-finalization-20261130으로 보존하고 feature/ai-diagnosis-finalization에서 작업했다. #52 DB/API/실제 Firefox를 대조해 enp1s0/Carrier true/up/100Mbps/full, RX61701→63382(+1681), TX73799→76569(+2770), errors/drops증가0,41.135040688초, interval valid, L1/L2 NO_VIOLATION/complete를 확인했다. Rule normal/기존AI available/Score100 LOW_CONFIDENCE를 유지하며 TShark26과 별도 Probe240/연결20/20을 구분한다. DNS System27/Google61ms 성공, Cloudflare 연결거부/null이며 RCODE는 null이다.

기존 AI의 문자열32자 제한은 실제 #52 impact를 문장 중간에서 끝냈다. done_reason=stop만으로 완결성을 판단할 수 없었다. 새 복잡한 근거 입력에서4096context가 prompt4030+출력66 또는4052+44로 소진되어 JSON도 잘렸다. 작은 JSON Schema 지원은 실제로 동작하므로 특정 Ollama 버그로 확정하지 않는다. 초기 traceroute 과대해석·인용 오류도 별도 실패 자료로 보존했다.

### 34.2 ai-diagnosis-v2와 안전 경계

실제 Measurement/원래 Rule/저장 Score 및 읽기 전용 LAB·network-layer-v1.1 결과에 evidence_id를 붙인다. AI는 설명만 생성하고 점수/상태/Threshold를 계산하지 않는다. 모델 qwen3.5:4b-q4_K_M·Ollama0.32.1을 유지하고 JSON Schema/필수 필드/참조/Unicode숫자/종료 사유/완결 문장/과대해석을 검증한다. 내부6필드 출력은 서버가 구형 호환 필드와 explanation으로 구성한다. 실측값·계층·한계·impact는 서버 구성과 AI 자유 서술을 구분한다.

context8192/출력최대420/전체120초/최대2회로 제한하고, 검증 실패는 available=false·deterministic_fallback으로 명시한다. Measurement/Rule/Score가 먼저 저장되므로 AI 실패가 원본 저장을 막지 않는다. 미래 결과용 ai_explanations 보조 테이블만 추가하고 기존 AI는 덮어쓰지 않았다. POST /api/v1/measurements/{id}/ai-analysis는 인증된 비저장 분석이며 새/기존 Performance UI에서 요약·근거·계층·가설·점검·한계·출처를 구분한다. 새 AI 경로의 Frontend proxy read timeout만150초로 연결했다.

### 34.3 대표 사례 평가와 남는 한계

실제9건(#22/26/31/36/43/45/48/51/52) 및 격리LOSS/JITTER_HIGH/BANDWIDTH3건을 비저장 평가했다. 12건 중 Ollama설명 채택10, Fallback2(#26근거 불일치, LOSS수집하지 않은 UDP재전송 권고)다. 마지막 후보 JSON/문장완결/실제ID존재는 각각12 PASS지만 자유서술 사실8 PASS/4 PARTIAL, 권고5 PASS/6 PARTIAL/1 FAIL이다. 실패권고는 검증에서 거부했고 채택된 설명에도 부분적인 의미·초점 문제가 남는다. 서버 사실 보존을 AI 정확도로 집계하지 않는다. 가설은12건 모두 유보했으므로 원인 규명 성능을 주장하지 않는다.

원래 호출시간25.491~66.753초/중앙45.505초다. 최종 보완 후 11건은 실제 저장 모델 원문과 입력 본문 동일성을 확인해 현재 검사기로 재검증했으며 새 추론은0회였다. LOSS는 새 비저장 호출했다. 실제 모델 출력과 재생된 서버 Fallback, 원래 추론시간과 재검증 시간을 구분한다. 마지막 실제 UI #52는 Ollama available/stored=false,30.237초/1회였다. 단일 정확도나 속도 개선율은 제시하지 않는다.

### 34.4 테스트·배포·화면

Backend 기존333+신규34=367 PASS, 배포Python3.12이미지367 PASS, 독립PostgreSQL16의 관련154 PASS, Frontend기존16+신규3=19 PASS/build성공이다. 임시DB/네트워크는 제거했고 운영 DB에 가짜 측정값을 삽입하지 않았다. 기존 API/Rule/Score/계층/LAB/결측/실패·Sidecar·Timeout/제한재시도/Fallback·구형 화면을 검증했다. lint명령 부재와 기존 bundle/deprecation경고는 남는다.

실행 소스b0e1823을 Backend/Frontend만 --no-deps로 배포했고 관련 소스7개 hash 일치·localhost/LAN health와Dashboard200을 확인했다. 실제 Firefox에서 기존6개 화면·과거ID·#43/#45차이·#52 L1/L2·비저장AI·다크/라이트/500px·JS오류0을 확인했다. 외부 Caddy 인증세션은 이번 범위에서 별도 확인하지 않았다.

### 34.5 원본 보존·산출물·판정

마지막 UI 호출 후 Agent3/Measurement51/Rule51/기존AI51/Score52가 원본 전체와 동일하다. ID21~52 및 정책Snapshot 포함 canonical SHA256은3391af3abdee15d77c4c31d0505b79bbc9f3386c7db5d48058f0a3ffd0b91735로 같고 새 설명 테이블은0행이다. 보호소스10개/정책YAML4개, 기존미추적91개, 미커밋Compose/논문/실험·보고서 prefix를 유지했다. 원본manifest254+526항목 모두 checksum 통과다. PG/Ollama/iperf3/UFW/Caddy 설정은 변경하지 않았다.

상세: AI_DIAGNOSIS_FINALIZATION.md. 발표표: reports/ai_before_after_comparison.csv, ai_validation_results.csv, ai_representative_cases.md. 평가원문/검토/proof/배포/보존: reports/ai_finalization_*.json, ai_narrative_review.json, ai_*_payload_equivalence.json. 화면: reports/screenshots/ai-finalization/. 비공개 복구 백업은 ~/.local/state/netdoctor/ai-finalization-*/에 있다.

최종 WARNING: 근거·완결성 검증과 안전한Fallback은 확인했지만 자유서술의 의미적 인용/핵심권고·문체 및 수십초 응답은 한계다. 신규 Agent 자동 v2 Sidecar 저장은 격리테스트만 확인했으며 실제 업로드는 다음 통합 단계다. 신규 Collector/Score/LAB Threshold/부하시험은 수행하지 않았다.

## 35. Release Candidate 및 최종 E2E 통합 준비 — 2026-11-30

### 35.1 운영/배포·원본 보존

feature/ai-diagnosis-finalization/9cde12d에서 현재192.168.0.3/enp6s0 및 SERVER-C .4 경로를 확인했다. Backend/PostgreSQL/Ollama/Dashboard/iperf3/chrony/UFW/Caddy는 정상이며 NTP yes/Leap Normal이다. Ollama는loopback11434·모델유지, iperf3는비특권 .3:5201/10M·1초/최대10초를 유지한다. UFW는C전용 TCP8000/3001/5201·UDP5201이고 외부NetDoctor Dashboard/API 익명접근401이다. 일반11434 LAN허용은 남지만 실제Ollama는loopback만listen한다.

원본 백업은 ~/.local/state/netdoctor/release-readiness-20261130-090100/에 있다. 실제AI권고 검증1줄만 보완했고 검증된 새Backend만 재배포했다. app22개파일 hash/health localhost·LAN200/기존 #52 진단·점수·계층API200을 확인했다. Frontend/PG와방화벽·Caddy·iperf·시간설정은바꾸지 않았다. Compose의 이전loopback복구1줄은작업시작bytes그대로필수설정으로커밋하고 .env.example/README의현행접속정보를정리했다.

### 35.2 저장/Timeout/중복의 실제 의미

POST는 인증·검증→Measurement/Rule/활성Score생성→첫commit→History/근거조회→동기AI→기존AI및v2보조테이블저장→두번째commit→직렬화/응답 순서다. AI실패는Fallback/available=false로처리하지만 첫commit뒤요청단절·프로세스종료나두번째commit실패시원본은남을수있다. LAB/계층판정은읽기전용계산으로기존Rule/Score와분리한다.

멱등키/Agent측측정UUID/payload고유제약이없어 같은Agent/timestamp/원문도다시POST하면새ID를만든다. 실제격리HTTP시험에서응답유실·readTimeout후에도첫commit이남고, 재전송·동시전송은2건저장됐다. AIdeadline시험은원본/Rule/Score를유지하고Fallback까지저장했다. 운영실제Agent43건에는같은timestamp중복이없으며 과거demo-agent의2개중복그룹은기존그대로보존했다.

AI120초는HTTP전체상한이아니다. DBstatement/lock timeout0, pool5+overflow10/대기30초, 전후조회·commit·스레드대기에는별도총deadline이없다. C는Backend8000에직접순차POST하고connect5/read180/전체클라이언트deadline210초를보수적시작값으로검토한다. requests (5,180)만으로총deadline이되지는않는다. oneshot systemd는수집최대시간+시도수×210+backoff+정리30초이상이며 수집≤360초·1시도일때TimeoutStartSec600초가예시다. 현재Agent의unit/type/timeout은접속하지않아확인불가이며 Type=simple의TimeoutStartSec는작업시간상한이아니다.

일반Dashboard /api 프록시의readTimeout은기본60초(두AI미리보기경로만150초)라Measurement장기POST에권장하지않는다. 불확실응답을미저장으로간주해즉시재POST하지말고AgentID/timestamp/전체payload및진단을GET로대조한다. 유한목록의미발견은미저장증명이아니다. 향후영속UUID/멱등키와원자적unique·기존ID반환·내용충돌·AI진행상태계약을별도로설계해야한다.

### 35.3 AI 권고 안전성

기존12건의권고FAIL은미수집UDP재전송을점검하라는제안이었고, 위험한설정변경은아니며 두후보모두이미Fallback으로차단됐다. 추가검증에서는공유기재시작/DNS서버바꾸기/방화벽중지동의어가통과해공통검증패턴만최소확대했다. 10개변형과제한재시도·Fallback을추가검증했다. 기존12건원문재생은채택10/Fallback2가같았고추가LLM추론0회다. 자유서술PARTIAL4건과권고의의미·초점한계는남으며 모든자연어의안전성을보증하지않는다. 자동명령실행은없다.

### 35.4 재현성/테스트·커밋

별도깨끗한worktree에서Python3.12.16 Docker no-cache설치·전체384 PASS(기존367+신규17), 독립PostgreSQL16환경의실제HTTP/DB시험을확인했다. DB관련시험은netdoctor_schema_test/내부network/tmpfs/nohostport를사용하고제거했다. Frontend는node22.23.5/npm ci/19 PASS/build/Docker no-cache성공이며실제Docker의HTML/JS/CSS가배포와byte-identical이다. 일반mount빌드의CSS utility2개차이는별도기록했다.

최초PostgreSQL실행은새시험이commit한행이공유testDB에남아57개무저장검증이실패했다. 자기Agent와종속행만정리하도록fixture를수정하고전체384개를다시통과했다. 운영DB오류가아니며실패를숨기지않았다. 실행코드b623821, fixture보완82fad6f다. 기존실제 .env/개인논문/원본실험/선행미커밋보고서는커밋에서제외한다. 신규릴리스태그/push는하지않았다. lintscript부재·기존bundle/deprecation경고·완전히고정되지않은전이의존성/baseimage는한계다.

### 35.5 통합 준비 판정

신규Agent업로드/추가부하시험없이기존Agent3/Measurement51/Rule51/AI51/Score52/설명0행이전수동일함을확인했다. ID21~52/정책10개/기존미추적91파일/.env·Compose실행bytes/실험manifest254+526항목을보존했다. 설명테이블항목까지포함한전후DBhash는 b615dad52be0a8079a6439f9727e0bde652b050f38cc09779fe892f34f9f92b6 으로같다.

최종WARNING. 조건부단일신규통합시험은가능하나무인재전송의중복위험, Compose restart=no에따른재부팅자동복구미설정, HTTP전체deadline부재가남는다. 실제신규1건의DB/API/Score/LAB/계층/AI sidecar/Dashboard/History대조는다음Agent단계다. 상세/인계/복구는 SERVER_RELEASE_READINESS.md, 검증은 reports/release_*.json 및release_pip_freeze.txt에기록했다. 최종릴리스태그는아직생성하지않았다.

## 36. 실제 #53 최종 E2E 교차 검증 및 릴리스 심사 — 2026-11-30

### 36.1 신규 실제 데이터와 자동 저장

SERVER-C 보고값을 실제 PostgreSQL 읽기전용 조회·GET API와 대조했다. 독립 Agent #53 원본 파일은 확보하지 않았으므로 원문 checksum 일치를 주장하지 않는다. 신규 ID는53 한 건, 같은Agent/timestamp도 한 건이다. 전체52건/실제Agent44건이며 이전demo중복과서버영구멱등성부재를구분한다.

Collector10개중9ok/DNS partial1이다. enp1s0/carrier true/up/100Mbps/full, RX+3693/TX+6872, errors/drops증가0, interval valid가일치했다. TCP receiver5.0659811779Mbps/target5/재전송0/실제6.00253초, UDP receiver2.0012721396Mbps/target2/jitter0.0565753185ms/loss0%/0of1037/실제6.002486초다. 소수6자리보고와반올림일치하며원본값은수정하지않았다. 기존TShark26과별도Probe240/연결20of20을구분했다.

Rule normal, Scorev1.1=100/LOW_CONFIDENCE/coverage0.95, LAB NO_VIOLATION/complete다. network-layer-v1.1은L1/L2위반미관측/complete, L3partial/L4저표본위반미관측, L5/L6미평가, L7WARNING이다. SystemDNS25/Google54ms성공·CloudflareUDP connection_refused/null/RCODE null을구분하고거부발생위치는미확정으로유지한다.

### 36.2 저장 AI와 소요시간

신규AIDiagnosis1건과ai-diagnosis-v2 sidecar1건의자동저장을확인했다. qwen3.5:4b-q4_K_M/source Ollama/available true/error null/1시도/done stop/Fallback없음이다. 서버가구성한measured_facts47개가원본과모두일치하고입력근거22개및생성참조가유효하다. 이것을LLM자유서술정확도100%로표시하지않는다.

summary의“연결상태정상”은DNS/health_score만인용하여범위가넓고, “클라우드DNS서비스상태확인”권고는collector_status만인용해resolver와오류위치를특정하지못하므로자유서술·권고각PARTIAL이다. 위험한설정변경은없어안전성PASS, 가설은유보, JSON/완결성/한계표시PASS다. 저장AI는재생성하거나수정하지않았다.

저장AI elapsed58.639초와Ollama log58.59446초/HTTP200이일치한다. SERVER-C POST200완료로그는00:30:12.657Z다. Agent HTTP58.80/전체111.80초는서버timestamp간격58.724/111.782초와정합하지만정확한전체소요시간을독립계측한것은아니다. AI created_at은PostgreSQL transaction시작시각이므로추론완료시각으로계산하지않는다.

### 36.3 실제 브라우저·테스트·보존

실제Firefox GET-only로Overview/Health·Detail·Performance·OSI·저장AI·History·구형22/43/45/52호환7항목을통과했다. LOW_CONFIDENCE/DNS부분실패/TShark와Probe분리/L1L2Counter/L5L6미평가가표시되며JS오류0/새AI호출0이다. 1920x3200고해상도패널PNG11개와다크·라이트/500px도확인했다. API Key입력폼은접은뒤캡처했으며인증된외부브라우저는별도미검증이다. 최초시험selector오류는검증스크립트만고쳤다.

Backend전체384 PASS/5 warnings, Frontend전체19 PASS다. Agent193 PASS는Agent보고이며독립재실행하지않았다. 운영DB검수시작·종료전체동일, 기존ID21~52의Measurement/Rule/AI/Score가직전스냅샷과전부같고#53도보존됐다. 현재Agent3/Measurement52/Rule52/AI52/Score53/sidecar1이다. 정책10개/기존미추적91개/원본실험manifest254+526항목/.env·Compose·기존보고서prefix를보존했다.

### 36.4 두 운영 범위의 릴리스 판정

발표·수동통제운영은제한수용조건PASS, 장기무인운영은FAIL, 전체심사는WARNING이다. A서버멱등성없음/BHTTP전체시간상한없음/CCompose restart=no는수동운영ACCEPTED_LIMITATION·무인운영RELEASE_BLOCKER다. DAI의미/권고·ECloudflare거부·F수동TShark저표본은수동운영ACCEPTED_LIMITATION·무인FUTURE_IMPROVEMENT, GL5L6미평가는양쪽ACCEPTED_LIMITATION이다. 구체적인수정안은제안만하고적용하지않았다.

Backend/PG/Ollama/Dashboard/iperf/chrony/UFW/Caddy정상,소스22파일일치·현행C전용LAN규칙·외부익명401을확인했다. Docker enabled여도컨테이너3개의restart=no이므로자동복구를보장하지않는다. 재부팅시험은하지않았다. Branch feature/ai-diagnosis-finalization/HEAD f411323/실행b623821을유지했고신규기능·업로드·AI재생성·부하시험·배포수정·최종태그·push·추가commit은없다.

상세: FINAL_E2E_RELEASE_REVIEW_SERVER.md. 근거: reports/final_e2e_53_crosscheck.json, final_e2e_53_ai_review.json, final_e2e_53_log_timing.json, final_e2e_53_browser.json, final_e2e_preservation.json, final_e2e_runtime.json, final_e2e_test_results.json. 위험표: reports/final_e2e_release_risks.csv. 발표캡처: reports/screenshots/final-e2e-53/ 및 final_e2e_53_screenshots.json. 비공개사전백업은 ~/.local/state/netdoctor/final-e2e-review-20261130-094241/에있다.

## 37. 최종 demo 릴리스 및 제출 자료 정리 — 2026-11-30

총괄승인에따라대학교네트워크이론및실습의발표·시연/수동통제운영만조건부릴리스로확정한다. 장기간무인운영은지원하지않으며서버멱등성·전체HTTP deadline·restart=no가해결됐다고표시하지않는다. 제품b623821/검증f411323/최종#53/Backend384·Frontend19와고정4정책을유지하고최종문서커밋을v3.0.0-demo local annotated tag로고정한다. 태그충돌/코드재현성문제가있으면강제하지않고중단하는절차다. 원격push는하지않는다.

운영제품코드/알고리즘/정책/Threshold/DB/서비스설정은변경하지않았다. 신규측정·부하시험·AI재생성도없다. 실제Backend22파일과현재소스가일치하고제품트리는b623821과같다. 동일소스트리의직전깨끗한설치/빌드·384/19검증을승계하며이번에는운영재설치를하지않았다. 기존태그와미커밋개인/논문/실험자료는보존한다.

기술문서5개 FINAL_PROJECT_SERVER.md/RELEASE_NOTES.md/SERVER_INSTALLATION_GUIDE.md/SERVER_OPERATION_GUIDE.md/KNOWN_LIMITATIONS.md와제출안내PACKAGE_README.md를작성했다. SERVER_RELEASE_READINESS.md에는현재승인범위를추가하고과거RC기록은유지했다. 필요한기술문서와이보고서36/37절만선별커밋하고기존선행122행/측정품질보고서/개인자료의미커밋변경은그대로남긴다.

발표자료는 release/presentation_server/의10개MD·CSV21개·기존검증PNG16개다. Measurement·정책·화면기능을색인화하고API Key폼이보이는과거전체화면은제외했다. 최종#53 자동저장과#52 비저장AI미리보기, 물리측정과namespace실험, v1/v1.1을구분한다. 패키지에는제품소스/DBdump/.env/키/비밀번호/개인논문/모델/PCAP를넣지않는다.

원본/DB를읽기전용으로대조해최초20건380개수치·통계76행·요약4행, Score비교20건, 유선5건, iperf원문680개수치, LAB통계132행/집계6행/Rule140행을확인했다. LAB은28세트27완전/1부분, 상태DEGRADED21/NO_VIOLATION88/POLICY_DISABLED28/TEST_ERROR3, JITTER_HIGH3/3양성이다. Listener차이로평균/SD는세션분리하고140/140을범용정확도로표현하지않는다. null/DNS n4/작은표본/미평가·구형query_success누락/Agent#53원본미대조를숨기지않았다. 검증은 release/FINAL_DATA_VALIDATION.json이다.

NETDOCTOR_SERVER_FINAL_PACKAGE.zip은공유가능문서/발표자료만담고내부PACKAGE_FILE_LIST.txt와SHA256SUMS, 외부release/SHA256SUMS·manifest로검증한다. tag/commit실제식별은ZIP의RELEASE_IDENTITY.json으로기록해패키지와commit의해시순환참조를피한다. 원본파일은삭제/이동하지않는다. 최종판정은승인범위내조건부PASS이며, 장기간무인운영은제외된상태다.
