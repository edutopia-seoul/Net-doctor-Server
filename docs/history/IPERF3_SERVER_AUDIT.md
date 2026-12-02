# SERVER-B iperf3 환경 및 NetDoctor 연동 구조 점검

- 점검일: 2026-10-08 KST, 최초 환경 조회 23:29:34.
- 서버: `IKEAWOLF-SERVER-B`, `192.168.0.201`; 상대 Agent: `192.168.0.202`.
- 프로젝트: `/home/ikeawolf/net-proj-server/NetDoctor-Server`, Git `main`.
- 범위: 읽기 전용 조사와 향후 설계. **이번에 작성한 운영 관련 결과물은 이 보고서뿐이다.**
- 하지 않은 작업: 설치, 서비스 추가/시작/재시작, 포트 개방, DB 변경, Backfill, AI 호출, 새 Measurement 전송, 패킷 캡처, 대역폭 부하 시험.
- 기존 논문 작성물과 REPORT_SERVER.md도 그대로 보존했다. 인증 키와 sudo 비밀번호는 출력하거나 기록하지 않았다.

## 1. 현재 iperf3 설치 및 실행 상태

| 확인 | 실제 결과 |
| --- | --- |
| `command -v iperf3` | PATH에서 실행 파일을 찾지 못함 |
| `iperf3 --version` | 실행 파일이 없어 실행하지 못함; 설치 버전 없음 |
| dpkg iperf3/libiperf0 조회 | 설치된 패키지 레코드 없음 |
| `apt-cache policy iperf3` | Installed `(none)`, Candidate `3.20-2` (Ubuntu resolute/universe) |
| `pgrep -a -x iperf3` | 프로세스 없음 |
| systemd `*iperf*` unit-file / loaded-unit 조회 | 각각 0개 |
| `/etc/systemd/system`, `/usr/lib/systemd/system`의 service/socket 검색 | `iperf3` 또는 `5201` 관련 설정 없음 |
| 실행 중 Docker Container / Compose 서비스 | iperf3 서비스 및 5201 publish 없음 |

현재 관측 범위에서 기존 테스트용 iperf 서버도 발견하지 못했다. 따라서 소유자/실행 용도에 해당하는 프로세스는 없다. 임의의 사용자 디렉터리나 중지된 이미지까지 전수 검색한 것은 아니므로 시스템 어디에도 과거 바이너리가 없다고 단정하지 않는다.

현재 OS는 **Ubuntu 26.04.1 LTS**이며 systemd `259.5-0ubuntu3.4`, iptables `1.8.11 (nf_tables)`다. 패키지 후보 3.20-2는 **설치/실행 버전이 아니며** apt 목록을 갱신하지 않고 현재 로컬 캐시에서 읽은 값이다. 향후 설치 후 B/C 양쪽의 실제 `iperf3 --version`, 빌드 옵션 및 `--help`를 다시 확인해야 한다.

## 2. 사용 중인 포트

`sudo ss -lntup '( sport = :5201 )'` 결과는 표 헤더만 있고 행이 없었다. IPv4/IPv6 TCP LISTEN 및 UDP bound socket 모두 관측되지 않았다.

| 포트 | 실제 Bind / 상태 | 용도 |
| --- | --- | --- |
| TCP 5201 | 없음 | 향후 iperf3 control 및 TCP data |
| UDP 5201 | 없음 | 향후 iperf3 UDP data |
| TCP 8000 | `0.0.0.0:8000`, uvicorn | FastAPI |
| TCP 3001 | `0.0.0.0:3001`, nginx | Dashboard |
| TCP 5432 | `127.0.0.1:5432`, Docker publish | PostgreSQL, 외부 비공개 |
| TCP 11434 | `192.168.0.201:11434`, ollama | 기존 LLM 서비스, 방화벽 제한 |

