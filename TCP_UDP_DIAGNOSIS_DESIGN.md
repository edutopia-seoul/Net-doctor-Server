# NetDoctor TCP/UDP 성능 진단 확장 설계

- 작성일: 2026-10-13 KST. 기준 소스: Git `add4dae` 및 현재 배포된 API.
- SERVER-B: IKEAWOLF-SERVER-B / 192.168.0.201. SERVER-C: IKEAWOLF-SERVER-C / 192.168.0.202.
- 실제 Agent ID: `549dc09b-4438-4e02-ad3b-2e70c4110b95`.
- 범위: 읽기 전용 기술 검토와 이 문서 작성. 코드·DB·Threshold·서비스·방화벽·기존 문서는 변경하지 않았다.
- 신규 필드와 Rule은 **미구현 계약**이다. SERVER-C는 Server Schema 배포 확인 전 확장 필드를 전송하지 않는다.

## 1. 설계 목표와 실험 근거

목표는 실제 관측값, 시험 설정, 데이터 품질, Rule 판단을 분리하여 TCP/UDP 성능을 설명하는 것이다. 낮은 송신 목표를 최대 링크 대역폭으로 해석하거나, iperf 결과만으로 AP·라우터·ISP를 원인으로 단정하지 않는다.

### ID 42 실제 저장값

READ ONLY PostgreSQL 조회와 실제 Measurement/Diagnosis GET 응답에서 확인했다.

| 항목 | 실제 값 |
| --- | ---: |
| timestamp | 2026-10-08T16:09:54.300488Z |
| metrics.throughput.tcp_mbps | 5.236 |
| metrics.throughput.udp_mbps | 2.002 |
| metrics.throughput.udp_jitter_ms | 0.4101799845633257 |
| metrics.throughput.udp_loss_pct | 0.0 |

target_profile.iperf_host는 192.168.0.201, iperf3 Collector는 ok다. 저장 Rule은 normal/발동 0개, AI available=true이며 네 값을 measured_facts에 포함한다. **현재 Rule은 throughput을 검사하지 않으므로 이를 iperf 정상 판정으로 해석하지 않는다.** 목표·시험 시간·packet count·세부 protocol 상태·version은 저장되어 있지 않아 복원할 수 없다.

### SERVER-C가 전달한 조건별 평균

아래 값은 사용자가 제공한 평균이며 각각 n=3, 시험 3초, TCP 목표 5 Mbps, UDP 목표 2 Mbps다. 이번 Server 저장소에서는 12회 raw JSON과 Agent 코드를 확인하지 못했다. 평균을 개별 레코드로 취급하지 않고 표준편차·탐지율·통계적 유의성을 만들어내지 않는다. 이번 실험의 정확한 netem 인수도 추정하지 않는다.

| Condition | TCP Receiver Mbps | TCP Retransmits 평균 | UDP Receiver Mbps | UDP Jitter ms | UDP Loss % | TCP 평균/목표 | UDP 평균/목표 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NORMAL | 5.117509 | 1.666667 | 2.001801 | 0.462917 | 0 | 1.023502 | 1.000900 |
| DELAY | 5.011876 | 0 | 1.936100 | 1.990210 | 0 | 1.002375 | 0.968050 |
| JITTER | 4.121383 | 14.666667 | 1.961316 | 14.308331 | 0.064226 | 0.824277 | 0.980658 |
| LOSS | 5.119094 | 78.333333 | 1.872120 | 1.460666 | 6.233525 | 1.023819 | 0.936060 |

마지막 두 열만 위 평균에서 계산한 값이다. 재전송의 소수는 평균 표현이며 **개별 tcp_retransmits는 정수**다. LOSS에서도 TCP 처리량은 목표 근처를 유지하면서 재전송이 증가했다. 따라서 처리량 Rule 하나로 품질을 판단하면 안 되며, 최대 가용 대역폭이 유지되었다는 결론도 낼 수 없다.

## 2. 기존 Schema와 저장·조회 경로

근거: backend/app/schemas.py의 ThroughputMetrics/MeasurementIn/MeasurementOut, models.py의 Measurement, main.py의 create_measurement 및 GET API. 실제 OpenAPI와 일치한다.

| 현재 필드 | Python/API 타입 | 현재 검증 조건 |
| --- | --- | --- |
| metrics.throughput.tcp_mbps | float/null, JSON number/null | 명시적 비음수·유한수 제한 없음 |
| metrics.throughput.udp_mbps | float/null | 동일 |
| metrics.throughput.udp_jitter_ms | float/null | 동일 |
| metrics.throughput.udp_loss_pct | float/null | 명시적 0~100 제한 없음 |

- throughput 자체와 각 필드는 생략/null 가능하다. 0과 null은 다르다.
- MeasurementIn은 schema_version `1.0`만 허용하고 최상위 추가 필드는 forbid다.
- nested ThroughputMetrics의 미정의 추가 필드는 현재 기본 ignore이므로 **신규 값이 DB 도달 전에 소실될 수 있다**.
- metrics/target_profile/collector_status는 실제 PostgreSQL JSONB다. Pydantic model_dump 결과를 저장한다.
- POST/GET `/api/v1/measurements`와 GET `/api/v1/measurements/{id}`: 객체 또는 목록 원소의 `metrics.throughput`.
- GET `/api/v1/diagnoses` 및 `/{id}`: `measurement.metrics.throughput`.
- GET `/api/v1/agents/{agent_id}/history`: 시간순 목록의 각 원소 `metrics.throughput`.
- CollectorStatus는 name/status/message 문자열이다. 현재 UI가 ok/partial/error/skipped 등을 표시한다.
- Agent/Measurement/Diagnosis API는 `X-NetDoctor-Key` 인증을 유지한다. 키 값은 기록하지 않는다.

