# NetDoctor link-layer-v1 — SERVER-C 구현 계약

작성일 2026-11-30. 경로는 **`metrics.link_layer`**다. 기존 `metrics.interface.*`는 설계 초안이었으며 실제 수신 계약이 아니었다. 새 이름으로 하나의 계약을 확정하고 과거 값을 변환/보충하지 않는다.

## 1. 전송 및 호환성

- 기존 `POST /api/v1/measurements`, `schema_version="1.0"`, `X-NetDoctor-Key` 인증을 유지한다.
- 기존 실제 Measurement에 새 Optional 객체만 추가한다. 새 객체가 없거나 null이어도 유효하다.
- Agent는 현재 Agent ID·기존 수집값·Collector 상태를 유지해야 한다. 아래 Fixture 수치를 실측값으로 전송하면 안 된다.
- 신규 값은 Pydantic 직렬화 후 기존 `measurements.metrics` JSONB에 저장하고 기존 Measurement/Diagnosis/History GET에 반환한다. DB migration은 없다.
- 구형 DB 행에는 새 객체를 backfill하지 않는다. 기존 값이 없으면 GET에도 absent/null이며 미측정으로 다룬다.

## 2. 정확한 필드

객체를 보낼 경우 contract_version/status만 필수다. 나머지는 nullable이며 생략한 값은 새 업로드의 직렬화에서 null이 된다. 객체/Counter의 알 수 없는 필드는 422다.

| `metrics.link_layer` 필드 | 자료형/범위 | 의미 |
|---|---|---|
| contract_version | 필수 literal `link-layer-v1` | 수집 계약 버전 |
| interface | string 1~64자, 공백 없음 또는 null | 실제 수집 Interface 이름 |
| status | 필수 `ok / partial / error / skipped` | 수집 실행 상태; 실제 carrier down과 다름 |
| sample_started_at | timezone 포함 ISO-8601 string 또는 null | Counter 관측 시작 시각 |
| sample_finished_at | timezone 포함 ISO-8601 string 또는 null | Counter 관측 종료 시각 |
| duration_seconds | 유한 number >0 또는 null / 초 | 실제 관측 구간 |
| carrier | 엄격한 boolean 또는 null | false도 실제 관측값; 실패/미지원은 null |
| operstate | `up/down/dormant/unknown/notpresent/lowerlayerdown/testing` 또는 null | Linux Interface 상태 원문 분류 |
| speed_mbps | 유한 number >0 또는 null / Mbps | 관측 시 협상 속도. 0/-1/미지원은 Agent에서 null로 처리 |
| duplex | `full/half/unknown` 또는 null | 실제 협상 관측 |
| counters_before | 아래 Counter 객체 또는 null | 같은 Interface 구간 시작 누적값 |
| counters_after | 아래 Counter 객체 또는 null | 구간 종료 누적값 |
| counters_delta | 아래 Counter 객체 또는 null | 유효 구간에서만 제공하는 증가량 |
| counter_interval_valid | 엄격한 boolean 또는 null | true=동일 유효 구간, false=무효, null=유효성 미확인/미지원 |
| counter_invalid_reason | 1~256자 비공백 문자열 또는 null | 무효/미평가 사유; 코드 또는 구체적인 문자열 |

Counter 객체의 **정확한 필드 6개**: `rx_packets`, `tx_packets`, `rx_errors`, `tx_errors`, `rx_dropped`, `tx_dropped`.

각 필드는 **엄격한 비음수 integer 0~18446744073709551615 또는 null**이다. 숫자 문자열, boolean, 소수, 음수, NaN/Infinity, 범위 밖 값은 422다. 미지원은 null이며 0으로 채우지 않는다. 패킷/이벤트 카운터이고 손실률·초당 비율이 아니다. errors/drops를 packets로 나눠 임의의 손실률을 생성하지 않는다.

### status의 구분

