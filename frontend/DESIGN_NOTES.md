# NetDoctor 관제 대시보드 개편

기준: 2026-11-27. Branch: `feature/binance-observability-dashboard`.

## 방향

- Product: 네트워크 측정·규칙 판단·AI 설명을 실제 근거와 함께 확인하는 대학 프로젝트 관제 화면.
- Character: 정확함, 절제, 선명함.
- World: 어두운 관제실의 계측기. 중립적인 검정 표면과 제한적인 노랑 강조.
- Moments: 큰 Health Score와 실제 Internet RTT 시계열. 모든 숫자는 기존 API 응답에서 가져온다.
- Signature: 측정 → 규칙 → AI 흐름을 화면 탐색과 진단 근거의 구분에 일관되게 사용한다.

## 기존 화면에서 확인한 개선 지점

| 위치 | 기존 상태 | 적용 |
|---|---|---|
| `main.jsx` 개요 | 긴 점수 설명이 차트 앞에 위치 | 점수 패널과 주 RTT 차트를 병렬 배치 |
| HealthScorePanel | 모든 감점 상세가 처음부터 노출 | 개요에서는 접기, 영역 클릭 시 펼치기; 상세 화면은 전체 근거 유지 |
| 전역 CSS | 작은 보조 글씨, 여러 임의 간격, 청록 배경 | 중립 표면·4px 간격 체계·한글 중심 계층 |
| 상단 연결 설정 | API 키와 필터가 항상 펼쳐짐 | 연결 후 접고 오류 시 펼침; 키는 기존 sessionStorage만 사용 |
| 차트 | 같은 크기의 6개 패널 | Internet RTT를 가장 크게, 나머지 지표는 보조 영역으로 유지 |
| AI | 카드 사이 시각적 구분이 약함 | 실측/규칙/가설/권고를 번호·라벨·선/표면으로 분리 |
| 아이콘 | 문자/emoji 혼합 | 일관된 18px/1.5px stroke SVG; 새 아이콘 패키지 없음 |
| Table | 작은 셀과 동일한 배치 | 우측 숫자 정렬, 선택/hover/focus, 헤더 범위·caption 추가 |

기존 화면에 없던 과장된 효과나 문제를 있다고 주장하지 않는다. 실제 개편은 사용자 요청에 따른 새 방향 적용이며, 기존 화면에도 이미 다크모드·실측 구분·카드 구조가 있었다.

## 참고 자료와 우선순위

1. NetDoctor의 실제 데이터·기능·보안 계약을 최우선으로 유지한다.
2. 루트 `DESIGN-binance.md`의 팔레트·숫자·표면·간격을 디자인 기준으로 사용한다.
3. Unslop의 검토 절차로 간격, 색, 아이콘, 문구, 글자, 레이아웃, 세부 요소, 시각 요소, 모션을 순서대로 점검한다.

Binance 로고·전용 글꼴·홍보 문구·거래 화면을 복제하지 않았다. 문서 자체도 실제 Spot/Futures 거래 화면은 분석 대상이 아니었다고 명시한다. 노랑은 주요 동작·선택·주 그래프를 강조하고, 상태는 별도 정상/주의/심각 텍스트와 의미색을 사용한다. RTT 상승을 가격 상승처럼 초록으로 표현하지 않는다. 차트 구분색은 단순 계열 식별이며, 색만으로 장애를 단정하지 않는다.

MD와 Unslop의 기본 모서리·글자 굵기·마케팅 간격 규칙이 다른 부분은 NetDoctor의 발표 가독성과 화면 밀도를 우선했다. 한국어 본문은 시스템의 Noto Sans KR 등 sans-serif fallback을 사용하며, 없는 폰트를 설치된 것으로 주장하거나 전용 파일을 내려받지 않았다. 숫자는 tabular-nums를 사용한다. 밝은 테마의 노랑 계열 텍스트는 대비를 위해 어두운 색으로 조정했다.

## 유지한 기능