현재 동작은 소스와 배포 OpenAPI를 우선 근거로 삼았다. extra 기본 동작은 [Pydantic 공식 문서](https://docs.pydantic.dev/latest/concepts/models/)도 확인했다.

## 3. 신규 Schema 결정

### 계층·자료형

기존 endpoint와 schema_version `1.0`을 유지하고 `metrics.throughput` 안에 Optional 필드를 추가한다. 새 수집기는 `iperf_contract_version="iperf-summary-v1"`을 보낸다. 이 마커는 Measurement Schema/Score 정책 버전과 별개다.

모든 추가 필드는 생략/null 가능(default=None)하다. 단, 새 마커를 사용하는 수집기는 알고 있는 설정과 protocol 상태를 명시한다. 아래 범위는 **향후 구현할 검증 규칙**이며 현재 적용된 규칙이 아니다.

- number는 유한한 JSON 숫자다. 신규 계약은 NaN/Infinity, 음수, bool, 숫자 문자열을 거부한다.
- count는 bool이 아닌 0 이상의 JSON 정수다. 개별 결과에 평균 소수나 추정 segment 수를 넣지 않는다.
- Mbps는 bits_per_second/1,000,000이다. jitter는 ms, loss는 %이며 다시 단위를 곱하지 않는다.
- unlimited 또는 목표 불명은 target_mbps=null로 보낸다. 목표를 실측 sender 값으로 대체하지 않는다.
- 과거 레코드 조회에 새 엄격 검증을 적용해 원본을 정정/손실시키지 않는다. 신규 입력과 legacy read adapter를 분리한다.

### TCP 필드

| throughput 필드 | 타입·유효 범위 | 의미/iperf3 JSON 경로 |
| --- | --- | --- |
| tcp_mbps | number/null, 신규 정상 입력 >=0 | 기존 receiver Mbps alias |
| tcp_target_mbps | number/null, >0 | 설정 목표; start.test_start.target_bitrate / 1e6 |
| tcp_sender_mbps | number/null, >=0 | 실측; end.sum_sent.bits_per_second / 1e6 |
| tcp_receiver_mbps | number/null, >=0 | 실측; end.sum_received.bits_per_second / 1e6 |
| tcp_retransmits | integer/null, >=0 | sender count; end.sum_sent.retransmits |
| tcp_duration_seconds | number/null, >0 | 실제 receiver 집계 구간; end.sum_received.seconds |
| tcp_requested_duration_seconds | number/null, >0 | 설정 시간; start.test_start.duration |
| tcp_streams | integer/null, >=1 | 설정 stream 수; start.test_start.num_streams |
| tcp_test_status | enum/null | 실행·완결성·파싱 상태 |

tcp_retransmits가 없는 OS/JSON은 null이지 실측 0이 아니다. TCP sum_received의 sender flag는 출력 endpoint 역할을 나타낼 수 있어 false만 허용하는 검증은 하지 않는다. 요청 시간과 실제 집계 시간을 구분한다.

iperf의 -b 목표는 다중 stream에서 stream별로 적용되지만 end 요약은 합산값이다. 초기 평가는 stream=1만 허용하며, 여러 stream의 합산 receiver를 단일 stream 목표와 나누지 않는다. 다중 stream 지원은 별도 profile 검증 후 합산 목표의 의미를 정의한다. [3.20 공식 옵션 설명](https://github.com/esnet/iperf/blob/3.20/src/iperf3.1)

### UDP 필드

| throughput 필드 | 타입·유효 범위 | 의미/iperf3 JSON 경로 |
| --- | --- | --- |
| udp_mbps | number/null, >=0 | 기존 receiver Mbps alias |
| udp_target_mbps | number/null, >0 | 설정 목표; start.test_start.target_bitrate / 1e6 |
| udp_sender_mbps | number/null, >=0 | 실측; end.sum_sent.bits_per_second / 1e6 |
| udp_receiver_mbps | number/null, >=0 | 실측; end.sum_received.bits_per_second / 1e6 |
| udp_jitter_ms | number/null, >=0 | receiver; end.sum_received.jitter_ms |
| udp_lost_packets | integer/null, >=0 | receiver; end.sum_received.lost_packets |
| udp_total_packets | integer/null, >=0 | receiver 보고 분모; end.sum_received.packets |
| udp_loss_pct | number/null, 0~100 | receiver; end.sum_received.lost_percent |
| udp_duration_seconds | number/null, >0 | 실제 receiver 집계 구간; end.sum_received.seconds |
| udp_requested_duration_seconds | number/null, >0 | 설정 시간; start.test_start.duration |
| udp_streams | integer/null, >=1 | 설정 stream 수; start.test_start.num_streams |
| udp_datagram_bytes | integer/null, >0 | datagram 설정 byte; start.test_start.blksize |
| udp_test_status | enum/null | 실행·파싱 상태 |

UDP packets는 iperf가 보고한 sequence/분모 집계이지 PCAP의 실제 도착 packet 수로 이름을 바꿀 수 없다. 지터·손실·처리량을 같은 receiver 집계에서 가져온다. sender 집계의 0 jitter/loss를 정상 수신 결과로 사용하지 않는다. legacy end.sum은 역할이 모호해 우선 사용하지 않는다. [iperf3 3.20 공식 집계 코드](https://github.com/esnet/iperf/blob/3.20/src/iperf_api.c)

### 공통 필드와 중복 제거

| 위치/필드 | 타입·범위 | 결정 |
| --- | --- | --- |
| throughput.iperf_contract_version | Literal("iperf-summary-v1")/null | 확장 계약 식별; legacy는 생략 가능 |
| throughput.test_direction | Literal("agent_to_target")/null | 첫 계약은 C→B 단방향만 지원 |
| throughput.test_status | ok/partial/error/skipped/unknown/null | 두 protocol 상태의 종합 |
| throughput.iperf_version | string/null, 최대 128자 | Client JSON start.version; server 버전으로 대체 금지 |
| target_profile.iperf_host | 기존 string/null | 목적 host의 유일한 표현 유지 |
| target_profile.iperf_port | integer/null, 1~65535 | Optional 추가; 신규 Agent는 5201 명시 |

제안된 iperf_target은 추가하지 않는다. 이미 target_profile.iperf_host가 있다. 같은 Client 바이너리로 TCP/UDP를 실행해 공통 version/방향/host/port를 일치시킨다. reverse/bidir 또는 서로 다른 목적지를 한 개 flat 요약에 섞는 기능은 이번 계약에서 제외한다.

## 4. SERVER-C 전달용 API 계약

### 요청·응답과 배포 순서

```text
POST http://192.168.0.201:8000/api/v1/measurements
Content-Type: application/json
X-NetDoctor-Key: <Agent가 보유한 기존 키>
schema_version: "1.0"
```

기존 agent_id/timestamp/network/다른 metrics/collector_status를 유지한다. 새 값은 기존 MeasurementOut.metrics.throughput 안에서 반환한다. endpoint를 새로 만들지 않는다.

Server Optional Schema를 먼저 배포하고 OpenAPI에 새 properties가 있는지 확인한 후 Agent 기능을 활성화한다. 신규 Measurement 한 건의 POST와 GET을 대조한다. **HTTP 200만으로 구버전 Server의 새 필드 보존을 증명할 수 없다.** 과거 레코드 재전송/Backfill은 하지 않는다.

### Alias 정책

1. 새 canonical 값은 tcp_receiver_mbps/udp_receiver_mbps다.
2. 새 Agent는 파싱한 receiver 숫자를 tcp_mbps/udp_mbps에도 그대로 복사한다. 전송 전 따로 반올림하지 않는다.
3. 둘 다 nonnull이면 값이 같아야 한다. 다르면 신규 입력 422; 임의 우선순위로 충돌을 숨기지 않는다.
4. 새 receiver만 있는 신규 요청은 Server가 legacy alias를 채워 신규 행을 저장할 수 있다.
5. old alias만 있는 요청/기존 DB는 그대로 읽는다. read adapter/UI가 receiver 없을 때 alias를 표시할 뿐 기존 행에 새 receiver를 저장하지 않는다.
6. 둘 다 null이면 미측정이다. target/sender를 receiver로 사용하지 않는다.
7. ID42의 기존 반올림값은 그대로 보존한다. 과거 raw 값이나 추가 설정을 추정해 쓰지 않는다.

### Protocol 상태와 부분 실패

tcp_test_status/udp_test_status는 `ok | error | timeout | skipped | unknown`이다. null/unknown은 과거 또는 metadata 불명이다.

| TCP 상태 | UDP 상태 | test_status | Collector iperf3.status |
| --- | --- | --- | --- |
| ok | ok | ok | ok |
| ok | error/timeout/skipped/unknown | partial | partial |
| error/timeout/skipped/unknown | ok | partial | partial |
| skipped | skipped | skipped | skipped |
| 어느 쪽도 ok 아님, 하나 이상 error/timeout | 동일 조건 | error | error |
| 나머지 unknown/null 조합 | 동일 조건 | unknown | unavailable 또는 legacy 상태 보존 |

새 마커를 쓰는 Agent는 두 protocol 상태를 모두 제공한다. 전체 status를 위 표로 계산하며 명시된 값과 모순되면 422다. Collector 상태와도 일관되어야 한다. collector.message에는 실패 종류만 간결하게 기록하고 키/민감정보를 넣지 않는다.

- ok는 수집/파싱 성공이지 성능 정상 판정이 아니다.
- error/timeout/skipped이면 해당 protocol의 실측값은 null이다. 알고 있는 target/requested_duration 설정은 유지할 수 있다.
- 재전송 등 부가 필드가 없어도 유효 receiver 결과는 ok로 보존할 수 있다. 해당 지표가 필요한 Rule만 미평가한다.
- timeout의 일부 interval 출력을 완결된 end 요약으로 사용하지 않는다.
- 잘못된 JSON/범위/미완결 receiver는 오류로 표시한다. Agent가 실패를 null/status로 바꿔 다른 Collector 결과를 살리고, 잘못된 계약 값 자체는 Server가 422로 거부한다.

### UDP count/percent 검증

counts가 모두 있으면 `0 <= lost <= total`. total>0일 때 기대 비율은 `100 * lost / total`이다. 원문 reported_loss_pct를 보존하고 차이가 **0.01 percentage point 이하**인지 검사한다. 이는 파싱·표시 rounding 허용량이지 장애 Threshold가 아니다. 더 큰 불일치는 신규 입력 422이며 Agent는 업로드 전에 해당 protocol을 error/null로 처리한다.

total=0이면 loss/jitter를 정상 0으로 합성하지 않는다. iperf가 0을 보고해도 표본 없는 값은 무손실 증거가 아니다. 새 Agent는 해석 불가 값은 null, 유효 표본 없음은 message로 전달한다. total 미제공은 허용하지만 표본 의존 Rule은 평가하지 않는다. 실제 유효 관측 0과 실패 null을 구별한다.

### 유효 JSON 예시: skipped 계약

아래는 계약 설명용이며 실제 Measurement가 아니다. 이번에 전송하지 않았다. 실측값을 만들지 않고 설정·상태만 제시한다. 실제 Agent는 자신의 신규 timestamp와 다른 Collector의 실제 metrics를 채운다.

```json
{
  "schema_version": "1.0",
  "agent_id": "549dc09b-4438-4e02-ad3b-2e70c4110b95",
  "timestamp": "2026-10-13T00:00:00Z",
  "target_profile": {
    "internet_host": null,
    "dns_domain": null,
    "http_url": null,
    "iperf_host": "192.168.0.201",
    "iperf_port": 5201
  },
  "network": {},
  "metrics": {
    "throughput": {
      "iperf_contract_version": "iperf-summary-v1",
      "iperf_version": null,
      "test_direction": "agent_to_target",
      "test_status": "skipped",
      "tcp_test_status": "skipped",
      "tcp_target_mbps": 5,
      "tcp_sender_mbps": null,
      "tcp_receiver_mbps": null,
      "tcp_mbps": null,
      "tcp_retransmits": null,
      "tcp_requested_duration_seconds": 3,
      "tcp_duration_seconds": null,
      "tcp_streams": 1,
      "udp_test_status": "skipped",
      "udp_target_mbps": 2,
      "udp_sender_mbps": null,
      "udp_receiver_mbps": null,
      "udp_mbps": null,
      "udp_jitter_ms": null,
      "udp_lost_packets": null,
      "udp_total_packets": null,
      "udp_loss_pct": null,
      "udp_requested_duration_seconds": 3,
      "udp_duration_seconds": null,
      "udp_streams": 1,
      "udp_datagram_bytes": 1200
    }
  },
  "collector_status": [
    {"name": "iperf3", "status": "skipped", "message": "계약 예시: 시험 미실행"}
  ]
}
```

### DB 변경 판단

Measurement 필드 확장만으로는 migration이 필요 없다. 기존 JSONB를 재사용한다. 그러나 현 rule_diagnoses에는 severity/findings/triggered_rules만 있어 구조화된 미평가·품질·정책 근거를 재현 가능하게 저장할 자리가 없다.

이 설계의 상세 평가까지 구현할 단계에는 최소 변경으로 `rule_diagnoses.performance_evaluation` nullable JSONB 한 열을 추가한다. 새 표는 만들지 않고 과거 행은 null로 남긴다. 신규 측정에만 policy version/snapshot, legacy Rule 결과, protocol별 평가를 저장한다. RuleDiagnosisOut에도 같은 이름의 Optional 응답 필드를 추가하며 기존 필드는 유지한다.

따라서 **메트릭 계약만 적용: DB DDL 없음 / 구조화된 Rule 평가 영속화: nullable 열 1개를 위한 명시적 migration 필요**다. 이번에는 둘 다 구현하지 않았다. 현재 startup의 create_all은 기존 테이블에 새 열을 추가하는 migration이 아니다.

## 5. TCP Rule 후보

### IPERF_TCP_THROUGHPUT_BELOW_TARGET

같은 시험의 receiver/target, target>0, status=ok, 실제 시간, 방향/목적/stream/version 및 적합한 profile이 필요하다. `receiver / target`을 계산값으로 기록하고 profile 경계 미만이면 warning 후보다. 목표를 모르면 UNKNOWN_CONFIGURATION이다.

수신이 목표를 초과해도 즉시 invalid/critical로 만들거나 비율을 1로 자르지 않는다. 짧은 pacing 시험에는 초과가 있을 수 있다. 판단은 **해당 paced 송신 목표에 미달**했다는 것까지이며 최대 링크 대역폭·ISP 용량 부족을 확정하지 않는다.

### IPERF_TCP_RETRANSMITS_ELEVATED

기존 TCP_RETRANSMISSION_HIGH는 TShark %, 새 후보는 iperf sender count이므로 이름을 재사용하지 않는다. 절대 count만으로 warning을 내리는 방식은 채택하지 않는다.

- count>0은 재전송 관측 사실로 표시한다. count=1만으로 심각한 장애라고 하지 않는다.
- count 누락은 null/INSUFFICIENT_DATA다.
- 높은 재송 판단은 같은 target/시간/stream/방향/OS에서 독립 정상 baseline을 확보한 뒤 검증한다. 현재 1.67/14.67/78.33 평균에 맞춘 cutoff는 정하지 않는다.
- 초기 cutoff는 null/disabled다. 필요하면 향후 TCP bytes 등을 수집해 비교하되 count/bytes도 segment 재송률은 아니다.
- bytes/MSS를 추정 분모로 써서 TShark retransmission_pct를 생성하거나 기존 tcp 지표를 덮어쓰지 않는다.

## 6. UDP Rule 후보

### IPERF_UDP_PACKET_LOSS_HIGH

receiver loss%, lost/total, 실제 시간, status=ok, 방향/설정/version과 적합한 profile을 확인한다. packet 수와 시간이 품질 gate를 충족하고 경계를 초과할 때 warning 후보다. loss=0도 표본이 부족하면 완전 정상의 증거가 아니다. configured netem loss와 관측값이 매번 같을 필요는 없다.

### IPERF_UDP_JITTER_HIGH

receiver jitter, 유효 packet 정보, 실제 시간, datagram size, target/방향/stream/profile이 필요하다. 지터 경계 초과를 평가하되 Ping RTT 표준편차나 단순 delay와 혼동하지 않는다. 최종 iperf jitter는 시험 중 최대 지터도 아니다. 평활화 계산 및 단위는 [iperf_udp.c](https://github.com/esnet/iperf/blob/3.20/src/iperf_udp.c)와 [RFC 3550](https://www.rfc-editor.org/rfc/rfc3550.html)을 확인했다.

### IPERF_UDP_THROUGHPUT_BELOW_TARGET

같은 시험의 receiver/target 비율로 평가한다. loss와 종료 시점의 미처리 데이터가 영향을 줄 수 있지만 어느 하나를 유일한 원인으로 확정하지 않는다.

같은 UDP 시험에서 loss Rule과 target 미달 Rule이 모두 qualified이면 **loss를 primary 경고, target 미달을 supporting evidence**로 한 group에 표시한다. 후자의 평가 결과는 SUPPRESSED_DUPLICATE로 남기며 수치·계산을 삭제하지 않는다. loss Rule이 발동하지 않거나 미평가면 target Rule을 독립 평가한다. jitter는 다른 특성이라 별도 finding을 유지한다.

짧은 시험의 sender/receiver 차이에 in-flight 데이터가 영향을 줄 수 있다는 [ESnet FAQ](https://software.es.net/iperf/faq.html)도 고려한다. UDP 처리량 감소만으로 관측하지 않은 loss를 역산하지 않는다.

## 7. Threshold 설정 방안

운영용 일반 Threshold는 미확정이다. 다음은 **disabled lab 후보**로, 경계 테스트와 추가 데이터 수집의 출발점일 뿐이다. 현재 YAML은 변경하지 않았다.

| 항목 | 임시 후보값 | 검증 필요 사항 |
| --- | --- | --- |
| UDP loss | >3% | 기존 Ping 3%를 검증 시작점으로만 참조; 두 metric이 동일하다는 의미 아님 |
| UDP jitter | >20 ms | 설정 가능한 검증점; JITTER 평균 14.308에 맞춘 값 아님 |
| TCP/UDP receiver/target | <0.90 | 10% 미달이라는 초기 시험점; 공인 품질 기준 아님 |
| 실제 duration | >=5초 | 3초 smoke와 성능 평가를 나누는 임시 품질 gate |
| UDP total | >=500 | 표본 gate; 통계적 신뢰구간을 보장하지 않음 |
| UDP lost | >=3, loss 경고 때 | 한 packet만의 경고 억제 후보; loss%와 함께 검사 |
| stream 수 | 1 | 최초 검증 대상 profile |
| TCP 재송 count cutoff | null/disabled | baseline 부족으로 미확정 |

향후 별도 iperf_rules.yaml에 profile_version/enabled/대상·방향·설정/경계/품질 gate를 관리한다. finite/range/ratio 0~1/시간>0/packet 정수를 검증한다. lab profile을 운영 경보나 Score에 반영하지 않는다.

현재 3초 12회는 이 임시 gate에서는 short_test다. 값과 의심 signal은 남기지만 검증된 장애 또는 완전 정상으로 강제 분류하지 않는다. 평균 표만으로 개별 Rule 탐지 건수도 계산할 수 없다.

추가 검증은 반복·시간대·실험 순서 변화, 다른 정상 표본, rate/packet size 영향 및 독립 hold-out으로 오탐/미탐을 확인한다. 서버의 현재 최대 10초 제한 안에서 수행할 시험은 별도 승인으로 계획한다. 이 설계를 이유로 부하·시간 한도를 변경하지 않는다.

## 8. Data Quality와 평가 상태

세 종류를 분리한다: execution(tcp/udp_test_status), quality(complete/partial/short_test/low_sample/unavailable), evaluation.

| 상황 | 평가 상태와 의미 |
| --- | --- |
| qualified 입력·경계 내 | NO_VIOLATION: 측정한 범위/profile에서 경계 위반 없음 |
| qualified 입력·경계 밖·활성 운영 정책 | DEGRADED: warning 후보 |
| 필요한 값/count/실제 시간 부족 | INSUFFICIENT_DATA: 장애 판정 아님 |
| 목표/방향/stream/대상/version/설정 불명 | UNKNOWN_CONFIGURATION: 해당 Rule만 미평가 |
| 미실행 | SKIPPED: 0 Mbps 장애로 표시 금지 |
| TCP만 성공 또는 UDP만 성공 | 성공 부분만 평가, 실패 부분 TEST_ERROR, 전체 partial |
| 실측은 있지만 짧은 시간/적은 표본 | LOW_SAMPLE: 관측 signal은 남기며 운용 경보와 구별 |
| 대상 정책 disabled | POLICY_DISABLED: 후보 계산은 운용 경보가 아님 |
| 동일 UDP 시험의 중복 경고 | SUPPRESSED_DUPLICATE: 보조 근거는 유지 |

Rule마다 required_fields/missing_fields를 기록한다. UDP total-lost를 보조 추정으로 쓰더라도 실제 도착 수·독립 표본 수라고 단정하지 않는다. 기존 tcp.captured_packets와 UDP total을 같은 sample로 취급하지 않는다.

향후 performance_evaluation 저장 형태:

```text
profile_version / profile_snapshot
legacy_rule: severity, findings, triggered_rules
tcp / udp:
  execution_status / quality / required_fields / missing_fields
  rule_evaluations:
    code / state / severity / source / scope
    measured_evidence / configured_parameters / derived_values
    threshold / suppression_reason
```

snapshot을 저장하고 GET 때 현재의 가변 Threshold로 옛 Rule을 재판정하지 않는다. 과거 null 평가 값은 '당시 미구현/미평가'로 표시한다.

## 9. 기존 Rule·AI·계층 해석

### 실제 기존 Rule과 관계

현재 코드는 GATEWAY_UNREACHABLE, INTERNET_UNREACHABLE, LOCAL_PACKET_LOSS, EXTERNAL_PACKET_LOSS, LOCAL_HIGH_LATENCY, EXTERNAL_HIGH_LATENCY, DNS_DELAY, TCP_RETRANSMISSION_HIGH, HTTP_SERVER_RESPONSE_DELAY, INSUFFICIENT_DATA를 사용한다.

- TShark 기반 TCP_RETRANSMISSION_HIGH와 5% 기준은 유지한다. 새 iperf Rule은 IPERF_ prefix로 충돌을 피한다.
- EXTERNAL_PACKET_LOSS는 다른 목적지의 Internet Ping이다. B 대상 UDP loss와 같은 packet/증거가 아니다.
- EXTERNAL_HIGH_LATENCY는 평균 RTT, UDP jitter는 변동이다. DELAY 라벨과 jitter를 동의어로 보지 않는다.
- DNS/HTTP는 별도 transaction이다. 변화가 함께 보여도 인과를 확정하지 않는다.
- alias 중복과 동일 UDP 시험의 loss/rate 경고만 정리하고, 별도 목적지/protocol의 실제 증거는 scope와 함께 유지한다.
- 기존 INSUFFICIENT_DATA는 근거 부족 표시다. throughput만 있는 요청에 이 기존 Rule이 나올 수 있지만 이를 iperf 장애로 설명하지 않는다. 신규 미평가 상태 자체는 장애 severity를 올리지 않는다.

### AI 구조

AI에 observed_metrics, configured_parameters, performance_evaluation, legacy/combined Rule, read-only Health Score를 구분하여 전달한다.

현재 _measured_facts는 metrics의 모든 scalar를 열거하므로 신규 target/status/version도 실측 목록에 들어갈 위험이 있다. 향후 throughput에만 명시적 allowlist를 적용하여 실제 sender/receiver/count/jitter/loss/실제 시간을 facts로 유지한다. 기존 fact 키는 보존하고 동일 receiver alias를 두 번 열거하지 않는다.

target/requested_duration/stream/packet size/version/status는 설정·실행 metadata로 별도 표시한다. receiver/target 비율은 Server 계산값이지 실측 fact가 아니다. AI가 target을 receiver로 표현하거나 누락 재송/loss를 생성하지 못하도록 한다.

Primary Cause는 새 code 사전을 추가한 Server의 Rule 기반 구성으로 유지한다. LOW_SAMPLE/UNKNOWN을 심각한 장애로 설명하지 않는다. 기존 정상 prompt도 'legacy Rule 미발동=iperf 모두 정상'으로 해석하지 않도록 확장한다.

기존 AI 출력 severity/primary_cause/confidence/measured_facts/rule_findings/hypotheses/impact/recommendations/additional_checks는 유지한다. 과거 AI를 재추론·재작성하지 않는다. 최근 History context는 현재 gateway/internet/DNS만 있으므로 성능 이력 비교가 필요하면 새 시험 설정과 같이 추가하되 다른 조건을 섞지 않는다. queue/model 변경은 이번 설계 대상이 아니다.

### OSI/TCP-IP 관점

TCP 재송은 transport 신뢰성 관측, UDP loss는 수신단의 datagram/sequence 누락 관측, throughput은 시험의 end-to-end 전송 성능, jitter는 도착 지연 변동이다. HTTP TTFB는 application까지의 여러 왕복과 서버 처리도 포함한다.

송신 NIC·Wi-Fi/AP·경로·수신 OS/부하 등이 관여할 수 있으나 iperf만으로 특정 장비에 위치를 단정하지 않는다. 미확인 원인은 hypotheses, 확인 방법은 additional_checks에만 둔다.

## 10. Health Score 영향과 v1.1 보호

v1/v1.1 설정·계산·저장 결과를 보존하고 우선 iperf performance 상태를 별도로 표시한다. v1.2는 이번에 구현하지 않는다.

현 main.py는 Rule을 store_score에 전달하고 v1.1 Guard는 warning/critical을 읽는다. 따라서 새 Rule을 단순 merge하면 **점수 숫자가 같아도 Final Status가 바뀔 수 있다**. 이를 v1.1 무변경으로 보고해서는 안 된다.

초기 확장 시 채택할 입력 분리:

```text
Measurement → 기존 diagnose → legacy_rule → 기존 v1.1 Score/Status
            → iperf 평가    → performance 상태
legacy_rule + performance → 신규 Rule 목록 / AI 설명 / 별도 UI
```

신규 행의 performance_evaluation에 legacy_rule snapshot을 저장한다. 기존 version Score에는 legacy_rule만 전달하며, score_store.stored_rule의 후속 Backfill 경로도 이 snapshot을 사용하도록 한다. 옛 행은 기존 저장 Rule로 fallback한다. ID21~42를 재진단/Backfill하지 않는다.

combined Rule이 warning, v1.1 Health Status가 normal일 수 있으며 UI는 서로 다른 평가 범위라고 표시한다. 이후 v1.2에서 통합 여부를 결정한다.

v1.2 검토 과제:

- Internet Ping loss와 LAN UDP loss는 다른 대상/용도이므로 자동으로 같은 Internet 감점으로 더하지 않는다.
- TShark %와 iperf count는 분모·범위가 달라 상호 대입하지 않는다.
- 기존 5 Category/weight 제약을 검토하고 임의의 6번째 Category나 weight 변경을 하지 않는다.
- 같은 UDP 시험의 loss/target 미달은 같은 group의 max 등으로 double penalty를 억제한다. 별도 TCP test와 인과가 확증된 것은 아니다.
- short_test/low_sample은 Quality로 분리하고 부족한 부분을 100점으로 채우지 않는다.
- 새 score_version/config snapshot으로 저장하며 v1/v1.1을 덮어쓰지 않는다.

## 11. Dashboard 변경 범위

기존 Overview/측정 상세/AI/History, Agent 선택, Refresh, limit, 정책 선택, Dark Mode를 유지한다.

- TCP Performance: Target(설정), Sender/Receiver(실측), 재송 count, 실제 시간·stream·방향·대상·상태·품질·평가.
- UDP Performance: Target(설정), Sender/Receiver, jitter ms, loss %, lost/total, 실제 시간·datagram 크기·방향·상태·품질.
- 미측정은 '미측정'; 실패/설정 불명/미평가를 구별한다. 유효 실측 0만 0으로 표시한다.
- History는 기존 TimeSeriesPanel/metricValue를 재사용해 receiver Mbps와 UDP jitter/loss를 추가한다. Target 선은 설정값으로 시각적으로 구별한다.
- old receiver alias만 있으면 표시 fallback을 사용하고 Target/Sender/Count/Duration을 추정하지 않는다. ID42에 5/2/3을 사후 입력하지 않는다.
- 설정이 달라진 시험을 같은 baseline으로 비교하지 않는다. 현 chartPoints는 null을 제외해 선이 이어질 수 있으므로 새 성능 차트는 gap 또는 명확한 결측 주석을 둔다.
- DB에 없는 NORMAL/DELAY 등의 라벨을 ID/metric으로 생성하지 않는다.
- 수치 존재, 정책 위반 없음, 평가 불가를 분리하고 단순 미발동을 GOOD으로 표시하지 않는다. v1.1 Health Status와 performance Status도 별도다.

## 12. 기존 데이터 호환성

ID21~41의 null throughput과 ID42의 네 실측값을 그대로 보존한다. 신규 Optional 필드가 없어도 과거 payload와 기존 응답 경로를 읽을 수 있어야 한다.

새 receiver fallback은 읽기 변환일 뿐 DB migration/backfill이 아니다. 추가할 nullable 평가 열도 옛 행은 null이다. 옛 Rule을 새 Threshold로 재평가하지 않는다. 향후 열 추가 전후 회귀 비교는 기존 열을 명시하여 새 null 열 자체를 실험값 변경으로 오인하지 않는다.

이번 보호 범위는 Measurement 22건, v1 Score 20행, v1.1 Score 22행이다. ID21~42 Measurement/Rule/AI/Score 묶음의 변경 감지 MD5는 `51805f0ec58341248be3ec12585a518d`다. 보안 서명 용도가 아니다. READ ONLY repeatable-read, statement_timeout 5초, ROLLBACK으로 조사했다.

## 13. 구현 후 검증 계획

다음은 개발 후 수행할 테스트 계획이며 이번에 구현/수행한 결과가 아니다. 기존 12회 평균에 맞춰 기대 결과를 고정하지 않는다.

| 테스트 | 기대 결과 |
| --- | --- |
| 기존 fixture/ID42 파싱 | 새 필드 없이 같은 값/경로를 읽음 |
| 신규 payload 저장 | 모든 추가 값이 POST/GET에 보존됨 |
| alias 한쪽/충돌 | new-only 신규 행 보완, old-only 원본 유지, 불일치 422 |
| 타입·범위 | 새 계약의 NaN/Inf/음수/bool/문자열/소수 count 거부 |
| TCP만 또는 UDP만 성공 | 실패 부분 null, 전체 partial, 성공 부분 독립 평가 |
| skipped | 실측 null, 설정만 보존, 성능 장애 생성 없음 |
| UDP 산술 | synthetic lost10/total1000=1%; 원문 %와 tolerance 확인 |
| count 모순/0 분모 | lost>total 거부, 0 sample을 정상으로 판단하지 않음 |
| target 불명 | 실측 표시, below-target만 UNKNOWN_CONFIGURATION |
| sender/receiver 다름 | receiver만 canonical alias로 사용 |
| 실제/설정 시간 다름 | 둘을 바꾸지 않음 |
| short/low sample | 후보값 초과에도 품질 제한을 표시, 운용 경보와 구별 |
| Rule 경계 | 임시 loss3%·jitter20ms·ratio0.90 직전/등값/직후와 gate 조합 |
| ratio>1 | clip/최대 대역폭 주장 없음 |
| TCP count | 1회는 관측 info, 누락은 null, TShark % 불변 |
| UDP 중복 | loss primary, rate supporting/SUPPRESSED_DUPLICATE |
| policy disabled | POLICY_DISABLED, 운영 경보/Score 영향 없음 |
| Collector partial | 정상 protocol 값 보존 |
| AI facts | target은 실측 목록에서 제외, legacy facts 보존, alias 중복 없음 |
| Dashboard | 단위/방향/gap/미측정/partial 및 기존 기능 유지 |
| v1.1 Guard 격리 | 새 iperf warning만으로 기존 v1.1 Status가 바뀌지 않음 |
| Backfill 경로 | legacy snapshot 입력 사용, 보호된 기존 결과 불변 |
| 명시적 migration | 새 nullable 열, 과거 행 null, 기존 테스트 유지 |
| 평가 재현 | 정책 변경 후에도 저장 snapshot의 당시 결과 유지 |

Rule별 code/source/scope/필요값/설정/실측/계산/경계/상태를 assert한다. 운영 DB에 synthetic 데이터를 업로드하지 않고 격리 테스트에서 확인한다. 실제 추가 부하 시험은 별도 승인으로 수행한다.

## 14. SERVER-C 변경 요청

1. Agent GitHub/commit, 12회 raw iperf JSON, 개별 시험 시각·target·실제/요청 시간·stream·datagram 크기·version·exit code·netem 적용/해제 로그를 제공한다. API key/PCAP는 필요 없다.
2. Server Optional Schema 배포 확인 후에만 새 계약을 전송한다. 한 건의 POST/GET으로 추가 필드 보존을 확인한다.
3. sum_sent/sum_received를 따로 파싱하고 UDP end.sum을 우선 사용하지 않는다. 버전별 receiver 집계가 없으면 오류/부분 상태와 raw 요약으로 확인한다.
4. target와 receiver를 분리하고 alias는 같은 raw receiver 값에서 복사한다. 표시 rounding을 전송 값에 적용하지 않는다.
5. tcp_retransmits는 정수/누락 null, UDP count/%는 정합 확인한다. 조건 평균을 개별 레코드에 넣지 않는다.
6. protocol 상태와 reason을 분리하고 실패 부분만 null로 보낸다. 다른 Collector 값을 버리지 않는다.
7. 실제 receiver 시간, 요청 시간, stream, 방향, datagram 크기, Client version을 알려진 값만 보낸다.
8. ID21~42를 새 형식으로 갱신하려고 재전송하지 않는다. 신규 측정부터 적용하며 현재 동기 AI 처리 때문에 업로드를 직렬화한다.
9. 짧은 시험의 품질 제한을 표시할 raw 근거를 유지한다. 설계 단계에서 고부하·장시간·netem 재실험을 시작하지 않는다.

## 15. 추천 구현 순서와 예상 파일

1. 계약 합의/raw sample 대조 → Server Optional Schema/validation 및 격리 테스트.
2. 상세 평가 영속화용 nullable JSONB 열의 명시적 migration/backup 계획 → additive API 응답과 옛 데이터 검증.
3. 별도 iperf 평가 모듈/disabled lab profile → execution/quality/평가 상태.
4. legacy Rule snapshot과 v1.1 입력 분리 → 신규 생성·Backfill 경로 회귀 확인.
5. AI의 실측/설정 분리와 신규 code 사전 → 기존 출력/fallback 보존.
6. Server 선행 배포 → Agent 전환 → 신규 한 건 cross-check.
7. 기존 component 기반 성능 UI/History.
8. 추가 정상·장애/hold-out 검증 후 별도 승인으로 운용 enable. v1.2는 별도 작업.

| 예상 파일 | 향후 변경 목적 |
| --- | --- |
| backend/app/schemas.py | Optional 입력·cross-validation·평가 응답 |
| backend/app/models.py + 명시적 migration | nullable performance_evaluation JSONB |
| backend/app/iperf_rules.py, iperf_rules.yaml (신규 후보) | 기존 Rule과 분리된 평가/profile |
| backend/app/main.py | legacy Score 입력, combined Rule/AI, 평가 저장 |
| backend/app/score_store.py | 신규 행의 legacy snapshot 읽기 및 옛 정책 보호 |
| backend/app/ai.py | 실측/설정 allowlist, 신규 code/Prompt |
| backend/tests/ | 계약/Rule/품질/AI/저장/Guard 회귀 |
| frontend/src/main.jsx, lib/dashboard.js, presentation.js | 성능 명세/fallback/단위/상태 |
| frontend/src/components/dashboard/ | 기존 MetricCard/TimeSeriesPanel 재사용, 필요 시 PerformancePanel |
| Agent collector/parser/tests | Agent 저장소 미확인: 실제 경로 추측 안 함 |
| README/REPORT | 구현 후 실제 상태/검증 기록 |

초기 확장의 변경 대상에서 **scoring.py, health_score.yaml, health_score_v1_1.yaml, 기존 rules.yaml, iperf service/UFW/Docker 설정은 제외**한다. helper의 입력 분리와 정책 변경은 다르다. 현재 migration framework가 확인되지 않았으므로 기존 Alembic이 있다고 가정하지 않는다.

## 16. 위험과 구현 준비 판정

주요 위험은 구버전 Server의 추가 필드 소실, alias rounding 충돌, target/receiver 혼동, 단일 status에 의한 부분 실패 은폐, null의 0 변환, 짧은 표본과 설정 의존성, 12회 평균에 대한 과적합, count의 허위 % 변환, 같은 UDP 증거의 이중 경고, 새 Rule의 v1.1 Guard 유입이다.

DDL은 잠깐의 lock도 동반할 수 있으므로 구현 때 backup/짧은 lock timeout/명시적 rollback을 준비한다. AI context 확장으로 인한 짧은 token 예산과 자유 가설 한계도 검증한다. UI 변경을 이유로 기존 수집/DB/서비스 구조를 재설계하지 않는다.

**Optional 데이터 계약과 연동 설계는 구현 착수 가능하다. 일반 Threshold와 높은 TCP 재송 cutoff는 미확정이며 raw sample 대조와 독립 검증이 필요하다.** 우선 metadata 저장·품질·미평가 표시부터 구현하고 lab 후보를 운용 경보/Score에 섞지 않는다.

이번에는 소스·설정·문서 읽기, 보호 범위 READ ONLY DB 조회, ID42 GET/OpenAPI 검증, 사용자 평균의 설명용 계산, 이 문서 작성만 수행했다. 신규 API POST/LLM 호출/실험/설치/서비스 변경은 하지 않았다. 최종 재대조에서 보호 데이터 MD5가 동일했고 기존 주요 소스·정책·Compose·서비스 원본·두 iperf 보고서의 SHA256 14개도 모두 같았다. 문서의 JSON 예시는 메모리에서 파싱·skipped/null 일관성을 확인했다. 신규 Rule/계약 검증 코드는 아직 구현하지 않았다.
