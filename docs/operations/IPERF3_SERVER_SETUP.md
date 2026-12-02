# SERVER-B iperf3 측정 서버 구축 결과

- 작업 시작: 2026-10-08 23:57 KST; 최종 구성/검증: 2026-10-09 KST.
- 대상: `IKEAWOLF-SERVER-B`, `192.168.0.3`, LAN Interface `enp6s0`.
- 허용 Agent: SERVER-C `192.168.0.4`.
- 프로젝트: `/home/ikeawolf/net-proj-server/NetDoctor-Server`.
- 근거: 기존 `IPERF3_SERVER_AUDIT.md`를 검토했으며 해당 파일은 수정하지 않았다.
- 결과: **SERVER-B 구축 완료(PASS)**. 실제 SERVER-C TCP/UDP 시험은 다음 단계다.

## 1. 설치 버전 및 작업 전 보존

설치 전 iperf3 실행 파일/프로세스/서비스와 5201 TCP/UDP 소켓이 없었다. 실제 OS는 Ubuntu 26.04.1 LTS다. Git에는 이전 논문 및 audit 문서의 미추적 파일이 있었으며 그대로 보존했다. 기존 tracked 소스 변경은 없었다.

설치 전 상태:

| 항목 | 결과 |
| --- | --- |
| Backend LAN `/health` | HTTP200 |
| Dashboard LAN `/` | HTTP200 |
| PostgreSQL | healthy / pg_isready accepting connections |
| Ollama | active, PID7455 |
| ID21~41 | Measurement21건, v1 Score20행, v1.1 Score21행 |
| 8000/3001 UFW | `.202 → .201`, `enp6s0` 제한 유지 |

UFW 변경 전 root 소유의 0700 디렉터리에 백업했다:

```text
/var/backups/netdoctor-iperf3-20261008T235746/
  ufw/          # /etc/ufw 전체
  ufw-default   # /etc/default/ufw
```

APT simulation으로 관련 신규 패키지 3개만 설치되고 기존 패키지 업그레이드/제거가 없음을 확인했다. 실제 설치 명령은 다음과 같다. sudo 인증은 사용자 지정 파일의 표준입력으로 처리했으며 비밀번호는 기록하지 않는다.

```bash
sudo env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l apt-get install -y --no-install-recommends iperf3=3.20-2
```

설치 패키지:

- iperf3 `3.20-2`
- libiperf0 `3.20-2`
- libsctp1 `1.0.21+dfsg-1build2`

실제 `/usr/bin/iperf3 --version`은 **iperf 3.20 (cJSON 1.7.15)**다. `--help`에서 IPv4 bind, bitrate limit, max duration, forceflush 및 JSON 옵션을 직접 확인했다.

패키지 daemon 자동 시작을 막기 위해 설치 전에 `iperf3/start_daemon=false`를 debconf에 설정하고 **기본 `iperf3.service`를 mask**했다. 설치 후 실제 상태도 masked/inactive였다. 관련 패키지의 postinst를 확인했으며 자동 생성된 전용 계정을 활용했다. 기본 service 파일 자체는 변경하지 않았다.

## 2. 서비스 설정

- 서비스: `netdoctor-iperf3.service`.
- 재현용 원본: [ops/examples/netdoctor-iperf3.service](../../ops/examples/netdoctor-iperf3.service).
- 실제 배포: `/etc/systemd/system/netdoctor-iperf3.service`.
- root 소유, mode0644; 원본과 실제 파일의 내용 일치를 `cmp`로 확인했다.
- `systemd-analyze verify` 최종 검증 성공(경고 없음).

실제 ExecStart:

```text
/usr/bin/iperf3 -s -4 -B 192.168.0.3 -p 5201 --forceflush --server-bitrate-limit 10M/1 --server-max-duration 10
```

