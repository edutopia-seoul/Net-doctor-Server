# NetDoctor Server

## 프로젝트 진행자 / Project Team

| 이름 / Name | 학교 / University | 이메일 / Email |
|---|---|---|
| 이상헌<br>Lee sangheon | 한경국립대학교<br>[Hankyong National University](https://www.hknu.ac.kr/eng/index.do) | [lsh030417@gmail.com](mailto:lsh030417@gmail.com) |
| 안도경<br>An dokyeong | 한경국립대학교<br>[Hankyong National University](https://www.hknu.ac.kr/eng/index.do) | [adk0715@naver.com](mailto:adk0715@naver.com) |

실제 Agent의 네트워크 측정값을 PostgreSQL에 저장하고, 규칙 기반 진단·설명 가능한 Health Score·OSI 계층 분석·근거 기반 AI 설명을 제공하는 FastAPI + React 프로젝트입니다. 측정 사실, 결정론적 판정, AI 가설을 구분하며 결측값을 0으로 바꾸지 않습니다.

`v3.0.0-demo`는 대학 네트워크 프로젝트 발표·시연과 **수동 통제 운영**을 위한 릴리스입니다. 장기간 무인 자동 운영은 지원하지 않습니다. 최종 통합 검증은 Measurement #53을 기준으로 하며, 당시 자동화 테스트는 Backend 384개 / Frontend 19개를 통과했습니다.

## 폴더 구성

```text
NetDoctor-Server/
├── backend/                 FastAPI·DB 모델·진단 엔진·정책·테스트
├── frontend/                React/Vite 대시보드·테스트·디자인 문서
├── docs/                    API 계약·기능·운영·검증·과거 개발 이력
├── ops/                     운영 설정 예제
├── reports/                 실험 CSV·JSON·검증 스크립트·화면 캡처
├── paper/                   최신 논문 PDF·LaTeX·연구 근거
├── release/                 발표 자료·과거 릴리스 패키지 기록
├── docker-compose.yml       서비스 구성
└── .env.example             비밀값이 없는 환경 설정 예제
```

| 찾는 내용 | 위치 |
|---|---|
| 전체 문서와 프로젝트 개요 | [문서 색인](docs/README.md), [최종 프로젝트 설명](docs/FINAL_PROJECT_SERVER.md) |
| 설치·실행·백업·복구 | [설치 가이드](docs/operations/SERVER_INSTALLATION_GUIDE.md), [운영 가이드](docs/operations/SERVER_OPERATION_GUIDE.md) |
| Agent 데이터 계약 | [TCP/UDP](docs/api/TCP_UDP_API_CONTRACT.md), [L1/L2](docs/api/LINK_LAYER_API_CONTRACT.md), [DNS·TCP 품질](docs/api/MEASUREMENT_QUALITY_SERVER.md) |
| 알고리즘과 검증 결과 | [기능 문서](docs/README.md#기능과-알고리즘), [실측 자료](reports/README.md) |
| 최신 논문 | [최종 교정본 v5 PDF](paper/NetDoctor_Final_Paper_v5.pdf), [LaTeX·빌드·근거](paper/README.md) |
| 발표 자료 | [PPTX v2](release/presentation_server/NetDoctor_Final_Presentation_v2.pptx), [발표 자료 안내](release/README.md) |
| 릴리스와 한계 | [릴리스 노트](docs/release/RELEASE_NOTES.md), [기술적 한계](docs/release/KNOWN_LIMITATIONS.md) |
| 이전 개발 과정 | [전체 보고서](docs/history/REPORT_SERVER.md), [초기 실험 기록](reports/historical/README.md) |

## 시스템 구조

```text
Agent --X-NetDoctor-Key--> FastAPI :8000 --> PostgreSQL (JSONB)
                              ├── Rule Engine / Health Score
                              ├── TCP/UDP LAB / OSI 계층 분석
                              └── Host Ollama :11434
Browser --> React/Nginx :3001 --/api/--> FastAPI
```

정책은 `health-score-v1.1`, `iperf-lab-v1`, `network-layer-v1.1`, `ai-diagnosis-v2`를 사용합니다. 이전 Health Score v1 결과는 별도 버전으로 보존합니다. AI는 점수나 계층 상태를 결정하지 않습니다. [Health Score 가이드](docs/features/HEALTH_SCORE_GUIDE.md)에서 가중치·감점·Coverage·Severity Guard를 확인할 수 있습니다.

## 빠른 시작

Linux의 Docker Engine/Compose와 Host Ollama, `qwen3.5:4b-q4_K_M` 모델이 필요합니다. 다음 명령은 **새 환경을 설치할 때** 프로젝트 루트에서 실행합니다. 기존 운영 환경에서는 먼저 설치·운영 가이드를 확인합니다.

```bash
[ -e .env ] || cp .env.example .env
# .env의 POSTGRES_PASSWORD와 AGENT_API_KEY를 각각 새 비밀값으로 설정
chmod 600 .env
docker compose up -d --build
curl --connect-timeout 5 --max-time 10 http://127.0.0.1:8000/health
```

Backend와 Frontend는 host network를 사용합니다. PostgreSQL은 `127.0.0.1:5432`, Host Ollama는 `127.0.0.1:11434`에 연결합니다. 환경값은 `.env.example`을 참고하며 실제 `.env`는 Git에 포함하지 않습니다. iperf3 서비스 구성은 [ops/](ops/README.md)의 예제를 참고합니다.

## API와 대시보드

- Backend: `http://127.0.0.1:8000`, Swagger: `/docs`, 계약: `/openapi.json`
- Agent·측정·진단·History: `/api/v1/` 아래의 기존 REST API
- 측정 상세: `GET /api/v1/measurements/{id}`
- Health Score: `GET /api/v1/measurements/{id}/health-score`
- 성능 평가: `GET /api/v1/measurements/{id}/performance`
- 계층 분석: `GET /api/v1/measurements/{id}/network-layers?policy_version=network-layer-v1.1`
- Dashboard: `http://127.0.0.1:3001`
- 기존 Caddy 공개 경로: `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/` — 포털 인증 필요

`/api/v1/*`에는 `X-NetDoctor-Key` 헤더가 필요합니다. UI에서 입력한 키는 탭의 sessionStorage에 보관하며 번들에 포함하지 않습니다. SERVER-C의 직접 업로드 주소는 기존 구성에서 `http://192.168.0.3:8000`이며, 환경 이전 시 실제 주소와 방화벽 Source를 다시 확인합니다.

기존 Measurement에는 신규 Optional 필드가 없을 수 있습니다. 화면은 미측정·실패·작은 표본·평가 보류를 구분합니다. Health Score 100도 전체 네트워크 정상의 보증은 아닙니다. TCP/UDP LAB 평가는 기존 점수와 분리합니다.

## 테스트

```bash
uv venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
(cd frontend && npm ci && npm test && npm run build)
```

테스트에는 격리 fixture 또는 전용 테스트 DB를 사용합니다. 운영 DB를 테스트 대상으로 지정하지 않습니다. 논문의 체크섬·수치 검증·XeLaTeX 빌드 방법은 [paper/README.md](paper/README.md)에 있습니다.

## 운영 범위

Measurement·Rule·Health Score를 먼저 저장하고 동기 AI 처리가 끝난 뒤 HTTP 응답을 반환합니다. AI 시간 예산 120초는 HTTP 전체 상한이 아닙니다. 서버 측 영구 멱등 저장이 없어 불확실한 응답에 자동 재POST하면 중복될 수 있습니다. `restart=no`이므로 재부팅 후 자동 복구도 보장하지 않습니다. Timeout·재전송·수동 복구 절차는 [운영 가이드](docs/operations/SERVER_OPERATION_GUIDE.md)를 따릅니다.

과거 보고서의 IP·날짜·테스트 수·당시 Git 상태는 이력으로 보존합니다. 현재 문서 위치는 [docs/README.md](docs/README.md), 릴리스 당시 manifest는 [release/archive/](release/archive/v3.0.0-demo/README.md)에서 구분합니다.
