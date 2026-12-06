# L1′ 사전 조사 — 하네스·ADK에서 2-에이전트 구조의 실제 동작 (t_0159f294, CPU)

사실만 적는다. 만들지 말지에 대한 결론은 쓰지 않는다. GPU·push·제출 없음. `submissions/` 아래 새 번들 없음.
(리뷰어 추가 질문 Q9 AgentTool 포함 — 완료 기준의 Q1~Q8은 Q1~Q9로 읽는다.)

## 0. 방법과 한계

- 환경: `.venv_h0211` (swegemma 0.2.11, adk_submission 0.2.13, google-adk 1.36.1, python 3.12.15). 아래 줄 번호는 모두 이 설치본 기준이다. `A/` = `.venv_h0211/lib/python3.12/site-packages/`.
- **실행 방식**: 실제 `swegemma.harness.agent_runner.run_agent_sandbox`(A/swegemma/harness/agent_runner.py)를 그대로 호출한다. 실제 `compile_submission`, 실제 `SwegemmaContext`(예산·도구), 실제 ADK `Runner`/`App`, 실제 nudge 루프, 실제 `ToolErrorPlugin`/`ModelRetryPlugin`, 실제 git-diff 대체 경로가 돈다. 바꾼 것은 세 가지뿐이다.
  1. 모델: vLLM 대신 **스크립트로 응답하는 로컬 OpenAI 호환 서버**(`analysis/l1_probe/fake_llm.py`, stdlib). LiteLlm이 이 서버를 호출한다. 응답은 미리 쓴 텍스트·도구 호출이라 모델 품질과 무관하다.
  2. 도커: `FakeDocker`(명령을 기록하고 `git diff`에 고정 diff를 돌려준다). 컨테이너 셋업 함수 8개는 no-op.
  3. 위 때문에 **"patch_bytes=101"은 FakeDocker가 돌려준 가짜 diff**다. 패치 내용이 아니라 "git diff 대체 경로에 도달했는지"만 본다.
- 판정에 쓰지 않는다. 동작 확인 전용. 같은 시나리오를 **새 프로세스로 2회** 돌려 요청 로그·세션 상태·에러·도커 명령 전체의 sha256이 같은지 비교했다: **전 시나리오 32개 모두 run1==run2** (`analysis/l1_probe/logs/summary.json`, `run_all.out`).
- `scripts/inference.py`는 이 설치본에 없다(HARNESS_README가 가리키는 별도 스크립트). 그 파일이 만든다는 `events_compaction_config`(README §7.2: 5/2/14336/5)는 README와 이 저장소 커널 복제본(`kernels/abv2_v9v10/abv2_v9v10.py:296`)으로 확인했고, 로컬 실행에서는 같은 값을 `EvalConfig.events_compaction_config`로 넣었다. 채점기 쪽 `inference.py`가 이 값을 정말 넣는지는 **확인 불가(원본 스크립트 미보유)**.
- 재현: `.venv_h0211/bin/python analysis/l1_probe/run_all.py` (전체, 약 8분) 또는 시나리오 이름을 인자로. 단건 보기: `show.py`, `show_q9.py`.
- 번들: `analysis/l1_probe/bundle/` (Q8 최소 번들). 시나리오용 변형 번들은 실행 때마다 임시 폴더에 생성된다(`l1_probe.py` `write_bundle`).

## 요약 (한 줄 답)

| Q | 답 |
|---|---|
| Q1 | 상태 키는 `problem_description`(=`task.problem_statement` 전문, 이슈 본문만)와 `hints`(비어 있지 않을 때만). 하네스의 초기 프롬프트(예산·규칙·작업 트리·지침)는 상태에 없다. `include_contents: none` 하위 에이전트의 system instruction에 이슈 전문이 렌더링된다(실행 확인). |
| Q2 | 없는 키는 **KeyError → 첫 LLM 호출 전에 실행 중단**(`Sandbox execution error`, LLM 요청 0건). `{key?}`는 빈 문자열로 동작한다. `{hints}`는 힌트 없는 과제에서 터진다. |
| Q3 | A가 텍스트로 끝나면 **같은 run_async 안에서 B로 넘어간다.** nudge 후 다음 run_async는 **A부터 다시** 돈다(B만이 아님). resumability는 하네스가 켜지 않으며, 가정으로 켜도 결과가 같다. |
| Q4 | submit_patch가 없는 A가 부르면 `Tool 'submit_patch' not found` ValueError → `ToolErrorPlugin`이 오류 dict로 바꿔 A에게 돌려주고 **루프 없이 계속**(모델이 반복하면 호출 낭비는 모델 몫). B에만 주어도 정상. 끝까지 submit 없으면 `git diff` 대체 경로로 패치가 잡힌다(diff 비어 있으면 빈 패치+에러). |
| Q5 | `EvaluationBudget`은 과제당 `SwegemmaContext` 1개에 하나. 도구 호출·턴·시간 모두 **전 에이전트 합산 공유**. 에이전트별 예산 설정은 없다. LoopAgent `max_iterations`는 **run_async마다 새로 시작**하며 nudge와 독립이다. |
| Q6 | 토큰 임계 압축은 하위 에이전트에도 적용된다(앱 단위 config가 InvocationContext로 전달). 토큰 수는 **세션에서 가장 최근의 usage_metadata**(에이전트 구분 없음). **Sequential 루트 + 하네스 값(5/2/14336/5)에서, 공유 `config.summarizer`가 아직 None인 채로 invocation 종료 후 `app.root_agent`(=SequentialAgent)로 요약기를 만드는 경로에 들어가면 `No LlmAgent model available...`로 실행이 중단**된다. 경로는 (i) submit 없이 끝난 invocation의 마지막 prompt가 ≥14336이고 흐름 안 압축이 한 번도 없었던 경우(**첫 invocation에서도 발생**), (ii) 5번째 완료 invocation의 슬라이딩 윈도. 흐름 안 토큰 압축이 먼저 한 번 실행되면 summarizer가 생겨 (i)·(ii) 모두 안전하다(실행 확인, 단일 LlmAgent 루트 대조군은 정상). 또 `include_contents: none` 에이전트의 작은 usage가 마지막 usage가 되면 다음 fixer 호출 앞의 압축 검사가 통과되지 않는다(`q6c_mask_by_none_agent`). |
| Q7 | A의 마지막 텍스트가 `output_key`로 저장되어 B의 `{fixer_notes}`로 들어온다(실행 확인). 텍스트가 없으면 키가 생기지 않고, strict면 KeyError로 중단, `{fixer_notes?}`면 빈 문자열. |
| Q8 | 최소 번들(Sequential[fixer→completer]) `validate_directory`·`compile_submission` PASS. 기존 `check_bundle_h0211.py`는 루트가 LlmAgent라고 가정해 (e)에서 AttributeError(스크립트 한계). 리프별 검사로 바꾼 `check_tree.py`는 전부 PASS. |
| Q9 | AgentTool 하위는 **요청 문자열 + 부모 상태 사본**만 본다(`{problem_description}`·`{hints}` 렌더링됨, 초기 프롬프트는 못 봄). App 없이 만든 Runner라 **압축 미적용**. 도구 호출·턴·시간은 부모 예산에 합산(AgentTool 호출 자체는 미집계). 컨텍스트 초과(400)는 부모에게 오류 dict로 전달. 하위의 `write_file`은 같은 컨테이너에 반영되어 git diff 대체 채점에 잡힌다. |

