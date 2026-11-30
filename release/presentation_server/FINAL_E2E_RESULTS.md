# 실제 최종 #53 End-to-End 결과

신규1건/같은Agent·timestamp1건이었으며 기존ID21~52는보존됐다. 9Collector ok·DNSpartial1개, TShark26/Probe240·연결20/20을확인했다. L1/L2는enp1s0/carrier true/up/100Mbps/full, RX+3693/TX+6872,errors/drops증가0,interval valid다.

TCP receiver5.0659811779Mbps/target5/retransmits0/6.00253초, UDP receiver2.0012721396Mbps/target2/jitter0.0565753185ms/loss0%/0of1037/6.002486초다. 제한목표시험이지최대용량측정이아니다.

Rule NORMAL, Score100/LOW_CONFIDENCE/coverage0.95, LAB NO_VIOLATION, network-layer-v1.1의L1/L2위반미관측·L7WARNING·L5/L6미평가를구분했다. System25/Google54ms성공,Cloudflareconnection_refused/null/RCODE null이며거부발생위치는미확정이다.

ai-diagnosis-v2실제Ollama자동저장1건/58.639초/1시도/Fallback없음. 서버구성facts47개원본일치와자유서술·권고PARTIAL을구분한다. Agent HTTP58.80/전체111.80초보고는서버로그와정합하지만정확한전체시간을서버가독립계측하지는않았다. Agent독립원본파일도직접대조하지않았으며사용자보고값과DB/API를검증했다.

실제Firefox7검증항목·JS오류0·새AI호출0/GET-only. PNG11개,구형#22/#43/#45/#52호환도확인했다. Backend384/Frontend19 PASS다. 현재#53까지전체52Measurement/Rule52/AI52/Score53/sidecar1이며이숫자는개발demo데이터를포함한다. 실제주Agent는44건이고범용성능평가표본수로확대해해석하지않는다.

기능E2E는PASS, 최종기술심사는WARNING이었다. 총괄결정에따라발표·수동통제범위만조건부릴리스로승인됐고무인운영은제외된다. 상세측정은csv/final_measurement_53.csv,계층은osi_v1_1_measurement_53.csv,AI판정은ai_v2_measurement_53_evaluation.csv다.
