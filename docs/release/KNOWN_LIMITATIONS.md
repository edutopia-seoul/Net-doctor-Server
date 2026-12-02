# 알려진 기술적 한계와 지원 범위

`v3.0.0-demo`는 대학교 네트워크 이론 및 실습 프로젝트 발표·시연과 수동 통제 운영에 승인된 조건부 릴리스다. **장기간 무인 자동 운영은 지원하지 않는다.** 최종 E2E의 기술 심사 WARNING을 숨기거나 모든 운영 환경의 PASS로 바꾸지 않는다.

| 한계 | 현재 의미 | 수동 운영에서의 처리 |
|---|---|---|
| 서버 영구 멱등 저장 미구현 | 같은 Agent/timestamp/내용의 재전송도 새 ID를 만들 수 있음 | 단일 순차 POST, 불확실 응답 자동 재전송 차단, DB/API 대조 후 운영자 판단 |
| HTTP 서버 전체 처리시간 상한 없음 | AI120초는 DB/대기열/전후 commit을 포함한 HTTP hard deadline이 아님 | 직접8000 연결, Agent 보고 connect5/read180/전체210초, timeout을 미저장으로 오해하지 않음 |
| Compose restart=no | Docker가 enabled여도 Backend/Frontend/PG 자동 복구는 보장되지 않음 | 발표 전 수동 상태 확인·시작. 무인/재부팅 복구 지원으로 홍보하지 않음 |
| AI 자유 서술·권고 품질 | 구조와 근거 ID 검증이 의미적 정확성을 완전히 보장하지 않음 | 원본·Rule·한계를 함께 표시, 사람 검토, 자동 조치 기능 없음 |
| Cloudflare 연결 거부 위치 미확정 | transport connection_refused이고 RCODE REFUSED는 아님 | 성공한 System/Google 질의와 구분. ISP/장비/Resolver 중 원인을 단정하지 않음 |
| 기존 TShark 저표본 | #53 passive26 packets | Probe240/iperf와 별개. Score LOW_CONFIDENCE를 유지하며 표본≥50도 통계적 신뢰성 확증이 아님 |
| L5/L6 독립 평가 근거 부족 | NOT_ASSESSED이며 정상 판정이 아님 | 전체7계층 모두 정상이라고 설명하지 않음 |
| #53 독립 Agent 원본 미대조 | 사용자 보고값과 Server JSONB/API를 대조함 | Agent 원본 checksum/byte 일치를 검증한 것으로 주장하지 않음 |

추가 실험 한계: 첫4조건은 조건당5회·Agent1대·네트워크1곳이며 interface netem이 Gateway도 영향받았다. 짧은 Ping 표본은 설정 손실률과 관측 손실률이 다를 수 있다. LOSS-05의 관측0%는 삭제하거나 오진으로 단정하지 않는다. DNS cloudflare null20건, LOSS-03 system null을 유지한다.

TCP/UDP28세트는 완전27/부분1이며 JITTER-03 UDP 실패를 보존한다. 기존13세트 persistent Listener와 보완15세트 one-off Listener의 성능 평균을 합치지 않는다. 140/140은 고정 정책·해당 입력에서의 Rule 상태 일관성이지 범용 진단 정확도100%가 아니다. JITTER_HIGH3/3 양성도 제한된 양성 사례 검증이다. #43/JITTER-03 과거 실패 근본 원인은 미확정이다.

Health Score는 NetDoctor 내부의 설명 가능한 품질 지표이며 SLA/통신사업자 공인 점수나 장애 확률이 아니다. Score100이 DNS 일부 실패/작은 표본/L5L6 미평가를 지우지 않는다. 제한 송신률 iperf 결과는 최대 대역폭 시험이 아니다.

태그의 제품 소스와 설치 파일은 고정하지만 Docker base와 Python 전이 의존성이 모두 digest/lock으로 고정된 것은 아니다. 현재 버전·pip freeze 및 직전 깨끗한 설치/빌드 기록을 제공하며 미래의 영구적인 bit-for-bit 재현을 주장하지 않는다. Agent 테스트193 PASS와 HTTP/systemd 설정은 Agent 보고이고 SERVER-B에서 원격 재실행하지 않았다.

장기 무인 운용을 검토하려면 최소 멱등 키·원자적 중복 처리, 전체 작업/DB budget, 상태 조회, 재시작·readiness 순서 및 복구 시험을 별도 설계·검증해야 한다. 이번 릴리스에서 이 기능이나 정책을 변경하지 않는다.