---

## Q1 상태 키

**답**
- 세션 상태에 넣는 키는 정확히 두 개다. `problem_description` = `task.problem_statement`(전문), `hints` = `task.hints_text.strip()`(비어 있으면 키 자체가 없음).
  - 근거: `A/swegemma/harness/agent_runner.py:676-681`(`session_state = {'problem_description': ...}`, `if hints.strip(): session_state['hints'] = ...`), `:682-686`(`create_session(..., state=session_state)`), HARNESS_README §5.1(L288-296).
- 값의 출처는 이슈 본문뿐이다. `build_agent_prompt`(`:317-`)가 만드는 초기 사용자 메시지(저장소명, "Problem Statement", 힌트, **Task Budget**, **Execution Environment Rules**, 지침 0~5, 코드 그래프 도구 안내, **작업 트리**)는 상태에 들어가지 않고 첫 `user` 메시지로만 간다(`:700-712`).
- 이후 `output_key`로 쓰는 값(`fixer_notes` 등)이 상태에 추가된다.
- 부수 사실: 초기 프롬프트의 지침 4는 "Call submit_patch only after ..."이며 `declared_tools`는 트리 전체의 합집합(`:192-`, `:700-`)이라 submit_patch가 없는 에이전트(A)에게도 이 문구가 보인다.

