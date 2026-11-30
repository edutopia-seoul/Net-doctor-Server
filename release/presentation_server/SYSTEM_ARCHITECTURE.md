# 실제 구현 아키텍처

```mermaid
flowchart LR
  A[SERVER-C Python Agent] -->|Schema1.0 + API key| B[FastAPI :8000]
  B --> D[(PostgreSQL JSONB)]
  B --> R[YAML Rule Engine]
  R --> S[Health Score v1.1]
  S --> C[첫 commit: 측정·Rule·Score]
  C --> E[실측·판정·한계 evidence context]
  D --> L[LAB / OSI 읽기 전용 엔진]
  L --> E
  E --> O[Host Ollama loopback]
  O --> V[AI 출력 검사 / 명시적 Fallback]
  V --> X[AI + v2 sidecar commit]
  D --> F[React/Nginx :3001]
  X --> F
```

FastAPI가 실제 데이터를 받고 JSONB에 저장한다. 기존 Rule과 활성Score를 첫commit 후 동기AI를 수행하고 AI/sidecar를 두번째commit한다. LAB/OSI GET은 원본에서 읽기 전용 계산한다. AI120초는 전체 HTTP 상한이 아니다.

Docker: backend/frontend host network, postgres loopback5432+영속 volume. Host: Ollama loopback11434, 비특권 iperf3 .3:5201, chrony, UFW, Caddy. SERVER-C source .4에서 API8000/직접Dashboard3001/iperf TCP·UDP5201만 필요한 정책으로 허용한다. 실제 비밀값·운영DBdump는 패키지에 없다.
