# 실험 결과 — 실제 자료만 사용

## 데이터 읽는 법

CSV의 null 또는 원본 empty cell은 결측이며0이 아니다. sample_sd/sample_stddev는 n−1 표본표준편차, valid_n은 유효 표본 수다. 새로 계산한 파일은 null을 명시하고 원본 복사 CSV의 표현은 보존했다. condition은 사용자 지정 실험 mapping이며 운영 Measurement에 label을 추가한 것이 아니다. 소수 반올림은 본 표 표시만이며 CSV는 원래 정밀도를 유지한다.

## 1. 최초4조건20건 — ID21~40

원본 DB timestamp는2026-09-28 UTC다. NORMAL21~25/netem없음, HIGH_LATENCY26~30/delay200ms, PACKET_LOSS31~35/loss10%, MIXED36~40/delay100ms+loss5%다. 발표에서 LATENCY/LOSS라고 줄일 때도 CSV의 HIGH_LATENCY/PACKET_LOSS와 같은 집단임을 명시한다.

| Condition | Internet RTT ms 평균±SD | Loss % 평균±SD | System DNS ms 평균±SD(n) | TTFB ms 평균±SD | TShark 재전송% 평균±SD |
|---|---:|---:|---:|---:|---:|
| NORMAL | 2.827±0.387 | 0.000±0.000 | 25.400±33.441 (n=5) | 262.768±60.118 | 0.000±0.000 |
| HIGH_LATENCY | 203.120±0.363 | 0.000±0.000 | 52.600±117.617 (n=5) | 844.353±128.089 | 0.000±0.000 |
| PACKET_LOSS | 4.082±1.612 | 10.000±7.071 | 15.250±29.837 (n=4) | 759.800±870.517 | 4.292±3.266 |
| MIXED | 103.736±0.717 | 8.000±8.367 | 33.000±73.233 (n=5) | 725.824±277.367 | 1.255±1.745 |

조건당n5, DNS loss조건 n4. Cloudflare DNS는20건 모두 결측/partial이고 실제 System0ms는그대로유지한다. 그dig원문/파서를이번패키징에서다시검증하지는않았다. LOSS-03의TTFB2280.194ms를이상치라고삭제하지않는다. LOSS-05의관측loss0%는제한된Ping표본이며설정10%와다를수있다. netem이interface전체에적용돼Gateway도지연돼외부구간만의장애로단정하지않는다.

실제 Rule은NORMAL5normal/LATENCY5warning/LOSS4warning+1normal/MIXED5warning이다. 설정조건탐지와측정근거일관성은분리하며 LOSS-05 미발동 자체를오진으로세지않는다. 최초4조건은iperf를미사용했으며후속TCP/UDP시험과섞지않는다.

## 2. Score v1과v1.1 — 저장 결과 비교

v1.0이라고 부르는 기존 정책의 실제 score_version은 health-score-v1이다.

| Condition | v1 평균 | v1.1 평균 | v1 normal/warning/critical | v1.1 final status 분포 |
|---|---:|---:|---|---|
| NORMAL | 100.000 | 100.000 | 5/0/0 | 5/0/0 |
| HIGH_LATENCY | 73.500 | 72.346 | 0/5/0 | 0/5/0 |
| PACKET_LOSS | 80.250 | 78.640 | 2/3/0 | 1/4/0 |
| MIXED | 75.900 | 71.384 | 2/3/0 | 0/5/0 |

v1.1은부드러운감점과StatusGuard를사용하지만Weight는유지한다. 점수숫자가높아도국소Rule때문에WARNING일수있다. score 숫자의차이를일반적인성능개선율로제시하지않는다. 대표ID22/26/31/36과전체20건은CSV에서추적한다.

## 3. 유선 기준선5건 — ID46~50

실제6초시험/UDP1037packets/고정목표TCP5·UDP2Mbps의5건은LAB NO_VIOLATION이다. #48의Score95.12는HTTP지표영향이며수집한범위의차이다. 전체성능처리량정상과전체Score100은동일한조건이아니다. 당시DNS query_success는Server구형Schema에서누락돼Agent전체metric byte일치가아니었고 상세27필드만일치했다. 이False/dropped_extra_fields 표기를 CSV에서숨기지않았다. 이후품질계약개선과최종#53에서해당필드저장을확인했다.

## 4. 격리 TCP/UDP28세트

물리유선기준선과별개인namespace/veth시험이다. 기존13세트+보완15세트,27완전/1부분(JITTER-03 UDP실패)이다. 최종미실행은0이지만과거보고서의당시12미실행기록은고치지않는다. Listener persistent와one-off 차이로평균/SD를세션별로분리한다. 아래TCP/UDP n은성공값만의유효표본수다.

