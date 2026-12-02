# SERVER-B TShark / DNS 측정 품질 계약

분석·구현일: 2026-11-30 (Asia/Seoul). Branch: `feature/measurement-quality`.
목적은 기존 Schema 1.0에 수집 품질 정보를 추가하는 것이다. 신규 진단·Score 정책이나 Agent 측 측정기를 구현한 작업이 아니다.

## 1. 원문 조사 및 보존

- 실제 Agent 원문: `reports/final_tcp_udp_validation/final_tcp_udp_validation_2026-11-29/physical/NORMAL-01/measurement-original.json` 및 NORMAL-02~05.
- 원문의 `query_success`는 `{"system":true,"cloudflare":false,"google":true}` 형태의 Resolver별 불리언 객체다. 문자열/배열이 아니다.
- SERVER-C의 `netdoctor/collectors/dns.py`와 `netdoctor/parsers/measurements.py:parse_dig`를 읽기 전용 확인했다. 성공은 A 레코드 존재 여부이며 실패 시 해당 `*_ms`를 null로 둔다. 기존 Server의 DNS Pydantic 모델에 필드가 없어 저장 전에 제외되었다.
- 실제 원문 NORMAL-02~04의 System DNS `0 ms`는 성공 true와 함께 기록되어 있다. 반올림/계측 해상도의 영향을 받을 수 있으며 값을 변경하거나 결측으로 바꾸지 않는다.
- 기존 원문만으로 실패 유형, 전송 방식 또는 RCODE를 소급 복원하지 않는다. 과거 DB 행에도 backfill하지 않는다.
- 사전 Git 상태·diff, Report/Compose 복사본, 전체 DB JSON 및 정책 hash: `~/.local/state/netdoctor/measurement-quality-20261130/` (사용자 전용).
- 기존 Compose 미커밋 변경, 논문 및 이전 TCP/UDP 분석 자료는 그대로 유지한다. PostgreSQL·iperf3·UFW·Caddy 설정은 이번 변경 대상이 아니다.

## 2. 정확한 API 계약

경로와 인증은 동일하다: `POST /api/v1/measurements`, `schema_version: "1.0"`, `X-NetDoctor-Key`.
새 필드 전체는 Optional/nullable이다. 객체를 제공하면 아래 객체 내부의 `status`는 필수다. 신규 객체의 알 수 없는 필드는 HTTP 422이며 유효하지 않은 입력을 조용히 삭제하거나 0으로 치환하지 않는다.

### 2.1 DNS

| JSON 경로 | 자료형 / 허용값 | 의미 |
|---|---|---|
| `metrics.dns.query_success` | 객체 또는 null | 실제 기존 Agent 계약 유지 |
| `.query_success.system/google/cloudflare` | 엄격한 boolean 또는 null, 생략 가능 | 실제 A 응답 성공 여부. null/생략은 알 수 없음 |
| `metrics.dns.resolver_results` | 객체 또는 null | Resolver별 상세 정보 |
| `.resolver_results.system/google/cloudflare` | 아래 객체 또는 null, 생략 가능 | 다른 Resolver의 실패와 독립 |
| 각 객체 `.status` | `ok`, `timeout`, `connection_refused`, `dns_error`, `no_answer`, `error`, `skipped` | 성공/실패/생략 구분 |
| 각 객체 `.rcode` | 길이 1~64 문자열 또는 null | 실제 DNS 응답에서 관측한 코드만 기록 |
| 각 객체 `.transport` | `udp`, `tcp`, `unknown` 또는 null | 실제 사용/확인한 전송 방식 |

기존 `system_ms`, `google_ms`, `cloudflare_ms`, `resolved_ip`는 유지한다. 성공한 실제 0 ms는 유효하다. `query_success=false` 또는 상세 status가 ok 이외인 Resolver의 응답시간은 반드시 null이다. 실패 상태에 0 등 수치를 보내면 422이며 Server가 값을 수정하지 않는다. 성공 플래그와 상세 status가 서로 모순되어도 422다.

`connection_refused`는 TCP/UDP 전송 계층 연결 거부이며 DNS 응답 코드 REFUSED가 아니다. REFUSED를 실제 수신했다면 `status="dns_error", rcode="REFUSED"`로 보낸다. timeout/connection_refused/skipped에는 DNS 응답이 없으므로 rcode는 null이어야 한다. ok의 rcode는 `NOERROR` 또는 미확인 null이다. Agent는 dig 원문을 확인하지 않고 RCODE를 추정하면 안 된다.

