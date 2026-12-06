# v28_reviewtool 준비 확인: P1~P7 (t_e4478a4c, CPU·로컬만, GPU 0, Kaggle push 없음, 대회 제출 없음)

설계: `~/.hermes/profiles/reviewer-bot/outbox/gemma4_v28_reviewtool/design.md` (t_9982abfd). 사전 조사: `docs/l1_harness_check.md`(Q1~Q9).
사용자 지시(reviewer-bot 코멘트 2026-11-04): GPU push·LB 제출 중지. 이 카드는 CPU 준비만이다.

## 0. 방법

- 환경·방식은 l1_harness_check §0과 같다: `.venv_h0211`(swegemma 0.2.11, adk_submission 0.2.13, google-adk 1.36.1), **실제** `run_agent_sandbox`·`compile_submission`·ADK Runner·nudge 루프·플러그인·git diff 대체 경로. 바꾼 것은 모델(스크립트 응답 로컬 서버)과 도커(FakeDocker, 고정 diff)뿐이다. `patch_bytes=101`은 FakeDocker의 가짜 diff다(제출 경로 도달 여부만 본다).
- **번들은 수정하지 않은 실제 `submissions/v28_reviewtool/`**를 컴파일해 쓴다(프롬프트에 표식을 넣지 않음). 가짜 서버는 시스템 문구(`You are a senior reviewer` / `You are an expert autonomous software engineer`)로 에이전트를 구분한다(`fake_llm.py`에 `detect` 인자 추가; 기본값 None이라 기존 시나리오 지문 불변 — q1_render, q4_A_calls_submit, q5_tool_budget_shared, q9_agenttool_basic, q9_child_context_400, q6c_post_first_cross 지문이 이전 로그와 같음 확인).
- 코드: `analysis/l1_probe/v28_probe.py`(시나리오 8개), `show_v28.py`(요청 순서 보기), `show_atif.py`. 재현: `.venv_h0211/bin/python analysis/l1_probe/v28_probe.py all` (약 2분). 로그: `analysis/l1_probe/logs/v28_<시나리오>.run{1,2}.json`(+ `.trace.json`, `.atif.json`), 요약 `v28_summary.json`, `v28_run_all.out`.
- **지문 = 요청 로그·세션 상태·에러·도커 명령·하네스 로그 전체의 sha256. 새 프로세스 2회 실행이 8개 시나리오 모두 같다** (`ALL IDENTICAL: True`).
- 판정에 쓰지 않는다. 동작 확인 전용.

## 1. P1~P7 한 줄 답

| P | 질문 | 답 |
|---|---|---|
| P1 | reviewer 안의 submit_patch가 과제를 끝내는가 | **끝낸다.** reviewer가 submit_patch를 부른 뒤 **부모 LLM 호출은 0회**(총 요청 6건 = 부모 2 + reviewer 4), nudge 0, agent_error 없음. 설계는 성립한다. |
| P2 | 루트가 submit_patch를 부르면 / reviewer를 안 부르면 | 루트의 submit_patch는 `Tool 'submit_patch' not found` 오류 dict를 받고 계속(루프 없음). reviewer를 끝까지 안 부르면 **nudge 3회 후 종료**하고 git diff 대체 경로가 작업 트리 변경을 패치로 잡는다(편집이 있으면 점수 손실 없음). |
| P3 | reviewer 입력 | system instruction에 `{problem_description}`(이슈 전문)이 렌더링되고, 유일한 user 메시지가 부모가 넘긴 request 문자열이다. 부모의 예산·작업 트리·규칙 섹션은 안 보인다. `{hints}`는 reviewer.md에 없어 안 보인다. |
| P4 | reviewer 문맥 32k 초과 | 오류 dict(`ContextWindowExceededError`)가 부모에게 돌아오고 **재시도 없이** 호출이 끝난다. skip_summarization=true라 부모는 곧바로 nudge를 받는다. 루트가 다시 부르면 새 문맥으로 성공, 포기하면 git diff 대체 채점이 패치를 잡는다. |
| P5 | 예산 합산·경고 | reviewer의 도구 호출은 **28회 예산에 합산**된다(부모 15 + reviewer 13 = 28, 다음 호출은 BudgetExceeded). `budget_warning`은 reviewer의 도구 결과에도 붙는다(18/28부터). submit_patch는 예산이 소진돼도 성공한다. |
| P6 | 컴파일 트리 | check_bundle·check_bundle_h0211(루트가 LlmAgent라 **수정 없이** 동작)·presubmit 항목 1~5·8 PASS. 트리는 아래 §3. |
| P7 | 로컬 e4b 2과제 | 파싱 오류 0, **reviewer 호출 2/2**, reviewer 안 submit_patch 2/2로 제출, 하네스 오류 0. §4. (판정 불가: e4b) |

