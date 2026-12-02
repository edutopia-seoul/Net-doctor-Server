# 홈 디렉터리 NetDoctor 자료 정리

정리 일시: 2026-12-03T01:38:56+09:00

## 이동

| 이전 경로 | 현재 경로 |
|---|---|
| ~/NetDoctor_Final_Presentation_v2.pptx | release/presentation_server/NetDoctor_Final_Presentation_v2.pptx |
| ~/NetDoctor-End-to-End-검증결과.txt | reports/historical/NetDoctor-End-to-End-검증결과.txt |
| ~/NetDoctor-최종-4종-실험-분석-결과.txt | reports/historical/NetDoctor-최종-4종-실험-분석-결과.txt |
| ~/check-netdoctor-proxy.sh | ~/.local/share/NetDoctor/ops/check-netdoctor-proxy.sh |

위 프로젝트 상대 경로는 NetDoctor-Server를 기준으로 한다. 네 파일의 이동 전후 바이트와 SHA-256은 일치한다. PPTX는30장·822,782 bytes이며 기존 내용을 수정하지 않았다. 두 TXT는 2026-09-28 당시의 과거 검증 기록으로 표시했다. 운영 스크립트는 개인 인증파일 참조와 curl -k 동작을 바꾸지 않고 비공개0700 경로에 보관했으며 실행하지 않았다.

## 삭제

사용자의 추가 지시에 따라 B/C 패키지는 별도 archive 폴더에 보관하지 않았다. 다음5개 경로를 시스템 휴지통으로 옮겼으며 비우지 않아 복구할 수 있다.

- ~/NetDoctor-B-Final/
- ~/NetDoctor-B-Final.zip
- ~/NetDoctor-C-Final.zip
- ~/netdoctor-latex-check/
- ~/netdoctor-browser-profile.rpk9bA/

현재 홈 최상위에는 NetDoctor 이름의 파일·폴더가 남아 있지 않다. 프로젝트는 ~/net-proj-server/NetDoctor-Server, 최신 논문은 paper/에 있다. 기존 비공개 초기 측정 원자료9개도 ~/.local/share/NetDoctor/paper-source-data/에 유지한다. LaTeX 패키지나 운영 서비스는 삭제하지 않았다.

## 논문 검토 재현성

B 패키지를 없애기 전에 rule_engine.py, rules.yaml, scoring.py 세 파일만 paper/verification-engine/에 원형 보존하였다. 세 파일은 기존 v3.0.0-demo 태그와도 바이트가 같으며 PAPER_DATA_PROVENANCE.csv에 출처·해시를 추가했다. 제품 코드나 정책을 수정한 것이 아니다.

review/의4개 검증 스크립트에서 과거 B 폴더 및 v4 논문 절대 경로를 제거했다. B/C 삭제 후 /tmp에서 실행하여 다음을 재검증했다.

- Rule 결측 반례4개
- 초기20건의 Rule 상태·코드20/20
- Guard 순서16개 조합
- 독립 LAB 판정140개 및 기존 통계·원본 대조

재생성한 검증 JSON·CSV는 기존 값과 해시가 같다. 논문 PDF·본문·도식·실측값·정책·파생 통계는 변경하지 않았다. review/README.md, PAPER_BUILD_GUIDE.md 및 관련 색인을 현재 경로에 맞췄다. 새 실험·AI 생성·운영 DB 조회는 없다.

## Git 및 범위

이 정리는 로컬 파일에만 반영했으며 commit·push를 수행하지 않았다. 운영 Backend/Frontend·DB·방화벽·서비스 설정과 .env는 변경하지 않았다. 제품 전체 자동화 테스트는 재실행하지 않았으며 논문 오프라인 검사만 수행했다. PPTX 내용 및 프록시 점검 스크립트의 TLS/인증 동작을 개선한 작업은 아니다.

상세 이동 전후 해시와 휴지통 복구 정보: /tmp/netdoctor-home-organize-lq607yfb