### 2.2 통제된 TCP Probe

독립 경로: `metrics.tcp.controlled_probe`.

| 필드 | 자료형 | 범위·단위 |
|---|---|---|
| `status` | 필수 문자열 enum | `ok`, `partial`, `error`, `skipped` |
| `target` | 문자열 또는 null | 길이 1~2048, 실제 시험 대상 |
| `duration_seconds` | 숫자 또는 null | 유한한 양수, 실제 시험 시간(초) |
| `requested_connections` | 정수 또는 null | 0 이상, 설정한 연결 수 |
| `successful_connections` | 정수 또는 null | 0 이상, 요청 수 이하 |
| `captured_packets` | 정수 또는 null | 0 이상, 이 시험의 캡처 TCP 패킷 수 |
| `retransmissions` | 정수 또는 null | 0 이상, 캡처 패킷 수 이하 |
| `retransmission_pct` | 숫자 또는 null | 유한한 0~100, 단위 % |
| `duplicate_ack`, `rst`, `zero_window` | 정수 또는 null | 각각 0 이상, 캡처 패킷 수 이하 |

숫자 문자열/boolean을 숫자로 변환하지 않는다. NaN/Infinity, 음수, 소수 count는 422다. 모든 미수집 관측값은 null이며, skipped 상태의 관측값도 null이어야 한다(대상과 요청 연결 수는 설정 정보로 남길 수 있음). error/partial에는 실제로 확보한 부분 관측을 남길 수 있다. Server는 상태를 근거로 관측값을 생성하지 않는다.

재전송률은 `100 × retransmissions / captured_packets`다. 세 값이 모두 있으면 0.01 percentage point 오차 이내로 일치해야 한다. 캡처 0개에서는 재전송률을 계산할 수 없으므로 null이어야 한다. 개별 TCP 이벤트 count는 서로 겹칠 수 있어 합계 제한은 두지 않는다. 이 비율은 네트워크 패킷 손실률이 아니며 iperf3 재전송 횟수와 단위·범위가 다르다.

## 3. 예시 JSON

다음은 계약 설명용 metrics 부분이며 실제 운영 측정 결과가 아니다. 완전한 유효 Measurement fixture는 `backend/tests/fixtures/measurement_quality.json`이다.

```json
{
  "dns": {
    "system_ms": 0,
    "google_ms": 23,
    "cloudflare_ms": null,
    "resolved_ip": "93.184.216.34",
    "query_success": {"system": true, "google": true, "cloudflare": false},
    "resolver_results": {
      "system": {"status": "ok", "rcode": "NOERROR", "transport": "udp"},
      "google": {"status": "ok", "rcode": null, "transport": "udp"},
      "cloudflare": {"status": "timeout", "rcode": null, "transport": "udp"}
    }
  },
  "tcp": {
    "captured_packets": 30,
    "retransmissions": 0,
    "retransmission_pct": 0,
    "duplicate_ack": 0,
    "rst": 0,
    "zero_window": 0,
    "controlled_probe": {
      "status": "ok",
      "target": "https://example.com:443",
      "duration_seconds": 5,
      "requested_connections": 20,
      "successful_connections": 20,
      "captured_packets": 200,
      "retransmissions": 2,
      "retransmission_pct": 1,
      "duplicate_ack": 1,
      "rst": 0,
      "zero_window": 0
    }
  }
}
```

DNS RCODE 거부 예: `{"status":"dns_error","rcode":"REFUSED","transport":"udp"}`.
전송 연결 거부 예: `{"status":"connection_refused","rcode":null,"transport":"tcp"}`.
Probe 미실행 예: `{"status":"skipped","target":null,"requested_connections":null}`. 생략된 관측 필드는 GET에서 null로 직렬화된다.

## 4. 데이터 흐름 및 기존 정책 경계

`Request → MeasurementIn/DNSMetrics/ControlledTCPProbe → model_dump(mode="json") → measurements.metrics JSONB → 기존 GET/Diagnosis/History 응답`.
DB migration 및 새 테이블은 없다. 새 요청의 Optional 필드 기본값은 null로 저장된다. 과거 행의 신규 필드 부재는 그대로 반환하며 소급 보충하지 않는다.

