기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md를 v35_hygiene의 파일로 바이트 그대로 교체(문구 수정 없음). 원 번들 v35_hygiene의 변경: v12 + v14 두 줄(임시 파일 금지, 편집 거부 시 우회)을 Anti-Patterns에 추가. (원 CHANGES: submissions/v35_hygiene.CHANGES.md)
이식 사유: v10 기반 번들의 그래프 도구 선언(배열 인수)이 vLLM 0.19.1 파서 정지 위험(753973). v10과 v36의 system.md는 sha256이 같아 v35_hygiene의 system.md(sha256 67bd7c1f54aa8fcd19aece4609e78ede9604930bc1f2037cedd234b499887fff)를 v36 위에 얹어도 v35_hygiene와 차이는 agent.yaml의 그래프 도구 3줄뿐이다.

diff -rq submissions/v36_nograph submissions/v60_nog_hygiene: prompts/system.md 한 파일만 다름. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v60_nog_hygiene.zip 3,362 B, sha256 e178477026f62b74cbadc4e266ec759c06dbb926c2b1f37454c57410d0e2665a (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
