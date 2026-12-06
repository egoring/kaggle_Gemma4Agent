기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 한 줄 (종류: 프롬프트): prompts/system.md 읽기 규칙 (a) (10행 1줄 → 4줄: read_file에 start_line·end_line 필수, 80줄 이하, 읽은 뒤 NOTE 한 줄) + `## Context` 절 (b) (`## Budget` 줄 바로 앞에 추가: 요약이 도구 출력을 버린다는 설명, 요약 뒤 재읽기 금지). 나머지 3파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v10과 바이트 동일.

설계: reviewer 설계 카드 t_d0d8065b (~/.hermes/profiles/reviewer-bot/outbox/gemma4_v22_ctx/design.md). 문구는 설계 그대로.

diff -r submissions/v10_temp10 submissions/v22_ctx: 다른 파일 prompts/system.md 하나, 추가 8줄 / 삭제 1줄.

zip: submissions/v22_ctx.zip 3,423 B, sha256 14914199aa0ecacc82c2a9eaa40e9a11759a27e1c7da7145d3b033552a6cc463, md5 67b5628630d9b0a4dca312397fe4def0.

용도: GPU 비교(kernels/compare_v22, v10_temp10 대 v22_ctx 11과제)의 기전 판정(analysis/ctx_summary.py)을 통과하면 LB 2회 후보. 성능 주장 없음. 제출 여부는 사용자가 정한다.
