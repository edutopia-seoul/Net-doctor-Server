# 동결 LAB 엔진

B 최종 제출 소스의 `backend/app/performance.py`와 `iperf_rules.yaml`을 수정 없이 복사했다. 파일 해시는 PAPER_DATA_PROVENANCE.csv에 있다. score·Rule·AI·DB를 변경하지 않고 입력 dict에 대한 읽기 전용 평가만 수행한다.

상위 `verify_lab_engine.py`는 이 파일을 import해 28세트/140개 판단을 보존 CSV와 비교한다. 정책 및 알고리즘의 개선본이 아니며, 결과를 좋게 맞추기 위한 조정이 없다. 실행 방법은 PAPER_BUILD_GUIDE.md를 따른다.

## 과거 Rule 및 Guard 검토의 동결 소스

2026-12-03에 B 제출 패키지의 rule_engine.py, rules.yaml, scoring.py도 바이트 변경 없이 포함했다. 세 파일은 Git 태그 v3.0.0-demo의 같은 파일과도 일치한다. 추가 출처와 해시는 PAPER_DATA_PROVENANCE.csv를 따른다.

review/rule_counterexamples.py와 review/verify_initial_rules.py는 포함된 Rule과 YAML을 메모리에서 평가한다. review/verify_guard_order.py는 scoring.py에서 상태 순서 함수 두 개만 AST로 추출하여 검사하며 전체 Score 엔진이나 DB 처리를 실행하지 않는다. 이 복사본은 운영 제품 코드로 사용하지 않는다.