- ok: 수집 실행 완료. Carrier false/down도 성공적으로 관측할 수 있다. Counter 구간 유효성은 별도 필드로 판단한다.
- partial: 일부 지표 미지원/수집 실패. 실제 관측한 값은 유지하고 미측정 항목만 null.
- error: 수집 실패. 물리 상태 및 Counter 관측값은 전부 null이어야 한다. 시도한 구간 시간은 제공 가능하다. Server는 valid=false, 사유가 없으면 collector_error, delta=null로 정리한다.
- skipped: 미실행. 관측 시각/시간/물리 상태/Counter는 전부 null. Interface 설정 이름만 제공 가능하다. Server는 valid=null, 사유가 없으면 skipped, delta=null로 정리한다.

Carrier/operstate/speed/duplex는 종료 샘플에 가까운 시점에 읽은 관측값을 제공한다. 여러 sysfs/도구 읽기는 원자적 동시 측정이 아니므로 구간 전체의 상태를 증명하지 않는다. Counter 시작/종료 시각은 해당 실제 읽기 범위를 나타내고, Agent는 동일 clock에서 일관된 duration을 기록해야 한다.

시각은 Pydantic의 ISO 직렬화를 거친다. UTC의 `+00:00`이 `Z`로 정규화될 수 있으므로 POST/GET 대조 시 문자열 모양이 아니라 timezone-aware 시각의 동일성을 확인한다. 실제 관측 시각을 다른 시각으로 보정하는 동작은 아니다.

0 Counter가 실제 관측됐으면 error/skipped 대신 ok/partial을 사용한다. 실패 상태와 실제 0을 혼합한 요청은 422다. Collector 목록에 새 항목을 추가한다면 `name="link_layer"`와 같은 실행 상태를 사용한다.

## 3. Counter 정합성 및 정규화

1. Counter 자체의 자료형/범위는 구간 상태와 무관하게 항상 검증한다. 음수 delta도 422이며 reset 때는 null로 보낸다.
2. valid=true는 Agent가 시작/종료의 동일 Interface·동일 Counter 생명주기를 확인했다는 뜻이다. Interface 이름, 양쪽 시각, 양수 duration 및 최소 1개 Counter 쌍이 있어야 한다.
3. finish>start이고 duration과 시각 차이가 **0.01초 이내**로 일치해야 한다. 이는 시각/직렬화 정합성 허용 오차이며 장애 Threshold가 아니다.
4. before/after가 모두 있는 Counter 중 하나라도 감소하면 무효로 처리한다. reset/wrap/Interface 재생성 가능성을 구분할 근거가 없어 임의로 wrap을 보정하지 않는다.
5. 무효/유효성 미확인 구간의 **counters_delta 객체 전체는 null**로 저장한다. 보내온 가짜 양수 delta나 0도 유지하지 않는다. 시작/종료 값은 그대로 보존한다.
6. 유효 구간에서 보내온 non-null delta만 `after-before`와 정확히 일치하는지 검증한다. 해당 양쪽 Counter가 없거나 수치가 다르면 422다. 빠진 delta를 Server가 계산해 채우지 않는다.
7. 일부 Counter가 미지원이면 before/after/delta의 해당 필드를 null로 유지한다. 다른 Counter 쌍이 유효하면 valid=true를 유지할 수 있으나 L2 전체 정상으로 해석하지 않는다.
8. valid=false이고 알려진 자동 검증 사유가 없다면 설명 문자열이 필수다. valid=true인데 invalid_reason이 있으면 모순이므로 422다.

valid=null인 구간에 단순히 시각/duration이 누락됐다면 null(미확인)을 유지한다. 실제 Counter 감소·시각 역전·제공된 시간 간 불일치가 있을 때만 false(무효)로 바꾼다. valid=true라고 선언했지만 필수 시각/시간이 빠진 경우는 그 선언을 검증할 수 없어 false/incomplete_interval로 정리한다. 두 경우 모두 delta는 null이다.

