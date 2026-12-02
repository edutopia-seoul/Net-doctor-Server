# NetDoctor SERVER-B AI Diagnosis 최종 안정화

분석일: 2026-11-30 KST. 운영 원본은 읽기 전용으로 분석한다. 신규 Agent 진단·네트워크 부하 시험·기존 AI 재저장은 수행하지 않는다. 대표 실제 자료 12건의 비저장 평가와 Backend/Frontend 배포·브라우저 검증을 완료했다. 기능 안전성은 통과했지만 자유 서술의 의미적 정확성과 권고의 초점에 한계가 있어 최종 판정은 WARNING이다.

## 1. 복구 지점과 변경 범위

- 기반: `feature/link-layer-measurements`, `ee67c4a`.
- 작업: `feature/ai-diagnosis-finalization`, 복구 태그 `recovery/before-ai-finalization-20261130`.
- 비공개 백업: `~/.local/state/netdoctor/ai-finalization-*/`. Git 상태/미커밋 diff, 기존 보고서·Compose·환경 파일, 원본 DB JSON 및 `pg_dump -Fc`, 정책·기존 미추적 파일 해시를 보존한다. 환경 파일의 내용이나 비밀번호는 본 보고서에 기록하지 않는다.
- 이전 이미지: `netdoctor-server-backend:before-ai-finalization-20261130`, Frontend도 같은 suffix.
- 변경 대상: AI evidence/출력 검증/호출, 미래 AI 결과용 보조 테이블, 비저장 API, 기존 화면의 AI 영역, 해당 프록시 timeout, 회귀 테스트와 보고서.
- 기존 Measurement 계약·Rule·Health Score·Guard·LAB/계층 정책·원본 실험은 변경하지 않는다. 기존 미커밋 Compose 및 논문 자료도 별도로 유지한다.

## 2. 실제 Measurement #52 교차 검증

`reports/ai_finalization_52_crosscheck.json`은 실제 DB 스냅샷·GET API·v1.1 계층 API를 대조한 결과다. 실제 Firefox 검증은 `reports/ai_finalization_browser_before.json` 및 `reports/screenshots/ai-finalization/before-52-*.png`에 있다.

| 항목 | 실제 저장 및 조회 결과 |
|---|---|
| Interface / Carrier / operstate | enp1s0 / true / up |
| Speed / Duplex | 100 Mbps / full |
| RX | 61701 → 63382, delta 1681 |
| TX | 73799 → 76569, delta 2770 |
| RX/TX errors 및 drops delta | 모두 0 |
| Duration | 41.13504068800012초; Agent 보고 41.135041초와 반올림 차이 |
| Counter interval | true, invalid reason null |
| L1 / L2 | 각각 NO_VIOLATION / complete |
| 기존 Rule / AI | normal / available=true |
| Health Score | 100, low_confidence, coverage 0.95 |
| 기존 TShark / 별도 Controlled Probe | 26 / 240 packets; Probe 연결 20/20, 재전송 0 |
| DNS | System 27ms / Google 61ms; Cloudflare null, connection_refused, RCODE null |

Counter 누적값과 구간 증가량을 실제 화면에서 확인했다. 100Mbps/full duplex나 구간 오류 증가 0이 전체 경로의 완전한 정상을 증명하지 않으며, Probe 표본이 커져도 기존 TShark의 Score 품질은 자동 변경하지 않는다.

## 3. 기존 AI 문제와 원인

