기준: v71_nog_time12 (zip sha256 4b0b5460e7a2a65d5f7ade99b6410532e56fe19fb6668c8c40f82fb40751ab1d; v36_nograph + eval_config max_time_minutes 8→12). eval_config는 240/28/12/80 그대로.
바뀐 것 (종류: 프롬프트 2줄 + 기준 번들이 이미 바꾼 eval_config): prompts/system.md만. v73_nog_tools40_fx와 같은 두 줄(prompts/system.md는 v73과 바이트 동일).
**§3.5 override (사용자 결정 2026-11-19)**: 한 번들에서 eval_config(기준 번들에서 물려받음)와 프롬프트 두 줄을 함께 바꾸므로 탐색용이다. 목적: fast exit로 12분 번들의 12h 초과 위험을 낮추는 것(timeout_risk.py 추정: 첫 제출 시간 초과 15~33% → 4~11%, fast exit ×0.965 가정; 효과는 compare_v73fx 결과를 그대로 적용).

diff -r submissions/v71_nog_time12 submissions/v76_nog_time12_fx:
```
diff -r v71_nog_time12/prompts/system.md v76_nog_time12_fx/prompts/system.md
30c30
<   3. Output a short summary of the fix to end the session.
---
>   3. Then reply with the single word "Done" and nothing else. Do not summarize; the reply ends the session.
33a34
> - If a tool reply says the tool call budget is exhausted, stop investigating: call `submit_patch` once right away (it does not count against the budget), then reply "Done".
```
나머지 파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v71과 바이트 동일.
zip: submissions/v76_nog_time12_fx.zip 3,096 B, sha256 e54777b7ca9707bcc94cd68eab1a5beb2d88ade940ec03bfc1e7e3592c0f5013, md5 81a6da598950dced672c2e3d8463d4ab (2회 빌드 동일). LB·V4 미측정, 제출 안 함.
