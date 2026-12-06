기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: 프롬프트): prompts/system.md 의 `## Core Objective` 절과 `## Workflow` 사이에 `## Run It, Don't Simulate It` 절(7줄 + 빈 줄)을 삽입. 나머지 3파일은 v10과 바이트 동일.

설계: ~/.hermes/profiles/reviewer-bot/outbox/gemma4_actbatch/design.md (t_15c48e1d). 점검: docs/actbatch_check.md. GPU push·LB 제출은 사용자 지시로 하지 않음(2026-11-04, "설계랑 준비까지만"), 제출 노트북 push 안 함.

diff -r submissions/v10_temp10 submissions/v31_act:
  prompts/system.md: 6행 앞에 8줄 삽입 (5a6,13), 삭제 0

zip: submissions/v31_act.zip 3,311 B, sha256 de12ef278253c217ecf20102b4f280a0042827a9b17d2d308e69c4c7ea4d36d9, md5 e2ca628e0cbb0fa248a721a92ace52b4
