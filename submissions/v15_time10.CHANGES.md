기준: v10_temp10 (zip sha256 b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08, 제출 57042593, 공개 LB 0.17). 출처·라이선스는 v9_budgetfit.CHANGES.md와 NOTICE.md §7, §8을 따른다. agent.yaml, configs/sampling.yaml은 v10과 바이트 동일.
바뀐 것 한 줄 (종류: 예산): 시간 예산 8분 -> 10분 (같은 숫자가 세 곳에 있어 함께 바꿨다. 프롬프트 문구를 예산 값에 맞추는 방식은 v11_tool40과 같다).
- eval_config.yaml: `max_time_minutes: 8` -> `10`
- prompts/system.md 32행: `## Budget: 28 tool calls, 8 minutes` -> `10 minutes`
- prompts/system.md 33행: `You have at most 28 tool calls and 8 minutes` -> `10 minutes`
- 바꾸지 않은 것: 도구 상한 28, timeout_seconds 240, max_turns 80, sampling, agent.yaml.

diff -r submissions/v10_temp10 submissions/v15_time10:
  diff -r v10_temp10/eval_config.yaml v15_time10/eval_config.yaml
  4c4
  <   max_time_minutes: 8
  ---
  >   max_time_minutes: 10
  diff -r v10_temp10/prompts/system.md v15_time10/prompts/system.md
  32,33c32,33
  < ## Budget: 28 tool calls, 8 minutes
  < - You have at most 28 tool calls and 8 minutes for this task. When either runs out, ...
  ---
  > ## Budget: 28 tool calls, 10 minutes
  > - You have at most 28 tool calls and 10 minutes for this task. When either runs out, ...

zip: submissions/v15_time10.zip 3,034 B, sha256 647a6129ab2bce24d66c0a0bb949a348c2153cc044b74e87a93dc3aecb770014, md5 ba37d07e0cbbbe25233f3f221444e686 (2회 빌드 동일). check_bundle_h0211 RESULT PASS.

사용자 결정(override) 2026-10-28: AGENTS §1-6 런타임 게이트(120과제 외삽 ≤ 8.4h) 예외로 v15_time10을 1회 제출 후보로 준비한다. 근거: v10의 abv2 외삽이 이미 9.36h로 게이트 밖인데 실제 채점은 완료됐다(0.17). v11(도구 40, 외삽 10.3h) ERROR는 대기열 장애 시기(공지 747519)라 원인 미확정이다. v15 외삽은 9.7h(fable 하한 추정)이다. 위험: 12h 초과 시 제출 1회가 무점수가 된다.

런타임 추정 (하한, analysis/v15_runtime_estimate.py 로 재현):
- 방법: abv2 records.jsonl(v9·v10 각 34과제 = 68행)에서 budget_hit == "time"(8분 상한에 걸림)인 과제만 10분까지 연장된다고 가정, 나머지는 v10과 같은 궤적. 120과제 합계 = 120 × 평균 task_wall(에이전트+설정+검증) + 커널 시작 476.5 s. 기준선 평균 task_wall은 277.0 s(채점 평균 277 s)이다.
  (A) 걸린 과제가 늘어난 2분을 전부 사용 (B) 걸린 시점의 도구 호출 수가 28 미만이면 호출당 평균 시간으로 28회까지만 이어감(최대 120 s).
- 결과 (68행): 기준선(8분) 9.36h(fable 9.36h와 일치) → v15 (A) 9.84h, (B) 9.80h. 시간 상한 과제는 8개/68행.
- 결과 (v10만 34행): 기준선 9.63h → v15 (A)(B) 9.98h. 시간 상한 과제 3개(rich_3521, rich_3180, rich_3063).
- fable 하한 9.7h(10 s/호출 중도절단 외삽)와 같은 범위(9.7~10.0h). 12h까지 여유는 약 2.0~2.3h.
- 이 값은 하한이다: 시간 상한 과제만 늘렸고, 다른 과제의 궤적 변화, 숨은 120과제의 저장소·길이 분포, 공식 채점기의 시작·과제 간 오버헤드(abv2 커널은 과제 간 0 s), 서버 지연은 넣지 않았다. v11(외삽 10.3h)이 ERROR였으므로 외삽은 과소추정일 수 있다.
- §1-6 게이트(8.4h)는 기준 v10도 넘는다(9.36~9.63h). 위 override로 1회 제출 후보로만 준비한다.

해석 규칙:
- 1회 제출의 1차 목적은 12h 안에 끝나는지 확인하는 것이다.
- ERROR이면 "12h 초과 또는 시스템 오류(구분 불가)"로 기록하고 예산 증가 방향을 접는다.
- 완료되면 v14와 같은 반복 비교 대상에 넣는다(v10과 교대 각 4회 이상 LB 평균, 차 ≥ +3과제/58일 때만 GPU A/B 후보). 1회 점수로 판정하지 않는다.
- 제출 여부는 사용자가 "제출해줘"라고 할 때 reviewer가 한다. V2 채점 없음, 성능 주장 없음.