자동 무효 사유: `counter_decreased`, `invalid_timing`, `incomplete_interval`, `no_counter_pair`, `interface_unidentified`. Agent가 이미 유효한 사유를 제공했다면 이를 보존한다. Server가 무효를 발견하면 valid를 false로 정리하고 사유가 없을 때 위 사유를 붙인다. 따라서 무효 입력의 GET 값은 원래 요청의 신뢰할 수 없는 delta와 의도적으로 달라질 수 있다.

Agent는 재부팅/드라이버 reset/Interface 교체 등을 알아차리면 수치가 우연히 증가했더라도 valid=false와 `counter_reset`, `interface_changed`, `clock_adjusted` 등의 실제 사유를 보내야 한다. **한 개의 interface 이름과 두 시각만으로 Server가 동일 생명주기를 독립적으로 입증할 수는 없다.** Agent가 ifindex/재생성 여부 등을 현장에서 확인해야 한다.

## 4. 유효한 예시 JSON

다음은 Measurement의 metrics 부분에 들어가는 **계약 예시이며 실측 데이터가 아니다**. 기존 정상 측정 본문의 나머지 필드는 유지한다. 전체 유효 Fixture는 `backend/tests/fixtures/link_layer_full.json`이다.

```json
{
  "link_layer": {
    "contract_version": "link-layer-v1",
    "interface": "enp1s0",
    "status": "ok",
    "sample_started_at": "2026-11-30T02:00:00+09:00",
    "sample_finished_at": "2026-11-30T02:00:05+09:00",
    "duration_seconds": 5,
    "carrier": true,
    "operstate": "up",
    "speed_mbps": 100,
    "duplex": "full",
    "counters_before": {"rx_packets": 1000, "tx_packets": 2000, "rx_errors": 8, "tx_errors": 3, "rx_dropped": 10, "tx_dropped": 4},
    "counters_after": {"rx_packets": 1100, "tx_packets": 2090, "rx_errors": 8, "tx_errors": 3, "rx_dropped": 10, "tx_dropped": 4},
    "counters_delta": {"rx_packets": 100, "tx_packets": 90, "rx_errors": 0, "tx_errors": 0, "rx_dropped": 0, "tx_dropped": 0},
    "counter_interval_valid": true,
    "counter_invalid_reason": null
  }
}
```

누적 errors/drops가 0보다 커도 현재 구간 증가량은 0이므로 과거 누적 오류를 현재 장애로 판단하지 않는다. 100Mbps/full duplex만으로 성능 장애나 링크 전체 정상을 확정하지 않는다.

### Counter 초기화/무효 예시

```json
{
  "contract_version": "link-layer-v1",
  "interface": "enp1s0",
  "status": "partial",
  "sample_started_at": "2026-11-30T02:00:00+09:00",
  "sample_finished_at": "2026-11-30T02:00:05+09:00",
  "duration_seconds": 5,
  "carrier": true,
  "operstate": "up",
  "speed_mbps": 100,
  "duplex": "full",
  "counters_before": {"rx_packets": 1000},
  "counters_after": {"rx_packets": 5},
  "counters_delta": null,
  "counter_interval_valid": false,
  "counter_invalid_reason": "counter_reset"
}
```

미실행 최소 객체: `{"contract_version":"link-layer-v1","interface":"enp1s0","status":"skipped"}`. 미지원은 status partial, 해당 필드 null, valid=null, reason="unsupported"로 표현할 수 있다. 부분 미지원 객체도 실제로 확보한 물리/Counter 값만 제공한다.

## 5. 계층 분석 API 및 정책

기존 route: `GET /api/v1/measurements/{id}/network-layers`.

