# NetDoctor 최종 연구논문

현재 기준은 **최종 교정본 v5**이다. 논문 PDF와 재현 가능한 LaTeX 원본은 이 폴더에서 함께 관리한다.

- [최종 PDF: NetDoctor_Final_Paper_v5.pdf](NetDoctor_Final_Paper_v5.pdf)
- [빌드·통계 검증 안내](PAPER_BUILD_GUIDE.md)
- [v5 교정 내역](PAPER_CORRECTION_V5.md)
- [논문 품질 검수](PAPER_QA_REPORT.md)
- [주장과 근거 대응](PAPER_EVIDENCE_INDEX.md)
- [자료 출처](PAPER_DATA_PROVENANCE.csv)

## 구성

| 경로 | 내용 |
|---|---|
| main.tex, preamble.tex, metadata.tex | 본문 진입점·조판·저자 정보 |
| references.bib, IEEEtran.cls, IEEEtran.bst | 참고문헌과 기존 IEEE 조판 파일 |
| sections/ | 최종 논문 11개 장 |
| figures/ | 벡터 도식·그래프·검증된 화면 |
| paper-data/inputs/ | 논문에 사용한 공유 실측 자료 |
| paper-data/policies/ | 논문 분석의 고정 정책 |
| paper-data/derived/ | 재현 가능한 표·통계·그래프 입력 |
| paper-data/verification/ | v5 독립 수치 검증과 반례 근거 |
| review/ | v4 검수 당시의 반례·학술 문체 검토 기록 |
| analyze_paper.py, verify_paper_evidence.py | 통계 생성과 독립 수치 대조 |
| build.sh | 논문 빌드 |

18쪽 IEEEtran journal/A4 2단, 그림13·표17·수식8·문헌23을 유지한다. review/는 v5 교정의 근거인 과거 검토 기록이며, 별도의 구버전 논문이나 현재 미해결 목록이 아니다. 현재 판정은 PAPER_QA_REPORT.md를 따른다.

## 확인 및 빌드

프로젝트 루트에서 실행한다. 무결성 검사를 먼저 수행하고, 재빌드는 별도 복사본에서 진행하면 제공된 산출물을 보존할 수 있다.

```bash
cd paper
sha256sum -c SHA256SUMS
python3 -B verify_paper_evidence.py
bash build.sh
```

빌드 결과는 build/main.pdf다. 제공된 최종 PDF를 자동으로 덮어쓰지 않는다. XeLaTeX와 기존 한글 폰트가 필요하며 자세한 환경은 PAPER_BUILD_GUIDE.md를 따른다.

## 정리 및 보존

2026-12-03에 홈 디렉터리의 v5를 이 경로로 통합했다. 기존 논문 내용·PDF·측정값·정책은 변경하지 않았다. 구버전 논문과 중복 산출물은 휴지통으로 옮기고, 예전 paper-data의 DB 스냅샷과 측정 원자료는 비공개 로컬 경로에 별도 보존한다. 해당 운영 스냅샷은 이 논문 폴더에 포함하지 않는다. 상세 위치와 정리 결과는 PAPER_LOCAL_ORGANIZATION.md를 따른다.

공개 PDF에는 승인된 두 저자의 이름·소속·이메일이 포함된다. 제품 코드·DB·운영 설정과 기존 실험 패키지는 정리 대상에서 제외하였다.
