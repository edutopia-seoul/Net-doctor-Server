# v5 교정 근거

`numeric_summary.json`, `independent_rule_check.csv`, `initial_statistics.csv`, `lab_statistics_check.csv`는 v5의 `verify_paper_evidence.py` 실행 결과다. 고정 실측 자료를 표준 라이브러리로 재계산하였으며 제품 함수나 운영 DB를 사용하지 않는다.

`rule_counterexamples.json`, `guard_order16.json`, `initial_rule20_check.json`, `ACADEMIC_STYLE_REVIEW.csv`는 직전 v4 제출 전 검수의 보존 기록이다. 당시 보존 제품 모듈을 메모리에서 실행하거나 문장을 검토한 결과이며 이번 교정을 위한 근거로 복사했다. 새로운 네트워크 실험이나 새 Measurement가 아니다.

수치 평가109개와 정책 비활성28개·시험 실패3개가 합계140개를 이룬다. 모든 상태의 일치가 범용 원인 분류 정확도를 뜻하지 않는다. 코드 성질16개 조합과 반례 검사 역시 시스템 전체의 완전성을 증명하지 않는다.

교정본의 원자료는 `../inputs/`, 고정 정책은 `../policies/`에 있다. 입력과 정책은 읽기만 하며 실행 결과는 이 폴더에 기록한다. 각 파일의 최종 해시는 논문 루트 SHA256SUMS를 따른다.