- 생략/`?policy_version=network-layer-v1`: 기존 v1 응답과 해석을 유지한다. 새 링크 데이터가 있어도 기존 L1/L2 결과를 바꾸지 않는다.
- `?policy_version=network-layer-v1.1`: 새 L1/L2를 분석한다. v1을 호출해 L3~L7/관련성/LAB 결과를 재사용하며 기존 저장값을 덮어쓰지 않는다.
- 알 수 없는 정책은422, API Key가 없으면401, 없는 Measurement는404다.
- 새 Dashboard의 기본 선택은 v1.1이며 v1 선택도 제공한다. API의 기본값은 호환성을 위해 v1이다.

L1은 Carrier false 또는 실제 down 상태 관측을 WARNING으로 표시한다. Carrier true+operstate up일 때 평가 범위 내 위반 미관측이며, 미지원 속도/duplex는 여전히 미측정/partial이다. full duplex나 speed만으로 정상 판정하지 않는다.

L2는 유효 구간의 errors/drops 증가만 관측한다. 하나라도 실제 증가하면 추가 점검 필요 WARNING, 유효한 6개 delta가 모두 있고 오류/drop 증가가 없으면 평가 범위 내 위반 미관측이다. 결측/무효 구간은 INSUFFICIENT_DATA다. 부하 패킷도0인 구간은 실제 부하 성능의 증거가 아님을 명시한다. Counter 증가는 물리 장애나 원인 위치 확정이 아니며 새 속도/오류율 Threshold를 만들지 않는다.

기본 Interface와 다른 Interface의 링크 값은 저장하지만 해당 Measurement의 경로 L1/L2에 대입하지 않는다. 기본 Interface가 미확인이면 link.interface로 명시된 범위에 한정한다. Agent 등록의 Link Speed는 실측으로 보충하지 않는다.

## 6. 기존 정책·AI 보호 및 Dashboard

신규 링크 객체는 기존 Rule/AI 입력에서 제외한다. 기존 Score가 읽는 path와 Collector 집합은 변경하지 않는다. health-score-v1/v1.1, Guard, iperf-lab-v1, 기존 AI Prompt/저장 결과는 그대로다. 링크 down으로 새 L1 WARNING이 표시돼도 기존 Health Score를 인위적으로 낮추지 않는다.

화면은 Interface/Carrier/속도/Duplex/시각/구간 품질과 Counter 시작·종료·증가량을 명확히 구분한다. L5/L6는 계속 미평가다. Counter는 Server에서 U64 정수로 정확히 저장하지만 JavaScript 안전 정수 범위 밖이면 UI는 반올림한 값을 정확한 값처럼 보여주지 않고 원문 확인 안내를 표시한다.

## 7. 검증 및 배포 기록

- 별도 PostgreSQL16 컨테이너에서 신규63개 테스트 PASS. 실제 JSONB 타입/POST→DB→GET/History/Diagnosis와 유효 delta 및 reset 무효화 경로를 확인했다. 운영 가짜 Measurement는 생성하지 않았으며 테스트 컨테이너/전용 볼륨을 제거했다.
- 기존 테스트는 보존한다. v1 분석·L3~L7·Rule/AI 입력·Score 불변, Carrier down/100Mbps/half duplex, Counter 증가/reset/미지원/결측/NaN/Infinity/자료형/버전 선택을 검증한다.
- 실제 배포 OpenAPI/브라우저/전체 회귀 및 DB 보존의 최종 결과는 후속 절에 기록한다. SERVER-C는 배포 OpenAPI의 LinkLayerMetrics/LinkCounters를 확인하고 구현해야 한다.

## 8. 운영 및 복구

Branch `feature/link-layer-measurements`, 기반 commit `9975038`. 기존 미커밋 파일·DB·정책 hash 백업은 `~/.local/state/netdoctor/link-layer-20261130-020210/`이다. 이전 Backend/Frontend 이미지 태그는 `before-link-layer-20261130`이다. 배포는 Backend/Frontend만 `--no-deps`로 수행하며 PostgreSQL/Ollama/iperf3/UFW/Caddy는 수정하지 않는다. 복구가 필요하면 이번 두 이미지/소스만 되돌리고 DB 원본을 덮어쓰지 않는다.