| Session | Condition | TCP n/UDP n | TCP Receiver Mbps 평균±SD | UDP Receiver Mbps 평균±SD | UDP jitter ms 평균±SD | UDP loss % 평균±SD |
|---|---|---|---:|---:|---:|---:|
| original_persistent | NORMAL | 3/3 | 5.066102±0.000035 | 2.001390±0.000006 | 0.012139±0.004810 | 0.000000±0.000000 |
| original_persistent | DELAY | 3/3 | 4.982872±0.000087 | 1.968536±0.000069 | 0.072559±0.010194 | 0.000000±0.000000 |
| original_persistent | JITTER | 3/2 | 0.807224±0.099568 | 1.981914±0.001853 | 15.228053±2.541789 | 0.144648±0.204563 |
| original_persistent | LOSS | 2/2 | 5.066062±0.000002 | 1.882670±0.004095 | 0.011948±0.002110 | 5.930569±0.204563 |
| original_persistent | BANDWIDTH | 2/2 | 2.812654±0.000280 | 2.001347±0.000018 | 0.010708±0.000760 | 0.000000±0.000000 |
| supplement_oneoff | NORMAL | 2/2 | 5.066096±0.000224 | 2.001498±0.000174 | 0.011061±0.001695 | 0.000000±0.000000 |
| supplement_oneoff | DELAY | 2/2 | 4.982940±0.000067 | 1.968523±0.000023 | 0.062111±0.003975 | 0.000000±0.000000 |
| supplement_oneoff | JITTER | 2/2 | 0.865252±0.242260 | 1.984061±0.002927 | 13.739279±0.572747 | 0.096432±0.000000 |
| supplement_oneoff | LOSS | 3/3 | 5.066041±0.000086 | 1.899748±0.007361 | 0.011557±0.001491 | 5.078753±0.365086 |
| supplement_oneoff | BANDWIDTH | 3/3 | 2.727408±0.146727 | 2.000865±0.000907 | 0.013442±0.003919 | 0.000000±0.000000 |
| supplement_oneoff | JITTER_HIGH | 3/3 | 0.344491±0.001655 | 1.967092±0.003093 | 31.636503±3.560690 | 0.321440±0.111350 |

동일 condition 이름이라도 Listener 수명·준비/종료 방식이 달라 세션 간 성능 평균을 합치지 않는다.

| Condition | 전체 TCP/UDP 성공 n | 경고 관측 세트 | 실제 Rule |
|---|---|---:|---|
| NORMAL | 5/5 | 0 | 없음 |
| DELAY | 5/5 | 0 | 없음: 고정지연 직접 Rule은 없음 |
| JITTER | 5/4 | 5 | TCP 목표 미달 |
| LOSS | 5/5 | 5 | UDP Packet Loss |
| BANDWIDTH | 5/5 | 5 | TCP 목표 미달 |
| JITTER_HIGH | 3/3 | 3 | TCP 목표 미달 + UDP jitter 높음 |

28×5=140행은 DEGRADED21 / NO_VIOLATION88 / POLICY_DISABLED28 / TEST_ERROR3이다. TEST_ERROR3은UDP실패1건의3Rule이며실측손실100%가아니다. **140/140은고정입력·경계·자격조건의측정근거일관성이지범용진단정확도100%가아니다.** TCP재전송경고는비활성이다.

JITTER_HIGH3건 UDP jitter28.804833/35.633956/30.470721ms(평균31.636503,표본SD3.560690,n3)는고정20ms를넘어모두양성이다. 기존JITTER의20ms이하표본에Rule이안뜬것은정책에부합한다. DELAY도현재Rule이직접탐지하지않는다고지연이없었다는뜻은아니다. JITTER의낮은TCP처리량과재전송/변동은관측됐지만정확한인과를입증하지못했다. #43/JITTER-03 실패원인은추가근거없이미확정이다.

## 5. AI와최종#53

AI12사례와최종#53은 AI_EVALUATION.md/FINAL_E2E_RESULTS.md 및각CSV를사용한다. 숫자grounding·JSON·참조ID·자유서술·권고를분리한다. 기존facts47개일치나LLM채택10/12를범용AI정확도처럼발표하지않는다.

## 파일 대응

four_condition_measurements/summary/statistics:최초20건. health_score_v1_vs_v1_1/condition_summary/representatives:저장Score비교. wired_baseline_46_50:유선5건. tcp_udp_lab_28_measurements/full_campaign_statistics/counts/rule_evaluation:격리28세트·세션별통계·140Rule. ai_v2_representative_evaluation/ai_before_after_comparison:12대표사례. final_measurement_53/osi_v1_1_measurement_53/ai_v2_measurement_53_evaluation:최종자동통합. osi_v1_historical_cases는기존v1의L1/L2자료부족을보존하므로최종v1.1결과로혼동하지않는다.

원본DB덤프/Agent raw JSON/패킷payload는포함하지않는다. 개인식별AgentUUID/로컬IP등이필요없는최초20건CSV는발표지표만투영했다. 원본은이동·수정하지않았고데이터확인은 ../FINAL_DATA_VALIDATION.json에있다.
