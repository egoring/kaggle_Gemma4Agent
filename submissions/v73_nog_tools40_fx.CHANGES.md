기준: v72_nog_tools40 (zip sha256 d3973ebeead8adda2ab223c4f7d2ef898bfe65af5deed6d522a7d8dbb8008536; v36_nograph + eval_config max_tool_calls 28→40). eval_config는 240/40/8/80 그대로.
바뀐 것 (종류: 프롬프트 2줄 + 기준 번들이 이미 바꾼 eval_config): prompts/system.md만.
**§3.5 override (사용자 결정 2026-11-19)**: 한 번들에서 eval_config(기준 번들에서 물려받음)와 프롬프트 두 줄을 함께 바꾸므로 탐색용이다. 목적: fast exit로 도구 40회 번들의 12h 초과 위험을 낮추는 것(줄일 수 있는 시간은 총 시간의 3.3~3.6%, 상한; analysis/claude_1115/exit_overhead_out.txt).

diff -r submissions/v72_nog_tools40 submissions/v73_nog_tools40_fx:
```
diff -r v72_nog_tools40/prompts/system.md v73_nog_tools40_fx/prompts/system.md
30c30
<   3. Output a short summary of the fix to end the session.
---
>   3. Then reply with the single word "Done" and nothing else. Do not summarize; the reply ends the session.
33a34
> - If a tool reply says the tool call budget is exhausted, stop investigating: call `submit_patch` once right away (it does not count against the budget), then reply "Done".
```
나머지 파일(agent.yaml, configs/sampling.yaml, eval_config.yaml)은 v72와 바이트 동일. 예산 문구 "28 tool calls, 8 minutes"는 v70·v72와 같게 그대로 둔다.

하네스 근거(swegemma 0.2.11): agent_runner.py 854~863행 패치를 낸 뒤 글로 된 답이 한 번 나오면 세션 종료; tools/execution.py 76행 submit_patch는 count_tool_call=False라 예산이 끝난 뒤에도 호출 가능.

검증: analysis/v73fx_local/(가짜 LLM, 점수 아님), GPU 시험 compare_v73fx(카드 t_e4cd2af5), 판정 analysis/v73fx_verdict.py(사전 등록). LB 미제출.
zip: submissions/v73_nog_tools40_fx.zip 3,094 B, sha256 ad1439dbb09509dc79d28cae661eb530f1d5025d58c31bcc5620a4a81636387b (2회 빌드 동일).