기존 Rule의 데이터 부족 판단이 새 메타데이터 객체를 측정값으로 오인하지 않도록 `legacy_diagnostic_metrics()`가 신규 DNS/Probe 필드만 제거한 사본을 전달한다. 같은 경계를 현재 AI 요청 및 최근 DNS history에도 적용한다. 저장 JSONB를 수정하는 동작이 아니다.

기존 Rule/AI Prompt/Score 엔진·YAML·정책 hash·Severity Guard는 변경하지 않는다. 기존 Score는 여전히 `metrics.tcp.captured_packets`만 표본 수로 사용한다. 통제 Probe 1000 packets를 보내도 기존 30 packets의 low_sample은 유지된다. iperf-lab-v1도 기존 throughput 경로만 평가한다.

## 5. Dashboard

측정 상세의 기존 Performance/Rule/Collector와 함께 별도 측정 품질 패널을 제공한다.

- DNS Resolver별 성공/실패/생략, 응답시간, 오류 유형, 실제 RCODE와 transport.
- 구형 latency만 있는 경우 '응답시간만 제공 · 상태 미제공'; query_success만 있으면 오류 유형은 미제공으로 표시.
- 기존 TShark와 controlled Probe의 캡처 수/재전송률/이벤트 통계를 독립 카드로 표시하고 Probe 대상·시간·성공/요청 연결을 추가.
- 50 packets 미만은 작은 표본. 50 이상은 기준 표본 수 충족이며 통계적 신뢰성 확증이 아님을 명시.
- 미수집 null은 미측정, 실제 0은 0. Cloudflare 단독 실패가 전체 DNS 장애를 뜻하지 않음을 안내.
- 기존 개요·이력·Health Score·TCP/UDP 성능 메뉴 및 인증은 유지.

## 6. 검증 및 배포 진행

- 격리 SQLite 전체 Backend: 231 PASS (기존 174 + 신규 57).
- Frontend: 10 PASS (기존 7 + 신규 3), Vite production build 성공.
- 별도 일회성 PostgreSQL 16 컨테이너: 품질/Throughput 계약 테스트 140 PASS. `pg_typeof(metrics)=jsonb`와 POST/DB/GET/History/Diagnosis의 값 일치 확인. 테스트 컨테이너는 제거했으며 운영 DB에 테스트 행을 만들지 않았다.
- 빌드 경고: 기존 500 kB 초과 JS bundle 경고. Backend 기존 lifespan/TestClient API deprecation 경고는 이번 범위에서 변경하지 않는다.
- 실제 배포·브라우저·운영 데이터 보존 최종 결과는 아래에 이어 기록한다.

### 6.1 실제 배포 및 브라우저 최종 확인