**로컬 실행 (`q1_render`, 2회 동일)**
- 세션 상태 키: `['fixer_notes','hints','problem_description']`. `problem_description`은 1088자 전체(끝 표지 `<<END-OF-PROBLEM>>`가 두 에이전트의 system instruction에 모두 포함됨: `system_has_end_sentinel=True`).
- `include_contents: none`인 completer의 system instruction 앞 500자 (`logs/q1_render.run1.json`, request #2 `system_first500`; 이슈 본문은 시험용 합성 문장 "Detail sentence." 반복이다):
  ```
  [AGENT:completer] You are the COMPLETER.
  ISSUE-BEGIN
  PS-HEAD: Fix bug in foo.bar() when value is None. Detail sentence. Detail sentence. ... (이슈 전문이 이어짐)
  ```
  system 전체 길이 1278자, 끝부분에 `HINTS=[HINT-TEXT-123]`, `FIXER-NOTES=[FIXER-NOTES-TEXT: edited pkg/foo.py]` 렌더링 확인.
- completer가 받은 **사용자 메시지는 `For context: [fixer] said: FIXER-NOTES-TEXT: ...` 한 줄뿐**이다. 하네스의 초기 프롬프트(예산, 작업 트리, 규칙)는 completer에게 전달되지 않았다(첫 요청의 messages 참조). → 이슈 본문은 볼 수 있지만, 작업 트리·예산 섹션·지침은 `include_contents: default`인 에이전트(fixer)만 본다.

## Q2 없는 키

**답**
- 상태에 없는 `{key}` → `KeyError('Context variable not found: `key`.')`. `A/google/adk/utils/instructions_utils.py:116-122`(분기 `:113-122`). 이 예외는 첫 모델 호출 전 instruction 처리에서 나므로 **LLM 요청 0건에서 실행이 중단**되고 하네스는 `agent_error = "Sandbox execution error: 'Context variable not found: `hints`.'"`를 남긴다(`agent_runner.py:1041-1043`, git diff 대체 경로는 그대로 시도됨).
- `{key?}`는 이 버전(1.36.1)에서 동작한다: 끝의 `?`를 떼고 optional로 보고, 없으면 `''`(`instructions_utils.py:84-86`, `:116-121`).
- 식별자가 아닌 중괄호(`{"a": 1}`, `{x for x in y}`, `{ not valid }`, `{}`)는 치환하지 않고 그대로 둔다(`:107-108`, `_is_valid_state_name`). 정규식은 `{+[^{}]*}+`(`:124`).
- 영향: 힌트 없는 과제(`hints` 키 없음)에서 `{hints}`를 쓰면 그 과제는 전부 시작 불가. `{hints?}`를 써야 한다.

**로컬 실행 (각 2회 동일)**
| 시나리오 | 결과 |
|---|---|
| `q2_nohints_optional` (hints 없음, `{hints?}` `{nokey?}`) | 정상 실행, LLM 3건, 상태 키에 `hints` 없음 |
| `q2_hints_strict` (hints 없음, `{hints}`) | `agent_error: Sandbox execution error: 'Context variable not found: `hints`.'`, **LLM 요청 0건** |
| `q2_unknown_key_strict` (`{nokey}`) | 같은 형태, `nokey`, LLM 요청 0건 |
| `q2_braces_literal` | 정상 실행. fixer system 끝부분: `HINTS=[x] OPT=[]` 뒤에 `JSON={"a": 1} PY={x for x in y} BAD={ not valid } E={}` 그대로 유지 |
- 주의: `q2_hints_strict`의 patch_bytes=101은 FakeDocker의 고정 diff(§0). 실제로는 작업 트리가 그대로라 빈 패치다.

## Q3 Sequential 진행

**답**
- A가 submit 없이 텍스트로 끝나면 같은 `run_async` 안에서 B로 넘어간다. SequentialAgent는 자식을 순서대로 `run_async(ctx)`로 돌리고 끝나면 다음으로 간다(`A/google/adk/agents/sequential_agent.py:50-86`).
- B도 submit 없이 끝나면 하네스가 nudge(user 메시지)를 보내고(`agent_runner.py:965-1024`, `max_nudges=3` `:784`) `runner.run_async`를 다시 호출한다(`:806`). **새 invocation은 루트(Sequential)부터 시작해 A→B를 다시 돈다**: `_find_agent_to_run`은 마지막 이벤트 작성자가 서브에이전트이고 그 상위가 LlmAgent가 아니면 루트로 돌아간다(`A/google/adk/runners.py:1082-1134`, 폴백 `:1133-1134`). 에이전트 상태를 이어받는 경로(`sequential_agent.py:58-61`, `_get_start_index`)는 `ctx.is_resumable`일 때만 쓰인다.
- resumability: 하네스가 `App(...)`에 `resumability_config`를 넘기지 않는다(`agent_runner.py:691-697`: name/root_agent/plugins/context_cache/events_compaction만). ADK 쪽 판정은 `runners.py:539-548`. 번들 yaml로는 이 설정을 바꿀 수 없다.
- nudge 메시지는 A(`include_contents: default`)에게만 보인다. B(`none`)는 nudge 문구를 못 본다(B의 사용자 메시지는 항상 `For context: [fixer] said: ...` 한 줄).

**로컬 실행 (`q3_nudge_restart`, 2회 동일)** — 요청 순서(에이전트#호출순번 ← 마지막 입력):
```
fixer#0     <- user:You are evaluating a software engineering task...   (run_async 1)
completer#0 <- user:For context: [fixer] said: A-run1-text              (같은 run_async 안에서 B로 진행)
fixer#1     <- user:Please continue your work using the available tools... (nudge → run_async 2는 A부터)
completer#1 <- user:For context: [fixer] said: A-run2-text
completer#2 <- tool:{"status": "ok", "patch_size": 101 ...}             (B가 submit_patch)
```
- 두 번째 run_async에서 fixer의 입력 이력에는 `[completer] said: B-run1-text`가 사용자 메시지로 섞여 있다(다른 에이전트 발언은 `For context` 사용자 메시지로 변환: `A/google/adk/flows/llm_flows/contents.py:616-641`).
- `q3_never_submit`: 4번의 run_async(nudge 3회) × (A+B) = **LLM 요청 8건**, 로그 `Reached maximum continuation nudges (3)`, 이후 git diff 대체.
- `q3_resumable_hypothetical`(App에 `ResumabilityConfig(is_resumable=True)`를 우리가 강제 주입): 요청 순서 **동일**(A부터 재시작). 세션에 `l1_seq` 상태 이벤트만 추가됨. 가정 실험이며 채점기에서는 켜지지 않는다.

## Q4 A가 submit_patch를 부르면

**답**
- 선언되지 않은 도구 호출은 ADK가 `ValueError("Tool 'submit_patch' not found.\nAvailable tools: ...")`를 던지고(`A/google/adk/flows/llm_flows/functions.py:985-1000`), 하네스의 `ToolErrorPlugin.on_tool_error_callback`이 `{'status':'error','error_type':'ValueError','error':...}` dict로 바꿔 모델에게 돌려준다(`agent_runner.py:244-281`). 하네스 로그에 WARNING 한 줄. 실행은 중단되지 않고, `patch_submitted`는 False로 남는다. 루프가 생기는지는 모델이 같은 호출을 반복하느냐에 달렸다(스크립트 모델은 1회만 호출).
- submit_patch를 B에게만 주는 것은 문제 없다: submit_patch는 `@budget_gated(count_tool_call=False)`(`A/swegemma/tools/execution.py:76-77`)이고 `ctx.docker.exec`로 diff를 만들어 `ctx`에 저장한다. 어느 에이전트가 불러도 같은 컨텍스트다.
- 끝까지 submit이 없을 때: `if not context.patch_submitted:` 분기에서 `git add -N .` 후 `git diff --binary _swegemma_baseline || git diff --binary HEAD`를 실행해 패치로 쓴다(`agent_runner.py:1055-1075`; README §5.3 L235, L573-577). diff가 비면 `agent_error='Agent completed execution without calling submit_patch.'`(`:1082`).

**로컬 실행 (각 2회 동일)**
- `q4_A_calls_submit`: A의 2번째 요청 입력에 `tool:{"status": "error", "error_type": "ValueError", "error": "Tool 'submit_patch' not found.\nAvailable tools: run_command, read_file, edit_file ..."}`. A는 이어서 텍스트로 종료 → B로 진행 → B의 submit_patch 성공(`patch_size 101`). `agent_error=None`.
- `q4_no_submit_fallback_diff`: LLM 8건, nudge 3회 후 로그 `Captured unsubmitted working tree modifications as fallback patch (101 bytes)`, `agent_error=None`.
- `q4_no_submit_empty_diff`(diff 빈 값): `agent_error: Agent completed execution without calling submit_patch.`, patch 0바이트.

## Q5 예산 공유

**답**
- 예산 객체는 `EvalConfig.budget`(`EvaluationBudget`: time_minutes / tool_calls / turns / cost_usd / total_tokens, `A/swegemma/budget.py:14-22`) 하나이고, 과제당 `SwegemmaContext` 하나가 복사해 가진다(`context.py:90-109`, 카운터 `:138-139`, 하네스의 생성 `agent_runner.py:521-531`). 모든 도구 래퍼 `budget_gated`가 같은 `ctx.check_budget()`를 호출한다(`A/swegemma/tools/base.py:80-107`, `context.py:467-550`) → **도구 호출 수는 에이전트와 무관하게 합산**. 시간은 `ctx.agent_start_time` 기준 하나(`context.py:435-466`)이고, 바깥 `asyncio.timeout`도 하나(`agent_runner.py:724-728`, `:783`).
- LLM 턴: `handle_adk_event`가 이름과 상관없이 모든 비부분 모델 이벤트를 센다("from root or sub-agents", `context.py:276-300`). 하네스는 `RunConfig(max_llm_calls=남은 턴)`을 매 `run_async`마다 새로 만든다(`agent_runner.py:789-801`).
- 에이전트별로 나누는 설정은 없다. 번들의 `eval_config.yaml`은 루트에 하나뿐이고(v27 번들 `evaluation:` 블록: `max_tool_calls`, `max_time_minutes`, `max_turns`, `timeout_seconds`), `adk_submission/schema.py`의 에이전트 설정에 예산 필드가 없다(`SandboxedLlmAgentConfig`: `schema.py:257-300`, extra=forbid).
- LoopAgent `max_iterations`: 한 번의 `run_async` 안에서 자식 목록을 최대 N회 반복한다(`A/google/adk/agents/loop_agent.py:76-110`). 하네스의 nudge는 `run_async`를 새로 호출하므로 반복 횟수가 다시 0부터 시작한다. 즉 nudge와 독립이고, 두 번 합쳐 최대 N×(nudge 수+1)번 돈다. adk_submission은 상한 500(`builders/workflows.py` `max_loop_iterations`)만 검사.

**로컬 실행 (각 2회 동일)**
- `q5_tool_budget_shared` (`tool_calls=3`): fixer 도구 2회 + completer 도구 2회째에서 `{"status":"error","error_type":"BudgetExceeded","error_message":"Tool call budget exhausted (3 calls)"}`. submit_patch는 `count_tool_call=False`라 예산이 소진돼도 성공.
- `q5_turn_budget_shared` (`turns=4`): fixer 2턴 + completer 2턴 후 `agent_error: Agent exceeded turns budget (4 turns)`.
- `q5_loopagent_vs_nudge` (루트 LoopAgent[fixer, completer], `max_iterations=2`): 첫 run_async에서 fixer,completer,fixer,completer(2회 반복) 후 nudge → 두 번째 run_async에서 다시 2회 반복(요청 9건). 시간 예산 공유는 소스로만 확인(시간 소진 시나리오는 돌리지 않음).

## Q6 압축

**답**
- 앱 단위 `events_compaction_config`는 하위 에이전트에도 적용된다. 토큰 임계 압축은 모든 LlmAgent의 LLM 흐름 전처리기(`A/google/adk/flows/llm_flows/compaction.py:36-52`)가 `invocation_context.events_compaction_config`(=App 설정, `runners.py:1429-1430`로 전달)로 수행한다. 요약기는 필요 시 **그 시점의 에이전트 모델**로 만들어 공유 config 객체에 저장된다(`A/google/adk/apps/compaction.py:224-237`).
- `include_contents: none` 에이전트의 토큰 계산: 압축 기준은 `_latest_prompt_token_count`가 **세션 전체에서 가장 최근의 `usage_metadata.prompt_token_count`**를 읽는다(작성 에이전트 구분 없음, `compaction.py:156-173`). 메타데이터가 없을 때만 `_get_contents(..., agent_name)`(include_contents 무시한 전체 이력)의 글자수//4로 추정한다(`:125-153`). 압축 대상 이벤트는 `event_retention_size`(5)만큼 남기고 그 앞이다(`:239-`, `:425-472`).
- **invocation 종료 후 후처리와 Sequential 루트 크래시**: `runner.run_async`가 끝까지 소비된 뒤에만 `_run_compaction_for_sliding_window(self.app, ..., skip_token_compaction=invocation_context.token_compaction_checked)`가 실행된다(`runners.py:598-612`, 인자는 `:609`). 하네스는 submit 후 `break`로 generator를 일찍 닫기 때문에(`agent_runner.py:859-864`) submit으로 끝난 invocation에서는 이 후처리를 건너뛴다. 후처리에는 요약기를 `app.root_agent`로 만드는 경로가 둘 있고, 공유 `config.summarizer`가 **아직 None**일 때 `root_agent`가 `LlmAgent`가 아니면 `ValueError('No LlmAgent model available for event compaction summarizer.')`(`compaction.py:223-237`, 메시지 `:234`)가 난다. **루트가 SequentialAgent/LoopAgent이면 이 예외가 난다.**
  - (i) **종료 후 토큰 임계 압축**: `skip_token_compaction=False`이고(흐름 안 압축이 실제로 압축을 수행하지 않았을 때; `token_compaction_checked`는 압축이 성공했을 때만 True로 설정, `flows/llm_flows/compaction.py:52-53`) 토큰 설정이 있으면 `compaction.py:585-591` → `_run_compaction_for_token_threshold`(`:475-490`, `agent=app.root_agent`) → `_ensure_compaction_summarizer`(`:458`). submit 없이 끝난 invocation의 마지막 usage의 prompt_token_count가 14336 이상이고 이벤트 수가 retention(5)보다 많으면 **첫 invocation에서도** 터진다.
  - (ii) **슬라이딩 윈도**: compaction_interval(5)번째 완료 invocation에서 `compaction.py:683`(`_ensure_compaction_summarizer(config, agent=app.root_agent)`).
  - **안전한 경우**: LlmAgent 흐름 안의 토큰 압축(`flows/llm_flows/compaction.py:36-52`, `agent=invocation_context.agent`, 즉 현재 LlmAgent → `compaction.py:458`)이 한 번이라도 실행되면 공유 config(`runners.py:1429-1430`에서 같은 `app.events_compaction_config` 객체가 InvocationContext로 전달됨)에 summarizer가 생겨 (i)·(ii) 모두 터지지 않는다. 단일 LlmAgent 루트는 두 경로 모두 정상이다.
- **`include_contents: none` 에이전트의 작은 usage가 압축 검사를 가린다**: `_latest_prompt_token_count`가 세션의 마지막 usage 하나만 읽으므로(`compaction.py:156-173`), none 에이전트(completer)의 작은 prompt(예: 300)가 마지막으로 기록되면 다음 run_async에서 fixer의 첫 호출 앞 압축 검사는 통과되지 않는다(fixer의 직전 20000은 무시됨). 이 경우 fixer는 압축 없이 큰 이력을 그대로 보낸다.

**로컬 실행 (하네스 값 5/2/14336/5, 각 2회 동일)**
- `q6_token_threshold_cross_agent`: fixer가 prompt_tokens 20000을 보고한 뒤 completer 첫 호출 앞에 **요약 요청(`_other`)이 한 번 발생**, completer의 입력이 `For context: [model] said: SUMMARY-OF-EVENTS`로 바뀜(fixer의 최종 텍스트가 요약으로 대체되어 completer의 사용자 메시지에서 사라짐; `{fixer_notes}`는 상태라서 system instruction에는 남음). completer 자신의 토큰은 300이었다 → 트리거는 직전 에이전트의 사용량이다. 그 전(fixer#1,#2)에는 retention(5) 이하라 압축 대상이 없어 발동하지 않았다.
- `q6b_real_sliding_sequential_root`: 5번째 invocation 완료 직후 `agent_error: Sandbox execution error: No LlmAgent model available for event compaction summarizer.` (LLM 15건에서 중단, git diff 대체로 패치 회수).
- `q6b_real_sliding_single_root_control`(단일 LlmAgent 루트, 같은 설정·같은 횟수): 5번째 invocation 뒤 `_other`(요약) 1건 발생, 오류 없이 submit까지 진행(13건).
- (리뷰 r1 반영, 각 2회 동일) `q6c_post_first_cross`(Sequential, fixer prompt 100×4, completer 첫 텍스트만 20000, submit 없음): **요청 5건 뒤** `agent_error: Sandbox execution error: No LlmAgent model available...` = 경로 (i), 첫 invocation (fp c94e953092bc). `q6c_post_control`(completer 100): 오류 없음, 요청 8건 (fp 88c5202e8009). `q6c_post_single`(단일 루트, 같은 패턴): invocation 1 뒤 `_other` 요약 1건, 정상 (fp 4f37b09bec2f). `q6c_token_first_then_sliding`(fixer가 먼저 20000을 보고해 흐름 안 압축 선행, 이후 5번째 invocation 뒤 슬라이딩): `_other#0,#1`(흐름 안)과 `_other#2`(슬라이딩)가 모두 정상 실행되고 오류 없이 submit, 요청 24건 (fp 017b77efda80). `q6c_mask_by_none_agent`: `completer#0(300) → fixer#4` 앞에 `_other` 없음, fixer#4가 20000 보고 후에야 `_other#1` → `fixer#5`; 12건, 오류 없음 (fp 8d7698f1fe7d). (q6b 원본 시나리오는 경로 (ii)의 재현이다.)

## Q7 output_key

**답**
- A의 **최종 응답의 텍스트 파트**(thought 제외)를 이어붙여 `event.actions.state_delta[output_key]`에 저장한다(`A/google/adk/agents/llm_agent.py:836-871`). 텍스트 파트가 하나도 없는 최종 이벤트는 저장하지 않는다(`:848-856`).
- 그러므로 도구 호출만 한 턴은 저장 대상이 아니고, A가 정상 흐름에서 도구 호출로 "끝"나면 ADK가 도구 결과로 모델을 다시 부른다(최종 응답은 항상 모델이 텍스트/빈 응답을 낸 이벤트). 도구 호출이 마지막 이벤트로 남는 것은 예산(턴·시간)으로 끊긴 경우뿐이다.

**로컬 실행 (각 2회 동일)**
- `q1_render`: 상태에 `fixer_notes="FIXER-NOTES-TEXT: edited pkg/foo.py"` 저장, B의 system에 `FIXER-NOTES=[FIXER-NOTES-TEXT: edited pkg/foo.py]`로 렌더링.
- `q7_empty_final_strict`(A의 최종 응답이 빈 텍스트, B는 `{fixer_notes}`): 상태에 `fixer_notes` 없음 → `Sandbox execution error: 'Context variable not found: `fixer_notes`.'`, completer 요청 0건, 실행 중단.
- `q7_empty_final_optional`(`{fixer_notes?}`): 빈 문자열로 렌더링되어 정상 진행. completer의 사용자 메시지는 fixer의 **도구 결과 이벤트**(`For context: [fixer] `run_command` tool returned result: ...`)로 채워졌다.
- `q7_fixer_ends_on_tool_call`(턴 예산 2로 A가 도구 호출에서 끊김): completer 실행 안 됨, `agent_error: Agent exceeded turns budget (2 turns)`, git diff 대체 경로로 패치 회수, `fixer_notes` 없음.

## Q8 컴파일

번들: `analysis/l1_probe/bundle/` (agent.yaml=SequentialAgent[fixer, completer], fixer: `output_key: fixer_notes`/submit_patch 없음, completer: `include_contents: none`/submit_patch 있음, 두 프롬프트는 `{problem_description}` `{hints?}` `{fixer_notes?}` 사용, 샘플링·eval_config는 v27_topp10 복사). `submissions/` 아님, 제출 안 함.

- `src/check_bundle_h0211.py analysis/l1_probe/bundle` → (a) validate_directory PASS, (b) compile_submission PASS, (c) 크기 PASS, (d) 확장자 PASS, (e1) PASS, **(e) FAIL `AttributeError: 'SequentialAgent' object has no attribute 'model'`** — 스크립트가 루트가 LlmAgent라고 가정한다(`check_bundle_h0211.py:103` `agent.model`). 번들 결함이 아니다. 로그 `logs/q8_check_bundle_h0211.txt`. (기존 파일은 수정하지 않았다.)
- 그래서 리프마다 같은 (e2) 단언(`enable_thinking`, `thinking_token_budget`, `include_thoughts`)을 하도록 만든 `analysis/l1_probe/check_tree.py` 실행 → **전부 PASS** (`logs/q8_check_tree.txt`).

컴파일된 에이전트 트리 (`check_tree.py` 출력):
```
- l1_probe_seq [SequentialAgent]
  - fixer [LlmAgent] model=openai/gemma-4-31b-it-qat-w4a16-ct include_contents=default output_key=fixer_notes
        tools=['run_command','read_file','edit_file','write_file','get_status']
        (e2) enable_thinking=True thinking_token_budget=4096 include_thoughts=True -> PASS
  - completer [LlmAgent] model=openai/gemma-4-31b-it-qat-w4a16-ct include_contents=none output_key=None
        tools=['run_command','read_file','edit_file','write_file','get_status','submit_patch']
        (e2) ... -> PASS
(e1) _extract_declared_tools (union over tree): edit_file, get_status, read_file, run_command, submit_patch, write_file
```
- 부수: 이 번들의 YAML 안 `!include`는 포함하는 파일 기준 상대경로다(서브 에이전트는 `../configs/sampling.yaml`).

## Q9 AgentTool (`tools: - agent_tool: {config_path, skip_summarization}`)

번들은 `q9_*` 시나리오에서 부모 LlmAgent(`parent`, tools에 `agent_tool`) + `sub_agents/helper.yaml`(output_key `helper_out`, 도구 run_command/read_file/write_file)로 만든다. 컴파일은 `A/adk_submission/resolvers/tools.py:88-120`에서 `AgentTool(agent=..., skip_summarization=ref.skip_summarization)`로 생성한다(`include_plugins`는 번들에서 못 바꾸고 기본 True).

### (a) 하위가 보는 입력
- **답**: `args['request']` 문자열이 유일한 사용자 메시지이고(`A/google/adk/tools/agent_tool.py:203-222`), 부모 `tool_context.state`를 `_adk*` 키만 빼고 복사해 새 세션의 초기 상태로 쓴다(`:251-259`). 새 `InMemorySessionService` 세션이라 부모의 이전 대화·초기 프롬프트는 없다. 이슈 본문은 상태 복사로 `{problem_description}`, `{hints}`가 하위 instruction에서 렌더링된다.
- **실행 (`q9_agenttool_basic`, 2회 동일)**: helper 첫 요청의 사용자 메시지는 31자(`REQ-FROM-PARENT: please fix foo`) 하나뿐(부모의 첫 사용자 메시지는 2663자). helper system은 1311자, 끝에 `HINTS=[HINT-H] PARENT_SEEN=[]`, 이슈 본문 전체 포함(`system_has_end_sentinel=True`), ADK가 `You are an agent. Your internal name is "helper"...` 문장을 덧붙인다. 즉 이슈·힌트는 보이고, 예산·작업 트리·규칙 섹션은 request에 부모가 직접 담지 않는 한 안 보인다. helper에 도구를 준 경우 AgentTool 이름은 `agent.name`, 설명은 `description` 필수 사용(없으면 빈 설명).

### (b) 압축·컨텍스트 한도
- **답**: 하위 Runner는 `Runner(app_name=..., agent=..., session_service=..., plugins=...)`로 **App 없이** 만든다(`agent_tool.py:236-250`) → `Runner.app`이 None이고 `events_compaction_config`도 None(`runners.py:177`, `:1429-1430`, `:601`). 하위에는 압축이 없다. 32768 토큰을 넘기는 것을 ADK가 막는 장치는 없고 서버(vLLM)가 거절한다.
- **실행 (`q9_child_no_compaction`, 하네스 값 5/2/14336/5, helper가 prompt_tokens=20000을 9턴 보고)**: 요약(`_other`) 요청 **0건**, helper 이력이 계속 누적. 같은 설정의 부모 쪽 비교는 이 시나리오에서 이벤트가 retention 미만이라 발동 조건이 없어서 직접 비교하지 않았다(Q6 시나리오가 부모 경로의 압축을 이미 보여 준다).
- **실행 (`q9_child_context_400`)**: 가짜 서버가 vLLM 스타일 400("maximum context length is 32768 tokens", **에뮬레이션**이며 실제 vLLM 응답을 쓴 것이 아니다)을 반환 → LiteLLM이 `ContextWindowExceededError`를 던지고, 재시도 없이(400은 retryable 아님; 요청이 1회만 소비됨) AgentTool 호출 안에서 예외 → `ToolErrorPlugin`이 부모에게 `{"status":"error","error_type":"ContextWindowExceededError",...}`로 돌려줌. 부모는 계속 진행(nudge 경로). 하네스 로그 `Tool 'helper' raised ContextWindowExceededError`. 실제 vLLM의 오류 문구는 확인 불가(서버 없음).

### (c) 예산 합산
- **답**: 하위의 도구는 같은 `ctx`에 묶인 `budget_gated` 도구라 **부모 예산과 하나로 합산**된다. AgentTool 호출 자체(`helper(...)`)는 swegemma 도구가 아니므로 `tool_calls_used`를 올리지 않는다. 하위 LLM 호출은 플러그인(`include_plugins=True`가 부모 플러그인을 하위 Runner에 전달: `agent_tool.py:236-240`)의 이벤트 콜백→`context.handle_adk_event`(`agent_runner.py:661-665(_on_event→context.handle_adk_event, 플러그인으로 연결 :667-), 계수 context.py:276-300`)로 턴에 합산된다. 하위 Runner는 `RunConfig(max_llm_calls=남은 턴)`을 받지 않아(ADK 기본값 사용) 하위 실행 도중 턴 한도로 끊기지 않고, 대신 도구가 `BudgetExceeded`를 돌려준다. 시간도 같은 `ctx` 하나다.
- **실행 (`q9_tool_budget_shared`, `tool_calls=3`, 각 2회 동일)**: 부모 run_command 1회(1) → helper 호출(미집계) → helper의 h1(2), h2(3), h3은 `BudgetExceeded` → 이어 부모 p2도 `BudgetExceeded`. (도구 3회 한도가 부모·하위 합계로 소진됨.)
- **실행 (`q9_turn_budget_shared`, `turns=4`)**: LLM 요청은 6건(parent#0, helper#0~#3, parent#1)이다. 부모 1턴 + helper 호출이 합산되어 helper의 **3번째 도구(h3)**에서 `BudgetExceeded`가 나지만 helper 실행은 그 자리에서 끊기지 않고 끝까지 가서 부모로 복귀하고(`parent#1`), 부모 쪽에서 `agent_error: Agent exceeded turns budget (4 turns)`로 감지된다. 한도를 넘긴 LLM 요청은 2건이다(하위 Runner는 `max_llm_calls` 기본값 500을 쓰고 `run_config.py:317`, 부모 invocation의 `max_llm_calls`는 부모 호출만 센다).
- include_plugins의 영향: 기본 True라 `ModelRetryPlugin`·`ToolErrorPlugin`·`EventDisplayPlugin`이 하위에도 적용된다(위 400 시나리오에서 `ToolErrorPlugin`이 부모 쪽에서 작동했고, 하위 도구 오류 변환은 하위 Runner의 같은 플러그인이 처리).

### (d) 부모로 돌아오는 것
- **답**: 하위의 마지막 `content`가 있는 이벤트의 텍스트(thought 제외)를 `'\n'.join`으로 합쳐 **전문 그대로** 반환한다(`agent_tool.py:262-286`). 잘림·요약 없음. ADK 도구 응답이 문자열이면 `{"result": "<텍스트>"}`로 래핑되어 부모 이력에 들어간다. 하위의 `state_delta`(`output_key` 포함)는 부모 상태로 전달된다(`:270-272`).
- **실행 (`q9_agenttool_basic`, skip_summarization=false)**: helper 최종 텍스트 2027자 → 부모 이력의 tool 메시지 2041자(`{"result": ...}` 래핑 14자). 부모는 곧바로 다음 LLM 호출(`parent#1`)을 한다. 부모 상태에 `helper_out`(2027자) 존재.
- **실행 (`q9_agenttool_skip_summarization`, true)**: tool 메시지 길이는 동일(2041자). 달라지는 점은 `tool_context.actions.skip_summarization=True`(`agent_tool.py:213`)로 이벤트가 최종 응답이 되어(`A/google/adk/events/event.py:91`) **부모의 후속 LLM 호출 없이 그 run_async가 끝난다**는 것. 로그에서 helper 3건 다음 부모 요청이 곧바로 nudge(`parent#1 <- user:Please continue...`)다. 즉 부모의 해석 턴 1회가 줄고 nudge 1회가 필요해진다(`q9_agenttool_basic` 대비 LLM 요청 8→7건, 결과 텍스트는 같은 길이로 이력에 남음).

### (e) 하위의 파일 편집이 부모 작업 트리에 반영되는가
- **답**: 반영된다. 하위가 쓰는 도구는 부모와 같은 `SwegemmaContext`(같은 `container_id`)에 묶인 도구라 같은 컨테이너의 `/workspace`를 수정한다. `git diff` 대체 경로는 컨테이너에서 diff를 뜨므로(`agent_runner.py:1055-1075`) 하위의 변경도 잡힌다.
- **실행 (`q9_agenttool_basic`)**: helper의 `write_file`이 `mkdir -p /workspace/pkg` + `COPY_TO fake0:/workspace/pkg/`를 같은 컨테이너(`fake0`)에 실행. 부모는 submit 없이 nudge 3회 후 종료 → `Captured unsubmitted working tree modifications as fallback patch (101 bytes)`.
- **대조군 (`q9_fallback_control_no_helper_write`)**: helper를 부르지 않으면 같은 FakeDocker(쓰기가 있어야 diff를 돌려줌)에서 패치 0바이트, `agent_error: Agent completed execution without calling submit_patch.`
- 한계: 실제 컨테이너 파일시스템이 아니라 "쓰기 이벤트가 같은 컨테이너로 갔는가"를 FakeDocker로 본 것이다. 실제 도커에서 diff 내용을 검증하지는 않았다.

---

## 시나리오 ↔ 로그 (모두 새 프로세스 2회, 지문 동일)

| 시나리오 | 질문 | 로그 |
|---|---|---|
| q1_render | Q1 Q7 | logs/q1_render.run{1,2}.json |
| q2_nohints_optional, q2_hints_strict, q2_unknown_key_strict, q2_braces_literal | Q2 | 〃 |
| q3_nudge_restart, q3_resumable_hypothetical, q3_never_submit | Q3 | 〃 |
| q4_A_calls_submit, q4_no_submit_fallback_diff, q4_no_submit_empty_diff | Q4 | 〃 |
| q5_tool_budget_shared, q5_turn_budget_shared, q5_loopagent_vs_nudge | Q5 | 〃 |
| q6_token_threshold_cross_agent, q6b_real_sliding_sequential_root, q6b_real_sliding_single_root_control, q6c_post_first_cross, q6c_post_control, q6c_post_single, q6c_token_first_then_sliding, q6c_mask_by_none_agent | Q6 | 〃 |
| q7_empty_final_strict, q7_empty_final_optional, q7_fixer_ends_on_tool_call | Q7 | 〃 |
| q9_agenttool_basic, q9_agenttool_skip_summarization, q9_tool_budget_shared, q9_turn_budget_shared, q9_child_no_compaction, q9_child_context_400, q9_fallback_control_no_helper_write | Q9 | 〃 |
| (Q8) | Q8 | logs/q8_check_bundle_h0211.txt, logs/q8_check_tree.txt |

지문 요약: `logs/summary.json`(시나리오별 run1/run2 해시, `identical`), `logs/run_all.out`.

## 확인 불가·주의

- `scripts/inference.py`(채점기 쪽)의 실제 App 설정: 원본 미보유. `events_compaction_config` 값과 `resumability_config` 미설정은 설치본 `agent_runner.py`와 README에서 확인한 것이다.
- 실제 모델·vLLM·도커로 돌린 것이 아니다. 모델이 같은 도구를 반복 호출하는지, 컨텍스트 초과 오류의 실제 문구, 실제 git diff 내용은 확인 불가.
- 시간 예산 공유와 `include_plugins` 세부는 소스 근거 중심이다(시간 소진 시나리오 미실행).
- Sequential 루트 압축 크래시는 가짜 서버가 보고하는 prompt_token_count(100/20000 등 스크립트 값)로 재현했다. 실제 과제에서 submit 없이 끝난 invocation의 마지막 prompt가 14336 이상이 되는 빈도, 5번째 완료 invocation에 도달하는 빈도(nudge 카운터가 도구 호출로 리셋되며 5번 이상 이어지는지)는 이 조사 범위 밖이다. 크래시 조건은 "공유 summarizer가 None인 상태에서 invocation 종료 후 `app.root_agent` 경로 진입"이며 (i)/(ii) 두 경로가 확인된 전부다(그 외 경로는 `grep _ensure_compaction_summarizer`상 `compaction.py:458`, `:683`뿐).
