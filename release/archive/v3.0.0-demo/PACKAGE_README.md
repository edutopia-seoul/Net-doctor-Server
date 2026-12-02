# NETDOCTOR_SERVER_FINAL_PACKAGE

v3.0.0-demo의대학교발표·수동통제운영용제출자료다. **장기간무인자동운영은지원하지않는다.**

## 구성

- 루트기술문서: FINAL_PROJECT_SERVER.md, RELEASE_NOTES.md, SERVER_INSTALLATION_GUIDE.md, SERVER_OPERATION_GUIDE.md, KNOWN_LIMITATIONS.md.
- release/presentation_server/: 발표용10개Markdown, csv/21파일, screenshots/16개기존검증이미지.
- release/FINAL_DATA_VALIDATION.json: 원본/DB대조집계, 세션분리, Rule140행의제한된일관성검증.
- release/FINAL_CODE_FREEZE.json, final_release_versions.json, DEPENDENCIES_BACKEND.txt: 제품소스해시·실제버전·설치재현기준.
- release/verified_references.json 및presentation_server/REFERENCES.md: 실제확인한기술출처.
- RELEASE_IDENTITY.json: ZIP생성시확정된local annotated tag와최종commit.
- PACKAGE_FILE_LIST.txt / SHA256SUMS: 압축내파일목록/파일별SHA-256. SHA256SUMS는자신을해시하지않는다.

ZIP은제품소스/Git저장소/DBdump/Agent전체rawJSON/.env/API Key/비밀번호/개인논문/모델/PCAP를포함하지않는다. 설치에는검증된소스checkout과별도로관리하는환경값이필요하다. 태그는로컬생성이며아직원격push하지않았으므로GitHub에해당tag가있다고가정하지않는다.

## 검증

별도빈폴더에압축을풀고다음을수행한다.

```bash
sha256sum -c SHA256SUMS
```

전체ZIP의SHA-256은외부release/SHA256SUMS를확인한다. 압축내부해시는전송/파일무결성근거이며진단정확도나실험의통계적일반화를뜻하지않는다. null·측정실패·작은표본·미평가·세션차이를해설과CSV에보존했다. 140/140을범용진단정확도100%라고발표하지않는다.