- 개요 / 측정 상세 / AI 진단 / 이력의 4개 탭.
- 기존 `/api/v1` 호출·`X-NetDoctor-Key`·상대 base URL·Caddy 하위 경로.
- Agent 선택, 최근20/50/100건 필터, 새로고침, 표의 ID 상세 이동.
- v1/v1.1 저장 점수 선택, Score / Status / Data Quality 구분, 감점 원인·coverage·표본·정책 근거.
- RTT·손실·DNS·HTTP·TCP 차트와 Health Score 이력. null은 0으로 바꾸지 않는다.
- AI 미제공 시 Rule 결과와 fallback 안내. 실측 사실·규칙·가설·권고의 별도 영역.
- 밝은/어두운 테마, 키보드 focus, 모바일 배치, Loading/Error/Empty 상태.

Agent 수신 표시는 기존 5분 기준이며 heartbeat가 아니다. 미래/잘못된 시각을 최근 수신으로 판정하지 않는다. 표본이 적어도 숫자를 고쳐 좋게 표시하지 않는다. 시계열 연결선은 관측점 사이를 잇는 시각화이며 연속 측정의 증거가 아니다.

## 검증·재현

```bash
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend audit
uv run --with selenium python frontend/tests/browser_smoke.py
```

브라우저 테스트는 Firefox/geckodriver와 기존 `.env`의 키(또는 `NETDOCTOR_TEST_KEY`)를 사용한다. 키를 출력하지 않고 로컬 Dashboard에서 실제 Agent 데이터를 읽는다. Agent 등록/측정 POST를 하지 않는다. Loading/Empty는 브라우저 안에서만 GET 응답을 지연/빈 목록으로 대체해 검사하며 운영 DB에 가상 값을 저장하지 않는다. 실제 API 응답으로 찍은 화면과 이 상태 테스트를 구분한다.

Desktop1600 / Tablet1024 및 실제390px iframe viewport에서 문서 가로 넘침을 확인한다. iframe은 이 환경의 headless Firefox가 창 폭을 최소500px로 제한하기 때문에 테스트 안에서만 사용한다. 운영 UI에 iframe을 추가하지 않는다.

실제 화면 캡처: `reports/screenshots/dashboard-{before-binance,binance-overview,binance-diagnosis,binance-mobile}.png`.

외부 주소: `https://ikeawolfr.duckdns.org:30001/NetDoctorServer/`. 비인증 요청은401이며 로그인 후 외부 브라우저 화면은 별도 확인이 필요하다. 내부 Dashboard는 `http://127.0.0.1:3001/`이다.

## 배포와 복구

```bash
docker compose build frontend
docker compose up -d --no-deps frontend
```

Backend/PostgreSQL은 재시작하지 않는다. 코드/DB/Rule/AI/Score 정책, UFW/Caddy 설정은 이번 UI 개편 범위 밖이다. 기존 사용자 변경 `docker-compose.yml`도 그대로 둔다.

변경 전 소스 백업: `/var/backups/netdoctor-dashboard-20261127T230802/frontend-before.tar.gz` (root 전용). 이전 운영 이미지: `netdoctor-server-frontend:pre-binance-20261127`.

필요한 경우 Frontend 이미지만 복구할 수 있다:

```bash
docker image tag netdoctor-server-frontend:pre-binance-20261127 netdoctor-server-frontend:latest
docker compose up -d --no-deps frontend
```

DB restore나 전체 Compose down은 필요 없다. 자동 새로고침/heartbeat, 새 실험 라벨, 새 점수 계산, 새 AI 추론은 추가하지 않았다. 생성 이미지·스토리 영상 대신 실제 측정 그래프와 캡처를 사용했다.

## 출처

Unslop by **Damir Sokolovsky (@heydamir)**, [heydamir/unslop](https://github.com/heydamir/unslop), **CC BY 4.0**. `.agents/skills/unslop`은 프로젝트 전용 사본이며 원문 credit를 유지했다. 이 문서는 그 검수 절차를 NetDoctor와 제공된 디자인 명세에 맞게 적용한 기록이다. 스킬은 다음 턴부터도 사용할 수 있다.

실제 차트는 기존 Bklit 컴포넌트를 재사용했다. 신규 UI 런타임 라이브러리는 추가하지 않았다. 기존 빌드 보안 경고를 해결하기 위해 Vite8.3.1→8.4.0 및 관련 lockfile 의존성을 갱신했다. `source-map-js`는1.2.4, npm audit 결과0건. 빌드의 약558kB 청크 경고는 남으며 이번에 대규모 번들 구조 개편은 하지 않았다.
