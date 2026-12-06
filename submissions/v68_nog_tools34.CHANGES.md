기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: eval_config): eval_config.yaml의 `max_tool_calls: 28` → `34` 1줄. 목적: 12h 시간 관문(§1-6)을 탐색용 LB 제출에 한해 푼 시험(도구 상한 +6, 시간 +3~11% 추정, 총 10.3~11.1h; analysis/claude_1115/tool_cap_projection_out.txt). 기대 +0.1~0.4과제(추정).

diff -r submissions/v36_nograph submissions/v68_nog_tools34:
```
3c3
<   max_tool_calls: 28
---
>   max_tool_calls: 34
```
나머지 3파일(agent.yaml, configs/sampling.yaml, prompts/system.md) sha256은 v36과 같다.

**시스템 프롬프트 28 문구 유지(의도)**: prompts/system.md의 "at most 28 tool calls"(32·33행)는 그대로 둔다. 28번째 호출까지의 지시가 v36과 같다. 하네스가 사용자 프롬프트에 채우는 "Tool calls allowance"는 34가 되므로 모델은 28(system)과 34(user) 두 숫자를 본다(v26_tools34와 같은 구조; 작업총정리 v26 절 참고). 하네스는 34회까지 받고 35번째부터 BudgetExceeded로 거부한다(가짜 LLM 시험: analysis/v68_local/chk_trace_summary.txt).

zip: submissions/v68_nog_tools34.zip 3,000 B, sha256 f839d7288415b9619e63d5bb7170971a452fb567a88f171feef94cef7982e613 (2회 빌드 동일: True).

LB·V4 미측정. §1-6 런타임 관문(1.10×v10)은 이 번들이 통과하지 못할 수 있다(presubmit [5] WARN 예상). 제출 여부는 v65 시리즈가 멈춘 뒤 사용자가 정한다.
