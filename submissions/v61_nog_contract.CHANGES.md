기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md를 v38_contract의 파일로 바이트 그대로 교체(문구 수정 없음). 원 번들 v38_contract의 변경: 첫 편집 전에 이슈에 인용된 정확한 이름을 한 줄로 나열. (원 CHANGES: submissions/v38_contract.CHANGES.md)
이식 사유: v10 기반 번들의 그래프 도구 선언(배열 인수)이 vLLM 0.19.1 파서 정지 위험(753973). v10과 v36의 system.md는 sha256이 같아 v38_contract의 system.md(sha256 327b02ee601cac76f7b2b3af0708c9dda3979698ceebe5cc1659134e69bf6e10)를 v36 위에 얹어도 v38_contract와 차이는 agent.yaml의 그래프 도구 3줄뿐이다.

diff -rq submissions/v36_nograph submissions/v61_nog_contract: prompts/system.md 한 파일만 다름. agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v61_nog_contract.zip 3,085 B, sha256 8e6a63bb3f5a4de189b1db850a524c0e3757a26305988bc721857f053c208794 (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