향후 iperf3 server가 대기 중일 때 TCP 5201만 보이고 UDP 소켓은 실제 UDP 시험 중 생성될 수 있다. **대기 상태의 UDP listen 부재만으로 UDP 장애라고 판정하지 않는다.** 기본 포트와 TCP 제어 연결은 [ESnet 공식 사용 설명](https://software.es.net/iperf/invoking.html)을 확인했다.

## 3. 네트워크 Interface

실제 `ip -br addr`, `ip route`, `ip route get 192.168.0.202` 결과:

```text
enp6s0 UP 192.168.0.201/24
default via 192.168.0.1 dev enp6s0 proto static metric 100
192.168.0.0/24 dev enp6s0 proto kernel scope link src 192.168.0.201
192.168.0.202 dev enp6s0 src 192.168.0.201
```

`enp6s0`는 UP/LOWER_UP, MTU 1500, qdisc `fq_codel`이다. Agent 방향은 Docker bridge나 tailscale이 아닌 이 LAN Interface의 직접 경로다. NIC 링크 속도나 Wi-Fi의 실제 가용 대역폭은 이번에 측정하지 않았다.

이는 **SERVER-B의 route 선택**을 확인한 것이며 SERVER-C의 방화벽/라우팅 또는 실제 iperf 연결 성공까지 입증하지는 않는다.

## 4. UFW 및 Docker/nftables 현황

UFW는 active, logging low, 기본 정책은 incoming deny / outgoing allow / routed deny다.

NetDoctor 관련 유효 허용 규칙:

```text
192.168.0.201 8000/tcp on enp6s0 ALLOW IN 192.168.0.202
192.168.0.201 3001/tcp on enp6s0 ALLOW IN 192.168.0.202
```

- TCP/UDP 5201 허용 규칙 없음. 현재 Agent의 신규 5201 연결은 기본 deny 대상이라는 설정상 판단이다. 실제 Agent 연결 시험은 하지 않았다.
- 11434는 기존 `192.168.0.200 → 192.168.0.201` TCP 규칙만 확인했다. Agent C에 Ollama를 공개할 필요가 없고 이번에 변경하지 않았다.
- 5432는 loopback publish이며 LAN 허용 규칙 없음.
- 기존 SSH/HTTPS/Minecraft 규칙은 조사만 하고 변경하지 않았다.

`nft list tables`, `nft -a list ruleset`, `iptables -S`, NAT 조회를 통해 iptables-nft가 관리하는 IPv4/IPv6 filter/nat 및 Docker 규칙을 확인했다. INPUT/FORWARD는 drop이며, 5201용 DNAT/accept는 없다. IPv4 `DOCKER-USER`는 선언만 있고 사용자 제한 규칙은 없다. nf_tables 관리 경고는 해당 테이블을 iptables-nft가 소유한다는 안내이며 별도의 충돌 증거가 아니다. nft로 관리 테이블을 직접 수정하지 않는다.

현재 Backend/Frontend는 실제 inspect에서도 **host network**, PostgreSQL만 Compose bridge와 loopback publish를 사용한다. 따라서 Backend/Frontend의 LAN 입력은 host INPUT/UFW 경로다.

향후 iperf를 bridge에 `5201:5201`로 publish하면 Docker DNAT/FORWARD 경로를 타므로 **UFW의 source 제한만으로 안전하다고 간주할 수 없다**. Docker 공식 문서도 publish 트래픽의 UFW 우회를 설명한다. [Docker 방화벽 문서](https://docs.docker.com/engine/network/packet-filtering-firewalls/)

현재 충돌은 관측하지 않았으나 아직 존재하지 않는 iperf 서비스의 실제 경로는 검증할 수 없다. Host service 또는 host-network container를 택하면 이 추가 DNAT 경로를 피할 수 있다.

## 5. TCP/UDP 통신 준비 상태 및 최소 권한 계획

판정: **설계 준비 가능 / 실행 준비 미완료**. 설치된 server와 5201 허용 정책이 모두 없다.

향후 별도 승인을 받은 경우에만 적용할 후보 규칙이다. **아래 명령은 이번에 실행하지 않았다.**

```bash
sudo ufw allow in on enp6s0 proto tcp from 192.168.0.202 to 192.168.0.201 port 5201 comment 'NetDoctor iperf3 Agent TCP'
sudo ufw allow in on enp6s0 proto udp from 192.168.0.202 to 192.168.0.201 port 5201 comment 'NetDoctor iperf3 Agent UDP'
```

`192.168.0.0/24` 전체가 아니라 확인된 Agent `.202/32`만 허용하고 목적 IP/입력 NIC/프로토콜/포트를 고정한다. 공유기 Port Forwarding, Caddy 프록시, IPv6 광역 허용은 추가하지 않는다. LAN bind만으로 인터넷 비공개가 보장되지는 않으므로 기존 라우터 전달 설정과 source 제한을 함께 유지해야 한다. 라우터 내부 설정은 이번에 조사하지 않았다.

UDP 시험도 TCP control 연결이 필요하다. UDP만 개방해서는 성공하지 않는다. SERVER-C의 outbound/control 및 UDP return 정책도 별도 확인한다. 초기는 C→B 단방향만 진행하고 reverse/bidir는 허용 범위와 Agent 방화벽을 확인한 뒤 별도 단계로 다룬다.

## 6. Measurement Schema 및 기존 API 계약

근거: `backend/app/schemas.py:23,70,94,100`, `backend/app/main.py:29,57,88`; 실제 `/openapi.json`과 필드 및 header 일치를 확인했다.

### 6.1 변경 없이 활용 가능한 계약

- 등록: `POST /api/v1/agents/register`; Agent가 먼저 등록되어야 한다.
- 업로드: `POST /api/v1/measurements`.
- 인증: `X-NetDoctor-Key: <AGENT_API_KEY>`; HTTP header는 대소문자를 구분하지 않는다. 키는 보고하지 않는다.
- 최상위 필수: `schema_version`, `agent_id`, `timestamp`, `target_profile`, `network`, `metrics`.
- `schema_version`은 `1.0`만 허용한다. `collector_status`는 생략 시 빈 목록이다.
- `target_profile.iperf_host`: `str | null`; 예정 값은 `192.168.0.201`. 전용 port 필드는 없다. 이번 설계는 기본 5201을 사용한다.
- `metrics.throughput` 자체도 `null`/생략 가능하다.

| 실제 JSON path | 타입 | 사용 의미 제안 |
| --- | --- | --- |
| `metrics.throughput.tcp_mbps` | float/null | TCP receiver 처리량, decimal Mbps |
| `metrics.throughput.udp_mbps` | float/null | UDP receiver 처리량, decimal Mbps |
| `metrics.throughput.udp_jitter_ms` | float/null | UDP receiver 지터 ms |
| `metrics.throughput.udp_loss_pct` | float/null | UDP receiver 손실률 % |

**receiver 기준은 향후 Agent와 합의할 매핑이지 현재 측정으로 확인된 규약은 아니다.** 기존 네 필드에는 방향이나 sender/receiver 메타데이터가 없으므로 초기 C→B/단일 stream으로 의미를 고정한다. 기존 실제 실험 ID21~40에는 이 네 필드의 유효 실측값이 없었다.

Collector는 `name: str`, `status: str`, `message: str`(기본 빈 문자열)이며 status Enum으로 제한하지 않는다. Agent와 `name=iperf3`, `ok/partial/error/skipped`를 합의하면 현재 화면에서도 표현 가능하다. 일부 실패는 해당 값 `null` + 상세 status로 보내고, 성공한 다른 수집값은 유지한다. 모두 실패해도 기존 다른 측정과 함께 요청을 유지할 수 있다.

### 6.2 저장되지 않는 상세 정보 및 입력 검증 한계

현재 throughput 모델에는 다음 구조화 필드가 없다:

- TCP sender/receiver 각각의 값, iperf sender retransmit count.
- requested/actual duration, protocol별 버전/방향/port/stream 수.
- UDP target bitrate, lost packets, total packets.

`MeasurementIn` 최상위 추가 필드는 forbid여서 HTTP validation 오류 대상이다. 그러나 **nested throughput 추가 필드는 현재 Pydantic 기본 ignore**이므로 임의의 `tcp_sender_mbps`, `lost_packets`, `duration` 등을 보내면 모델 변환에서 소실될 수 있다. JSONB라는 이유만으로 이 값이 보존되는 것은 아니다.

현재 네 float에는 비음수/유한수/손실률 0~100의 명시적 Field 제한이 없다. 향후 Agent parser에서 우선 검증하고, API의 범위 검증 추가가 필요하면 별도 승인 범위로 다룬다. 실패/누락을 0으로 만들지 않는다. 성공한 실제 0과 실패를 구분한다.

기본 네 필드 저장 단계는 API 수정 없이 가능하다. 상세 정보를 Server에 구조화 저장하려면 **기존 endpoint/필수 필드를 유지하는 optional Schema 확장**을 Agent와 먼저 합의해야 한다. 초기에는 상세 JSON 결과를 Agent의 시험 산출물로 보존하고, 현재 네 값만 업로드하는 방법도 가능하다. 이는 요약 시험 결과이지 packet payload/PCAP 보관이 아니다.

## 7. DB 저장 확장 가능성

근거: `backend/app/models.py:26`, `backend/app/main.py:94` 및 READ ONLY `information_schema` 조회.

실제 `measurements.metrics`, `target_profile`, `collector_status`는 모두 PostgreSQL **JSONB**다. 기본 throughput 네 값은 `payload.model_dump(mode='json') → metrics JSONB` 경로로 저장되고 기존 조회/History에서도 반환된다. 새 테이블/column/migration은 필요 없다.

상세 optional 필드를 나중에 Schema에 추가한다면 현재 JSONB 수용 범위에서는 필수 DB DDL 없이 보존할 수 있다. 대규모 집계/검색용 인덱스는 향후 필요가 확인될 때만 검토한다. 현재 Rule/AI/health_scores 테이블을 변경할 이유는 없다.

READ ONLY 조회 결과 보호 실험은 Measurement 20건, v1 Score 20행, v1.1 Score 20행이다. 데이터 수정/재계산/Backfill 없이 조회했다.

## 8. Rule Engine 연동 가능성

근거: `backend/app/rule_engine.py:6`, `backend/app/rules.yaml`.

현재 Rule은 gateway/internet ping, DNS, TShark TCP, HTTP만 검사하며 throughput을 읽지 않는다. 따라서 네 필드를 추가해 저장하는 것만으로 `LOW_THROUGHPUT`, `UDP_HIGH_JITTER`, `UDP_PACKET_LOSS` 같은 판단이 생기지 않는다. 현재 Rule의 `INSUFFICIENT_DATA` 판단도 throughput을 검사하지 않아 **iperf 지표만 업로드하면 기존 진단 입력이 부족한 상태**가 될 수 있다.

후속 확장 위치는 rule_engine.py와 rules.yaml 및 관련 tests다. UDP 지터/손실은 receiver evidence와 Collector 상태를 함께 사용한다. 낮은 처리량은 목표 bitrate/링크/방향/시험 조건이 있어야 해석할 수 있다. 예를 들어 1 Mbps로 제한한 smoke test의 약 1 Mbps 결과를 임의의 100 Mbps 기준으로 장애 판정해서는 안 된다. LAN iperf loss를 인터넷 Ping loss와 동일한 지표로 취급하지 않는다.

이번에 Rule, Threshold, 기존 저장 결과는 변경하지 않았다.

## 9. Health Score v1.1 영향

근거: `backend/app/scoring.py:94,225`, `backend/app/health_score_v1_1.yaml`, `backend/app/score_store.py:9,25`.

- Category는 local/internet/dns/tcp/http 다섯 개로 validation된다.
- 기존 가중치 20/25/15/20/20 및 v1/v1.1 정책은 유지한다.
- 현재 YAML에는 throughput policy가 없다. 새로운 iperf 수치는 **현재 numeric Score/coverage/quality에 직접 반영되지 않는다**.
- TCP sample_size는 `tcp.captured_packets`다. iperf bytes/UDP packets를 이 값에 대입하면 안 된다.
- iperf sender retransmit count는 기존 TShark 재전송률의 분자/분모가 아니며 `tcp.retransmissions`/`retransmission_pct`를 덮어쓰지 않는다.
- 지금은 iperf 결과를 별도 실측 지표로 표시하고 기존 Score를 유지하는 단계가 안전하다.

추후 iperf Rule을 추가하면 v1.1의 Rule Severity Guard를 통해 신규 측정 **Final Status**가 달라질 수 있다. 이는 numeric Score 반영과 별개의 영향이다. 이를 사용자에게 명시하고 기존 ID21~40 Rule/AI/Score는 재작성하지 않는다.

정량 점수 정책까지 확장하려면 검증 가능한 baseline/target/단위/누락 정책을 먼저 정하고 **새 score_version/config hash**를 사용한다. v1/v1.1 YAML을 같은 version으로 바꾸지 않는다. 현재 저장 정책 hash가 다른 설정은 store/startup validation에서도 거부한다.

## 10. AI 및 Dashboard 영향

### AI

근거: `backend/app/ai.py:39,92,102`, `backend/app/main.py:104`.

현재 Measurement 전체(상세 traceroute hops 제외)는 Ollama에 전달되고 `_measured_facts()`는 throughput 안의 유효 scalar도 `throughput.tcp_mbps=...` 형태로 구성한다. AI가 처리량을 생성하는 구조가 아니다. 현재 최근 History context에는 gateway/internet/DNS만 있어 과거 throughput 추이는 포함되지 않는다.

Primary Cause는 기존 Rule 목록에서 Server가 구성한다. 따라서 throughput Rule이 없는 상태에서 낮은 iperf 값만 보고 Primary Cause가 새 장애를 설명한다고 기대할 수 없다. 향후 필요 시 LAN 시험과 인터넷 품질의 차이, receiver 기준, 속도 제한, 미측정 정책을 Prompt에 명시하되 기존 사실/규칙/가설 구분을 유지한다. 시험 결과 저장마다 기존 동기 AI 호출이 동작하므로 업로드는 직렬화하고 여러 결과를 동시에 밀어 넣지 않는다.

### Dashboard

근거: `frontend/src/main.jsx:15,23`, `frontend/src/lib/dashboard.js`, `frontend/src/lib/presentation.js:18`, dashboard/DiagnosisPanel.jsx 및 TimeSeriesPanel.jsx.

throughput 네 필드의 한국어 fact label은 이미 있다. 전체 AI 실측 사실 목록에서는 새 값이 표시될 수 있다. 그러나 **전용 KPI/차트/측정 표 column은 현재 없음**. chartPoints/metricValue/TimeSeriesPanel을 재사용하여 Mbps 및 UDP ms/% 차트를 추가할 수 있다. null은 '측정 없음'으로 표시하고 유효 값만 사용한다.

처리량에 기존 Ping 규칙만 연결해 GOOD 상태를 표시하지 않는다. 전용 규칙이 없다면 '수치 확인/판정 기준 없음'을 구분한다. TCP 처리량과 TShark TCP 재전송률, UDP loss와 Ping loss를 별도 명칭으로 표시한다. Score/Status/Quality UI를 제거하거나 throughput으로 덮어쓰지 않는다.

이번 실제 브라우저 확인/신규 차트 구현은 하지 않았다. 서버 자체의 Dashboard HTTP200만 확인했다.

## 11. 권장 서버 구성 및 TCP/UDP 시험 설계

### 11.1 구성 비교

| 기준 | A. Host 별도 systemd | B. 별도 Docker service |
| --- | --- | --- |
| 기존 서비스 격리 | 별도 unprivileged 프로세스/unit/cgroup | 별도 container/filesystem/cgroup |
| 시작/재시작 | network-online 이후 시작, on-failure 재시작 | Docker restart policy; daemon 의존 |
| 로그 | journald로 unit별 조회 | docker logs/log driver 회전 설정 |
| 측정 경로 | enp6s0 host stack, 추가 bridge NAT 없음 | host mode는 동일 네트워크 경로, bridge는 NAT/veth 경유 |
| 포트/방화벽 | LAN bind + UFW INPUT source 제한 | host mode 동일; bridge publish는 FORWARD 통제 필요 |
| 자원 | systemd accounting/제한 | container resource 제한 |
| 관리 | 패키지 업데이트와 단일 unit | image 버전/digest, 공급망 및 Docker 설정 관리 |

**추천: A, Host의 별도 `netdoctor-iperf3.service`.** 현재 Backend/Frontend도 host network이며, native iperf는 DB/API 컨테이너 변경 없이 목적지 LAN IP에 bind하고 기존 UFW 제한 방식에 맞추기 쉽다. 같은 Host의 CPU/NIC를 공유하므로 물리적 성능 격리는 아니다. B도 가능하나 채택한다면 host network + non-root + image digest 고정을 우선 고려한다. host mode에는 ports publish를 함께 쓰지 않는다. Docker [host network 설명](https://docs.docker.com/engine/network/drivers/host/)

후속 systemd 설계:

- 바이너리 확인 후 `Type=exec`, foreground `iperf3 -s -4 -B 192.168.0.201 -p 5201 --forceflush` 사용; `-D`와 중복 daemon 관리 금지.
- `DynamicUser=yes`, `NoNewPrivileges=yes`, 빈 `CapabilityBoundingSet`, `ProtectSystem=strict`, `ProtectHome=yes`, `PrivateTmp=yes` 등으로 제한. 5201은 privileged port가 아니므로 iperf 실행 자체에 root/capability가 필요 없다. 특권이 필요할 수 있는 `--bind-dev` 대신 확인된 IP bind를 사용한다.
- `Wants/After=network-online.target`, `Restart=on-failure`, `RestartSec=3s`; auto-start enable 여부는 후속 승인 시 결정한다.
- stdout/stderr journald; payload/PCAP를 저장하지 않는다. 장기간 상세 JSON/로그 누적을 무제한 허용하지 않는다.
- CPU/메모리 accounting으로 먼저 관찰하고, 무리한 CPUQuota/낮은 메모리 상한으로 측정 병목을 만들지 않는다. 안전 상한을 둘 경우 시험 조건에 기록한다.
- 초기 server 보호 후보: `--server-bitrate-limit 10M/1`, `--server-max-duration 10`; 실제 설치 버전 지원 확인 후 사용한다. 이는 과속/장시간 시험의 거부·중단 정책이지 정확한 순간 트래픽 shaping 보장은 아니다.
- 패키지가 기본 iperf 서비스를 자동 활성화하는지 설치 단계에서 확인하여 custom unit과 동시 기동/0.0.0.0 bind가 생기지 않게 한다.

unit 실행/보안 설정은 [systemd service](https://raw.githubusercontent.com/systemd/systemd/v259/man/systemd.service.xml), [systemd exec](https://raw.githubusercontent.com/systemd/systemd/v259/man/systemd.exec.xml)의 현재 서버 주요 버전 문서를 참고한 설계다. **unit 파일을 생성하거나 검증/기동하지 않았으므로 배포 검증 완료로 보고하지 않는다.**

### 11.2 JSON 매핑: 공식 iperf 3.20 소스 기준

현재 APT 후보의 upstream 3.20 코드 [iperf_api.c](https://raw.githubusercontent.com/esnet/iperf/3.20/src/iperf_api.c)를 확인했다. 이는 실제 SERVER-C JSON 표본 검증이 아니라 **후속 parser 계약 설계**다.

| 시험/값 | JSON path | 현재 업로드 필드 또는 보관 위치 |
| --- | --- | --- |
| protocol | `start.test_start.protocol` | 상세 시험 로그; TCP/UDP 확인 |
| direction | `start.test_start.reverse` / `bidir` | 초기 0/0 고정 |
| 요청 시간 | `start.test_start.duration` | 현재 structured 필드 없음 |
| 실제 시간 | `end.sum_sent.seconds`, `end.sum_received.seconds` | 각각 구분 보관 |
| TCP sender bps | `end.sum_sent.bits_per_second` | 별도 상세 로그 |
| TCP receiver bps | `end.sum_received.bits_per_second` | `/ 1_000_000 → throughput.tcp_mbps` |
| TCP sender retransmits | `end.sum_sent.retransmits` | count; 없는 경우 null, TShark 필드에 대입 금지 |
| UDP 목표 bps | `start.test_start.target_bitrate` | 설정값, 실제 수신값과 구분 |
| UDP receiver bps | `end.sum_received.bits_per_second` | `/ 1_000_000 → throughput.udp_mbps` |
| UDP receiver jitter | `end.sum_received.jitter_ms` | `throughput.udp_jitter_ms` |
| UDP receiver loss | `end.sum_received.lost_percent` | `throughput.udp_loss_pct` |
| UDP lost / total | `end.sum_received.lost_packets` / `packets` | 현재 structured 필드 없음 |

3.20은 UDP `sum_sent`/`sum_received`를 분리하며 receiver 객체의 sender는 false다. legacy UDP `end.sum`은 **공식 코드 자체가 sender/receiver 모호성 때문에 비권장**이라고 명시한다. 이를 우선 경로로 쓰거나 sender의 0 jitter/loss를 정상 수신 결과로 사용하지 않는다. receiver summary가 없는 다른 버전은 우선 partial/error로 처리하고, `--get-server-output` 수신측 JSON을 확보하여 버전별 매핑을 검증한 뒤 사용한다. TCP `sender` flag는 JSON 생성 endpoint 역할을 담을 수 있어 TCP 수신 집계를 이 flag 하나로 판단하지 않는다.

`error`, process exit code, complete end summary, protocol/direction, 유한수·범위·실제 송수신 여부를 함께 확인한다. 중단/timeout/JSON 일부 출력의 누락값을 0으로 대체하지 않는다. 이미 ms/% 단위인 jitter/lost_percent는 다시 1000/100을 곱하지 않는다. sender와 receiver bps 차이는 짧은 시험의 in-flight/control 종료 영향도 있으므로 즉시 손실률로 환산하지 않는다. [ESnet FAQ의 짧은 시험 해석](https://software.es.net/iperf/faq.html)

### 11.3 향후 낮은 부하 smoke test (실행 안 함)

SERVER-C에서만, 별도 승인 및 서버/방화벽 준비 후 순서대로 실행할 계획:

```bash
# TCP: C sender → B receiver, 1 stream, 1 Mbps, 3 seconds
iperf3 -4 -c 192.168.0.201 -p 5201 -P 1 -b 1M -t 3 --connect-timeout 3000 -J

# UDP: 같은 방향, 1 Mbps, 1200-byte datagrams, 3 seconds
iperf3 -4 -c 192.168.0.201 -p 5201 -u -P 1 -b 1M -l 1200 -t 3 --connect-timeout 3000 -J
```

Agent wrapper에 전체 실행 timeout(예: 15초)을 별도로 두고 하나씩 실행하며 시험 사이 cooldown(예: 10초)을 둔다. 혼잡/기존 health 저하/CPU 과부하/손실 급증 시 다음 시험을 중단한다. TCP→UDP 완료 후 JSON receiver 값과 업로드 값을 대조한다. Agent의 버전별 옵션은 실제 help로 검증한다. [3.20 공식 manual](https://raw.githubusercontent.com/esnet/iperf/3.20/src/iperf3.1)

이 테스트는 **연결/수집/저장 검증이며 최대 가용 대역폭 측정이 아니다**. 1 Mbps pacing과 짧은 시간은 결과를 제한한다. 본 성능 시험은 별도 승인 후 시간이 충분한 표본/허용 bitrate를 정의해야 한다. `-b 0`, 다중 stream, 무제한 TCP, reverse/bidir, 추가 netem/MTU/offload 변경은 초기 단계에 사용하지 않는다.

## 12. 구현 시 예상 변경 파일

이번에 아래 파일은 변경하지 않았다. 미래 작업 범위의 후보이며 모두가 필수인 것은 아니다.

| 파일/경로 | 향후 필요성 |
| --- | --- |
| `/etc/systemd/system/netdoctor-iperf3.service` | Host 방식 채택 시 새 unit; 기존 서비스와 분리 |
| UFW source-specific 규칙 | `.202 → .201:5201` TCP/UDP만 승인 후 추가 |
| Agent iperf collector/parser/config/tests | 실제 Client 실행/receiver 매핑; Agent 저장소 미제공이라 경로 추측 금지 |
| `frontend/src/main.jsx` | throughput KPI/chart specs 추가 시 |
| dashboard/MeasurementTable.jsx, lib/presentation.js | 표/상세/단위/전용 Rule 명칭 추가 시 |
| `backend/app/schemas.py` 및 API tests | 상세 optional 필드/범위 검증을 합의한 경우만 |
| `backend/app/rule_engine.py`, `rules.yaml`, tests/test_rules.py | 실제 성능 장애 Rule을 도입하는 후속 단계 |
| `backend/app/ai.py` 및 AI tests | LAN 성능 해석/새 Rule 명칭 안내가 필요한 경우 |
| 새 score 정책 YAML 및 scoring tests | 정량 Score 반영을 별도 승인한 경우; v1/v1.1 파일 보존 |
| README.md, REPORT_SERVER.md | 설치/측정/검증을 실제 수행한 후 기록 |
| docker-compose.yml | B Docker 방식을 채택할 때만; A 추천에서는 변경 불필요 |

기본 4값 저장에는 main.py/models.py/DB migration 수정이 필요 없다. 기존 chart component나 API client를 재작성할 이유도 없다.

## 13. 예상 장애 및 보안 위험

1. **아직 실행 불가:** 바이너리/server/5201 allow가 모두 없음. ping/API 성공이 iperf 성공을 뜻하지 않는다.
2. **UDP 제어 누락:** UDP allow만 추가하면 TCP control이 실패한다.
3. **공개/우회:** broad bind, IPv6, Docker publish, 라우터 전달로 source 제한이 무효화될 수 있다. iperf에는 NetDoctor API key가 적용되지 않는다.
4. **운영 간섭:** B/C의 NIC/CPU/Wi-Fi를 공유하여 Ollama/HTTP/기존 수집값에 시험 부하가 섞일 수 있다. 기존 netem 상태도 Agent 측에서 기록만 확인하고 무단 변경하지 않는다.
5. **단위/방향 오인:** sender 목표속도, receiver 처리량, Mbps, UDP receiver loss/jitter, TShark 재전송을 혼동하면 결과가 잘못 저장된다.
6. **표본/버전:** 짧은 duration, UDP 적은 packets, 버전별 JSON 차이, 미완료 출력이 통계와 parser를 왜곡한다.
7. **해석 오인:** B↔C LAN 시험은 외부 Internet capacity 측정이 아니다. 낮은 cap 결과를 저성능 장애로 평가하지 않는다.
8. **조용한 필드 손실:** 기존 nested Schema에 없는 상세값은 JSONB 도달 전에 ignore될 수 있다.
9. **Score 회귀:** 같은 정책 버전에 새 metric/threshold를 넣거나 과거 Rule을 재작성하면 보호 데이터 의미가 바뀐다. 기존 결과는 유지하고 새 정책만 별도 저장한다.
10. **권한/자원 제한:** root 실행/privileged container 불필요. 과도한 CPU/memory 제한도 처리량 병목을 만들 수 있다.

실제 packet payload는 수집하지 않았다. 향후에도 server 지표 로그/Agent 요약 JSON까지만 다루고 PCAP를 요구하지 않는다.

## 14. 권장 구현 순서와 이번 검증 결과

### 이후 승인받아 수행할 순서

1. Agent 실제 버전/collector 코드 확인 → 방향·receiver·단위·오류·상세 로그 계약 합의.
2. 현재 설정 백업 및 설치 후 기본 service 자동 기동 여부를 통제; 안전한 단일 unit 설계 확정.
3. Host iperf 설치 → 버전/help 재확인 → LAN-only unprivileged unit 검증.
4. `.202/32` TCP/UDP만 허용 → 다른 source 거부와 기존 8000/3001/5432/11434 경계 유지 확인.
5. SERVER-C의 짧은 TCP/UDP smoke test → receiver JSON과 기본 4필드 대조.
6. 기존 API로 직렬 업로드 → PostgreSQL/실측 사실/History 검증; 원본 ID21~40 미변경 확인.
7. 기존 UI component로 전용 수치/차트 추가 → null/partial/error/단위 및 regression 검증.
8. 새 baseline과 충분한 표본 확보 후에만 Rule 확장 및 별도 Score 정책 도입 여부 결정.

### 이번 실제 검증

| 검증 | 실제 결과 |
| --- | --- |
| 기존 Backend LAN `/health` | HTTP200 |
| 기존 Dashboard LAN `/` | HTTP200 |
| 실제 OpenAPI | HTTP200, throughput 4필드/nullable/header 일치 |
| Ollama service | active; 새 추론 요청 안 함 |
| Compose backend/frontend/postgres | Up4days, PostgreSQL healthy; 재시작 안 함 |
| 메모리 내 Schema assert | PASS: 네 값 round-trip, null/partial 허용, nested extra ignore, root extra forbid |
| 같은 fixture에 throughput만 추가 | Rule 및 v1.1 numeric Score 동일; 네트워크 실험 결과로 보고하지 않음 |
| 보호 데이터 | Measurement20건, v1/v1.1 각20행; JSONB 타입 및 작업 전후 fingerprint 일치 |
| 방화벽/원본 파일 | UFW 허용 목록과 주요 NAT 규칙 동일, 정규화한 규칙 hash 안정; tracked diff 없음 |
| 실제 C↔B TCP/UDP 시험 | 미실시 |
| iperf JSON runtime parser | 공식 3.20 source 검토만 완료; 실제 표본 미검증 |
| 브라우저/처리량 차트 | 미실시/미구현 |

Schema 검증에는 기존 fixture를 **메모리에서만** 사용했다. API POST/운영 DB 쓰기/실험값 수정/새 파일 fixture 생성은 하지 않았다. DB 쿼리는 `BEGIN TRANSACTION READ ONLY`, statement_timeout5초, `ROLLBACK`으로 종료했다. API 정상 확인은 SERVER-B 자체에서 수행했으므로 SERVER-C 접근 증명과 구별한다.

보존 확인 기준:

- ID21~40 Measurement/Rule/AI/Score 묶음 JSONB의 변경 감지 MD5: `735f07b0fc4cf1b2bcffcc5da3e45891` (보안 용도가 아닌 before/after 대조용).
- IPv4 iptables-save 정규화 규칙 SHA256: `cd35848f2042d0136798444324de3815a6685a3d7f9966fbe6ae2312aee11a11` (마지막 두 조회 일치). 주석과 chain의 `[packets:bytes]` 카운터를 제거/정규화했다. 첫 단순 hash는 chain 카운터까지 포함해 트래픽에 따라 달라졌으므로 설정 변경 판단에 사용하지 않았다. UFW 허용 목록 및 Docker NAT 규칙도 초기 출력과 동일했다.
- 보고서 작성 후 보호 데이터 fingerprint, 5201 미사용, Backend/Frontend HTTP200을 재확인했다. `git diff --exit-code`는 성공했으며 기존 미추적 논문 파일은 그대로다. 새 결과물은 이 보고서다.

**최종 판정: 기존 API의 기본 4값 저장 연동은 준비되어 있으나, iperf 실제 실행/5201 경로/성능 판정/전용 UI는 아직 준비되지 않았다. 설치와 개방을 별도로 승인받으면 제한된 smoke test부터 진행할 수 있다.**