| 설정 | 값 / 의미 |
| --- | --- |
| Type | exec, foreground; `-D` 사용 안 함 |
| User / Group | iperf3 / iperf3 |
| 실행 순서 | Wants/After network-online.target |
| 자동 시작 | enabled, multi-user.target |
| 자동 재시작 | on-failure, 5초 간격 |
| 재시작 한도 | 60초 내 시작 3회 |
| stdout / stderr | journald, identifier netdoctor-iperf3 |
| 보호 | NoNewPrivileges, 빈 CapabilityBoundingSet, ProtectSystem=strict, ProtectHome=yes, PrivateTmp=yes |
| 주소 계열 | AF_INET / AF_UNIX만 허용 |
| 자원 | MemoryAccounting=yes; CPUQuota/대역폭 shaping/CPU affinity 변경 없음 |

최종 서비스는 2026-10-09 **00:01:48 KST** 이후 active/running이며 검증 시 PID3263429, `NRestarts=0`, `ExecMainStatus=0`이다. `enabled`와 시작 symlink를 확인했다. **실제 재부팅은 하지 않았다.**

초기 unit 검증에서 systemd259가 `CPUAccounting=`를 제거된 설정으로 경고했다. 신규 unit에서 해당 줄만 제거한 뒤 verify/install/reload와 **이 신규 서비스만 의도적으로 1회 재시작**하여 반영했다. 기존 서비스는 재시작하지 않았으며, 과거 경고와 의도한 종료 로그는 journald에 남는다. 최종 verify에는 해당 경고가 없다. CPUUsageNSec는 실제 조회 가능했다.

## 3. 실행 계정

패키지가 만든 전용 system account를 재사용해 불필요한 계정 추가를 하지 않았다:

```text
iperf3:x:116:118::/nonexistent:/usr/sbin/nologin
uid=116(iperf3) gid=118(iperf3)
```

실제 프로세스의 UID/GID는 모두116/118, effective/permitted/bounding capability는 모두0, `NoNewPrivs=1`이었다. root로 실행하지 않는다. 계정은 login shell과 사용자 home을 제공하지 않는다. 다른 호스트에 재현할 경우 UID/GID 숫자는 달라질 수 있으므로 계정명으로 unit을 관리한다.

## 4. Bind IP 및 Port

실제 `ss -lntup` 결과:

```text
tcp LISTEN 192.168.0.201:5201 users:(("iperf3",pid=3263429,fd=3))
```

- `0.0.0.0:5201`, `127.0.0.1:5201`, IPv6 `:::5201` listener는 없다.
- IPv4 LAN IP만 bind하고 Docker Compose/네트워크는 수정하지 않았다.
- server 대기 상태에서 UDP 5201 소켓이 없는 것은 실패 판정 근거가 아니다. UDP 소켓은 활성 시험 때 열릴 수 있다.
- 이 구성은 C↔B LAN 시험 대상이다. 외부 인터넷에 대한 iperf 품질이나 최대 처리량을 측정하는 구성이 아니다.

## 5. 방화벽 규칙

중복 규칙이 없음을 확인한 뒤 다음 두 IPv4 규칙만 추가했다:

```bash
sudo ufw allow in on enp6s0 proto tcp from 192.168.0.4 to 192.168.0.3 port 5201 comment 'NetDoctor iperf3 Agent TCP'
sudo ufw allow in on enp6s0 proto udp from 192.168.0.4 to 192.168.0.3 port 5201 comment 'NetDoctor iperf3 Agent UDP'
```

실제 상태:

```text
192.168.0.201 5201/tcp on enp6s0 ALLOW IN 192.168.0.202
192.168.0.201 5201/udp on enp6s0 ALLOW IN 192.168.0.202
```

UFW active와 기본 incoming/routed deny는 유지했다. 백업과 diff 비교 결과 **user.rules에 위 두 tuple/accept block만 추가**되었으며 user6.rules와 `/etc/default/ufw`는 동일했다. 기존 SSH/HTTPS/Minecraft/Ollama/NetDoctor8000/3001 규칙은 보존했다. 기존 규칙 번호는 추가로 인해 일부 바뀔 수 있으므로 복구에 번호를 고정하지 않는다.

