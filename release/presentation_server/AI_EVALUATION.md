# AI 평가 — 서버 사실과 자유 서술을 분리

최종 모델은 qwen3.5:4b-q4_K_M, policy ai-diagnosis-v2/prompt ai-evidence-v2다. 기존12대표사례 중 Ollama설명채택10·결정론적Fallback2(#26/LOSS-01)였다. 마지막후보 JSON/문장완결/참조ID존재는각12 PASS지만 자유서술사실8 PASS/4 PARTIAL,권고5 PASS/6 PARTIAL/1 FAIL이다. FAIL인미수집UDP재전송권고는검증에서차단됐고Ollama성공으로세지않았다. 일부채택된문장에도인용/권고초점의PARTIAL이남는다.

모든가설이유보돼원인규명정확도를측정한시험은아니다. 원래선정사례의응답시간중앙45.505초/범위25.491~66.753초는당시캐시·부하조건의기록이며이전대비속도개선율이아니다. 최종검증기보완후같은실제원문을재검증한사례와새추론을구분한기존평가를보존했다.

이전32자문장제한·context4096소진은실제잘림원인이었다. v2는내부출력을단순화하고8192context/420출력/최대2회120초·종료사유검사와Fallback을사용한다. 복잡한Schema문제의내부원인을특정Ollama버그라고확정하지않는다.

#53은새실제업로드에서Ollama1회58.639초/available true/자동sidecar저장/Fallback없음이다. 서버facts47개와실제원본metric의일치는PASS, 자유서술과권고는PARTIAL이다. “연결상태정상”은참조범위보다넓고,클라우드DNS점검은모호하지만위험한설정변경제안은없다. impact는서버의한계문구이며LLM사용자영향예측정확도가아니다.

csv/ai_v2_representative_evaluation.csv, ai_before_after_comparison.csv, ai_v2_measurement_53_evaluation.csv를사용한다. #52 before는과거저장AI, after는비저장preview, #53은실제자동저장AI이므로같은생성결과로혼동하지않는다. 이번패키지제작에서는추론을수행하지않았다.
