# 논문 빌드 및 분석 재현

## 실제 사용 환경

- XeTeX 3.141592653-2.6-0.999997 / TeX Live 2025 Debian
- latexmk 4.87, BibTeX 0.99d, Python 3.14.4
- IEEEtran journal/A4/2단. 원래 클래스와 `.bst`를 수정하지 않고 포함했다.
- xeCJK, fontspec, TikZ, PGFPlots 1.18, amsmath, booktabs, tabularx, graphicx, cite, xurl, hyperref.
- 한글 Noto Serif CJK KR·Noto Sans CJK KR, 영문 Nimbus Roman/Sans/Mono PS.
- Noto TTC의 KR face는 `FontIndex=1`이다. PDF subset의 내부 PostScript 이름에 `CJKjp`가 보여도 face 선택과 실제 한글 렌더링을 함께 확인했다.

이 작업에서는 패키지 설치나 운영 환경 재설치를 하지 않았다. 다른 PC에서는 TeX Live의 위 패키지와 `fonts-noto-cjk`, `fonts-urw-base35`에 해당하는 글꼴이 필요하다. `preamble.tex`의 폰트 경로는 Ubuntu 경로이므로 다른 OS에서는 해당 경로를 확인한다.

## 독립 복사본에서 실행

제공된 산출물을 보존하려면 paper 폴더를 별도 작업 경로에 복사한다. 프로젝트 루트 또는 복사본의 상위 경로에서 다음을 수행한다. 스크립트는 해당 논문 폴더 안의 파생 파일만 쓴다.

```bash
cd paper
sha256sum -c SHA256SUMS
python3 -B verify_paper_evidence.py
python3 -B analyze_paper.py
latexmk -xelatex -interaction=nonstopmode -halt-on-error \
  -file-line-error -outdir=build main.tex
pdfinfo build/main.pdf
```

또는 `bash build.sh`를 사용한다. `build/main.pdf`에 새 빌드가 생성되며 제공된 `NetDoctor_Final_Paper_v5.pdf`를 덮어쓰지 않는다. `latexmk`가 BibTeX 및 필요한 반복 패스를 수행한다. 그래프는 PGFPlots가 포함 CSV를 읽어 빌드하므로 matplotlib·네트워크·DB 접속은 필요 없다. `analyze_paper.py`는 Python 표준 라이브러리만 사용한다.

동일 소스와 수치의 재현을 목표로 한다. PDF 생성 시각·문서 ID·TeX/폰트 버전 차이 때문에 재빌드 PDF의 바이트 해시까지 동일하다고 보장하지 않는다. v5는 기존 빌드 캐시가 없는 별도 출력 경로에서 컴파일했다. 과거 ZIP 해제본의 재빌드 기록은 v1 제작 당시의 검증이며 현재 PDF의 바이트 재현성 검사와 구분한다.

## 실제 LAB 엔진 선택 재실행

제품 환경과 분리된 Python 가상환경을 사용할 수 있다.

```bash
python3 -m venv .paper-venv
.paper-venv/bin/pip install -r verification-requirements.txt
PYTHONDONTWRITEBYTECODE=1 .paper-venv/bin/python -B verify_lab_engine.py
```

기존 정책과 실제 함수 `evaluate_performance`를 메모리에서만 실행한다. 28세트의 140개 판정 상태·실측값·기준값을 보존된 CSV와 비교하며 불일치 시 assert로 실패한다. `verification-engine/iperf_rules.yaml`은 `paper-data/policies/iperf_rules.yaml`과 동일하다. 신규 Measurement 저장, AI 호출, 부하 시험은 수행하지 않는다.

## 데이터 처리

- 유효 숫자만 사용하고 null·실행 실패는 0으로 바꾸지 않는다.
- 표본표준편차는 n−1 분모이며 유효 n<2이면 미정의로 둔다.
- 초기 20건, 과거 Wi-Fi 12건, 최종 유선 5건, 격리 28세트의 캠페인을 구분한다.
- 격리 초기 persistent listener와 보완 one-off listener의 평균·SD는 합치지 않는다. 시도/성공 건수와 고정 Rule 판정은 전체 범위로 집계한다.
- JITTER-03 UDP 실패는 유지하며 TCP 성공만 유효 표본에 포함한다.
- #53 비식별 Payload와 보존 GET의 시간 문자열은 같은 UTC 시각의 `Z`/`+00:00` 표현을 정규화한 뒤 비교한다. 비식별 전 identity까지 검증한 것으로 해석하지 않는다.
- 반올림은 표시 단계에서만 하며 통계는 원래 정밀도를 사용한다.

## 산출물

`paper-data/derived/all_statistics.csv`, `score_means.csv`, `initial_samples.csv`, 그래프 CSV, 표 `.tex`, `verification.json`이 재생성된다. `actual_engine_replay.json`은 선택 검증 명령으로 재생성된다. 원래 입력과 정책은 읽기만 한다. 빌드 후 만들어진 캐시·가상환경·build 디렉터리는 원래 공유 ZIP의 일부가 아니다.

## v5 독립 수치 검증

`python3 -B verify_paper_evidence.py`는 표준 라이브러리만으로 초기 통계32개 집합, 세션별 통계132개 집합, LAB140개 판정, 성공 원본 summary55개와 실패1개, AI12건 및 #53 실측 사실47개를 대조한다. 결과는 `paper-data/verification/`에 기록한다. 제품 함수의 호출이나 운영 DB·네트워크 접속은 없다. 별도로 보관한 Rule 결측 반례4개와 Guard16개 조합, 초기 Rule20건 재평가 JSON은 직전 제출 검수 기록이며 이번에 새 실험으로 생성한 값이 아니다.

## 반례·과거 Rule의 선택 재검증

2026-12-03에 검토 스크립트의 과거 홈 경로 의존성을 제거했다. 논문 폴더의 동결 소스와 포함된 측정 자료를 사용하므로 B/C 제출 ZIP이나 구버전 논문 폴더는 필요하지 않다.

```bash
python3 -B review/rule_counterexamples.py
python3 -B review/verify_initial_rules.py
python3 -B review/verify_guard_order.py
python3 -B review/independent_numeric_audit.py
```

Rule 검사는 PyYAML이 필요하다. 기존 검증 가상환경을 사용한다면 그 환경의 Python으로 실행한다. 원래 검토 결과와 동일함을 확인했으며 새 Measurement·AI·네트워크 실험을 생성하지 않는다.
