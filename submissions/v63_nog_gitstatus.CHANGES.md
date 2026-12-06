기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md를 v41_gitstatus의 파일로 바이트 그대로 교체(문구 수정 없음). 원 번들 v41_gitstatus의 변경: submit_patch 전 git status --short && git diff 한 번. (원 CHANGES: submissions/v41_gitstatus.CHANGES.md)
이식 사유: v10 기반 번들의 그래프 도구 선언(배열 인수)이 vLLM 0.19.1 파서 정지 위험(753973). v10과 v36의 system.md는 sha256이 같아 v41_gitstatus의 system.md(sha256 d87951f2b5eed7c5a21ace57274fec95db10b1883f73adb35aaddf3b0e0136a0)를 v36 위에 얹어도 v41_gitstatus와 차이는 agent.yaml의 그래프 도구 3줄뿐이다.

diff -rq submissions/v36_nograph submissions/v63_nog_gitstatus: prompts/system.md 한 파일만 다름. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v63_nog_gitstatus.zip 3,053 B, sha256 585d003bff86e9551476f694d2feb3d03744576bca0d158b5e8b6c73f53bfa80 (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