패키지 설치로 `/etc/ufw/applications.d/iperf3` application profile도 추가되었다. 이는 iperf3 패키지가 제공하는 이름/포트 정의이며, profile 자체가 포트를 허용하는 것은 아니다. 광역 `ufw allow iperf3`는 실행하지 않았고 실제 accept 규칙은 위 source-specific 두 개뿐이다.

5201은 `.202/32` source + `.201` destination + `enp6s0` ingress + TCP/UDP port만 허용한다. LAN 전체/Anywhere/IPv6 허용은 추가하지 않았다. Docker publish, Caddy, 공유기 Port Forwarding을 추가하지 않았다. 외부/다른 source 차단은 현재 방화벽 정책으로 확인한 것이며 다른 물리 호스트의 음성 연결 시험까지 수행한 것은 아니다.

## 6. 로컬 TCP 연결 시험

SERVER-B에서 아래 시험을 **1회만** 실행했다. 전체 process timeout은15초였다.

```bash
iperf3 -4 -c 192.168.0.3 -p 5201 -P 1 -t 3 -b 5M --connect-timeout 3000 -J
```

시험 시작: 2026-10-09 00:01:48 KST (`2026-10-08 15:01:48 UTC`).

| 항목 | 실측 결과 |
| --- | --- |
| process exit / JSON error | exit0, error 없음 |
| protocol / stream / direction | TCP / 1 / B→B, reverse/bidir0 |
| 요청 bitrate / duration | 5,000,000bps / 3초 |
| 실제 sender duration | 3.006593초 |
| 실제 receiver duration | 3.006681초 |
| sender bytes / Mbps | 1,966,080 bytes / 5.2313831636 Mbps |
| receiver bytes / Mbps | 1,966,080 bytes / 5.2312300507 Mbps |
| TCP sender retransmits | 0 |
| client / server CPU | 약0.109% / 약0.053% (iperf JSON 요약) |

단일 stream, TCP, 요청3초/5Mbps, 양쪽 bytes>0 및 receiver bitrate>0를 assert로 확인했다. sender/receiver 값을 별도 추출하고 Mbps는 bits_per_second/1,000,000으로 계산했다.

실제 수신 평균은 목표5Mbps보다 약4.6% 높았다. 목표 bitrate는 엄격한 순간 shaping 한도가 아니며, 짧은 시험/128KiB 송신 블록과 pacing 등의 영향으로 차이가 생길 수 있다. 원인을 별도 분해 실험으로 확정한 것은 아니다. 값을5Mbps로 보정하지 않았다. 허용된 목표 송신률은5Mbps였고 서버 보호 한도10Mbps 안에서 완료했다.

**이 시험은 host 내부 경로이므로 SERVER-C Wi-Fi 성능/Agent 방화벽 통과/실제 LAN 수신 성공을 입증하지 않는다.** 결과를 NetDoctor API에 업로드하지 않았고 Measurement/Rule/AI/Score 행을 생성하지 않았다. PCAP/payload 저장도 하지 않았다.

## 7. TCP/UDP 준비 상태 및 부하 제한

- TCP: server active, LAN listener, `.202` allow 및 로컬 자기 시험 성공.
- UDP: 실행 바이너리/서비스/`.202` UDP allow 준비 완료. **실제 SERVER-C UDP 시험 미실시**.
- UDP 시험에는 같은5201의 TCP control 연결도 필요하다.
- 서버 보호: `--server-bitrate-limit 10M/1`, 합산 bitrate의1초 평균을 검사하는10Mbps 제한과 `--server-max-duration 10`.
- 이 값은 client TCP5Mbps/UDP2Mbps보다 여유를 둔 안전 상한이다. 과속 시험을 거부/중단하는 장치이며 순간 트래픽을 정밀 shaping하는 것은 아니다. 넘는 bitrate/장시간 거부 시험은 고부하/반복을 피하기 위해 실행하지 않았다.
- server측 CPUQuota/netem/MTU/offload/커널 파라미터는 변경하지 않았다.

