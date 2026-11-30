# 저장 자료 기반 발표 시연 — 새 측정·추론 없음

1. 발표전담당자가서비스/DB/모델목록/NTP/접근정책을확인한다. 재시작이필요하다면별도운영판단으로처리한다. 기존#53을선택하고API Key설정을접는다.
2. Overview에서Score100과LOW_CONFIDENCE를같이설명한다. 만점이모든항목정상이라는뜻이아님을먼저말한다.
3. Detail에서DNS System/Google성공·Cloudflare전송거부/null을보여준다. DNS RCODE REFUSED나ISP장애로단정하지않는다. TShark26과Probe240/연결20/20의범위차이를설명한다.
4. Performance에서target/sender/receiver·약6초·UDP1037패킷·지터/손실과LAB NO_VIOLATION을보여준다. 최대대역폭이라고설명하지않는다.
5. OSI에서L1/L2실제counter와L7경고, L5/L6미평가를보여준다. 계층관측과장애위치를분리한다.
6. AI에서저장된v2/Ollama출처·facts/판정/가설/권고/한계를보여준다. 신규AI버튼은누르지않는다. PARTIAL설명도숨기지않는다.
7. History와CSV로최초4조건20건/Score비교/유선5건/격리28세트를소개한다. namespace실험을물리망장애라고말하지않는다. 140/140은정책일관성이고일반정확도가아니다.
8. 마무리로서버멱등성·전체deadline·restart=no때문에무인운영은지원하지않는다고설명한다. 새POST/부하시험/AI재생성으로시연내용을즉흥변경하지않는다.

접속이안되면원인확인없이방화벽을끄거나장비를재부팅하지말고검증된PNG/CSV로전환한다. Agent표시는heartbeat가아닌마지막수신기준이므로오래된데이터의“최근수신없음”을조작하지않는다. 백업/중지는 ../../SERVER_OPERATION_GUIDE.md를따른다.
