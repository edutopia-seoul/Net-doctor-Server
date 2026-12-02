# NetDoctor SERVER-B 서버 이전 후 종합 점검 보고서

- 점검 시각: 2026-11-29 13:36~15:00 KST
- 범위: 서버 이전 후 현재 시스템·네트워크·서비스·DB·Git·문서·#43 UDP 실패 조사
- 원칙: 운영 코드·방화벽·네트워크·DB·컨테이너를 변경하지 않음. Agent 등록/Measurement POST/AI 신규 추론/iperf 부하 시험을 수행하지 않음.

## 1. 시스템 상태

| 항목 | 현재 확인값 |
|---|---|
| Hostname | `IKEAWOLF-SERVER-B` |
| OS / Kernel | Ubuntu 26.04.1 LTS / Linux 7.0.0-44-generic x86_64 |
| CPU | Intel Core i7-9700, 8 CPU/8 cores |
| RAM / Swap | 15GiB / 4GiB (약 323MiB 사용) |
| Disk | `/dev/sda2` ext4, 457G 중 279G 여유 (36% 사용) |
| Uptime | 2026-11-23 22:35:03 부팅 후 약 5일 15시간 |
| PostgreSQL volume | `netdoctor-server_postgres_data`, 약 47MiB, root ext4 위 |
| Failed systemd | `netdoctor-iperf3.service` 1개 |

과거 프로젝트 기준은 Ubuntu 24.04/192.168.0.201이었다. 현재 OS와 주소가 바뀌었지만 데이터 디스크와 Docker volume은 존재한다. 무관한 LivLab/Minecraft/중지 컨테이너는 변경하지 않았다.

## 2. 이전/현재 네트워크 비교

| 항목 | 이전 기준 | 현재 실측 | 영향 |
|---|---|---|---|
| SERVER-B IPv4 | `192.168.0.201` | `192.168.0.3/24` | 변경. bind/방화벽/문서 stale 가능 |
| Interface | `enp6s0` | `enp6s0 UP` | 유지 |
| SERVER-C IPv4 | `192.168.0.202` | Agent metadata `192.168.0.4` | 변경 |
| SERVER-C interface | `wlp1s0` | Agent metadata `enp1s0`, 100Mbps | 변경 |
| Gateway/Route | `.1`, enp6s0 | `default via 192.168.0.1 dev enp6s0 src .3` | 정상 |
| DNS | 과거 미확정 | `1.0.0.1`, `8.8.4.4` | DHCP profile `프로파일 1`, auto |
| Link | 과거 미확정 | 1000Mb/s, Full duplex, MTU 1500 | 정상 |

`192.168.0.4 dev enp6s0 src 192.168.0.3` 직접 경로가 확인됐다. 전체 LAN scan은 수행하지 않았다.

## 3. IP 의존성 및 방화벽

- 프로젝트 `.env`: `OLLAMA_BASE_URL=http://192.168.0.3:11434`, model `qwen3.5:4b-q4_K_M`.
- working tree의 `docker-compose.yml`도 기본값이 `.3:11434`지만 미커밋 변경이다.
- 실행 중 Backend container 환경은 **stale `.201:11434`**다. Container는 재생성되지 않았다.
- 실제 Ollama는 `127.0.0.1:11434`만 listen한다. 따라서 `.201`과 `.3` 모두 현재 Ollama endpoint로 동작하지 않는다.
- 실제 systemd iperf unit은 `.201` bind이고, 저장소 `ops/netdoctor-iperf3.service`는 `.3`이다. 배포 unit과 source가 다르다.
- `.env.example`, README, TCP/UDP 문서와 과거 보고서는 `.201/.202`를 기록용·운영용으로 혼용한다.

UFW는 active, incoming deny/outgoing allow이다.

- 현재 허용: `.4 → .3 TCP 8000/enp6s0`.
- stale 허용: `.202 → .201` TCP 8000/3001/5201, UDP 5201.
- 현재 `.4 → .3` TCP 3001 및 TCP/UDP 5201 규칙은 없다.
- PostgreSQL은 `127.0.0.1:5432`만 publish된다.
- 외부 iperf 공개는 확인되지 않았다.

## 4. 시간 동기화

정상이다. `System clock synchronized: yes`, timezone `Asia/Seoul`, RTC UTC, chrony active, Leap `Normal`, Stratum 3, selected source `ec2-3-39-176-65.ap-northeast-2.compute.amazonaws.com`, Reach `377`, 8 sources online, system offset 약 0.0004초다. 이전 157초 오차는 현재 재현되지 않았다.

## 5. Git/배포 상태

현재:

```text
branch: feature/binance-observability-dashboard
HEAD: ca48563 feat: redesign monitoring dashboard with Binance-inspired visual hierarchy
```