이 작업은 수신/검증/저장/표시 준비다. 현재 #51까지는 새 링크 실측이 없으며 실제 SERVER-C가 이 계약을 구현해 보낸 뒤 원문·DB·API·UI를 다시 대조해야 한다. AI 확장·새 Score·부하 시험은 수행하지 않는다.

## 9. 배포 및 최종 확인

- Backend 기존270+신규63=**333 PASS**, 격리 SQLite와 실제 배포 Python3.12 이미지에서 모두 통과했다. Frontend 기존13+신규3=**16 PASS**, Vite/Compose production build 성공. 의존성을 추가하지 않았다.
- Backend/Frontend만 `docker compose up -d --no-deps backend frontend`로 배포했다. 운영 OpenAPI의 Metrics.link_layer, LinkLayerMetrics의15필드/필수2개, LinkCounters6필드, 상태 Enum과 v1/v1.1 분석 응답을 확인했다. localhost/LAN health 및 Dashboard200 확인 결과는 검증 JSON에 기록한다.
- 기존 대표12건의 **기본/v1 응답은 이전 `reports/network_layer_representatives.json`과 완전히 동일**하다. v1.1에서도 L3~L7/관련성/LAB 결과가 그대로이며, 과거 Measurement GET에는 새 링크 필드를 추가하지 않는다. #51 Score100 및 기존 데이터는 유지된다.
- 실제 Firefox에서 #51의 링크 미측정 표시와 v1/v1.1 전환, 기존5개 화면을 확인했다. 새 링크 화면은 **브라우저 내부 GET 응답만 바꾼 명시적 UI Fixture** 5종(정상/오류 증가/reset/carrier down/미지원)으로 검증했다. 실제 Agent 측정으로 표현하지 않았고 운영 POST/새 측정/LLM 호출은0회다. 테마 전환·500px 페이지 넘침 없음·JS오류0을 확인했다.
- Fixture 정상은 누적 rx_errors8→8, 구간0을 정상 관측 범위로 표시한다. errors는8→11/구간3을 점검 필요로 표시하고, reset1000→5는 valid=false/delta null/미평가로 표시한다. UI에서 이를 실제 0으로 바꾸지 않는다.
- 산출물: `reports/link_layer_validation.json`, `reports/link_layer_browser.json`, `reports/link_layer_ui_fixtures.json`, `reports/screenshots/link-layer/`. Fixture 파일과 캡처는 실측 아님을 명시했다. #51 실측 미지원 캡처는 별도 파일이다.
- Server 수신·계층 평가·화면·배포 준비 판정 **PASS**. 실제 SERVER-C의 새 계약 구현 및 최초 실측 교차 확인은 남아 있다.
- 최종 운영 DB 전후 hash는 `20c4798959c4cfde9bbba7a7a470fb93d4def32f93602fe7a10744c2549a8403`로 동일하다. Measurement50(최신51)/Rule50/AI50/Score51/Agent3 모두 보존됐다. 기존 v1 엔진·Rule/AI/Score/LAB 소스와 YAML hash, 미커밋 Compose/논문/실험 파일도 동일하다. 두 기존 보고서는 append-only로 확인했다.
- localhost/LAN health·Dashboard HTTP200, 배포 Backend 소스 hash 일치, 원본 v1 응답12건 일치를 확인했다. 검증 시각과 이미지 ID는 `reports/link_layer_validation.json`에 기록했다. 테스트용 PostgreSQL 컨테이너/볼륨 외 운영 저장소를 변경하지 않았다.
- 최종 결측 구간 보완 뒤 Backend만 다시 배포했다. 재생성 직후 최초 GET은 listen 준비 전 연결 거부였으며, 추가 재시작/설정 변경 없이 readiness 확인 후 health200과 대표12건 일치를 재확인했다.
