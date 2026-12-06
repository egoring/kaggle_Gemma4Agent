기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 도구 선언): agent.yaml에서 그래프 도구 3개(get_code_neighbors, search_similar_code, get_code_subgraph) 선언 제거(하네스 Code Intelligence 절 제거 목적). 프롬프트 불변(12행 그래프 도구 금지 문구 유지). 나머지 3파일은 v10과 바이트 동일.

diff -r submissions/v10_temp10 submissions/v36_nograph: agent.yaml 11,13d (−3줄, 삭제만)

zip: submissions/v36_nograph.zip 2,999 B, sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7, md5 8e15d94dd0792a2456bf1b7ebaf69cae (2회 빌드 동일).

제출 여부는 사용자가 정한다.
