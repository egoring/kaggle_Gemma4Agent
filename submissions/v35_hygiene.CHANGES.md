기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): 프롬프트 Anti-Patterns에 v12(임시 파일 금지)·v14(편집 거부 시 우회) 두 줄을 함께 추가. 두 줄은 각각 단독으로 LB 0.17(57138844, 57846166). prompts/system.md 39행 다음에 v12_noscratch 40행, v14_editfallback 40행을 바이트 그대로 삽입(순서 v12, v14). 나머지 3파일은 v10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v35_hygiene: prompts/system.md 39a40,41 (+2줄, 삭제 0).

zip: submissions/v35_hygiene.zip 3,394 B, sha256 6a296a4754c0018f5843cbc1be7f6fc8079ef872e1e679a42b9ff777fa9745e0, md5 83caeecb9c49dc3206af97c2466b2ed4 (2회 빌드 동일).

두 줄을 묶은 조합은 LB 미측정. 제출 여부는 사용자가 정한다.
