# SERVER-B 서버 이전 후 운영 환경 복구 기록

## 1. 점검 일시 및 범위

- 점검/복구 일시: 2026-11-29 (KST)
- 대상: `IKEAWOLF-SERVER-B`, `192.168.0.3`, `enp6s0`
- Agent: SERVER-C `192.168.0.4`
- 범위: Ollama 연결, iperf3 listener, NetDoctor 전용 UFW 규칙, 기존 서비스 회귀 검증
- 제외: 신규 TCP/UDP Rule·AI·Health Score·Dashboard 기능 개발, DB 데이터 수정

## 2. 발견된 문제

1. Backend 컨테이너가 과거 Ollama 주소 `192.168.0.201:11434`를 사용해 AI 호출이 fallback 상태였다.
2. Ollama는 host loopback `127.0.0.1:11434`에서만 수신 중이었다. Backend는 `network_mode: host`이므로 loopback 연결이 안전하고 주소 이전에도 유지된다.
3. `netdoctor-iperf3.service`가 과거 주소 `192.168.0.201`에 bind하여 `Cannot assign requested address`로 시작하지 못했다.
4. NetDoctor 전용 UFW 규칙이 과거 `.202 -> .201` 주소에 남아 있었다.

## 3. 백업

복구 전 설정 백업:

`/var/backups/netdoctor-recovery-20261129T182414/`

백업 대상은 UFW 설정, iperf3 systemd unit, Caddyfile, 프로젝트 `.env`이다. DB는 읽기 전용으로 조회했으며 초기화·마이그레이션·재생성을 수행하지 않았다.

## 4. 수행한 변경

- `.env`의 `OLLAMA_BASE_URL`을 `http://127.0.0.1:11434`로 변경했다.
- `docker-compose.yml`의 동일 기본값을 loopback 주소로 변경했다.
- `ops/netdoctor-iperf3.service`를 현재 unit에 설치하고 daemon-reload/enable/restart했다. 실행 명령은 `-B 192.168.0.3 -p 5201`이며 기존 `10M/1`, `10초` 보호 제한을 유지한다.
- UFW에 `enp6s0`에서 `192.168.0.4 -> 192.168.0.3`의 TCP 8000, TCP 3001, TCP 5201, UDP 5201만 허용했다.
- 동일 목적의 과거 `.202 -> .201` NetDoctor 전용 규칙 4개를 제거했다. SSH, HTTPS, Ollama, SentinelLab 규칙은 변경하지 않았다.
- `docker compose up -d --no-deps backend`로 Backend만 재생성했다. PostgreSQL과 Frontend는 재시작하지 않았다.

## 5. 검증 결과

### 서비스 및 네트워크

- `http://127.0.0.1:8000/health`: HTTP 200
- `http://192.168.0.3:8000/health`: HTTP 200
- `http://192.168.0.3:3001/`: HTTP 200
- Backend/Frontend는 `0.0.0.0:8000/3001`에서 수신한다.
- PostgreSQL은 `running healthy`, `127.0.0.1:5432`로 유지된다.
- iperf3는 `active (running)`, `enabled`, `192.168.0.3:5201/tcp` LISTEN, `NRestarts=0`이다. UDP는 시험 시 동적으로 사용된다.
- UFW는 active/deny incoming이며 새 SERVER-C 전용 4개 규칙이 확인된다.
- `timedatectl`: synchronized=yes, `chronyc`: Stratum 3, Leap status Normal, 시스템 오프셋 약 0.0002초.

### Ollama/AI

- Ollama `/api/version` 응답은 `0.32.1`, 모델 `qwen3.5:4b-q4_K_M`이 유지된다.
- Backend 컨테이너의 실제 loopback 연결을 사용한 비저장 `app.ai.analyze` 호출이 `success=True`, `severity=normal`, `confidence=HIGH`로 완료되었다.
- 기존 Measurement #44의 fallback/`available=false` 결과는 조회만 했고 덮어쓰지 않았다.

### 데이터 및 API 보존

- measurements 43건(ID 2~44), rules 43건, ai 43건.
- `health-score-v1` 20건, `health-score-v1.1` 24건.
- 기존 Agent 측정 ID 21~44와 Rule/AI/Score 결과를 변경하지 않았다. 복구 명령에서 DB 쓰기는 수행하지 않았다.
- 인증 API, Health Score 44, Agent history가 모두 HTTP 200이다.
- 복구 후 읽기 전용 데이터 지문: `8628757058a67a3512f6b561d52a168f`.

### 테스트

- Backend: 147 passed, 3 deprecation warnings.
- Frontend: 4 passed.
- Frontend production build: 성공. 500 kB chunk 경고만 남았다.
- Caddy 서비스는 active이며 `/NetDoctorServer/*`를 `127.0.0.1:3001`로 proxy한다. 이 호스트에서 외부 DuckDNS:51739는 연결되지 않아 공인 경로는 별도 외부 네트워크에서 확인이 필요하다.

## 6. 복구/롤백

설정 복구가 필요하면 백업 디렉터리의 `.env`, Caddyfile, UFW, systemd unit을 원래 위치로 복사한 뒤 systemd daemon-reload 및 Backend 재배포를 수행한다. DB 복구는 이 작업 범위가 아니며, 데이터 삭제 명령은 사용하지 않는다.

## 7. 남은 작업

SERVER-C에서 `192.168.0.3:5201` TCP/UDP 짧은 smoke test와 Agent 업로드를 수행해야 한다. 이번 작업에서는 실제 부하 시험과 신규 TCP/UDP 진단 기능을 수행하지 않았다.