1. `PerformanceNarrative`의 문자열 `max_length=32`가 실제 문장 중간 종료를 유도했다. #52의 저장 impact는 정확히 32자이며 “사용자에게 직접적인 영향은”으로 끝난다. 기존 최종 실험 보고서에서도 동일 유형의 미완성 문장을 기록했다.
2. #52의 기존 구현을 비저장 재현한 결과 JSON 자체와 `done_reason=stop`은 정상이었으나 의미상 미완성 문장이 반환됐다. 따라서 종료 토큰만으로 문장 완결성을 판단할 수 없다. 원문: `reports/ai_v1_52_live.json`.
3. 신규 구조 실험에서 실제 Ollama context가 4096이었다. 각각 `prompt_eval_count=4030, eval_count=66`, `4052+44`에서 JSON이 끊기고 `done_reason=length`가 반환됐다. 입력과 출력 합계가 context 한도에 도달했다. 원문: `reports/ai_v2_52_schema_probe.json`. 단순히 num_predict만 늘리는 것으로 해결할 수 없다.
4. context 여유만 확보한 초기 시도는 90초 deadline으로 취소됐다. 실제 journal에서 prompt 처리 후 약 5 tokens/sec의 디코딩과 취소를 관측했다. 제한 없는 생성 길이·재시도는 응답시간을 악화시킨다.
5. 초기 #22 자유 서술은 정상 Ping/성공 HTTP와 달리 traceroute timeout을 라우팅 설정 오류 및 외부 접근 제한으로 과대해석했다. 인용된 근거와 문장의 지표 종류도 달랐다. 이 결과를 `reports/ai_finalization_evaluation_initial.json`에 보존하고 검증 규칙을 보완했다. 이는 개선 전 실패이며 성공 사례로 집계하지 않는다.

## 4. ai-diagnosis-v2 데이터 흐름

```text
실제 Measurement + 저장 Rule + 저장 Health Score
        + 고정 LAB/계층 엔진의 읽기 전용 결과
                       ↓
서버 evidence_id / 원본 값 / 설정·실측·계산·한계 분류
                       ↓
Ollama JSON Schema 출력 (설명과 근거 참조만 생성)
                       ↓
구조·종료 사유·문장 완결성·숫자·근거·과대해석 검증
              ┌────────┴────────┐
          검증된 AI 설명      결정론적 Fallback
              └────────┬────────┘
           기존 호환 필드 + 버전이 있는 explanation
```

정책 버전은 `ai-diagnosis-v2`, Prompt 버전은 `ai-evidence-v2`다. 모델은 기존 `qwen3.5:4b-q4_K_M`을 유지한다. 확인한 Ollama 버전은 0.32.1이다.

서버 근거 ID는 `metrics.link_layer`, `metrics.gateway_ping`, `metrics.internet_ping`, `metrics.dns`, `metrics.traceroute`, `metrics.http`, `metrics.tcp`, `metrics.tcp.controlled_probe`, `rule_engine`, `health_score`, `performance.tcp/udp`, `network_layers.L1`~`L7`, `collector_status`, `measurement_scope` 등이다. 최근 history가 있으면 별도 history 근거로 제공한다.

원본 Measurement 및 결정론적 분석에서 실측 사실을 구성한다. iperf configured/observed/derived를 분리하고 OSI 상태·품질·관련 Rule은 기존 엔진에서 가져온다. AI는 점수·감점·Guard·계층 상태·LAB 판정을 만들거나 수정하지 않는다.

## 5. 응답 계약 및 호환성

기존 severity/primary_cause/confidence/measured_facts/rule_findings/hypotheses/impact/recommendations/additional_checks/model/available을 유지한다. 기존 저장 결과는 `explanation=null`로 읽을 수 있으며 버전이 기록되지 않은 과거 응답을 새 버전이라고 표시하지 않는다.

추가 `explanation`:

- policy_version, prompt_version
- source: `ollama` / `deterministic_fallback`
- summary: `{text, evidence_ids}`
- observed_findings: 서버의 `{evidence_id, kind, value}` 목록
- affected_layers: 실제 결정론적 계층 상태 목록; 미평가 계층도 명시
- possible_causes: 근거를 참조하는 가설; 근거 부족 시 빈 목록
- impact: 근거를 참조하는 영향 또는 불확실성 설명
- recommended_checks: 근거 기반 읽기 전용 점검 권고
- limitations, confidence
- generation: 모델, 전체 경과시간, deadline, context/output 한도, 시도별 종료 사유·토큰 수·검증 결과