## 2. P1~P5 상세 (시나리오 = 2회 지문 동일)

| 시나리오 | 지문(12자, run1=run2) | LLM 요청 | 관찰 |
|---|---|---|---|
| p1_reviewer_submits | a0fcf599b493 | 6 | 부모: write_file → reviewer(request). reviewer: git diff → write_file → submit_patch(patch_size 101) → 텍스트. **그 뒤 부모 요청 없음**(skip_summarization=true + patch_submitted로 하네스 루프 종료). agent_error None, 패치 101B. |
| p1b_reviewer_no_submit | ec589bd17606 | 7 | reviewer가 submit 없이 텍스트로 끝나면 부모는 nudge를 3회 받는다(`nudge 1/3..3/3`, 부모 LLM 3회 추가). 그 뒤 git diff 대체 경로로 패치 101B, agent_error None. nudge 문구는 "call submit_patch"라 루트가 할 수 없는 일을 안내한다(system.md가 reviewer를 안내). |
| p2a_root_calls_submit | 3d975e1daee9 | 6 | 루트가 submit_patch → `{"status":"error","error_type":"ValueError","error":"Tool 'submit_patch' not found.\nAvailable tools: run_command, read_file, edit_file, write_file, get_status, get_code_neighbors, search_similar_code, get_code_subgraph, reviewer ..."}`. 루트는 같은 턴에서 계속해 reviewer를 불렀고 제출됨. 하네스 WARNING 1줄. |
| p2b_root_never_reviewer | 375c0ac9f229 | 5 | 루트가 편집 후 텍스트만: **nudge 3회**(`Reached maximum continuation nudges (3)`) 뒤 종료, 패치 101B는 git diff 대체 경로(`git add -N .` + `git diff --binary`), agent_error None. |
| p2c_reviewer_after_nudge | 2a496e901437 | 6 | 첫 nudge 1회 뒤 reviewer 호출 → 제출. 부모 LLM 호출 추가 없음. |
| p4a_ctx400_root_retries | af6426bf53f3 | 9 | 가짜 서버가 vLLM식 400(에뮬레이션)을 반환 → 부모에게 `{"status":"error","error_type":"ContextWindowExceededError",...}`(하네스 WARNING `Tool 'reviewer' raised ContextWindowExceededError`), reviewer 요청은 1건만 소비(재시도 없음). 부모는 nudge 2회 뒤 reviewer를 다시 불러 성공 제출. |
| p4b_ctx400_root_gives_up | 1cddd0f0474c | 7 | 같은 오류 후 루트가 재호출하지 않음 → nudge 3회 → git diff 대체 경로로 패치 101B, agent_error None. |
| p5_budget_shared | cf2e817d767f | 32 | 예산 28: 부모 write_file+run_command 14 = 15회, reviewer run_command 13회에서 소진, 14번째는 `{"status":"error","error_type":"BudgetExceeded","error_message":"Tool call budget exhausted (28 calls)"}`. reviewer의 `r2`(18/28 사용)부터 도구 결과에 `"budget_warning": "Only 10 tool call(s) remaining (18/28 used). Finalize your edits and call submit_patch soon."`가 붙는다(부모 도구 결과에는 경고가 없다: 부모 호출은 15/28까지였다). reviewer 호출 자체는 미집계. submit_patch는 소진 뒤에도 성공(patch_size 101). |

한계(그대로): 실제 모델·vLLM·도커가 아니다. 컨텍스트 초과 400은 에뮬레이션이다(실제 vLLM 문구 확인 불가). 모델이 오류 뒤 같은 호출을 반복하는지는 모델 몫이다.

