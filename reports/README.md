# 실험·검증 자료

CSV·JSON·스크린샷과 재현 스크립트를 보존하는 폴더입니다. 문장으로 작성한 기능 설명과 검증 보고서는 [docs/](../docs/README.md)로 모았습니다. 자료 경로는 논문의 출처 기록과 기존 분석 스크립트가 참조하므로 그대로 유지합니다.

| 자료 이름·경로 | 내용 | 설명 문서 |
|---|---|---|
| `health_score_*` | 초기 20건의 Score, v1/v1.1 비교와 정책 검증 | [Health Score](../docs/features/HEALTH_SCORE_GUIDE.md) |
| `final_tcp_udp_*`, `final_wired_baseline.csv` | 최초 13세트·유선 기준선 분석 | [최초 실측 검증](../docs/validation/FINAL_TCP_UDP_VALIDATION_SERVER.md) |
| `tcp_udp_*`, `final_tcp_udp_validation/` | 최종 28세트, 원본 전달 자료와 세션별 통계 | [보완 검증](../docs/validation/FINAL_TCP_UDP_SUPPLEMENT_SERVER.md) |
| `ai_*`, `finalize_ai_review.py` | AI 비저장 평가와 개선 전후 비교 | [AI 안정화](../docs/features/AI_DIAGNOSIS_FINALIZATION.md) |
| `network_layer_*`, `link_layer_*`, `measurement_quality_*` | 계층 분석·데이터 계약·실측 교차 검증 | [OSI 분석](../docs/features/NETWORK_LAYER_DIAGNOSIS_SERVER.md) |
| `release_*`, `final_e2e_*` | 릴리스 재현성·최종 통합 시험 증거 | [릴리스 심사](../docs/validation/FINAL_E2E_RELEASE_REVIEW_SERVER.md) |
| `historical/` | 초기 실험 보고서 원문 | [과거 기록 안내](historical/README.md) |

이름이 비슷해도 최초 13세트, 최종 28세트, 실제 유선 기준선은 서로 다른 분석 범위입니다. 실패·미평가·결측을 0이나 정상으로 바꾸지 않습니다. `140/140`은 고정 LAB 정책과 실측값의 판단 일관성이며 범용 진단 정확도가 아닙니다.

스크립트는 결과 CSV·JSON·이미지를 생성하거나 갱신할 수 있습니다. 보존된 제출 자료를 다시 만들 때는 별도 복사본에서 실행합니다. 운영 DB 덤프, 비밀 로그, `.env`, 패킷 Payload는 공개 자료에 추가하지 않습니다.
