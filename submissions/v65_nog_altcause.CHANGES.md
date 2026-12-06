기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md를 v43_altcause의 파일로 바이트 그대로 교체(문구 수정 없음). 원 번들 v43_altcause의 변경: 테스트가 계속 실패하면 다른 원인 하나를 말하고 편집 변경. (원 CHANGES: submissions/v43_altcause.CHANGES.md)
이식 사유: v10 기반 번들의 그래프 도구 선언(배열 인수)이 vLLM 0.19.1 파서 정지 위험(753973). v10과 v36의 system.md는 sha256이 같아 v43_altcause의 system.md(sha256 d8c239d69022f1f3c6d326766eba9f2af9640e65f0638ccbd9cab7f1e77c03e5)를 v36 위에 얹어도 v43_altcause와 차이는 agent.yaml의 그래프 도구 3줄뿐이다.

diff -rq submissions/v36_nograph submissions/v65_nog_altcause: prompts/system.md 한 파일만 다름. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v65_nog_altcause.zip 3,100 B, sha256 947b164a8dddeeb770c64912140b3bc2e7c0961b4a67471464d821fe4f52340f (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
