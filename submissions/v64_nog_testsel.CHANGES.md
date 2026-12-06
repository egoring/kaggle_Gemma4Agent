기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md를 v42_testsel의 파일로 바이트 그대로 교체(문구 수정 없음). 원 번들 v42_testsel의 변경: 바꾼 함수의 테스트를 git grep으로 찾아 -k로 실행. (원 CHANGES: submissions/v42_testsel.CHANGES.md)
이식 사유: v10 기반 번들의 그래프 도구 선언(배열 인수)이 vLLM 0.19.1 파서 정지 위험(753973). v10과 v36의 system.md는 sha256이 같아 v42_testsel의 system.md(sha256 1c1efe13ee011658c01d34f7b1b0c75ea53165ab42df620440d562f0a7f7beee)를 v36 위에 얹어도 v42_testsel와 차이는 agent.yaml의 그래프 도구 3줄뿐이다.

diff -rq submissions/v36_nograph submissions/v64_nog_testsel: prompts/system.md 한 파일만 다름. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v64_nog_testsel.zip 3,106 B, sha256 f471f58d4c99107a9ef5484a76e3cc4aae9d00d7dfe719b31dfee88f095d07f7 (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
