기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: eval_config): eval_config.yaml의 `max_time_minutes: 8` → `10` 1줄. 목적: 8분을 넘겨야 푸는 실행을 더 가게 하는 시험(가끔 푸는 과제가 이긴 편집 6건 중 5건이 330~447초에 나옴: analysis/claude_1115/budget_relief_model_out.txt; 공개 측정 "Solved, but How Late?"에서 8분 39.4% → 10분 40.8%). 기대 +0~0.5과제(추정). 4회 규칙 통과 확률 3~16%(리뷰 추정).

diff -r submissions/v36_nograph submissions/v69_nog_time10:
```
4c4
<   max_time_minutes: 8
---
>   max_time_minutes: 10
```
나머지 3파일(agent.yaml, configs/sampling.yaml, prompts/system.md) sha256은 v36과 같다.

**문구 8분 유지(의도)**: prompts/system.md 32·33행의 "8 minutes"는 그대로 둔다. 모델은 지금과 같은 속도로 일하고, 8분을 넘긴 실행만 더 가게 하려는 것이다. 하네스가 사용자 프롬프트에 채우는 시간 표기는 10 minutes가 되므로 모델은 8(system)과 10(user) 두 숫자를 본다. **v15_time10과의 차이**: v15는 v10 기반이고 system 문구도 10분으로 바꿨다(문구+상한 동시 변경). v69는 문구를 두고 상한만 올린다.

하네스 시간 게이트: swegemma/context.py `elapsed_minutes > budget.time_minutes`이면 TimeoutExceeded(도구 호출 때 검사). 가짜 LLM 지연 시험 결과는 docs/gemma4_작업총정리.md v69 절과 analysis/v69_local/chk_time_summary.txt 참고.

zip: submissions/v69_nog_time10.zip 3,001 B, sha256 238f83bc7c9c44f4d05937034c714fc75495c54e2f2ac45f0834caf8b8f4af01, md5 b3ce39f45da3615d6344b109f095c49c (2회 빌드 동일).

LB·V4 미측정. §1-6 런타임 관문(1.10×v10)은 통과하지 못할 수 있다(presubmit [5] WARN 예상, 제출 시 사용자 override 필요). 제출 여부·순서는 사용자가 정한다.
