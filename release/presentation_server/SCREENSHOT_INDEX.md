# 발표용 스크린샷 색인

기존 검증 화면을 byte-identical 복사했다. 새 캡처·실측·AI 생성은 없다. #53 패널11개는 실제 자동 저장 자료이며, #52 이후 화면은 과거 비저장 미리보기다. namespace 차트는 운영 DB 측정 화면과 구분한다.

| 파일 | Measurement/사례 | 범위 | 기능/주의 |
|---|---|---|---|
| [53-ai-v2-stored-dark.png](screenshots/53-ai-v2-stored-dark.png) | 53 | actual_physical_agent | ai-v2-stored-dark |
| [53-ai-v2-stored-light.png](screenshots/53-ai-v2-stored-light.png) | 53 | actual_physical_agent | ai-v2-stored-light |
| [53-detail-dns-tcp.png](screenshots/53-detail-dns-tcp.png) | 53 | actual_physical_agent | detail-dns-tcp |
| [53-health-history.png](screenshots/53-health-history.png) | 53 | actual_physical_agent | health-history |
| [53-health-score.png](screenshots/53-health-score.png) | 53 | actual_physical_agent | health-score |
| [53-osi-layer-1.png](screenshots/53-osi-layer-1.png) | 53 | actual_physical_agent | osi-layer-1 |
| [53-osi-layer-2.png](screenshots/53-osi-layer-2.png) | 53 | actual_physical_agent | osi-layer-2 |
| [53-osi-layer-7.png](screenshots/53-osi-layer-7.png) | 53 | actual_physical_agent | osi-layer-7 |
| [53-overview.png](screenshots/53-overview.png) | 53 | actual_physical_agent | overview |
| [53-performance-history.png](screenshots/53-performance-history.png) | 53 | actual_physical_agent | performance-history |
| [53-tcp-udp-performance.png](screenshots/53-tcp-udp-performance.png) | 53 | actual_physical_agent | tcp-udp-performance |
| [52-ai-before-stored.png](screenshots/52-ai-before-stored.png) | 52 | actual_physical_agent | AI v2 전 저장 응답; 미완성 impact 포함 |
| [52-ai-v2-preview.png](screenshots/52-ai-v2-preview.png) | 52 | actual_physical_agent_nonpersistent_preview | 기존 비저장 AI v2 검증; #53 자동 저장과 구분 |
| [48-wired-performance.png](screenshots/48-wired-performance.png) | 48 | actual_physical_agent | 유선 정상 기준선의 LAB 성능; Score95.12 사례 |
| [46-50-wired-history.png](screenshots/46-50-wired-history.png) | 46-50 | actual_physical_agent | 유선 기준선5건 이력 |
| [isolated-jitter-high-positive.png](screenshots/isolated-jitter-high-positive.png) | not_applicable | isolated_namespace_lab | JITTER_HIGH3건 jitter와20ms 경계; 운영 DB Measurement 아님 |

사진 속 값은 화면에서 읽기 좋게 반올림될 수 있다. CSV는 원래 정밀도를 유지한다. API Key 입력 폼을 포함하는 과거 전체화면 캡처는 패키지에서 제외하고, 실제 패널·기존 과학 차트만 선정했다. 상세 해시·해상도·원본 경로는 csv/screenshot_index.csv에 있다.