**설계에 영향 있는 사실 (reviewer-bot 판단용, 고치지 않았다)**
1. 부모의 하네스 초기 프롬프트("Call submit_patch only after ...", nudge 문구 "call submit_patch ...")는 v28에서도 그대로다. system.md는 reviewer를 안내하지만 하네스 문구가 상충한다. P2a에서 루트는 오류 dict를 받고도 reviewer를 불러 복구했다(가짜 모델의 행동이라 실제 모델 행동은 모른다).
2. reviewer가 submit하지 못하면(문맥 초과·예산 소진 등) 부모는 **nudge 3회(= 최대 3번의 부모 LLM 호출)** 를 더 쓴 뒤 git diff 대체 경로로 간다(P1b/P2b/P4b). 점수는 안 잃지만 시간이 든다(판정 ③에 반영됨).
3. reviewer 호출은 부모 예산의 도구 호출을 쓴다. 부모가 20회 넘게 쓰면 reviewer 몫이 8회 미만이 된다(P5). reviewer.md의 "at most 8 tool calls"는 예산이 남아 있을 때만 성립한다.

## 3. P6 컴파일 트리 (`analysis/l1_probe/logs/v28_check_tree.txt`, `v28_check_bundle_h0211.txt`)

```
- swe_agent [LlmAgent] model=openai/gemma-4-31b-it-qat-w4a16-ct include_contents=default
      tools=['run_command','read_file','edit_file','write_file','get_status','get_code_neighbors','search_similar_code','get_code_subgraph','reviewer']
      (e2) enable_thinking=True thinking_token_budget=4096 include_thoughts=True -> PASS
  - reviewer [LlmAgent] (agent_tool, skip_summarization=true) model=openai/gemma-4-31b-it-qat-w4a16-ct include_contents=default
        tools=['run_command','read_file','edit_file','write_file','get_status','submit_patch']
        (e2) enable_thinking=True thinking_token_budget=4096 include_thoughts=True -> PASS
(e1) _extract_declared_tools: edit_file, get_code_neighbors, get_code_subgraph, get_status, read_file, reviewer, run_command, search_similar_code, submit_patch, write_file
```
- `src/check_bundle_h0211.py submissions/v28_reviewtool`: (a)(b)(c)(d)(e1)(e2)(e) 전부 PASS, `RESULT: PASS`. 루트가 LlmAgent라 스크립트 수정 없이 동작.
- `analysis/l1_probe/check_tree.py`는 agent_tool로 감싼 에이전트도 트리에 나오게 `walk`를 확장했다(다른 번들의 출력은 불변).
- `src/check_bundle.py`는 시스템 python에 adk_submission이 없어 실행되지 않는다(이전 번들도 같음). 대신 `.venv_h0211`의 h0211 검사와 presubmit이 같은 항목을 한다.
- presubmit (`python3 -B src/presubmit_check.py v28_reviewtool`): 1 번들 검사 PASS, 2 zip 결정성 PASS(빌드1=빌드2=커밋 zip), 3 금지 파일 PASS(0건), 4 오염 검사 PASS(과제 특이 토큰 **0**, 허용 3건은 기존 v10과 같은 일반어 `_test`·`python3`·`test_data`), 5 기준 번들 대비 변경 PASS(추가 2·삭제 0·변경 2: agent.yaml 2줄, system.md 6줄(3줄 교체), 추가 reviewer.md 14줄·reviewer.yaml 12줄). **6 제출 노트북 FAIL**(Kaggle에 커널이 없음: push하지 않으므로 예상), **7 제출 가능 여부 FAIL**(이전 제출 57946868 PENDING; 사용자 지시로 제출 중지), 8 PASS. 6·7은 push·제출 단계의 항목이라 이 카드 범위 밖이다.

## 4. P7 로컬 e4b (ollama `gemma4:e4b` 별칭, `SMOKE_LOCAL_OPENAI=1`, `tests/compare/run_local.sh` + `kernels/compare_v28`, 과제 rich_3052·rich_3772 × 번들 2개 = 4실행, 554.9초, exit 0; **§1-2 비교 불가·점수 판정에 쓰지 않음**)