주요 과거 commit/tag는 v1.0-mvp, v2.0-health-score-v1, 89be9fa TCP/UDP Schema가 존재한다. 원격 pull/push/reset/merge/rebase는 수행하지 않았다.

미커밋/미추적 항목에는 `docker-compose.yml` 변경, 논문 LaTeX 자료, `.ipynb_checkpoints/`, `Untitled.ipynb`, 운영·설계 문서가 있다. 삭제하지 않았다.

Docker:

| Container | 상태 |
|---|---|
| `netdoctor-server-postgres-1` | Up, healthy |
| `netdoctor-server-backend-1` | Up, restart 0 |
| `netdoctor-server-frontend-1` | Up, restart 0 |

## 6. Backend/API

현재 `http://192.168.0.3:8000`에서 `/health`, `/docs`, `/openapi.json`, Agent/Measurement/Diagnosis/Health Score/History GET를 인증 후 HTTP 200으로 확인했다. 무인증 API는 HTTP 401이다. Backend는 `0.0.0.0:8000`, Frontend는 `0.0.0.0:3001`, PostgreSQL은 loopback이다. OpenAPI에는 throughput 27필드와 `udp_receiver_packets`가 있다.

SERVER-C `.4`에서 2026-11-29 `/health`와 `/openapi.json` HTTP 200 로그가 Backend에 남아 TCP/API 접근은 정상이다.

## 7. PostgreSQL 데이터 무결성

운영 DB를 `BEGIN TRANSACTION READ ONLY`로 조회했다.

- 전체 Measurement **43건**, ID 2~44
- 실제 Agent `549dc09b-4438-4e02-ad3b-2e70c4110b95`: **35건**, ID 10~44
- 개발 Agent: `demo-agent` 8건 등
- Rule 43/43, AI 43/43
- Health Score v1 20행, v1.1 24행
- 실제 Agent timestamp 중복 없음. `demo-agent` 중복 timestamp는 fixture 개발 데이터다.
- ID21~43의 기존 Measurement/Rule/AI/Score는 변경하지 않았다.

### ID43

- 2026-10-14 22:32:53 KST
- TCP target 5Mbps, sender 5.241903Mbps, receiver 5.240228Mbps, retransmits 0, status `ok`
- UDP target 2Mbps, sender/receiver/jitter/loss/count null, status `error`
- aggregate `partial`, collector message `udp: iperf3 udp connection_failed (exit 1)`
- Health Score v1.1: 100/normal, coverage 0.95, low_confidence

### ID44

- 2026-11-27 11:26:57 KST 최신 실제 Agent 측정
- TCP/UDP 모두 skipped, iperf collector `not configured`
- Health Score v1.1: 100/normal, low_confidence
- AI `available=false`, model qwen3.5:4b-q4_K_M, `ConnectError: [Errno 113] No route to host`

## 8. Ollama/AI

Ollama service는 active, restart 0, loopback `127.0.0.1:11434`, version 0.32.1이다. 설치 모델은 `qwen3.5:4b-q4_K_M`, `qwen3.5:2b-q4_K_M`, `bge-m3:latest`다. 모델 자체는 존재하지만 Backend가 `.201:11434`를 사용해 최신 AI는 fallback이다. Prompt/AI schema/모델 파일은 변경하지 않았다.

## 9. Health Score

활성 정책은 `health-score-v1.1`; v1/v1.1 결과 공존, category/coverage/Data Quality/Severity Guard/cause group/policy hash 저장 정상이다. ID44의 100점은 기존 지표 기준 계산이며 iperf skipped/low_confidence를 숨긴 것이 아니다. Score 공식은 변경하지 않았다.

## 10. Dashboard/Caddy

Frontend container와 내부 3001은 정상이다. Caddy custom service가 active이고 외부 `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/`는 비인증 HTTP 401을 반환한다. `/usr/local/bin/caddy-duckdns validate`는 `Valid configuration`이며 불필요한 header_up 경고만 있다. 일반 `caddy validate`는 custom log 문법을 이해하지 못해 실패하므로 custom validator 결과를 기준으로 했다.

Dashboard는 기존 RTT/Loss/DNS/HTTP/TShark TCP·Health Score를 제공하지만 TCP/UDP target/sender/receiver/jitter/loss 전용 화면은 아직 없다.

## 11. iperf3 및 #43 UDP 실패

iperf3 3.20, 비특권 `iperf3` 계정, 보호 옵션 `--server-bitrate-limit 10M/1`, `--server-max-duration 10`은 확인됐다. 하지만 실제 service는 `.201` bind라 현재 `.3`에서 `Cannot assign requested address`로 2026-11-23부터 failed이며 5201 listener가 없다. `.4 → .3` 5201 UFW 규칙도 없다.

ID43 시각의 historical journal:

- 22:32:53 cookie `Bad file descriptor` 후 listener 재개
- 22:33:19 `.202`에서 TCP 연결 수락, 3초 receiver 5.24Mbps 성공
- 22:34:26 cookie `Bad file descriptor` 후 listener 재개
- UDP receiver/loss/jitter 성공 로그 없음

판정은 **확인 불가**다. 당시 서버 전체 down은 아니었고 TCP는 성공했지만 UDP 전용 원인은 Agent 설정·제어 세션·UDP 경로·짧은 시험 등으로 분리되지 않는다. 현재 이전 후 `.201` bind 실패와 ID43을 동일 원인으로 단정하지 않는다.

## 12. 테스트

운영 DB가 아닌 `DATABASE_URL=sqlite://`로 실행했다.

- Backend: **147 passed, 3 deprecation warnings**
- Frontend: **4 passed**
- Frontend build: 성공, 약 558kB chunk warning
- 실제 API/OpenAPI/인증/DB read-only 검증: 정상
- 새 DB 행, Agent 등록, AI inference, iperf 부하 시험: 없음

## 13. 실제 구현 진행 상황

| 기능 | 상태 |
|---|---|
| FastAPI/PostgreSQL/Rule/History | 구현·운영·검증 완료 |
| Ollama AI | 구현 완료, 현재 endpoint mismatch로 fallback |
| Health Score v1/v1.1 | 구현·버전 공존 완료 |
| TCP/UDP 상세 Schema | 수신·validation·JSONB·조회 구현 완료 |
| TCP/UDP 신규 Rule | 미구현 |
| TCP/UDP AI 확장 | 미구현. caller는 legacy 4 throughput 값만 전달 |
| TCP/UDP 전용 Dashboard | 미구현 |
| iperf3 Server | 설치·보호 설계는 완료, 현재 bind mismatch로 failed |

## 14. P0~P3 작업

### P0 필수

1. Backend Ollama endpoint를 현재 loopback 정책과 맞추고 Backend만 재생성한 뒤 AI 정상 응답·DB 불변을 확인한다.
2. iperf unit의 bind를 `.3`으로 맞추고 source/deployed unit을 일치시킨다.
3. 승인 후 `.4 → .3` TCP/UDP 5201 UFW 규칙을 최소 추가하고 SERVER-C에서 저속·단시간 smoke test를 한다.
4. Agent URL을 `http://192.168.0.3:8000`으로 확정해 문서/설정을 정리한다.

### P1 권장

- UDP 실패 phase/exit code/stderr 구조화
- 실제 TCP/UDP POST→DB→Rule/AI/History 1건 검증
- TCP/UDP Rule·전용 Dashboard·AI allowlist 확장
- 발표용 최신 실제 Agent 캡처

### P2 선택

- README/`.env.example`/계약 문서의 current-vs-historical 주소 정리
- endpoint mismatch startup diagnostic
- Frontend chunk 분할

### P3 장기

- 다중 Agent/heartbeat, async AI queue, 계층별 원인 분석, score calibration

## 15. SERVER-C 현재 연결 정보

- Server URL: `http://192.168.0.3:8000`
- Agent ID: `549dc09b-4438-4e02-ad3b-2e70c4110b95`
- Agent: `192.168.0.4`, `enp1s0`
- Header: `X-NetDoctor-Key` (키는 기록하지 않음)
- 현재 허용: `.4 → .3 TCP 8000/enp6s0`
- 현재 미준비: `.4 → .3 TCP 3001`, `.4 → .3 TCP/UDP 5201`
- Public Dashboard: `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/` (Caddy 인증 필요)

## 16. 안전한 복구/재개 순서

1. 현재 uncommitted/untracked 파일을 보존하고 설정 백업
2. Ollama endpoint를 `127.0.0.1:11434` 등 한 가지 정책으로 결정
3. Backend만 재생성 후 `/health`, AI, OpenAPI, DB hash 확인
4. iperf unit/UFW를 `.3/.4` 기준으로 별도 승인 후 적용
5. SERVER-C 저속 TCP smoke → UDP smoke → 실제 Measurement 순서로 검증
6. 기존 ID21~44는 수정하지 않고 새 결과만 확인
7. README/REPORT/발표 캡처를 current address와 실제 AI/iperf 상태로 갱신

## 17. 최종 판정

**WARNING — Backend/PostgreSQL/Frontend/API/DB/Health Score는 개발 재개 가능하지만, iperf3는 이전 주소 bind 실패이고 Backend Ollama endpoint도 stale하여 TCP/UDP 실험과 AI 정상 응답은 준비되지 않았다.**

이번 단계에서 수행한 변경은 이 보고서 작성뿐이다. 서비스 재시작, 방화벽 수정, Agent 등록, Measurement 업로드, DB 수정, AI 신규 추론은 하지 않았다.
