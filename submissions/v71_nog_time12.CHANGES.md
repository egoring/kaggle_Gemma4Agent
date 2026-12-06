기준: v36_nograph (zip sha256 2143ef5985086022c96d27c6ed6d398943be269505d19d231625880a1bc8a0f7; v10에서 그래프 도구 3개 선언만 뺀 번들, LB 0.17/0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md를 따른다.
바뀐 것 (종류: eval_config): eval_config.yaml의 `max_time_minutes: 8` → `12` 1줄. 목적: 8분을 넘겨야 푸는 실행을 더 가게 하는 시험(v69의 10분보다 더 크게 풀어 준다). 근거: 가끔 푸는 과제가 이긴 편집 6건 중 5건이 330~447초에 나옴(analysis/claude_1115/budget_relief_model_out.txt).

diff -r submissions/v36_nograph submissions/v71_nog_time12:
```
4c4
<   max_time_minutes: 8
---
>   max_time_minutes: 12
```
나머지 3파일(agent.yaml, configs/sampling.yaml, prompts/system.md) sha256은 v36과 같다.

**문구 8분 유지(의도)**: prompts/system.md 32·33행의 "8 minutes"는 그대로 둔다(v69와 같은 방침). 모델은 지금과 같은 속도로 일하고 8분을 넘긴 실행만 더 가게 하려는 것이다. 하네스가 사용자 프롬프트에 채우는 시간 표기는 12 minutes가 되므로 모델은 8(system)과 12(user) 두 숫자를 본다.

하네스 시간 게이트: swegemma/context.py `elapsed_minutes > budget.time_minutes`이면 TimeoutExceeded(도구 호출 때 검사) → 12분 = 720초. 가짜 LLM 시험 결과는 docs/gemma4_작업총정리.md v71 절과 analysis/v71_local/chk_time_summary.txt 참고.

**기대·시간 위험(전달받은 보수적 계산, 모두 추정이며 측정값 아님)**: 기대 +0.23~0.72과제. 1회차 시간 초과 17~23%, 4회 완주 54~64%, 4회 규칙 통과 2.9~24.8%. 비교: 10분+34회는 1회차 시간 초과 38%, 4회 완주 37%, 통과 1.7~11.9%. 기준선 소요 약 10.5h(90% 9.9~11.2h)는 완주 기록(8분·28회 19회, v15 10분 1회)으로 좁힌 가정 포함 추정이다.

zip: submissions/v71_nog_time12.zip 3,001 B, sha256 4b0b5460e7a2a65d5f7ade99b6410532e56fe19fb6668c8c40f82fb40751ab1d, md5 0d09b8e0aac78d901acdf983bc276932 (2회 빌드 동일).

LB·V4 미측정. §1-6 런타임 관문(1.10×v10)은 통과하지 못할 수 있다(presubmit [5] WARN 예상, 제출은 탐색용 LB 한정으로 사용자 확인·override 필요). 제출 여부·순서는 사용자가 정한다.