- `docker compose build backend frontend` 및 `docker compose up -d --no-deps backend frontend` 완료. PostgreSQL 컨테이너·볼륨 및 iperf3는 재시작하지 않았다.
- 실제 배포용 Python 3.12 Backend 이미지에서도 전체 231 PASS. Host Python 3.13 결과와 일치한다. Frontend production 이미지 생성 성공.
- 2026-11-30 01:11 KST, localhost/LAN `192.168.0.3:8000/health` HTTP 200, Dashboard localhost/LAN 3001 HTTP 200. 운영 OpenAPI에서 DNSQuerySuccess/DNSResolverResult/DNSResolverResults/ControlledTCPProbe 및 정확한 status enum을 확인했다.
- 기존 ID21/22/26/31/34/36/38/40~50의 Measurement·Diagnosis GET과 실제 Agent History(41건) 조회 성공.
- Firefox 실제 화면: #43/#45/#46/#50 구형 데이터, 측정 품질 미제공 표시, 기존 TCP/UDP Performance 및 History 정상. JavaScript 오류 없음.
- 신규 필드 UI는 **브라우저 내부 GET 응답만 교체한 명시적 Fixture**로 검사했다. 시험 화면 상단에 'UI 검증 Fixture · 운영 실측 데이터가 아닙니다'를 표시했다. 운영 POST·가짜 DB 행·새로운 네트워크 실험은 없다. Light/Dark/좁은 화면(500px)에서 성공 0ms/전송 연결 거부/실제 DNS REFUSED/30 대 200 packets/20 대 20 연결을 확인했다. 실제 신규 Agent 측정이 들어온 결과로 주장하지 않는다.
- 증거: `reports/measurement_quality_validation.json`, `reports/measurement_quality_browser.json`; 화면: `reports/screenshots/measurement-quality/` (실측 구형 1장, 명시적 Fixture 3장).
- 운영 DB 전후 전체 hash: `66ad1cd680f24e41361fae92c29f4a80554e29d00e2fbe3bc870844e593d1bfb` 동일. Measurement 49건(최신 #50), Rule 49, AI 49, Score 50, Agent 3 모두 동일. 기존 AI Prompt/Rule/Score/YAML hash도 동일하다.
- 서버 수신·저장·조회·표시 및 배포 판정 **PASS**. SERVER-C의 실제 신규 Resolver/Probe 전송 교차 확인은 후속 단계다.

### 6.2 구현 중 발견 및 해결

- 기존 Rule의 INSUFFICIENT_DATA는 중첩 메타데이터를 유효 측정처럼 볼 수 있었다. 정책 자체를 변경하지 않고 호출 경계에서 신규 상세 필드를 제외했으며 metadata-only 입력의 기존 경고 유지 테스트를 추가했다.
- 초기 테스트에서 경계 함수 이름 변경 후 테스트의 이전 이름 참조 2건이 실패했다. 두 참조를 수정하고 전체 테스트를 다시 통과시켰다.
- Firefox는 요청한 420px 창 폭을 그대로 적용하지 않아 실제 좁은 화면 검증 폭을 500px로 명시했다. 긴 패널 캡처의 Fixture 안내가 잘리지 않도록 촬영 높이를 늘리고 전체 패널을 시각 확인했다.
- Git user 설정이 없어 최초 commit이 거부되었다. 기존 프로젝트 commit의 `NetDoctor Developer <netdoctor@localhost>` identity를 이번 명령에만 적용했으며 전역/저장소 사용자 설정은 변경하지 않는다. 기존 Report의 미커밋 29/30절은 이번 commit에서 제외하고 새 31절만 stage했다.

## 7. 변경 파일

- `backend/app/schemas.py`: 실제 query_success 및 DNS 상세/Probe Optional 모델과 정합성 검증.
- `backend/app/main.py`: 기존 Rule/AI 입력 경계 유지. API 경로 및 저장 방식 유지.
- `backend/tests/test_measurement_quality.py`, `backend/tests/fixtures/measurement_quality.json`: 독립 계약 및 round-trip/정책 불변 검증.
- `frontend/src/components/dashboard/MeasurementQualityPanel.jsx`, `frontend/src/lib/measurement-quality.js`, 대응 Node 테스트: 표시 기능.
- `frontend/src/main.jsx`, `frontend/src/styles.css`: 기존 측정 상세에 패널 배치 및 반응형 스타일.
- 본 보고서와 `REPORT_SERVER.md`: 계약·검증·운영 인계.

## 8. 운영 복구 및 Agent 인계

기존 Docker 이미지에 `before-measurement-quality-20261130` 태그를 남겼다. 문제가 있으면 해당 Backend/Frontend 이미지로만 복구하고 PostgreSQL 볼륨과 기존 Compose 설정은 유지한다. 원본 파일은 사전 diff/Report 백업으로 대조할 수 있다. DB 복원은 이번 배포의 일부가 아니며 정상 데이터에 덮어쓰지 않는다.

SERVER-C는 새 계약을 보내기 전에 실제 배포 `/openapi.json`에서 DNSQuerySuccess/DNSResolverResults/ControlledTCPProbe 모델을 확인해야 한다. 새 Resolver 결과는 실제 dig 응답/오류에서만 생성하고, 기존 측정은 기존 tcp에, 통제 시험은 controlled_probe에만 넣는다. 비수집값/분모 없는 비율은 null로 보낸다. 기존 query_success만 보내는 Agent도 계속 허용한다.

본 작업은 Server의 수신·보존·표시 준비이며 DNS 경로 장애 자체나 Agent의 TShark 표본 수를 직접 개선하는 작업은 아니다. 실제 신규 Agent 전송 후 원문과 JSONB를 다시 대조해야 한다. OSI 분석·멀티 Agent·새 Score 정책·추가 부하 시험은 수행하지 않는다.

## 9. 실제 신규 Measurement #51 교차 검증 — 2026-11-30

앞선 6.1절의 서버 준비/Fixture 검증 이후 실제 SERVER-C 전송이 완료되어 검증했다. 이번 절은 Fixture가 아닌 실제 #51을 기준으로 한다. Server source는 `feature/measurement-quality / b5fa339` 그대로이며 이번 작업에서 코드·설정·정책·서비스를 변경하지 않았다.

### 9.1 실측 식별 및 Agent 원문 근거

- Agent ID: `549dc09b-4438-4e02-ad3b-2e70c4110b95`, SERVER-C `192.168.0.4 / enp1s0`.
- 실제 최신 Measurement **51**, timestamp `2026-11-29T16:26:01.085495+00:00` = KST 2026-11-30 01:26:01.085495. Server created_at은 KST 01:26:42.112757.
- 원문: C의 `/home/ikeawolf/NetDoctor-Agent/data/validation/measurement_quality_2026-11-30/measurement.json`.
- 원문 SHA-256: `0f5fb340d47135dea6dc6732d4168b88c4cbcd6b7b9a334dc91040a4990ea5fa`. 해당 디렉터리 SHA256SUMS 전 항목을 C에서 읽기 전용 검증해 모두 OK를 확인했다.
- `collector_diagnostics.json`, `post_get_comparison.json`, `verification_summary.json`, `MEASUREMENT_QUALITY_AGENT.md` 및 실제 원문을 대조했다. Agent 기록은 POST 1회/HTTP 200, pending 0, 추가 iperf3 시험 0이다. Agent 자체 테스트 132 PASS는 전달 기록을 확인한 수치이며 Server에서 Agent 테스트를 재실행한 것이 아니다.
- 원문 수집 및 점검 전 DB/문서/Git 상태의 별도 사본은 `~/.local/state/netdoctor/quality-crosscheck-20261130-013408/`에 보존했다. 비밀번호/API Key를 보고서·산출물에 포함하지 않았다.

### 9.2 TCP 측정 범위 분리

| 항목 | 기존 TShark | 통제된 Probe |
|---|---:|---:|
| captured_packets | 30 | 236 |
| retransmissions | 0 | 0 |
| retransmission_pct | 0% | 0% |
| duplicate_ack / rst / zero_window | 0 / 0 / 0 | 0 / 0 / 0 |
| status | tshark Collector ok | controlled_probe ok |
| 성공 / 요청 연결 | 해당 필드 없음 | 20 / 20 |
| 실제 시험 시간 | metrics.tcp에 해당 필드 없음 | 16.077734905993566초 |
| Probe 대상 | 해당 필드 없음 | `http://192.168.0.3:8000/health` |

Probe 비율은 `0 / 236 × 100 = 0%`로 일치한다. 두 표본을 합한 266을 기존 표본으로 사용하지 않는다. 236개는 통제 Probe의 캡처 TCP 패킷이며 네트워크 전체 패킷 수·패킷 손실률·iperf3 retransmits가 아니다. 이번 #51의 iperf3는 미설정에 따른 skipped이고 실측값은 null이다.

### 9.3 DNS 실패 및 실제 0ms

| Resolver | query_success | status | rcode | transport | 응답시간 |
|---|---|---|---|---|---:|
| system | true | ok | NOERROR | udp | 62 ms |
| google | true | ok | NOERROR | udp | 63 ms |
| cloudflare | false | connection_refused | null | udp | null |

Cloudflare dig 원문은 `communications error to 1.1.1.1#53: connection refused`와 `no servers could be reached`, exit 9, 빈 stderr였다. 따라서 전송 연결 거부이며 DNS 응답 RCODE REFUSED로 해석하지 않는다. 오류 위치나 발생 주체(Agent/공유기/ISP/대상)를 확정할 근거는 없으며 이번 검증에서 추가 질의·방화벽 변경을 하지 않았다. System/Google 성공을 근거로 Cloudflare 단독 실패를 DNS 전체 장애로 확대하지 않는다.

**#51의 성공 시간은 62/63ms이며 0ms가 아니다.** 실제 성공한 0ms 처리는 기존 #49로 별도 확인했다. 기존 Agent `physical/NORMAL-04/measurement-original.json`의 `query_success.system=true, system_ms=0`와 현 DB/API/화면의 0ms가 일치한다. 실패 null을 0으로 채우거나 성공 0을 null로 바꾸지 않았다. #49의 과거 DB에 없던 query_success를 소급 저장하지도 않았다.

### 9.4 JSONB/API/History 및 기존 처리 경로

- PostgreSQL에서 #51 metrics의 타입은 실제 **jsonb**다. Agent 원문을 현재 MeasurementIn으로 직렬화한 전체 metrics와 DB JSONB, 독립 Measurement GET, Diagnosis 내 Measurement가 일치했다. network/target_profile/collector_status와 timestamp도 대조했다.
- `query_success`, `resolver_results`, Probe 12개 필드와 기존 TCP 6개 필드를 모두 확인했다. Agent 원문에 없는 지표를 보충하거나 저장값을 수정하지 않았다.
- Rule 행 1건: severity normal, triggered_rules/findings 빈 배열. 기존 입력 경계로 메모리 재평가한 Rule과 동일하다.
- AI 행 1건: available true, error null, model `qwen3.5:4b-q4_K_M`, severity normal, confidence MEDIUM. 기존 생성 파이프라인이 완료됐으며 fallback 상태는 아니다.
- 저장 AI의 measured_facts **26개 전부**를 기존 실측 스칼라 값과 대조해 일치했다. Probe 236개를 기존 TShark 30개로 바꿔 설명하거나 실패 DNS를 수치로 생성하지 않았다. 신규 메타데이터는 이번 AI 입력 범위에 포함하지 않는 기존 배포 설계를 유지한다.
- 활성 `health-score-v1.1` 결과 1행이 자동 생성됐다. Overall 100, Base/Final NORMAL, Guard 미발동, Overall quality **low_confidence**, TCP sample_size **30**, low_sample true다. Probe 236개로 기존 Score 신뢰도를 올리지 않았다. 메모리 재계산과 저장 결과 및 policy hash가 동일하다. 이번 업로드에 비활성 v1 행을 추가하지 않는 것은 기존 저장 정책이다.
- 실제 Agent History 42건에 #51이 포함되고 timestamp 오름차순이며 최신 metrics도 API와 일치한다.

### 9.5 실제 브라우저 및 회귀

Firefox에서 응답 대체·Fixture 없이 실제 #51 개요/측정 상세/DNS 품질 패널/Score/저장 AI/History를 확인했다. 기존 TShark 30, 통제 Probe 236, 연결 20/20, DNS 62/63ms 및 Cloudflare 미측정·연결 거부가 정확히 렌더링됐다. iperf3 skipped는 미실행/미측정으로 표시했다. 기존 #49 실제 0ms도 확인했다. 500px 화면의 가로 넘침과 JavaScript 오류는 없었다. 모든 요청은 GET이며 AI 버튼·업로드·새 Probe 실행은 없었다.

- Backend: 격리 SQLite 전체 **231 PASS**. 운영 DB를 테스트 DB로 사용하지 않았다.
- Frontend: 전체 **10 PASS**. 새 코드가 없어 재빌드·재배포는 하지 않았다.
- 기존 deprecation 경고는 유지하며 테스트 실패/신규 기능 regression은 관측되지 않았다.
- 화면: `reports/screenshots/measurement-quality-real-51/`의 실제 #51 품질 패널·저장 AI·500px 화면 3장. 이전 Fixture 캡처를 대체하지 않는다.
- 검증 근거: `reports/measurement_quality_51_crosscheck.json`, `reports/measurement_quality_51_browser.json`.

### 9.6 보존 및 잔여 문제

이전 서버 준비 시점 DB snapshot과 대조해 기존 ID21~50의 Measurement 30행, Rule 30행, AI 30행, Score 50행이 모두 동일함을 확인했다. ID21 이전의 기존 행도 원본 그대로다. 이번 조회 전후 전체 DB도 동일하며 Rule/AI 소스·Score/iperf YAML 및 policy hash를 변경하지 않았다. 현재 전체는 Measurement 50행(최신 #51), Rule 50, AI 50, Health Score 51, Agent 3이다. 기존 Compose 미커밋 변경·논문·실험 결과도 보존했다.

**기능 교차 검증 PASS / 잔여 품질 판정 WARNING**이다. Cloudflare UDP 거부 원인은 미확정이고 기존 TShark 30개에 따른 low_confidence는 의도적으로 유지된다. AI는 facts·구조·상태는 정상이나 자유 서술은 부분 적합이다. impact가 `사용자가 웹 페이지 로딩 속도가 느릴 수 있으며, DNS를`로 끝나 문장이 미완성이고, DNS 지연 가능성 가설은 62/63ms 및 DNS_DELAY 미발동만으로 지지되지 않는다. 가설을 사실로 승격하지 않으며 기존 AI 행이나 Prompt를 수정·재생성하지 않았다. 이 검증에서는 해결되지 않은 설명 품질 문제로 기록한다.
