# 확인한 출처

아래 URL을2026-11-30에실제확인했다. 문서내용은사용기술의설명이며NetDoctor LAB경계/점수/정확도의공인근거가아니다. 확인하지않은논문·DOI·Agent저장소URL은추가하지않았다.

1. [FastAPI Features](https://fastapi.tiangolo.com/features/) — API validation/OpenAPI 기술 확인. NetDoctor 성능 우위의 근거는 아님.

2. [PostgreSQL16 JSON Types](https://www.postgresql.org/docs/16/datatype-json.html) — JSONB 저장 의미. 원본 공백/키 순서의 byte 보존을 주장하지 않음.

3. [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs) — JSON Schema 기반 출력과 검증 방식.

4. [ESnet iperf3 invocation](https://software.es.net/iperf/invoking.html) — Sender/Receiver·제한 송신률·실행 옵션 개념. 웹문서3.22.1과실제3.20은구분.

5. [Linux tc-netem manual](https://man7.org/linux/man-pages/man8/tc-netem.8.html) — delay/loss/jitter 실험 도구 개념.

6. [Docker restart policies](https://docs.docker.com/engine/containers/start-containers-automatically/) — restart=no와자동복구의차이.

7. [Pydantic models](https://pydantic.dev/docs/validation/latest/concepts/models/) — 모델 validation/serialization 공식 문서.

내부근거: 최종코드f411323(실행b623821), backend/app의정책·엔진·schema·저장소스, reports의검증CSV/원문해시, 최종#53 PostgreSQL 읽기전용스냅샷·API·브라우저검증이다. 원본DBdump와Agent전체원문은패키지에포함하지않는다. SHA는전송/추적무결성근거이며통계적타당성이나독립연구재현성자체를보장하지않는다.
