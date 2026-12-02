# 발표 핵심 사실

- 릴리스: v3.0.0-demo. 대학교 발표·수동 통제 운영에 한정한 조건부 승인, 장기 무인 제외.
- 검증 소스 f411323 / 제품 b623821. 최종 문서 커밋은 tag로 확인. 제품·알고리즘·정책 변경 없음.
- 최종 실제 #53은 DB/API/저장AI/History/실제 Firefox까지 연결됐다. Agent 독립 원본 직접 대조는 미수행이다.
- 정책: health-score-v1.1 / iperf-lab-v1 / network-layer-v1.1 / ai-diagnosis-v2.
- Backend384 / Frontend19 PASS. Agent193 PASS는 Agent 보고값이다.
- 서버가 받은 구조화된 측정과 결정론적 판단을 먼저 보존하고 Local LLM은 설명을 추가한다. AI가 값·Score·계층 상태를 만들지 않는다.

슬라이드 순서 제안: 문제→구조→측정계약→Rule/Score→LAB/OSI→실험→AI 검수→실제#53→명시적 한계. 상세 버전·API·DB는 ../../FINAL_PROJECT_SERVER.md, 시연은 DEMO_SCENARIO.md를 사용한다.

2026-12-03에 기존 [발표 PPTX v2](NetDoctor_Final_Presentation_v2.pptx)를 이 폴더로 이동했다. 30장·822,782 bytes이며 ZIP 무결성과 이동 전후 SHA-256이 일치한다. 발표 내용은 이번 파일 정리에서 수정하거나 재평가하지 않았다. 아래 근거 문서·CSV·스크린샷과 논문은 각각의 검증 범위를 유지한다. 최신 논문은 [최종 교정본 v5](../../paper/NetDoctor_Final_Paper_v5.pdf)다.
