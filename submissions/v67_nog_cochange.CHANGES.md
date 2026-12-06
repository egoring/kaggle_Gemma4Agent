기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: 프롬프트): prompts/system.md에 "같이 바뀐 파일" 확인 규칙 추가. 17행(`- For documentation code tasks ...`) 바로 뒤에 3줄 추가(첫 소스 수정 직후 `git log --first-parent -m --full-diff -n 30 --name-only --format= -- PATH | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10`를 1회 실행, 목록 파일 중 같은 동작의 나머지 절반이 있으면 맞춰 고침, 다른 이유로는 고치지 않음). 원래 36행(Budget의 `After your edit: ...`) 1줄 수정(실제 위치 39행): "the changed-together check above (one call), then" 삽입. 그 외 줄 변경 0.
근거: analysis/claude_1115/README.md, cochange_out.txt (kanban t_849d84ca). 저장소 이력만 쓰므로 비공개 저장소에도 그대로 적용된다.

diff -rq submissions/v36_nograph submissions/v67_nog_cochange: prompts/system.md 한 파일만 다름(+3줄, 1줄 변경). agent.yaml·eval_config.yaml·configs/sampling.yaml은 v36과 바이트 동일. system.md 중괄호 0개.

zip: submissions/v67_nog_cochange.zip 3,281 B, sha256 c573b95ade5c89e8027c2eeb71dd705be35a6976c7cf80f458914241ea666dc3 (2회 빌드 동일: True).

LB·V4 미측정, 제출 여부는 사용자가 정한다.