옵션 의미는 실제 설치된 help 및 [ESnet iperf3 3.20 manual](https://github.com/esnet/iperf/blob/3.20/src/iperf3.1)을 확인했다. 이 안전 상한을 수정하는 본 성능 실험은 별도 승인·기록이 필요하다.

## 8. 기존 NetDoctor 영향 및 데이터 보존

검증은 HTTP GET, process 상태, PostgreSQL READ ONLY 조회만 사용했다. 새 LLM 추론/Agent 등록/Measurement POST/Backfill은 수행하지 않았다.

| 항목 | 구축 후 실제 결과 |
| --- | --- |
| Backend `.201:8000/health` | HTTP200 |
| Dashboard `.201:3001/` | HTTP200 |
| Agent 등록 정보 GET | HTTP200 |
| ID41 v1.1 health-score API | HTTP200, 저장 score100/status normal |
| PostgreSQL | healthy, pg_isready 성공 |
| Ollama | active, `/api/tags` HTTP200, qwen3.5:4b-q4_K_M 존재 |
| Backend/Frontend/PostgreSQL | 기존 StartedAt 그대로, RestartCount0 |
| Ollama | 기존 PID7455/ActiveEnterTimestamp 그대로 |
| 기존 Schema/Rule/Score/Prompt | 수정 없음, tracked Git diff 없음 |
| IPERF3_SERVER_AUDIT.md | SHA256 작업 전후 동일 |

보호 범위 ID21~41: Measurement21건, health-score-v1 20행, health-score-v1.1 21행이다. ID41은 기존 정책대로 v1.1만 있으므로 이번에 v1을 추가하지 않았다.

Measurement/Rule/AI/HealthScore 전체 레코드 묶음의 JSONB 변경 감지 MD5는 작업 전후 동일:

```text
b04d105a5527c4b7bec635fd68cc9711
```

이 MD5는 데이터 변경 감지용이며 보안 서명 용도가 아니다. DB 조회는 `BEGIN TRANSACTION READ ONLY`, statement_timeout5초, `ROLLBACK`으로 종료했다.

Audit 원본 SHA256:

```text
f96540b2f488228e29705af5e2cd95ab9eb413ec60e4c58112cef2d8b92329e9
```

Full pytest/frontend build는 운영 소스 변경이 없어 이번에 재실행하지 않았다. 기존 실제 서비스/API/저장 결과에 대한 위 회귀 점검을 수행했다.

## 9. 보안 검증

1. LAN-only IPv4 bind를 실제 socket으로 확인했다.
2. 5201의 두 source-specific UFW 규칙과 기존 규칙 보존을 확인했다.
3. 실제 계정 UID116, capabilities0, NoNewPrivs1을 확인했다.
4. 기본 package service는 masked/inactive, 신규 service만 active/enabled다.
5. 자동 restart는 제한되어 있고 관측한 비정상 재시작은0이다.
6. 조회한 journald 최근 로그는 서비스 상태/연결 IP/interval 집계이며 API key/비밀번호/저자 이메일/개인 payload는 기록되지 않았다.
7. sudo 인증 파일 내용은 출력하지 않았고 보고서에 API key를 포함하지 않았다.
8. 인터넷 포트 전달/Caddy/기존 Docker network 및 전체 UFW 상태를 변경하지 않았다. 라우터 자체 설정의 새 점검은 하지 않았다.

기존 API key는 iperf 인증 수단이 아니다. 현재 iperf 접근 보호는 source firewall/bind/계정/부하 상한이다. 허용된 Agent가 악의적인 트래픽을 보내지 않는다는 운영 전제가 있으며 bitrate guard가 완전한 DoS 방어를 보장하지 않는다.

## 10. 운영 및 복구 방법

일상 상태 확인:

```bash
sudo systemctl status netdoctor-iperf3.service --no-pager
sudo journalctl -u netdoctor-iperf3.service -n 50 --no-pager
sudo ss -lntup '( sport = :5201 )'
sudo ufw status numbered
```

시작/중지/재시작은 **이 서비스만** 대상으로 한다:

```bash
sudo systemctl start netdoctor-iperf3.service
sudo systemctl stop netdoctor-iperf3.service
sudo systemctl restart netdoctor-iperf3.service
```

StartLimit에 걸렸다면 원인을 수정한 뒤 이 서비스에만 `systemctl reset-failed` 후 start한다. 보호 한도를 무작정 없애지 않는다. 서비스 파일 변경 전 백업하고 verify/install/daemon-reload 후 신규 서비스만 재시작한다. 현재 unit은 enabled지만 실제 재부팅 검증은 미실시다.

### 장애 시 최소 롤백 (이번에는 실행하지 않음)

```bash
sudo systemctl disable --now netdoctor-iperf3.service
sudo ufw --force delete allow in on enp6s0 proto tcp from 192.168.0.4 to 192.168.0.3 port 5201
sudo ufw --force delete allow in on enp6s0 proto udp from 192.168.0.4 to 192.168.0.3 port 5201
sudo ufw status numbered
sudo ss -lntup '( sport = :5201 )'
```

추가한 두 규칙만 exact match로 삭제하고 8000/3001/SSH 등은 유지한다. 전체 UFW disable/reset/restore는 사용하지 않는다. 오래된 규칙 번호로 삭제하지 않는다. 복구 후에도 기본 iperf3.service mask는 유지하여 광역 bind daemon이 의도치 않게 시작되지 않도록 한다. 패키지/unit 파일은 disabled 상태로 남겨 원인 분석/재개에 사용할 수 있다.

root 백업은 비상 시 비교 자료다. 전체 백업 복원은 작업 이후 다른 관리자가 추가한 규칙까지 덮어쓸 수 있으므로 자동 실행하지 않는다. 불필요한 패키지 purge/계정 삭제도 하지 않는다.

## 11. SERVER-C 연결 시 주의사항 및 다음 단계

아래는 **SERVER-C에서 다음 단계에 실행할 명령**이며 이번 SERVER-B 작업에서는 실행하지 않았다:

```bash
# TCP: C sender → B receiver, 5Mbps, 3 seconds
iperf3 -4 -c 192.168.0.3 -p 5201 -P 1 -t 3 -b 5M --connect-timeout 3000 -J

# UDP: C sender → B receiver, 2Mbps, 1200-byte datagrams, 3 seconds
iperf3 -4 -c 192.168.0.3 -p 5201 -u -P 1 -t 3 -b 2M -l 1200 --connect-timeout 3000 -J
```

- C의 실제 IP가 `.202`인지 먼저 확인한다. 다른 source는 정책상 허용되지 않는다.
- 실제 Client 버전/help를 확인하고 시험은 직렬·최소 횟수로 수행한다. 무제한 `-b 0`, 다중 stream, reverse/bidir, netem 추가 실험은 이번 초기 범위가 아니다.
- TCP sender/receiver bps를 구분하고 기존 네 throughput 필드는 receiver 기준으로 합의한다. UDP도 receiver `end.sum_received`의 bitrate/jitter/loss를 우선 확인한다.
- JSON의 error/누락은 null+Collector 상태로 처리한다. iperf 재전송 count를 TShark 재전송률/표본에 대입하지 않는다.
- 현재 Schema에 없는 duration/UDP packet count/추가 sender 필드는 임의 업로드 시 소실될 수 있다. 상세 확장은 별도 API 계약 합의가 필요하다.
- 현재 Rule/Health Score v1.1에는 throughput 직접 평가가 없고 전용 KPI/차트도 없다. 이번 구축을 진단/점수/UI 기능 확장 완료로 보고하지 않는다.
- 본 local 시험은 Measurement로 저장하지 않았다. 실제 C 시험 완료 후에만 API→DB→진단/실측 사실→History 연결을 별도로 검증한다.

## 최종 상태

**PASS — SERVER-B 설치·비특권 서비스·LAN bind·SERVER-C 전용 TCP/UDP 규칙·로컬 TCP 시험·기존 서비스/데이터 보존·운영 문서 완료.**

남은 검증은 SERVER-C의 실제 TCP/UDP 및 재부팅 후 기동이다. 고부하 시험, 외부 공개, 기존 NetDoctor 코드/데이터 변경은 수행하지 않았다.
