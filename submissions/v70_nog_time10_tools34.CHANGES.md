기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: eval_config 2줄, §3.5 예외 — 사용자 결정(override) 2026-11-17, 탐색용): eval_config.yaml의 `max_tool_calls: 28` → `34`, `max_time_minutes: 8` → `10`. v68(도구 34)과 v69(시간 10)를 한 번들에 합친 것이다. §1-6 시간 관문도 탐색용 LB 제출에 한해 적용하지 않는다(사용자 결정). GPU 런타임 측정은 하지 않는다. 1회차가 'Notebook Timeout'이면 이 후보를 끝낸다.

diff -r submissions/v36_nograph submissions/v70_nog_time10_tools34:
```
3,4c3,4
<   max_tool_calls: 28
<   max_time_minutes: 8
---
>   max_tool_calls: 34
>   max_time_minutes: 10
```
나머지 3파일(agent.yaml, configs/sampling.yaml, prompts/system.md) sha256은 v36과 같다.

**문구 28 calls / 8 minutes 유지(의도)**: prompts/system.md의 "28 tool calls, 8 minutes" 문구는 그대로 둔다(v68·v69와 같은 방침). 하네스가 사용자 프롬프트에 채우는 표기는 34 calls / 10 minutes가 되므로 모델은 28/8(system)과 34/10(user) 두 숫자를 본다.

기대치: +0.20~0.65과제(추정, analysis/claude_1115/budget_relief_model_out.txt). 시간 위험: 기준선의 1.10~1.13배(추정)이고, 기준선이 10.2h 이하여야 12h 안에 든다(추정, 기준선 실측값 없음). 12h를 넘기면 전체가 실패한다. 완주 선례가 없다.

하네스 게이트: swegemma/context.py `elapsed_minutes > budget.time_minutes`이면 TimeoutExceeded(도구 호출 때 검사), 도구 호출 수는 `Tool call budget exhausted (34 calls)`로 35번째부터 거부. 가짜 LLM 시험 결과는 docs/gemma4_작업총정리.md v70 절과 analysis/v70_local/ 참고.

zip: submissions/v70_nog_time10_tools34.zip 3,001 B, sha256 1d51846aa8d4c658df144f965567754e85690357405be1292b0a82a13a8fb7a7, md5 8bf95828989ead25cea749f6fca012df (2회 빌드 동일).

LB·V4 미측정. §1-6 런타임 관문(1.10×v10)은 통과하지 못할 수 있다(presubmit [5] WARN 예상, 제출 시 사용자 override 필요). 제출 여부·순서는 사용자가 정한다.
