# 측정값에서 설명까지 — 구현 알고리즘

## 1. 기존 Rule

YAML 기준: Gateway RTT>20ms/loss≥3%, Internet RTT>150ms/loss≥3%, DNS>300ms, TShark retransmission≥5%, HTTP TTFB>800ms 등의 실제 코드 조건을 사용한다. 도달 불가100% 손실·결측도 구분한다. 정확한 비교 연산은 backend/app/rule_engine.py와rules.yaml이 기준이다. 이 수치는 공인 품질 기준이 아닌 프로젝트 설정이다. 여러 Rule과 실제값 evidence를 반환한다.

## 2. Health Score

각 영역100에서 설정 감점을 계산해0~100으로 제한한다. 같은 그룹의 관련 metric은 max 감점, 별도 그룹은 합산하며 실제 적용 points/원래값/경계/정책hash를 기록한다. 유효 category만 대상으로 아래 식을 사용한다.

Overall = Σ(weight_i × score_i) / Σ(valid weight_i)

weights: Local0.20 / Internet0.25 / DNS0.15 / TCP0.20 / HTTP0.20. 유효 weight 합계≥0.50일 때만 Overall을 제공한다. 전체 coverage는 원래 weight로 계산하며 결측을0으로 채우지 않는다.

v1.1의6개 연속 metric은 Gateway RTT/Internet RTT/두 loss/TCP retransmission%/HTTP TTFB다. 구간 감점은 d=d0+(x−x0)/(x1−x0)×(d1−d0)로 보간하고 끝 anchor에서 cap한다. 실제 YAML anchor를 보존하며 이번 결과에 맞춰 재조정하지 않았다. 예: HTTP400ms감점0→800ms25→1500ms40→3000ms60. RTT·loss anchor는 health_score_v1_1.yaml에 있다.

Base severity는80이상normal,60이상warning,60미만critical. Guard는 Category<60 또는<40의 심각한 국소저하를 최소warning으로, 기존Rule warning을최소warning/critical을critical로 보호한다. **숫자점수는낮추지않는다.** Score83/StatusWARNING도 유효하다. Category간 연관 효과는 cause_group으로 설명하지만 완전한 인과보정 점수가 아니다. TCP RST1건만으로 감점하지 않으며 저표본은 품질로 구분한다.

## 3. iperf-lab-v1

시험 실행 성공, 계약/대상/방향·목표·1stream·실제≥5초를 확인하며 UDP는total≥500도 필요하다. 수신/목표<0.90, UDP loss>3% 및lost≥3, jitter>20ms를 평가한다. TCP 재전송 횟수 경고는비활성이고 TShark%와혼합하지않는다. 미측정/실패/자격부족/정상범위/저하/비활성을별도상태로표시한다. 중복될수있는UDP손실/처리량효과는설명그룹과중복억제로구분한다. LAB은기존HealthGuard에유입되지않는다.

## 4. network-layer-v1.1

L1은실측Carrier/operstate·속도/duplex를읽고down관측을WARNING으로표시하되100Mbps/half라는이유로고장판정하지않는다. L2는동일한유효구간의counter before/after/delta만평가한다. reset/감소/결측은증가량정상0으로대체하지않는다. L3는Ping/경로·기존Rule, L4는passive/Probe/iperf범위, L7은Resolver별DNS/HTTP를연결한다. L5/L6는독립근거없어미평가다. Gateway/Internet동시지연·loss/TCP관련성은가능성을설명하고실제장애위치를확정하지않는다.

## 5. AI v2

실측·설정·서버계산·Rule/Score/LAB/OSI·한계에stable evidence_id를붙인다. 모델의6개flat필드(요약/참조, 가설/참조, 점검/참조)를JSON Schema/Pydantic·완결문장·실제참조·새숫자·과대해석·위험조치패턴으로검증한다. 참조존재가문장의의미를모두보장하지않으므로사람검토가필요하다. 서버가facts/impact/점수/계층/한계를구성한다. max2회·AI예산120초/context8192/output420,실패는명시적Fallback이다.

운영 알고리즘을 고친 것이 아니라 동결된 구현을 설명한 문서다. 정밀한 비교 연산/감점은 소스와정책이우선이며 실험에서관측되지않은원인을추가하지않는다.