AI 자유 서술은 summary/possible_causes/recommended_checks다. 모델에는 summary, summary_evidence_ids, possible_cause, possible_cause_evidence_ids, recommended_check, check_evidence_ids의 단순한 여섯 필드만 요구하고 서버에서 공개 응답을 조립한다. 실제 사용자 경험은 측정하지 않았으므로 impact는 서버가 정한 불확실성 문구이며 자유 서술 품질 평가에서 제외한다. 나머지 근거·판정·한계·신뢰도는 서버가 제공한다. 최종 모델 출력에는 숫자/IP를 넣지 않고 수치는 서버 근거에서만 표시한다. 서버 구성 measured_facts의 일치를 AI 자유 서술 정확도로 집계하지 않는다.

## 6. 검증, 시간 상한 및 Fallback

- JSON Schema를 format에 전달하고 Pydantic으로 필수 필드/자료형/추가 필드를 검증한다. evidence_id는 현재 입력 목록의 enum으로 제한하고 생성 후에도 다시 대조한다. impact는 모델 출력에서 제외하고 서버 정책 문구와 실제 scope 근거로 구성한다. 문자열 32자 강제 제한을 제거했으며 문장을 자르거나 마침표를 덧붙여 통과시키지 않는다.
- `done=true`, `done_reason=stop`이 필요하다. JSON 파싱 성공만으로 통과시키지 않는다.
- 자연스럽게 짧은 완결 문장과 명시적 근거 ID를 요구한다. 원본에 없는 근거, 모델이 생성한 숫자, 지표와 인용의 불일치, 확정적 장비/ISP 원인, 실패 시험의 손실/처리량 해석 등을 거부한다.
- DNS transport refusal와 RCODE REFUSED를 구분하고, 단독 resolver 실패를 전체 DNS 또는 ISP 장애로 바꾸지 않는다. L5/L6 미평가를 정상으로 표시하지 않는다.
- 입력의 중복 layer 배열과 Score bookkeeping을 줄이고, 호출 단위 `num_ctx=8192`, `num_predict=420`, temperature=0을 사용한다. Ollama 전역 설정과 모델을 변경하지 않는다.
- 전체 AI 예산 최대 120초, 시도 최대 2회다. 재시도도 남은 예산만 사용한다. asyncio.wait_for로 HTTP 전체 구간을 취소하며 정리/직렬화의 작은 부가시간은 별도다. 기존 동기 AI HTTP timeout 120초 범위를 늘리지 않는다.
- 실패하면 source=deterministic_fallback, available=false로 표시한다. 서버 근거·한계·추가 점검은 제공하지만 Ollama 생성 성공이라고 표시하지 않는다.
- Measurement/Rule/Score는 AI 호출 전에 commit한다. AI 예외가 기존 저장을 rollback하지 않도록 처리한다.

실제 전체 입력의 복잡한 중첩 Schema에서는 JSON 반복/설명 혼입/필드 누락도 관측했다. 다만 작은 단순·중첩·패턴 Schema의 Chat/Generate 확인은 성공했으므로 특정 Ollama 버그가 원인이라고 확정하지 않는다. 최종 내부 출력은 여섯 필드로 줄이고 실제 enum/숫자 패턴을 생성 단계와 사후 단계에서 각각 검사했다. Unicode 숫자도 사후 검사한다. 이 접근이 모든 미래 출력의 의미를 보증하지는 않는다. 근거: `ai_ollama_schema_capability.json`, `ai_ollama_nested_schema_capability.json`, `ai_ollama_pattern_capability.json` 및 초기 평가 파일.

