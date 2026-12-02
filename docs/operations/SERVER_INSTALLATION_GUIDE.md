# NetDoctor Server 설치 및 실행 가이드 — demo 릴리스

경로 안내: 아래 명령의 실행 위치는 별도 표시가 없으면 **프로젝트 루트**입니다.

이 문서는 **새 Linux checkout/검증 환경**에서의 재현용이다. 이번 릴리스 작업이 실제 운영 환경을 재설치했다는 뜻이 아니다. 기존 릴리스 ZIP은 문서/발표 자료이며 제품 소스는 포함하지 않는다. 아래 절차는 로컬에 `v3.0.0-demo` 태그가 있는 저장소를 기준으로 한다. 태그는 제품 동결 시점이며 이후 문서 정리는 현재 checkout의 docs/에서 확인한다.

## 1. 소스·요구 환경

검증된 로컬 Git 저장소에서 다른 빈 경로로 checkout한다. 운영 저장소의 미커밋 파일을 reset/clean하지 않는다.

```bash
git show v3.0.0-demo --no-patch
git worktree add --detach ../NetDoctor-Server-demo v3.0.0-demo
cd ../NetDoctor-Server-demo
```

Ubuntu/Linux·Docker Engine/Compose, Host Ollama와 qwen3.5:4b-q4_K_M, 시간 동기화가 필요하다. 실제 확인 버전은 [프로젝트 설명](../FINAL_PROJECT_SERVER.md)과 [릴리스 버전 기록](../../release/archive/v3.0.0-demo/final_release_versions.json)에 있다. host network 전제이므로 Docker Desktop의 bridge 구성과 동일하다고 가정하지 않는다. 설치 전8000/3001/5432/11434와 선택5201 충돌 및 현재 IP/Interface를 확인한다.

## 2. 비밀 환경 파일

**새 checkout이고 .env가 없을 때만** 복사한다. 기존 운영 파일은 덮어쓰지 않는다.

```bash
[ -e .env ] || cp .env.example .env
chmod 600 .env
```

에디터로 POSTGRES_DB/USER와 충분히 긴 POSTGRES_PASSWORD/AGENT_API_KEY를 설정한다. 실제 값은 발표·Git·이메일·보고서에 넣지 않는다. 현재 Compose가 DB URL에 비밀번호를 넣으므로 URL 예약문자 문제를 피할 수 있는 긴 무작위 hex 값 등의 안전한 구성을 사용한다. 예제 placeholder를 그대로 사용하지 않는다.

OLLAMA_BASE_URL=http://127.0.0.1:11434, OLLAMA_MODEL=qwen3.5:4b-q4_K_M을 사용한다. Backend가 host network이므로 loopback은 Host Ollama다. 실제 DB5432도 loopback만 publish된다. Ollama를0.0.0.0으로 공개할 필요가 없다.

## 3. Host Ollama 및 DB·웹 서비스

Host Ollama 설치·실행은 해당 시스템의 승인된 설치 절차를 사용한다. 모델 준비/조회 명령은 아래와 같으며 모델 다운로드는 새 설치에서만 필요하다.

```bash
ollama list
# 새 설치이고 모델이 없을 때만:
ollama pull qwen3.5:4b-q4_K_M
curl --connect-timeout 5 http://127.0.0.1:11434/api/tags
docker compose up -d postgres
docker compose ps
docker compose exec -T postgres sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
# PostgreSQL healthy를 확인한 뒤:
docker compose up -d --build --no-deps backend frontend
curl --connect-timeout 5 http://127.0.0.1:8000/health
```

Backend8000 / Frontend3001로 접근한다. 초기 DB 테이블은 startup create_all로 생성하며 기존 schema를 파괴적으로 재생성하지 않는다. 정책 hash 검증이 기존 저장값과 다르면 같은 score_version으로 YAML을 고치지 말고 원인/버전을 확인한다. 기존 운영 DB에 fixture/Backfill을 새로 넣는 것은 설치 필수 단계가 아니다.

## 4. iperf3 및 LAN 접근

iperf3는 Host의 별도 비특권 서비스다. 기존 실제 설정은 iperf3 3.20, User/Group iperf3, bind192.168.0.3, port5201, `--server-bitrate-limit 10M/1 --server-max-duration 10`이다. UDP도 TCP 제어 연결을 사용한다. 별도 새 환경에서 구축할 경우 실제 IP/Interface·설치 버전 옵션을 확인하고 이 조건을 재현한다. root 실행/외부인터넷 공개/보호 옵션 완화는 demo의 전제가 아니다.

현재 SERVER-C192.168.0.4 → SERVER-B192.168.0.3, enp6s0에 필요한 TCP8000/3001/5201와 UDP5201만 UFW로 허용한다. 이 문서만 보고 다른 IP 환경의 규칙을 그대로 적용하지 않는다. 전체 LAN 허용·UFW disable·DB/Ollama 공개가 필요하지 않다. 외부 Caddy의 포털 인증은 별도 운영 설정이며 실제 인증값을 패키지에 넣지 않았다.

## 5. 계약 및 화면 확인

/docs와 /openapi.json을 확인한다. Agent API는 기존 X-NetDoctor-Key header를 사용하고 API key를 URL에 넣지 않는다. metrics.link_layer/link-layer-v1, metrics.dns.resolver_results/query_success, metrics.tcp.controlled_probe, metrics.throughput/iperf-summary-v1은 Optional이다. 기존 schema_version1.0을 유지한다.

화면은3001이며 계층 API는 `/api/v1/measurements/{id}/network-layers?policy_version=network-layer-v1.1`을 명시한다. 기존 테스트 data가 없는 새 DB는 Empty로 표시되는 것이 정상이다. 운영 실험 데이터를 예시로 조작하거나 자동으로 삽입하지 않는다.

## 6. 재현 검증과 중지

```bash
uv venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
(cd frontend && npm ci && npm test && npm run build)
# 중지 예시 — 데이터 volume은 보존:
docker compose stop backend frontend
```

테스트는 기존 격리 fixture를 사용한다. NETDOCTOR_TEST_DATABASE_URL을 사용할 경우 전용 netdoctor_schema_test만 사용하고 운영 netdoctor DB를 지정하지 않는다. 현재 검증은 Backend384/Frontend19 PASS, Python3.12 image/독립PG 및 깨끗한 npm ci/Docker build까지 직전 검증됐다. 상위 requirements는 고정됐지만 전이의존성/base image가 영구 고정된 것은 아니다.

restart=no이므로 재부팅 후 자동 복구를 기대하지 않는다. 시연 전 수동으로 상태를 점검한다. 데이터 backup/운영 및 중복 재전송 주의는 [운영 가이드](SERVER_OPERATION_GUIDE.md)를 따른다. `docker compose down -v`/DB reset/prune은 재현 절차에 포함하지 않는다.
