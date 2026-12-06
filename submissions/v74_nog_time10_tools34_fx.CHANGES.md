기준: v70_nog_time10_tools34 (v36_nograph + eval_config max_tool_calls 34, max_time_minutes 10). eval_config는 240/34/10/80 그대로.
바뀐 것 (종류: 프롬프트 2줄 + 기준 번들이 이미 바꾼 eval_config): prompts/system.md만. v73과 같은 프롬프트 변경.
**§3.5 override (사용자 결정 2026-11-19)**: 한 번들에서 eval_config(기준 번들에서 물려받음)와 프롬프트 두 줄을 함께 바꾸므로 탐색용이다. 목적: fast exit로 v70(34.7~35.6% 12h 초과 위험, timeout_risk.py)의 시간 위험을 낮추는 것(상한 3.3~3.6%).

diff -r submissions/v70_nog_time10_tools34 submissions/v74_nog_time10_tools34_fx:
```
diff -r v70_nog_time10_tools34/prompts/system.md v74_nog_time10_tools34_fx/prompts/system.md
30c30
<   3. Output a short summary of the fix to end the session.
---
>   3. Then reply with the single word "Done" and nothing else. Do not summarize; the reply ends the session.
33a34
> - If a tool reply says the tool call budget is exhausted, stop investigating: call `submit_patch` once right away (it does not count against the budget), then reply "Done".
```
나머지 파일은 v70과 바이트 동일. prompts/system.md는 v73과 바이트 동일. 예산 문구 "28 tool calls, 8 minutes" 그대로.

GPU 시험은 v73(compare_v73fx)로만 한다. 프롬프트 변경이 같으므로 그 결과를 v74에 그대로 적용한다(따로 재지 않음). LB 미제출.
zip: submissions/v74_nog_time10_tools34_fx.zip 3,096 B, sha256 082ff90762f2e8d33cbfc6570edff1a55e1935df7a2ee940a7d67baebe9efe28 (2회 빌드 동일).
