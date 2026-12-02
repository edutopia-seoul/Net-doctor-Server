# NetDoctor v3.0.0-demo Release Notes

발행 기준: 2026-11-30 KST. 총괄 승인 범위는 **대학교 네트워크 이론 및 실습 과목의 발표·시연 및 수동 통제 운영**이다. 장기간 무인 자동 운영은 지원하지 않는다.

## 동결 기준

제품 b623821 / 최종 검증 f411323의 동일 코드 트리를 유지한다. 이후 릴리스 커밋은 필요한 문서·발표 CSV·기존 PNG·검증 요약만 포함한다. 정책은 health-score-v1.1, iperf-lab-v1, network-layer-v1.1, ai-diagnosis-v2로 고정한다. 태그 v3.0.0-demo는 annotated local tag로 생성하며 Git push는 하지 않는다. 과거 v1.0-mvp/v2.0-health-score-v1은 별도 역사적 릴리스다.

## 포함된 최종 기능

- API Key 기반 Agent 등록 및 Schema1.0 하위 호환 Measurement 수신·JSONB 저장·조회/History.
- YAML Rule과 독립적인 5영역 Score·감점 근거·Guard·coverage/품질·v1/v1.1 공존.
- 상세 TCP/UDP·Resolver 결과·Controlled Probe·L1/L2 counter 계약과 부분 실패/null 보존.
- LAB 성능 및 OSI7계층의 근거 기반 읽기 전용 분석. L5/L6 미평가.
- Ollama evidence 기반 v2 설명·자동 sidecar 저장·검증 실패 Fallback. 구형 AI 조회 유지.
- 실제 React Dashboard의 Overview/Detail/AI/Performance/OSI/History/테마/반응형.

## 최종 검증

Backend384/Frontend19 PASS. #53 실제 자동 저장 E2E와7개 Firefox 검증 항목·JS오류0. facts47개 원본 일치, 저장 Ollama58.639초/1회·Fallback없음이다. 자유 서술/권고 PARTIAL은 유지한다. #53 원본 Agent 파일 checksum을 독립 검증한 것은 아니다.

실험은 최초4조건20건, 유선5건, 격리28세트(27완전/1부분), 고정 LAB Rule140행이다. JITTER_HIGH3건에서 jitter양성3건을 확인했다. 140행의 evidence consistency와 범용 진단 정확도는 다르다. 구체 결과·SD/n·결측·세션 차이는 발표CSV와 EXPERIMENT_RESULTS.md에 있다.

## 승인된 제한

서버 멱등 저장 없음·HTTP 전체 처리상한 없음·Compose restart=no, AI 의미/권고 한계, Cloudflare 거부 위치 미확정, TShark저표본, L5/L6 미평가, 독립 Agent #53 원본 미대조를 공개한다. 단일POST/불확실응답 재전송 차단·운영자 확인·근거 동시표시 조건을 지킨다. 자세한 내용은 KNOWN_LIMITATIONS.md.

이번 릴리스 정리에서는 기능·알고리즘·정책·Threshold·운영 설정·DB를 변경하지 않았고 새 측정·추론·부하 시험도 하지 않았다. 실제 제품 코드 일치/데이터 보존/패키지 manifest·SHA는 release의 검증 요약과 ZIP 내부 파일 목록으로 확인한다.
