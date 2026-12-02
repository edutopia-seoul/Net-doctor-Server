# NetDoctor v4 제출 전 검수

이 문서는 v4 검수 당시의 역사 기록이다. 지적 사항은 최종 v5에 반영되었으며 현재 판정은 [최신 QA 보고서](../PAPER_QA_REPORT.md)를 따른다.

검수 결과: [PAPER_SUBMISSION_REVIEW.md](PAPER_SUBMISSION_REVIEW.md)

실제 PDF에 아직 적용하지 않은 최소 수정안: [SUBMISSION_REVISION_SUGGESTIONS.md](SUBMISSION_REVISION_SUGGESTIONS.md)

문체 교정16개: ACADEMIC_STYLE_REVIEW.csv. 독립 수치 검사: numeric_summary.json, independent_rule_check.csv, initial_statistics.csv, lab_statistics_check.csv. 반례: rule_counterexamples.json. 부분 형식 성질: guard_order16.json.

수치는 대조 범위에서 일치했으나 Rule 결측 처리 설명의 일반화, 송신측 netem 배치 한계, 구어체/작업 기록식 문장 등의 교정이 필요해 종합 WARNING이다. PDF 원본은 보존했다. 대학 과목 제출 범위에 대한 평가이며 학술지 채택이나 범용 진단 정확도를 보장하지 않는다.

재현은 포함 스크립트로 수행할 수 있다. independent_numeric_audit.py는 표준 Python, Rule 스크립트는 PyYAML이 설치된 Python을 사용한다. 2026-12-03에 경로를 상대 경로로 정리하여 ../paper-data/inputs와 ../verification-engine의 동결 소스를 사용한다. 과거 v4 폴더나 B/C 압축 해제 폴더는 필요하지 않다. DB·LLM·네트워크 시험·서비스에 연결하지 않는다.

sha256sum -c SHA256SUMS로 검수 파일을 확인한다.