원본: `results/v28_p7_local/`(git 제외; local.log, compare/records.jsonl, traces, patches, logs).

| 과제 | 번들 | 상태 | 도구 호출(예산 집계) | LLM 호출 | 에이전트 시간 | parse_error | reviewer 호출 | reviewer 내부 호출 | 제출 경로 |
|---|---|---|---|---|---|---|---|---|---|
| rich_3052 | v10 | done | 14 | 16 | 122.7s | 0 | – | – | 루트 submit_patch |
| rich_3052 | v28 | done | 15 | 18 | 149.3s | 0 | 1 | run_command 2, read_file 2, edit_file 1, submit_patch 1 | **reviewer 안 submit_patch** |
| rich_3772 | v10 | done | 7 | 10 | 138.8s | 0 | – | – | 루트 submit_patch |
| rich_3772 | v28 | done | 12 | 15 | 128.6s | 0 | 1 | run_command 1, read_file 1, edit_file 3, submit_patch 1 | **reviewer 안 submit_patch** |

- 파싱 오류 0/4, 하네스 오류 0, `error` 없음. v28 2실행 모두 루트가 reviewer를 1회 호출했고 reviewer가 편집(edit_file 1·3회)한 뒤 submit_patch로 제출했다. 최종 패치에 기존 소스 .py 수정이 있다. 예산 합산 확인: rich_3052 v28 trace의 도구 호출은 루트 10(reviewer 호출 제외) + reviewer 6(submit_patch 포함) = 16이고 records의 `tool_calls`는 15다(submit_patch는 예산에 세지 않는다). rich_3772 v28도 루트 7 + reviewer 6 − 1 = 12로 일치.
- e4b는 31B가 아니라 reviewer 지시 준수 여부를 예측하지 못한다. 확인한 것은 경로(도구 호출 파싱 → reviewer 호출 → 내부 편집 → reviewer 안 제출 → 루트 종료 → 패치 채점)가 실제 Evaluator에서 깨지지 않는다는 점뿐이다.

## 5. 커널이 reviewer 호출·내부 호출을 어디에 남기는가 (카드 4항)

실제 하네스 trace(ATIF `traces/trace_<id>.json`)에 **reviewer 하위 Runner의 이벤트도 남는다**(하위 Runner에 부모 플러그인이 전달되기 때문: `include_plugins=True`). 위 P7 실행과 `v28_probe.py`의 `.atif.json`에서 확인:
- 부모의 reviewer 호출 = `tool_calls[].function_name == "reviewer"`(그 tool_call의 `extra.author` = `swe_agent`). 판정 ①은 이것으로 센다.
- reviewer 내부 호출 = `extra.author == "reviewer"`인 tool_call. **주의: 한 step 에 합쳐질 수 있다** — 부모의 reviewer 호출과 reviewer의 첫 내부 호출(예: git diff)이 같은 step에 들어가고 step 의 observation은 하나뿐이다. 그래서 step 이 아니라 **호출별 author**로 센다(`analysis/reviewtool_summary.reviewer_trace`). 이 step 의 observation으로는 호출별 성공 여부를 알 수 없다.
- reviewer의 최종 텍스트는 `source: system`, `observation.extra.tool_name == "reviewer"`인 step 의 `{"raw": "REVIEW: ..."}`로 남는다. 문맥 초과는 같은 자리에 `ContextWindowExceededError` 오류 dict로 남는다.
- 예산 기록: `records.jsonl`/`task_results.jsonl`의 `tool_calls`·`total_llm_calls`는 부모+reviewer 합산 하나뿐이고 **reviewer 몫만 따로 기록하는 필드는 없다.** reviewer 내부 호출 수·편집은 위 trace(author)에서만 얻는다. 시간 기록도 합산(`agent_wall_s`) 하나다. 하네스 로그(`logs/<id>.log`)에도 `(reviewer) 🔧 ...` 줄로 남는다(보조).
- 한계: reviewer 첫 내부 호출의 성공 여부, 부모가 reviewer와 같은 응답에서 다른 도구를 병렬로 부른 경우의 귀속은 trace만으로 확정되지 않는다.
