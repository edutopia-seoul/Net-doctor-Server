# v3.0.0-demo 패키지 보관 기록

이 폴더의 JSON·CSV·파일 목록은 **2026-11-30 릴리스 패키지를 만들던 당시의 기록**입니다. 현재 Git 상태나 운영 점검 결과가 아닙니다. 기존 미추적 메타데이터를 포함해 2026-12-03에 한곳으로 모았습니다.

| 파일 | 의미 |
|---|---|
| [RELEASE_IDENTITY.json](RELEASE_IDENTITY.json) | 태그, 릴리스 Commit, 실제 배포 제품 Commit과 지원 범위 |
| [FINAL_CODE_FREEZE.json](FINAL_CODE_FREEZE.json) | 제품 소스 162개 해시와 동결 확인 |
| [FINAL_DATA_VALIDATION.json](FINAL_DATA_VALIDATION.json) | 당시 실험 자료 대조 결과 |
| [FINAL_RELEASE_PRESERVATION.json](FINAL_RELEASE_PRESERVATION.json) | 당시 데이터·미커밋 작업 보존 확인 |
| [FINAL_PACKAGE_VALIDATION.json](FINAL_PACKAGE_VALIDATION.json) | 당시 ZIP 크기·해시·무결성 검사 결과 |
| [NETDOCTOR_SERVER_FINAL_PACKAGE_MANIFEST.csv](NETDOCTOR_SERVER_FINAL_PACKAGE_MANIFEST.csv) | 동결 ZIP 내부 62개 파일의 경로와 해시 |
| [PACKAGE_FILE_LIST.txt](PACKAGE_FILE_LIST.txt) | ZIP 내부 파일 목록 |
| [PACKAGE_README.md](PACKAGE_README.md) | ZIP 제작 당시의 제출 안내 |
| [final_release_versions.json](final_release_versions.json) | 당시 확인한 도구 버전 |
| [DEPENDENCIES_BACKEND.txt](DEPENDENCIES_BACKEND.txt) | 당시 Backend 의존성 목록 |
| [verified_references.json](verified_references.json) | 당시 확인한 기술 출처 |
| [SHA256SUMS](SHA256SUMS) | ZIP과 외부 메타데이터의 검증 목록 |

`remote_push=false`, 이전 절대 경로, 당시 Branch·Commit은 역사적 기록으로 유지합니다. manifest의 루트 Markdown 경로도 **ZIP 내부 경로**이므로 현재 docs/ 구조로 치환하지 않습니다. 이전 위치는 바뀌었지만 ZIP 내용과 기존 해시는 바꾸지 않았습니다. 외부 SHA256SUMS의 ZIP 경로만 같은 폴더에서 검사하도록 조정했습니다.

로컬의 `NETDOCTOR_SERVER_FINAL_PACKAGE.zip`은 이 폴더로 옮겼으며 Git에서는 제외합니다. Git clone에는 ZIP이 없으므로 전체 `sha256sum -c SHA256SUMS`는 해당 원본 ZIP을 함께 갖고 있을 때만 통과합니다. 나머지 메타데이터는 Git으로 추적합니다. 이 ZIP은 홈에서 삭제한 B/C 통합 패키지를 다시 만든 것이 아닙니다.

이 기록의 `v3.0.0-demo` 태그와 제품 소스는 이번 정리에서 변경하지 않았습니다. 현재 문서 위치는 [프로젝트 문서 색인](../../../docs/README.md)을 따릅니다.