공식 지원 방식은 [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs)와 [Chat API](https://docs.ollama.com/api/chat)를 확인했으며, 실제 로컬 응답의 종료 사유와 토큰 수를 별도로 검증했다.

## 7. 저장 및 API

- 새 보조 테이블 `ai_explanations`: measurement_id PK/FK, policy_version, result JSONB, created_at. 기존 테이블 컬럼이나 저장 AI를 ALTER/UPDATE/backfill하지 않는다.
- 미래의 정상 업로드만 기존 AI 행과 별도 v2 설명을 저장한다. 실패 Fallback도 출처·버전을 명확히 기록한다.
- `POST /api/v1/measurements/{id}/ai-analysis`: 인증된 명시적 비저장 분석. 응답에 stored=false, policy_version, available, analysis, error를 제공한다. DB insert/update/commit은 없다.
- 기존 `performance-analysis` 경로도 새 엔진을 사용하며 LAB 정책 버전과 기존 응답 구조를 유지한다.
- Frontend Nginx의 명시적 AI 두 경로에만 read timeout 150초를 적용한다. 새 AI 경로를 일반 API의 기본 60초 timeout으로 처리하면 모델이 정상이어도 504가 발생할 수 있다. Caddy/UFW/인증 정책은 변경하지 않는다.

## 8. 실제 대표 사례 평가

대상은 #22/26/31/36/43/45/48/51/52와 실제 격리 LOSS-01/JITTER_HIGH-01/BANDWIDTH-01이다. 격리 입력에는 실제 throughput만 넣으며 없는 DNS/ICMP/링크 값을 만들지 않는다. 실험 scope를 isolated_namespace로 명시하고 운영 DB에 삽입하지 않는다. 평가 자료는 `reports/ai_finalization_evaluation.json`, 항목별 CSV는 `reports/ai_validation_results.csv`, 검토 판단은 `reports/ai_narrative_review.json`이다.

### 8.1 집계와 해석

- 12건 중 **검증 후 Ollama 설명 채택 10건, 결정론적 Fallback 2건(#26, LOSS-01)**이다. 두 Fallback을 AI 성공으로 세지 않는다.
- 마지막 모델 후보의 JSON 구조·문장 완결·참조 ID 존재 여부는 각각 12건 PASS다. 구조가 맞아도 내용 검증에서 실패할 수 있다. 시도 중 실패/재시도 기록은 원본 generation/raw_responses에 남겼다.
- 수동 검토한 모델 자유 서술 사실은 **8 PASS / 4 PARTIAL**, 권고는 **5 PASS / 6 PARTIAL / 1 FAIL**이다. 권고 FAIL인 LOSS는 검증에서 거부되어 화면에는 서버 점검 문구만 제공한다. 채택된 10건에도 사실 PARTIAL 3건과 권고 PARTIAL 5건이 남는다.
- 모든 사례에서 possible_causes는 빈 목록으로 유보했다. 가설을 무리하게 생성하지 않은 것이며 원인 규명 정확도를 입증한 결과는 아니다.
- 서버 구성 사실·한계 보존은 12건 PASS다. 이는 원본 복사 및 결정론적 계산 검증이며 **AI 자유 서술 정확도와 다르다**. impact도 서버가 정한 해석 한계 문구다.
- 참조 ID가 존재해도 문장의 모든 의미를 지지하는지는 별도다. #48의 DNS 표현에 L7 상태를 인용하거나 #52의 포괄적 정상 표현에 DNS/Collector만 인용하는 경우는 의미적 연결이 약하다. 현재 자동 검사만으로 이 문제를 모두 잡지 못한다.
- 원래 추론시간은 최소 **25.491**, 최대 **66.753**, 평균 **48.349**, 중앙값 **45.505초**다. 선정된 사례 및 당시 캐시/부하의 기록으로, 일반 성능 벤치마크나 이전 버전 대비 속도 개선율이 아니다.

| 사례 | 최종 출처 | 시간(초) | 자유 서술 사실 | 권고 | 검토 근거 |
|---|---|---:|---|---|---|
| Measurement-22 | ollama | 32.393 | PASS | PASS | Ping 손실 없음, DNS Collector partial, TCP 저표본과 일치. 다른 Resolver 재질의는 설정 변경이 아닌 추가 관측 제안으로 평가. |
| Measurement-26 | deterministic_fallback | 55.921 | PARTIAL | PARTIAL | RTT의 비ASCII 숫자 표기는 원본 202.9ms와 반올림상 일치하지만 숫자 없는 설명 정책을 위반했다. 마지막 후보는 DNS 관련 요약의 인용 근거가 불일치해 거부됐다. 최종 출력은 서버 Fallback이며 LLM 성공으로 집계하지 않음. |
| Measurement-31 | ollama | 63.593 | PARTIAL | PASS | Gateway/Internet 손실과 TShark 재전송 증가는 실측 및 Rule과 일치. HTTP 응답이 길다는 정성 표현은 기준이 불명확함: TTFB 690.465ms, 운영 HTTP 지연 Rule 미발동, Score의 연속 감점과는 구분 필요. |
| Measurement-36 | ollama | 25.491 | PASS | PASS | 실제 양쪽 Ping 손실 10% 및 RTT 약 105ms 관측과 일치. 외부 지연 Rule 발동이나 특정 장비 원인은 주장하지 않고 반복 비교 측정을 제안. |
| Measurement-43 | ollama | 45.539 | PASS | PARTIAL | UDP 시험 실패를 손실률로 바꾸지 않고 TCP/UDP 상태를 분리했다. DNS 점검 권고는 유효하나 핵심 UDP 제어 연결 실패의 추가 점검은 구체적으로 제시하지 못함. |
| Measurement-45 | ollama | 45.470 | PASS | PARTIAL | DNS 일부 실패와 TCP 저표본은 실제와 일치. LAB 평가 보류는 서버 근거/한계에서 제공하나 LLM 제안은 DNS에 치우쳐 시험 시간/UDP 표본 점검이 부족함. |
| Measurement-48 | ollama | 64.363 | PARTIAL | PARTIAL | 실제 TTFB 790.435ms 및 Score 95.12. 높은 HTTP 응답이라는 표현은 Score 감점과 관련될 수 있지만 운영 HTTP Rule은 미발동이다. DNS resolved_ip 문장에 DNS 원본 대신 L7 상태를 인용해 의미적 참조는 충분하지 않음. 권고도 HTTP보다 DNS 위주. |
| Measurement-51 | ollama | 44.767 | PASS | PASS | Cloudflare transport connection_refused 및 낮은 Score 품질을 그대로 설명하고 RCODE REFUSED나 ISP 장애로 바꾸지 않음. 클라우드flare라는 혼합 표기는 문체상 한계. |
| Measurement-52 | ollama | 42.245 | PARTIAL | PARTIAL | Cloudflare 연결 실패는 일치. 연결 상태 정상이라는 포괄 표현은 실제 L1/L2가 양호하더라도 인용은 DNS/Collector에 한정되어 의미적 근거 연결이 약함. 권고는 성공한 System/Google 로직 재확인으로 실패 Resolver에 대한 초점이 부족함. |
| JITTER_HIGH-01 | ollama | 66.753 | PASS | PARTIAL | 유효한 LAB TCP 목표 미달/UDP Jitter 높음과 일치. TCP 재전송 횟수 점검은 관련되지만 인용에 미수집 passive TCP를 포함하고 핵심 Jitter보다 손실 재측정 위주여서 권고의 정확한 범위와 유용성은 부분적. |
| BANDWIDTH-01 | ollama | 43.354 | PASS | PASS | TCP 목표 대비 저하와 UDP 시험 완료를 구분하며 최대 대역폭/실제 물리망 장애를 주장하지 않음. 해당 LAB 범위에서 TCP 송수신/재전송 확인을 제안. |
| LOSS-01 | deterministic_fallback | 50.304 | PASS | FAIL | LAB의 TCP 목표 초과/UDP 높은 손실 요약은 실제와 일치. 그러나 UDP 재전송 통계 분석 권고는 수집 계약에 없는 지표여서 두 후보 모두 거부됐다. 최종 서버 Fallback은 실제 성능 시험 설정·수신 결과·평가 조건 확인만 권고. |

### 8.2 실패를 남긴 사례와 개선 전후 비교

#26의 첫 모델 후보는 실제 RTT와 반올림상 맞는 비ASCII 숫자를 사용했으나 숫자 없는 설명 정책을 위반했다. 다음 후보도 DNS 요약의 근거 연결이 틀려 Fallback했다. 이를 존재하지 않는 RTT 생성이라고 과장하지 않는다. LOSS-01은 UDP 손실 요약 자체는 맞았지만 수집하지 않은 UDP 재전송 분석을 권고하여 두 후보 모두 거부했다. 성공한 시험을 실패로 바꾼 것이 아니라 **AI 설명 생성만 이용 불가**인 상태다.

#43은 UDP 실패와 null을 손실률로 바꾸지 않았고, #45는 LAB 평가 조건 미충족을 서버 근거에서 보존했다. #48의 Score 95.12와 HTTP 운영 Rule 미발동을 구분하며, HTTP가 길다는 정성 설명의 기준 불명확성을 PARTIAL로 남겼다. #51/#52의 Cloudflare 연결 거부는 RCODE REFUSED나 ISP 장애로 바꾸지 않는다.

일반 네트워크 설명과 성능 전용 설명을 구분했다. 격리 LAB에서는 유효한 TCP/UDP 평가를 없는 L1/DNS 자료 때문에 무시하지 않게 하되, 실험 조건 이름을 모델에 정답으로 제공하거나 Threshold를 변경하지 않았다. JITTER_HIGH는 TCP 목표 미달·UDP Jitter 관측을 설명하지만 권고가 손실 재측정/미수집 passive TCP에 치우쳐 부분적이다. BANDWIDTH는 제한된 목표 대비 처리량과 최대 링크 용량을 구분했다.

이전 AI의 같은 사례 응답은 `reports/ai_before_after_comparison.csv`에 비교했다. #52의 32자 미완성 impact는 새 응답에서 완결된 서버 한계 문구로 대체됐지만, 이것을 LLM의 사용자 영향 분석 능력 향상으로 주장하지 않는다. 과거 및 신규 입력 범위가 달라 단일 정확도/개선율을 제시하지 않는다. 대표 본문은 `reports/ai_representative_cases.md`다.

### 8.3 평가 실행 버전과 재현성

실제 모델 출력 및 원래 호출시간을 보존했다. 최종 LAB 범위/검증 보완 뒤 물리 사례 9건의 모든 시도 요청 본문이 생성 당시 a89cfbb와 동일하고 현재 검사 결과도 같음을 확인했다. LAB 2건(JITTER_HIGH/BANDWIDTH)도 64fbb0d와 동일함을 확인했다. 저장된 **실제 모델 원문**을 현재 검증기에 다시 넣은 것이며, 이 11건의 재확인은 새 추론 0회다. 해당 proof는 `ai_physical_payload_equivalence.json`, `ai_lab_payload_equivalence.json`에 있다. LOSS는 최종 검증 보완 후 새 비저장 호출했다. 재검증 처리시간과 원래 모델 응답시간을 혼합하지 않는다.

초기 실패 결과는 initial/reference_checks/scope_review/quality_reference_review/chat_format_review/format_only_review/flat_numeric_review 및 before_lab_focus 파일에 별도로 보존했다. 초기 #22의 traceroute 과대해석과 복잡한 출력 Schema 오류를 최종 성공 집계에 섞지 않았다.

## 9. 테스트·배포·보존 최종 결과

### 9.1 자동화 테스트

| 범위 | 결과 | 운영 DB 사용 |
|---|---:|---|
| Backend 격리 SQLite | 기존 333 + 신규 34 = **367 PASS** | 없음 |
| 실제 배포 Python 3.12 이미지 | **367 PASS** | 없음 |
| 별도 PostgreSQL 16의 AI/링크/측정 품질 | **154 PASS** | 없음 |
| Frontend | 기존 16 + 신규 3 = **19 PASS** | 없음 |
| Frontend production build | 성공 | 없음 |

추가 테스트는 OSI/근거 ID·허위 참조·숫자·실패 해석·잘린 JSON/문장·종료 사유·deadline/재시도/Fallback·구형 응답·Sidecar 저장·읽기 전용 API·기존 Score/Rule을 검증한다. PostgreSQL 테스트는 별도 임시 컨테이너/내부 네트워크에서 실행하고 모두 제거했다. 운영 업로드 0회다. Frontend에는 lint 명령이 없으며 기존 Vite 큰 bundle 및 라이브러리 deprecation 경고는 남았다. 근거: `reports/ai_finalization_tests.json`.

개발 중 실제 배포 이미지의 테스트를 /tests에 잘못 마운트해 Fixture 상대 경로 검사에 실패한 적이 있다. /app/tests로 고쳐 전체 재검증했다. 브라우저 회귀 스크립트도 접힌 설정의 select, React가 나눈 ID text 노드를 처리하도록 수정했다. 실제 UI 기능 오류와 테스트 실행 경로 문제를 구분했다.

### 9.2 배포와 실제 브라우저

- 배포 소스 **b0e1823**, branch `feature/ai-diagnosis-finalization`. 구현 커밋은 405a558 → a89cfbb → 64fbb0d → b0e1823이다. 마지막 보고서 커밋은 실행 코드를 바꾸지 않는다.
- Backend/Frontend만 build 후 `docker compose up -d --no-deps backend frontend`로 배포했다. PostgreSQL/Ollama/iperf3/UFW/Caddy 및 기존 Compose의 미커밋 내용은 변경하지 않았다.
- 실제 컨테이너의 관련 Python 소스 7개가 작업 소스와 일치하고 localhost/LAN의 health·Dashboard는 HTTP 200이다. LAN OpenAPI의 기존 link_layer와 새 ai-analysis 경로를 확인했다. 컨테이너 image ID/시각은 `reports/ai_finalization_deployment.json`에 있다.
- 실제 Firefox에서 기존 Overview/측정 상세/AI/Performance/History/OSI 이동, #22/43/45/48/51/52 선택, #43 UDP 실패와 #45 짧은 성공 시험의 차이, 구형 저장 AI 유지, L1/L2 실제 누적·구간 Counter, 새 AI 비저장 분석을 확인했다. 다크/라이트, 500px 폭 가로 넘침 없음, JavaScript 오류 0이다.
- 배포 후 실제 화면의 #52 신규 설명도 **available=true/source=ollama/stored=false**로 성공했다. 마지막 저장한 실제 UI 호출은 **30.237초, 1회 시도**다. 수치는 원본과 일치하고 L5/L6 미평가·Score100/LOW·DNS 거부가 구분된다. 요약의 LOW 서술에 health_score 참조가 빠지는 등 의미적 참조의 잔여 한계는 있다. 이 별도 화면 확인을 12건 집계에 추가하지 않았다.
- 화면 근거는 `reports/ai_finalization_browser_before.json`, `..._after.json`, 실제 비저장 응답은 `reports/ai_finalization_live_52.json`, 캡처는 `reports/screenshots/ai-finalization/`에 있다. 외부 Caddy의 인증된 브라우저 세션까지 검증한 것은 아니며 이번 실제 브라우저 범위는 서버 내부 Frontend 경로다.

### 9.3 원본 및 작업 보존

배포 및 마지막 실제 UI 호출 이후 읽기 전용 전수 비교 결과 Agent3 / Measurement51 / Rule51 / 기존AI51 / Score52행이 기존 백업과 같다. **ID21~52 전부 존재하며 원본 JSON/진단/점수/정책 Snapshot을 포함한 canonical SHA-256은 `3391af3abdee15d77c4c31d0505b79bbc9f3386c7db5d48058f0a3ffd0b91735`로 동일하다.** 전체 Measurement는 IDs2~52, 최신52다. 새 ai_explanations는 0행이며 과거 AI를 재저장하지 않았다.

보호 대상 소스 10개와 YAML4개(health-score-v1/v1.1, Rule, iperf-lab-v1)는 이전과 같고, 계층 정책을 변경하지 않았다. 기존 미추적 파일 91개와 미커밋 Compose/측정 품질 보고서·논문 자료도 보존했다. 이번 REPORT 변경은 기존 내용을 유지한 추가 기록이다. 원본 실험 manifest **254개 + 526개**의 checksum을 다시 확인해 모두 통과했다. 근거: `reports/ai_finalization_preservation.json`.

기존 `app.ai.analyze/analyze_performance` 구현은 과거 비저장 분석의 재현 및 기존 단위 테스트를 위해 보존한다. 운영 Measurement·두 명시적 AI API는 새 ai_v2 경로를 사용한다. 과거 분석 스크립트를 재실행해 새 정책 결과라고 오인하면 안 된다. 실제 **신규 Agent 자동 저장·Sidecar 통합은 다음 단계**이며, 이번에는 격리 자동화 테스트에서만 검증했다.

### 9.4 주요 변경 파일과 산출물

| 파일/디렉터리 | 변경 목적 |
|---|---|
| backend/app/ai_evidence.py | 원본/결정론적 근거 구성, 버전 응답 모델 |
| backend/app/ai_v2.py | Schema 호출, 근거·완결성 검사, 제한 재시도/Fallback |
| backend/app/ai.py, config.py | 기존 응답 호환 확장, AI 호출 상한 설정 |
| backend/app/main.py, models.py, schemas.py | 미래 Sidecar 저장, 비저장 API, 응답 연결 |
| backend/tests/test_ai_v2.py | 신규34개 및 기존333개 전체 회귀 포함 |
| frontend/src/components/dashboard/AIExplanationPanel.jsx | 새/서버/Fallback 출처 및 근거·계층·한계 구분 |
| DiagnosisPanel.jsx, PerformancePanel.jsx, main.jsx | 구형 결과 유지, 명시적 비저장 분석 및 선택 상태 |
| frontend/src/lib/api.js, ai-diagnosis.js 및 테스트 | API 호출과 출처/null/Counter 표시 |
| frontend/nginx.conf, styles.css | 명시적 AI 요청 timeout, 기존 테마·반응형 확장 |
| reports/validate_ai_finalization.py | 실제 DB/Namespace 비저장 모델 평가 |
| reports/verify_ai_request_equivalence.py | 입력/재검증 동일성 확인, 재추론과 구분 |
| reports/finalize_ai_review.py | 자동·수동 평가 분리 및 발표 CSV/사례 생성 |
| reports/check_ai_finalization_browser.py | 실제 Firefox/AI API 비저장 검증·캡처 |

최종 판정은 **WARNING**이다. 원본 보호·정량 정책 분리·완결성/참조 검증·Fallback·구형 호환·실제 화면은 확인했지만 자유 서술의 근거 연결과 권고 초점은 부분적이며 응답시간도 수십 초다. 정책이나 Threshold를 결과에 맞춰 바꾸지 않았다.

## 10. 운영 및 복구

복구 시 이전 Backend/Frontend 이미지와 Git 복구 태그의 소스를 사용한다. PostgreSQL 데이터 볼륨을 되돌리거나 기존 행을 덮어쓰지 않는다. 새 보조 테이블은 과거 버전이 무시하므로 rollback을 위해 DROP할 필요가 없다. 비저장 분석 호출은 모델 자원을 사용하므로 순차 요청을 권장한다. 자유 서술 검증은 의미적 진실을 완전히 증명하는 장치가 아니며, 문법상 완결된 문장도 잘못 해석할 수 있어 원본 근거와 함께 검토해야 한다.
