# NetDoctor Server 수동 통제 운영 가이드

경로 안내: 아래 명령의 실행 위치는 별도 표시가 없으면 **프로젝트 루트**입니다.

지원 범위는 대학교 발표·시연과 운영자가 감독하는 수동 운영이다. 장기 무인 운영은 지원하지 않는다. 다음 명령은 담당자가 필요할 때 수행하는 절차 예시이며 이번 릴리스 정리 중 서비스를 바꿨다는 뜻은 아니다.

## 발표 전 읽기 전용 확인

```bash
ip -br addr
ip route get 192.168.0.4
docker compose ps
curl --connect-timeout 5 --max-time 10 http://127.0.0.1:8000/health
curl --connect-timeout 5 --max-time 10 http://192.168.0.3:8000/health
curl -I --connect-timeout 5 --max-time 10 http://127.0.0.1:3001
systemctl is-active ollama netdoctor-iperf3 chrony caddy ufw
chronyc tracking
```

PostgreSQL healthy·Ollama 기존 모델·iperf LAN bind·NTP sync·C전용 방화벽을 확인한다. /health는 DB/추론을 모두 시험하지 않으므로 기존 #53의 GET/진단/Score/Layer도 확인한다. PostgreSQL5432/Ollama11434는 Agent용 포트가 아니다. Caddy 외부주소는 https://ikeawolfr.duckdns.org:30001/NetDoctorServer/이며 포털 인증을 유지한다. 직접LAN3001은 기존 허용 Source에서만 접근한다.

## 데이터와 AI를 동결한 시연

저장된 #53을 열어 Overview의100/LOW_CONFIDENCE, DNS partial, TShark26/Probe240, 제한 송신률 성능, L1/L2 실제 Counter, L5/L6 미평가, L7 경고, 저장 AI의 source/version/한계를 순서대로 보여준다. “AI v2 비저장 분석” 및 “AI 성능 설명 요청” 버튼은 새 추론을 일으키므로 동결된 발표에서는 누르지 않는다. 기존 #22/#26/#31/#36과 CSV는 과거 실험임을 표시한다.

새 측정을 별도 승인해 수행할 때는 SERVER-C가Backend8000에 한 건씩 순차 POST한다. Agent 보고 설정은 connect5/read180/전체210초, systemd600초다. read timeout은 전체deadline과 다르며 type=simple/oneshot에 따라 systemd 의미도 다르다. 전체 server hard deadline이 없는 사실은 유지한다.

## 응답이 불확실할 때

Measurement·Rule·Score가 첫 commit으로 먼저 저장되고 AI가 나중에 완료된다. Timeout/연결 단절/5xx를 미저장이라고 가정해 곧바로 재POST하지 않는다. Agent의 단일POST/불확실 응답 자동 재전송 차단을 유지하고 pending을 보류한다. 인증된 GET 목록/History에서 Agent ID·timestamp·전체 payload와 결과 상태를 서버 담당자와 대조한다. 조회 범위에서 발견되지 않았다는 사실만으로 미저장이 증명되지 않는다. 같은 timestamp만으로 서로 다른 측정을 합치지 않는다.

AI가 실패하면 available=false와 명시적 deterministic_fallback/서버 근거를 보여준다. 이를 Ollama 생성 성공이나 실제 장애 원인 확정으로 소개하지 않는다. AI 실패가 Rule/Score를 지우는 것은 아니지만 프로세스 중단 구간에는 AI가 없을 수도 있다. 기존 결과를 임의 재생성·UPDATE해서 채우지 않는다.

## 시작·중지·백업

```bash
# 필요한 경우 수동 시작; PG healthy 확인 후 웹 시작
docker compose up -d postgres
docker compose ps
docker compose up -d --no-deps backend frontend
# 시연 종료 시 웹만 중지, DB volume 보존
docker compose stop backend frontend
```

Compose restart=no는 이번 릴리스에서 바꾸지 않았다. Docker enabled만으로 재부팅/장애 자동 복구를 약속하지 않는다. 모델·iperf·Caddy/UFW/SSH 설정은 원인 확인 없이 재시작·완화하지 않는다.

DB backup은 비공개 경로로 저장하고 파일 권한을 제한한다. 아래 PRIVATE_BACKUP_DIR은 운영자가 만든 안전한 경로다. 패키지/공개 Git/발표 폴더에 dump를 두지 않는다.

```bash
umask 077
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$PRIVATE_BACKUP_DIR/netdoctor.dump"
```

복원은 별도 DB에 검증한 후 운영 교체 계획에 따라 수행한다. 실행 중인 운영 DB에 --clean/drop/reset을 즉흥적으로 적용하지 않는다. 원본 Measurement/Rule/AI/Score/정책 snapshot을 보존한다. `.env`와 Caddy 자격증명은 dump와 별도 비공개 관리한다.

## 로그·보안·복구 판단

로그에 key/password/Authorization 값을 붙여 공유하지 않는다. UI key는 브라우저 sessionStorage이며 화면 공유 시 설정을 접는다. 시연용 PNG는 이미 검증된 패널 캡처를 재사용한다. 서비스 실패는 listener·컨테이너 상태·PG health·모델 목록·현재LAN주소·UFW Source 순서로 조사한다. 과거 .201/.202나 외부51739를 현재 연결 주소로 쓰지 않는다.

제품을 되돌릴 때는 검증된 이전 이미지/소스를 확인하고 DB volume을 그대로 유지한다. 전이 의존성이나 Host 서비스를 무단 업데이트하지 않는다. code tag와운영 이미지의일치·원본 checksum을확인한뒤개발/시연을재개한다. [KNOWN_LIMITATIONS.md](../release/KNOWN_LIMITATIONS.md)의 제한을 수용할 수 없으면 시연 범위를 줄이거나 운영을 중단하고 원인을 보고한다.
