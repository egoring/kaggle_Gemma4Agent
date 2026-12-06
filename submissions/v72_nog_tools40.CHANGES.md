기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: eval_config): eval_config.yaml의 `max_tool_calls: 28` → `40` 1줄. 목적: 도구 상한을 풀면 풀리는 과제가 있는지 보는 탐색용 LB 제출(v68은 34, 이 번들은 40). 시간 관문(§1-6)은 탐색용 제출에 한해 푸는 것이며, 제출할 때 사용자에게 override를 확인받는다.

diff -r submissions/v36_nograph submissions/v72_nog_tools40:
```
3c3
<   max_tool_calls: 28
---
>   max_tool_calls: 40
```
나머지 3파일(agent.yaml, configs/sampling.yaml, prompts/system.md) sha256은 v36과 같다.

**시스템 프롬프트 28 문구 유지(의도)**: prompts/system.md의 "at most 28 tool calls, 8 minutes"는 그대로 둔다(v68과 같은 방침). 하네스가 사용자 프롬프트에 채우는 "Tool calls allowance"만 40이 되므로 모델은 28(system)과 40(user) 두 숫자를 본다. 하네스는 40회까지 받고 41번째부터 BudgetExceeded로 거부한다(가짜 LLM 시험: analysis/v72_local/chk_summary.txt, chk_trace_summary.txt). 시간 상한은 480초(8분) 그대로다.

근거:
- v71 12분 테스트(t_3edebc7a)에서 미해결 12실행이 끝난 방식: 도구 28회 상한 6건, 12분 상한 0건.
- 공개 노트북 bliverrigpdoge "LB 0.22 | 3 tweaks, 40 tool calls"는 도구 40회 + 8분으로 채점을 완주했다(temperature 0.2라 우리 설정과 다름).
- 우리 v11(40회)의 ERROR 원인은 Kaggle 시스템 오류였다(12h 초과 사례가 아님).

시간 위험(추정, 실측 없음): 기준선보다 총 시간이 약 +0.9h. 12h 한도에 닿을 수 있어 탐색용 LB 제출로만 쓴다. presubmit [5]는 WARN이 날 수 있다(max_tool_calls 40 > v10 28).

zip: submissions/v72_nog_tools40.zip 2,999 B, sha256 d3973ebeead8adda2ab223c4f7d2ef898bfe65af5deed6d522a7d8dbb8008536 (2회 빌드 동일: True).

LB·V4 미측정. 제출 여부는 v68 GPU 테스트(t_dfb92c2a) 결과를 보고 사용자가 정한다.
