# 비교 1 준비 확인: v31_act / v32_batch (t_0f1f0767, CPU·로컬만, GPU 0, Kaggle push 없음, 대회 제출 없음)

설계: `~/.hermes/profiles/reviewer-bot/outbox/gemma4_actbatch/design.md` (t_15c48e1d). 설계 문구와 수치는 바꾸지 않았다.
사용자 지시(설계 §사용자 결정): "추천대로 진행하고 일단 설계랑 준비까지만" → GPU push·제출 없음. V4 108과제 기준선 실행(t_4236d96f)은 11/14 주로 미룸.

## 0. 방법

- 환경은 v28 점검(`docs/v28_reviewtool_check.md` §0)과 같다: `.venv_h0211`(swegemma 0.2.11, adk_submission 0.2.13, google-adk 1.36.1), **실제** `run_agent_sandbox`·`compile_submission`·ADK Runner·nudge 루프·플러그인·git diff 대체 경로. 모델은 스크립트 응답 로컬 서버(`fake_llm.py`), 도커는 FakeDocker뿐이다(`copy_from` 추가: read_file용, 경로에 `nonexistent`가 있으면 파일을 만들지 않아 FileNotFoundError 경로로 간다).
- **번들은 수정하지 않은 실제 `submissions/<번들>/`**를 컴파일한다.
- `fake_llm.py` 확장 두 가지(기본값이 꺼져 있어 기존 시나리오 지문은 불변: `q1_render` 862c5f3d…, v28 `p5_budget_shared` cf2e817d…가 이전 로그와 같음을 확인): 응답 하나에 도구 호출 여러 개를 싣는 단계 `("tools", [(이름, 인수), …])`, 요청 JSON 원문 보존(`raw=True`: `raw_messages`, `raw_tools`).
- 코드: `analysis/l1_probe/actbatch_probe.py`(시나리오 10개), `show_actbatch.py`(요청 순서·ATIF 보기), `actbatch_p1.py`(P1 grep), `actbatch_p4.py`(P4 렌더링), `actbatch_parser_check.py`(실제 vLLM 파서 코드). 재현: `.venv_h0211/bin/python analysis/l1_probe/actbatch_probe.py all` (약 2분). 로그: `analysis/l1_probe/logs/actbatch_<시나리오>.run{1,2}.json`(+ `.atif.json`, `.trace.json`, `.facts.json`), 요약 `actbatch_summary.json`.
- **지문 = 요청 로그(요청 JSON 원문 포함)·세션 상태·에러·도커 명령·하네스 로그 전체의 sha256 + 예산 카운터(`tool_calls_used`, `llm_calls_used`)·ATIF 스텝 모양의 sha256. 새 프로세스 2회 실행이 10개 시나리오 모두 같다** (`ALL IDENTICAL`: `actbatch_summary.json`의 `identical: true` 10/10).
- 판정에 쓰지 않는다. 동작 확인 전용.

## 1. P1~P5 한 줄 답

| P | 질문 | 답 |
|---|---|---|
| P1 | 새 절이 instruction에 그대로 들어가나, 하네스 프롬프트와 충돌하나 | 들어간다(v31 +573자, v32 +362자, 새 절이 compiled instruction에 **문자 그대로** 있음, v10 instruction 대비 diff는 추가 8줄 / 6줄뿐). 하네스 초기 user 메시지는 세 번들이 **같다**. 충돌하는 "한 턴에 하나" 류 문구는 **없다**. 단 v32 자신의 "make one edit_file call per turn"이 유일한 'per turn' 표현이다(의도). |
| P2 | 한 응답 도구 2개를 하네스가 실행하나 | **둘 다 실행**한다(도커 명령 순서대로: 호출 순서 직렬). 예산은 **+2**(호출마다 1씩; submit_patch는 안 센다). trace는 **한 스텝에 호출 2개**. 다음 LLM 요청 history에 assistant 메시지 1개(`tool_calls` 2개) + tool 메시지 2개가 모두 들어간다. **trace의 observation: 첫 호출 결과는 그 스텝에, 둘째 이후 호출 결과는 바로 뒤 `source: system` 스텝의 observation에 있다**(§2, 개정 1 정정). |
| P3 | 하나가 오류일 때 | 오류 호출은 `{"status":"error","error_type":"FileReadError",…}` dict가 되고 **나머지 호출은 정상 실행·정상 전달**된다. 예산은 오류 호출도 **센다**(2/2). 예산 경계(3)에서 한 쌍이 걸치면 앞 호출은 실행되고 뒤 호출만 `BudgetExceeded`. |
| P4 | chat template | Kaggle 모델 `chat_template.jinja`(sha `94899c0f…`)로 렌더링 **성공**. 병렬 호출은 `call,call,response,response` 순서의 한 model 턴으로 렌더링된다(순차 호출은 `call,response,call,response`). 응답 블록에 함수 이름이 들어가 호출과 짝이 맞는다. 서버 vLLM **0.19.1**, vendor 파서 출처 **0.19.1**로 같다. |
| P5 | 로컬 e4b 2과제 × 3번들 | 6실행 모두 `done`, **파싱 오류 0**, 하네스 오류 0. v32의 **다중 호출 턴 0**, v31의 **python 실행 0**(v10도 0). 즉 e4b는 새 지시를 따르지 않았다 — 경로(컴파일·실행·집계)만 확인된 것이고 지시 준수는 31B에서만 알 수 있다. 비교 불가. |

추가로 확인한 위험(설계 위험 절의 "인수 깨짐" 항목 관련): 실제 vLLM 0.19.1 gemma4 파서로 한 응답의 호출 2~3개는 **정상 파싱**되지만, 호출 하나의 닫는 문자가 틀리면(알려진 백틱 실수) 첫 호출이 틀리면 뒤 호출까지 삼켜 1개로 합쳐지고, 둘째 호출이 틀리면 그 호출이 **오류 없이 사라진다**(§5).

## 2. P2·P3 상세 (`analysis/l1_probe/logs/actbatch_p2_*`, `actbatch_p3_*`; 시나리오 = 2회 지문 동일)

| 시나리오 | 지문(12자, run1=run2) | LLM 요청 | 예산 `tool_calls_used` / `llm_calls_used` | 관찰 |
|---|---|---|---|---|
| p2_parallel (한도 28) | b7ed04f45e65 | 4 | 3 / 4 | 응답 1: read_file+run_command → 같은 턴. 둘 다 실행(도커: `COPY_FROM …foo.py`, `echo hello`). ATIF step 3에 `tool_calls` 2개. 요청 #2의 history에 호출 2·응답 2. 이어 단일 호출 1개 + submit_patch(미집계). |
| p2_budget3 (한도 3) | 638ff6fce83e | 5 | 3 / 5 | 병렬 2 + 단일 1 = 3. 네 번째는 `{"status":"error","error_type":"BudgetExceeded","error_message":"Tool call budget exhausted (3 calls)"}`. **병렬 한 쌍이 +2.** submit_patch는 소진 뒤에도 성공. |
| p2_budget_straddle (한도 3) | 9ff0f1d5565a | 5 | 3 / 5 | 단일 2회(2/3) 뒤 한 응답에 2개: **앞 호출(read_file)은 실행(3/3), 뒤 호출(run_command)만 BudgetExceeded**. 한 쌍이 한도에 걸쳐도 집계가 초과하지 않는다. |
| p2_three_calls (한도 28) | 1f7a91d0041d | 3 | 3 / 3 | 호출 3개 한 턴, 모두 실행, 예산 +3. |
| p2_two_writes (한도 28) | 20b369b48a6d | 3 | 2 / 3 | write_file 2개 한 턴: 둘 다 실행, 결과 2개 전달(프롬프트는 편집 묶기를 금하지만 하네스는 막지 않는다). |
| p3_one_error | 4fc333604301 | 3 | 2 / 3 | read_file(없는 파일)→`FileReadError` dict, run_command→정상. 요청 #2 history: 호출 2개 + tool 메시지 2개(오류 하나, 정상 하나). |
| p3_one_error_budget3 | a598f75cf715 | 4 | 3 / 4 | 오류 호출도 예산 1을 쓴다(오류+정상 = 2, 이어 단일 1 = 3). |

요청 JSON 원문 일부(`p2_parallel` 요청 #2의 assistant/tool 메시지, `show`가 아니라 서버가 받은 `messages` 그대로):
```json
{"role":"assistant","tool_calls":[
  {"type":"function","id":"call_1_0","function":{"name":"read_file","arguments":"{\"filepath\": \"pkg/foo.py\"}"}},
  {"type":"function","id":"call_1_1","function":{"name":"run_command","arguments":"{\"command\": \"echo hello\"}"}}]}
{"role":"tool","tool_call_id":"call_1_0","content":"{\"status\": \"ok\", \"filepath\": \"pkg/foo.py\", \"content\": \"line1 = 1\\nline2 = 2\\nline3 = 3\", \"start_line\": 1, \"end_line\": 3, \"total_lines\": 3, \"is_truncated\": false}"}
{"role":"tool","tool_call_id":"call_1_1","content":"{\"status\": \"ok\", \"stdout\": \"fake-output-of: echo hello\", \"stderr\": \"\", \"exit_code\": 0}"}
```
`p3_one_error`의 같은 위치: 첫 tool 메시지 `{"status": "error", "error_type": "FileReadError", "error_message": "File 'pkg/nonexistent.py' not found in workspace."}`, 둘째 정상.

**설계·판정에 영향 있는 사실 (고치지 않았다, 보고)**
1. **trace(ATIF)에서 다중 호출 스텝의 결과는 두 곳에 나뉘어 있다(개정 1 정정; 이전 문구 "observation은 첫 호출 결과 하나뿐"은 틀렸다).** 에이전트 스텝의 `tool_calls`는 2~3개 모두 남지만 그 스텝의 `observation`은 첫 호출의 결과다(`observation.extra.tool_name`도 첫 호출 이름). **둘째 이후 호출의 결과는 바로 뒤에 붙는 `source: system` 스텝의 observation에 들어 있다**(`actbatch_p2_parallel.run1.json.atif.json`: step 3 = agent, 호출 `read_file`·`run_command` 2개, observation = read_file 결과; step 4 = system, `calls []`, observation = `run_command` 결과 `fake-output-of: echo hello`, `extra.tool_name = run_command`. 2026-11-04 개정 1에서 이 파일을 다시 열어 확인). 그래서 trace로 사후 분석이 가능하다: 편집 실패 분류, `malformed_args`의 "거부" 판정, `smoke_summary.obs_rejected`가 다중 호출 스텝의 둘째 이후 호출을 볼 수 있으려면 agent 스텝 뒤 연속한 system 스텝을 같은 턴의 결과로 이어 읽어야 한다(현재 스크립트가 이를 하는지는 확인하지 않았다 — 판정 스크립트 `analysis/actbatch_summary.py`는 observation을 쓰지 않으므로 판정에는 영향이 없다). 같은 턴의 도구 결과는 LLM에도 모두 전달된다(요청 원문으로 확인). 판정 ④(c)의 깨진 인수는 `arguments`로 보므로 다중 호출도 센다. 주의: system 스텝은 agent 스텝과 timestamp가 같게 찍힐 수 있어(위 파일 step 3·4가 같은 값) 60초 스텝·heavy 시간 계산의 "직전 스텝과의 간격"은 이 영향을 받지 않는지 실제 GPU 트레이스로 한 번 봐야 한다(미확인).
2. 호출은 하네스에서 **직렬 실행**이다(`tool_lock`; 도커 명령 순서 = 호출 순서). 한 턴으로 묶어서 줄어드는 것은 LLM 턴이지 도구 실행 시간이 아니다(설계의 "같은 호출 예산, 한 턴 시간"과 일치).
3. tool_call_id는 요청 history에서는 서버가 준 것(`call_1_0`…), trace에서는 ADK가 다시 붙인 것(`call_2`, `call_3`)이라 달라 보인다. 분석에서 id로 호출과 결과를 맞추지 말 것.
4. 하네스 초기 프롬프트(§P1)는 v10과 같아 병렬을 금하지도 권하지도 않는다.

한계(그대로): 실제 모델·vLLM·도커가 아니다. 모델이 실제로 여러 호출을 한 응답에 내는지는 31B만 안다.

## 3. P1 grep (`analysis/l1_probe/actbatch_p1.py`, 출력 `analysis/l1_probe/logs/actbatch_p1_grep.txt`)

컴파일된 instruction(요청 #0의 system 메시지) 길이: v10 4731자, v31 5304자(+573), v32 5093자(+362). v31·v32의 하네스 첫 user 메시지는 v10과 **동일**(2658자; `Single command timeout`, `Command output limit`, 지시 0~5번).
- 새 절이 compiled instruction에 문자 그대로 있는가: v31 **True**(573자, 402번째 문자부터), v32 **True**(362자, 402번째 문자부터). v10 대비 diff = 추가만(v31 8줄, v32 6줄).
- 새 절의 예산·턴·"one … per turn" 계열 문구:
  - v31: `One command is faster and exact`(속도 주장), `decide the next tool call, make it, then reason`. 숫자 없음.
  - v32: `issue them together in ONE turn as multiple tool calls. They cost the same call budget but one turn of time.`, `make one edit_file call per turn`(편집만 한정).
- 기존 문구(v10 = v31 = v32 공통)와의 충돌: `under 8–10 turns`(Core Objective), `## Budget: 28 tool calls, 8 minutes`, `Use at most about 10 tool calls to find and read the code`, `By your 12th tool call you must have edited a source file`, `Do not start new exploration after your 20th tool call`, `Do NOT spend turns running broad exploratory searches`. "한 턴에 호출 하나"를 요구하는 문구는 **없다**. v32의 병렬 권유는 "turn 수 절약"이라 `under 8–10 turns`와 같은 방향이다. v31의 python 실행은 도구 호출을 예산에서 쓴다(28회 안): `Never trace code by hand … run it`이 호출 예산을 늘릴 수 있다는 점은 문구상 충돌은 아니나 ①②와 ④가 함께 움직일지의 문제다.
- 하네스 첫 user 메시지: `Verify your implementation using targeted tests or inline assertions`(테스트 프레임워크가 꺼진 샌드박스에서는 `run targeted inline assertions via python3 -c "..."`라고 안내). v31의 `python3 -c` 권유와 같은 방향이고, 충돌 문구는 없다. 병렬·다중 언급은 없다.

## 4. P4 chat template 렌더링 (`analysis/l1_probe/actbatch_p4.py`, 출력 `analysis/l1_probe/logs/actbatch_p4_render.txt`; 2회 출력 sha256 동일 `71f64e48…2e2a`)

- 템플릿: Kaggle 모델 토크나이저 폴더 사본 `data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja` sha256 `94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413`(`docs/argtrace.md` §1에 같은 해시 기록), `transformers` 5.18.0 `apply_chat_template(…, add_generation_prompt=True, enable_thinking=True)`. 도구 목록은 P2에서 서버가 받은 실제 `tools`.
- vLLM 서버 로그(`data/compare_v28_gpu/vllm_server.log`): **vLLM 0.19.1**(`Initializing a V1 LLM engine (v0.19.1)`), 모델 `/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2`, `tool_call_parser: gemma4`, `reasoning_parser: gemma4`, `enable_auto_tool_choice: True`, `default_chat_template_kwargs: {enable_thinking: True}`, `max_model_len 32768`. vendor 파서(`analysis/argtrace/vendor/gemma4_tool_parser.py`, `SHA256SUMS` `682b2152…b889`)는 `docs/argtrace.md` §1에 따라 **vLLM 0.19.1 sdist에서 복사한 원본**이고 설치본과 sha256이 일치함을 확인한 것이다(`data/argtrace/real_run/installed_sha256.txt`) → Kaggle vLLM 버전과 **같다**.
- 렌더링 결과(첫 user 턴 뒤 부분; `p2_parallel` 요청 #2 history = 병렬 호출 2개 + 응답 2개, 3,152토큰):
```
<turn|>
<|turn>model
<|tool_call>call:read_file{filepath:<|"|>pkg/foo.py<|"|>}<tool_call|><|tool_call>call:run_command{command:<|"|>echo hello<|"|>}<tool_call|><|tool_response>response:read_file{value:<|"|>{"status": "ok", "filepath": "pkg/foo.py", "content": "line1 = 1\nline2 = 2\nline3 = 3", "start_line": 1, "end_line": 3, "total_lines": 3, "is_truncated": false}<|"|>}<tool_response|><|tool_response>response:run_command{value:<|"|>{"status": "ok", "stdout": "fake-output-of: echo hello", "stderr": "", "exit_code": 0}<|"|>}<tool_response|>
```
  같은 호출을 한 턴에 하나씩 보낸 순차 history의 렌더링은 `…call:read_file{…}<tool_call|><|tool_response>response:read_file{…}<tool_response|><|tool_call>call:run_command{…}<tool_call|><|tool_response>response:run_command{…}<tool_response|>`이고 길이는 **같다**(13,740자, 3,152토큰). 오류가 섞인 `p3_one_error`도 같은 모양: 오류 응답이 `response:read_file{value:<|"|>{"status": "error", "error_type": "FileReadError", …}<|"|>}`로 첫 응답 자리에 들어간다(3,119토큰).
- 판독: 호출 2개·응답 2개가 모두 렌더링되고(호출 여는 토큰 2, `<|tool_response>` 블록 2) 응답은 호출 순서대로 놓이며 `response:<함수이름>`으로 짝이 구분된다. 설계가 걱정한 "다음 턴에서 호출과 응답을 제대로 다시 그리지 못함"은 **템플릿 렌더링 수준에서는 발생하지 않는다.** 남는 미확인: 모델이 학습 때 보았을 모양이 `call,call,response,response`인지(순차 `call,response,call,response`도 한 model 턴 안에서 같은 길이로 렌더링되므로 모델 입장에서 두 모양 모두 새롭지 않을 가능성) — 이것은 31B 실측으로만 알 수 있다.

## 5. 실제 vLLM 파서 코드로 한 응답의 다중 호출 파싱 (`analysis/l1_probe/actbatch_parser_check.py`, 출력 `logs/actbatch_parser_check.txt`)

`analysis/argtrace/vllm_shim.py`(수정 없이 실행되는 vendor 파서 + 추론 파서; 비스트리밍 = 하네스 경로) 결과:

| 입력 | 결과 |
|---|---|
| thinking + 텍스트 + 호출 2개 | 호출 **2개** 파싱(`read_file{filepath,start_line,end_line}`, `run_command{command}`), content = 호출 앞 텍스트 |
| 호출 3개 | 3개 |
| 호출 사이에 텍스트 | 호출 2개, content=None |
| **첫 호출의 닫는 문자 오류**(`a.py` + 백틱 + `,start_line:3`, `argtrace`의 알려진 실패 모양) | 호출 **1개**: `filepath`가 `a.py`,start_line:3<tool_call|><|tool_call>call:run_command{command:` 까지 먹어버린다. **뒤 호출이 첫 호출의 인수로 흡수되어 사라진다.** |
| **둘째 호출의 닫는 문자 오류** | 호출 **1개**(첫째만). 둘째는 **오류 없이 삭제**. |

→ v32에서 인수 깨짐이 한 번 나면 단일 호출 때보다 영향이 크다(뒤 호출 소실/흡수, 하네스에는 오류가 안 보이고 모델은 호출 2개를 냈다고 믿는데 응답은 1개만 온다). 설계 ④의 "깨진 인수 ≤ v10"이 이 위험을 본다. 단 흡수된 경우 `bad_key`/거부 문구가 생기지 않을 수 있어 `malformed_args`가 세지 못하는 경우가 있다(첫 호출 인수에 이상한 문자열이 들어가도 키는 정상이므로). GPU 실행 후 `tool_calls` 개수(모델이 낸 호출 수)와 비교할 수 있는 지표는 없다.

## 6. P5 로컬 e4b (ollama `gemma4:e4b` 별칭, `SMOKE_LOCAL_OPENAI=1`, `tests/compare/run_local.sh` + `kernels/compare_actbatch`, 과제 rich_3535·rich_3772 × 번들 3개 = 6실행, 709.2초, exit 0; **§1-2 비교 불가·점수 판정에 쓰지 않음**)

원본: `results/actbatch_p5_local/`(git 제외; local.log, work/compare/records.jsonl·traces·patches). 표: `analysis/actbatch_p5_report.txt`(`analysis/actbatch_p5_report.py`).

| 과제 | 번들 | 상태 | 도구 호출 | LLM 턴 | 에이전트 시간 | 파싱 오류 | 다중 호출 턴 | python 실행 | heavy 스텝 |
|---|---|---|---|---|---|---|---|---|---|
| rich_3535 | v10 | done | 12 | 16 | 181.7s | 0 | 0 | 0 | 0 |
| rich_3772 | v10 | done | 13 | 15 | 149.2s | 0 | 0 | 0 | 0 |
| rich_3535 | v31 | done | 8 | 10 | 77.1s | 0 | 0 | **0** | 0 |
| rich_3772 | v31 | done | 10 | 12 | 148.2s | 0 | 0 | **0** | 1 |
| rich_3535 | v32 | done | 8 | 10 | 68.2s | 0 | **0** | 0 | 0 |
| rich_3772 | v32 | done | 7 | 9 | 64.3s | 0 | **0** | 0 | 0 |

- 파싱 오류 **0/6**, 하네스 오류 0, `error` 없음. v32의 다중 호출 턴 **0**, v31의 python 실행 **0**. e4b는 새 지시를 따르지 않았다(두 번들이 v10보다 호출·시간이 적게 나왔으나 n=2·e4b라 어떤 신호도 아니다. 읽지 않는다). 판정에 쓰지 않는다. 확인한 것은 **커널 → 번들 3개 회전 → 실제 Evaluator → trace → 새 집계(`run_metrics`) 경로가 깨지지 않는다**는 점뿐이다. 번들 실행 순서는 회전 규칙대로 과제 0은 [v10,v31,v32], 과제 1은 [v31,v32,v10].

## 7. 과제 선택 (결과 전 고정 규칙, `src/actbatch_pick.py`; 계산표 전체 `analysis/actbatch_core_pick.txt`)

규칙(설계 §과제): v10 실행 전체(비교 7개: editpath·v20·v22·v23·v24·v28·budget, v10 트레이스 **71개**, 과제 26개)에서 과제별 "completion ≥ 2,000 스텝" 수의 **실행당 평균**이 높은 순 8개. 동률이면 heavy 스텝들의 시간 합(실행당 평균), 그래도 같으면 id 순. 대조 3은 제외. 후보 = V4 목록 + V4 환경 있는 과제 23개. 스텝 시간 = 직전 스텝 timestamp와의 간격(같은 정의로 60초 초과 스텝을 세면 v10 71실행에서 **53개**로, 설계의 53과 일치한다).

| 순위 | 과제 | v10 실행 수 | heavy 스텝 합 | heavy/실행 | heavy 시간/실행(s) | 선택 |
|---|---|---|---|---|---|---|
| 1 | rich_3535 | 1 | 3 | 3.000 | 246.9 | CORE |
| 2 | rich_3521 | 1 | 2 | 2.000 | 183.9 | CORE |
| 3 | rich_3935 | 3 | 6 | 2.000 | 164.6 | CORE |
| 4 | rich_3942 | 1 | 2 | 2.000 | 155.0 | CORE |
| 5 | rich_3772 | 3 | 5 | 1.667 | 191.5 | CORE |
| 6 | rich_3063 | 2 | 3 | 1.500 | 99.2 | CORE |
| 7 | rich_3468 | 3 | 4 | 1.333 | 129.6 | CORE |
| 8 | rich_3934 | 3 | 4 | 1.333 | 125.3 | CORE |
| 9 | rich_4006 | 1 | 1 | 1.000 | 103.7 | |
| 10 | fastapi_14986 | 4 | 4 | 1.000 | 85.1 | |
| 11 | rich_3944 | 1 | 1 | 1.000 | 59.7 | |
| 12 | rich_3882 | 2 | 1 | 0.500 | 49.9 | |
| 13 | rich_3052 | 4 | 2 | 0.500 | 42.7 | |
| 14 | rich_4077 | 4 | 1 | 0.250 | 14.8 | |
| 15~ | fastapi_14463·14616·15661, rich_3105·3454·3471 … | | 0 | 0.000 | | |

- 8위와 9위 사이에 동률 없음(1.333 vs 1.000). 7·8위는 heavy/실행이 같고(4/3) 둘 다 CORE라 시간 동률 해소는 순서에 영향이 없다.
- **CORE 8 = rich_3063, rich_3468, rich_3521, rich_3535, rich_3772, rich_3934, rich_3935, rich_3942 (모두 rich)**. 대조 3(제외): rich_3905(7실행, heavy/실행 0.000), rich_3006(7, 0.429), rich_3718(6, 0.333).
- 4개(rich_3535·3521·3942 + rich_3063 2회)는 v10 실행이 1~2회뿐이라 heavy 평균이 불안정하다(설계가 1회뿐인 과제도 후보에 넣기로 했다). 저장소 편중(모두 rich)은 규칙의 결과다.
- 커널 과제 순서(11): `rich_3063, rich_3905, rich_3468, rich_3521, rich_3006, rich_3535, rich_3772, rich_3718, rich_3934, rich_3935, rich_3942` (CORE 정렬을 compare_v23과 같은 자리 0,2,3,5,6,8,9,10에, 대조를 1,4,7에).

## 8. 커널 `kernels/compare_actbatch/` (push 안 함)

- `src/make_compare2_kernel.py`에 `actbatch` 설정 추가(번들 v10/v31/v32, 과제 11개, 회전 k%3, `NEXT_TASK_MIN_S` 27분 = budget 비교와 같음, eval_config 검사는 세 번들이 같아 템플릿 그대로, 판정 `analysis/actbatch_summary.py` 내장). metadata: private, internet off, GPU, NvidiaL4, 모델 31b-it-qat-w4a16-ct/2, 데이터셋 wheelhouse(기존 비교 커널과 같음).
- (준비 시 값, 개정 1 이전; 현재 값은 아래 시간 가드 항목) `compare_actbatch.py` 130,912 B, py sha256 `e58605d17c9f93959e27888520f7608ea4708eac30486950d5e2bd2b5ba77ca5`(2회 생성 동일), `kernel-metadata.json` sha256 `d8a83918410c5334e3cd3498ebd9bc726eba173e56459922e38839caf4492a7a`, id `weense/gemma4-compare-actbatch`.
- **기존 커널 재생성은 바이트까지 동일 YES×7**: compare_v20·v22·v23·v24·v28·budget·v4full_v10(py·metadata 모두; 수정 전 코드로 만든 결과와, 그리고 저장소에 있는 `kernels/` 폴더와 모두 일치).
- DRYRUN(`tests/compare/run_dryrun.sh`, 가짜 모델·가짜 TaskResult, 판정값 무의미): exit 0, 11/11 완주, 내장 `actbatch_summary` 보고서 출력까지 동작. 서버 단계 전 sha 대조는 템플릿 그대로(번들 3개 zip을 바이트로 내장하고 실행 때 같은 zip을 다시 만들어 sha256 비교).
- **시간 가드 🟡 → 개정 1로 240분 (t_edb49838, 해결됨)**: 준비 때 템플릿 `TOTAL_LIMIT = 170분`이 설계의 "벽시계 약 3.2h"와 안 맞아 DRYRUN 305초에서 마지막 과제가 건너뛰어져 10/11이었다(`results/actbatch_dryrun_guard/dry.log`). 설계 개정 1이 이 설정에서만 `TOTAL_LIMIT = 240 * 60`으로 올렸다: `src/make_compare2_kernel.py`의 `_ACTBATCH_TPL_PATCH`에 항목을 추가해 템플릿의 상수 줄과 170분이 적힌 주석 3곳(상단 7행, 루프 머리말, 가드 주석)을 바꿨다. `NEXT_TASK_MIN_S` 27분·`TASK_WALL_CAP`·회전·과제 순서는 그대로다. 실행당 ~409초까지 11과제를 모두 시작한다(시작 약 500초 + 10×3×x ≤ 14400−1620). 예상 벽시계는 약 3.2h 그대로, 최악일 때 4h(쿼터 2배 차감으로 8h).
  - 새 커널: `compare_actbatch.py` 135,238 B, py sha256 `58c0bc706db6f4e3a283c23e51999c7783878f31734a6eab4af9dc998f144900`(2회 생성 동일), metadata sha256 `d8a83918…92a7`(불변). 새 커널에 `TOTAL_LIMIT = 240 * 60` 1줄, `170 * 60` 0줄. 기존 커널 7개 재생성 바이트 동일 YES×7(py·metadata 14파일 모두 수정 전 결과와 일치).
  - DRYRUN(개정 1, 가짜 모델, 판정값 무의미, 상한 14,400초): `COMPARE_FAKE_ADVANCE_S=330` → 11/11 완주, 33기록, 내장 보고서 끝까지 출력, exit 0. `=420` → **11과제 모두 시작**(DRYRUN은 vLLM 기동 시간 약 500초가 없어서 과제 11 시작 시점 경과 12,600초 < 가드 12,780초; 설계의 실행당 409초 한계와 일치하는 결과). 가드가 살아 있다는 증거는 같은 조건에서 시작 오프셋을 흉내 낸 두 실행: `=430` → 과제 10개까지 시작, `time guard: remaining 1498s < 1620s -> skip ['rich_3942']`; `=420` + 상한 13,900초(=500초 오프셋 환산) → 10개 시작, `remaining 1298s < 1620s -> skip ['rich_3942']`. 넷 모두 보고서 끝까지 출력(`results/actbatch_r1_dryrun_{330,420,430,420_lim13900}/dry.log`, git 제외).

## 9. 판정 스크립트 (`analysis/actbatch_summary.py`, `tests/actbatch_summary/`)

**개정 1의 판정 변경 (2026-11-04, 설계 §개정 1, t_edb49838, GPU 실행·결과 전에 고정; 아래 준비 때 서술 중 "파서·하네스 오류 0 / 깨진 인수 ≤ v10"과 "완주 하한을 두지 않았다"는 이 항목으로 대체된다)**
- 상수 3개 추가: `MIN_COMPLETE = 8`, `V32_PARSE_SLACK = 1`, `V32_MAL_TASK_SLACK = 2`. v31 규칙과 다른 상수는 불변.
- 완주 과제 < 8이면 v31·v32 둘 다 최종 `측정 불가(완주 N/11 < 8) → LB에 올리지 않음`(DISCARD·PASS·보류보다 우선; 항목별 값은 그대로 출력).
- v32 ④ = (a) 하네스 오류 v10·v32 모두 0, (b) v32 파서 오류 합 ≤ v10 합 + 1(records의 모든 실행), (c) 깨진 인수 **발생 과제 수**(완주 과제 중 m1 ≥ 1) v32 ≤ v10 + 2, (d) 대조 해결 ≥ v10 − 1. 보고서 detail에 (a)~(d)의 값과 한도가 모두 찍힌다. 깨진 인수 합계는 참고(ref)로만 남는다.
- 참고 지표 `cross_call_absorb`(인수 값 문자열, 중첩 포함에 `<|tool_call>`, `<tool_call|>`, 정규식 `call:[A-Za-z_]\w*\{`가 있는 호출 수): 번들별 합과 과제별을 출력, 판정에는 쓰지 않음(두 judge의 ref와 번들별 집계·과제별 표에 있음).
- 테스트 **34/34**(기존 27 + 신규 7; 옛 ④ 시험 1개와 가짜 폴더 시험 2개는 새 규칙에 맞게 고침): 완주 7→측정 불가·8→정상(v31·v32), 측정 불가가 DISCARD/보류를 덮음, 파서 v10=1·v32=2 PASS / v10=0·v32=2 FAIL / v10=2·v32=0 PASS / 경계 v10+1, 발생 과제 v10=1·v32=3 PASS / v32=4 FAIL(합계 99여도 발생 과제 수가 한도 안이면 PASS), 하네스 오류 v10 쪽 1 → FAIL(유지), detail에 (a)~(d) 값·한도, 흡수 카운터(`<tool_call|><|tool_call>call:run_command{`를 품은 filepath → 1, 정상 인수 → 0, 중첩, 판정 불변), 완주 7 가짜 폴더 흐름.
- 변이: 기준값 **13/13**(기존 10 + `MIN_COMPLETE` 8→7·8→9, `V32_PARSE_SLACK` 1→0·1→2, `V32_MAL_TASK_SLACK` 2→1·2→3 = 신규 6방향 6/6, 위·아래 모두 잡힘), 규칙 변이 **9/9**(기존 6: 옛 ④ 두 개는 코드가 사라져 새 ④(c) 경계·(b) 파서 판정 포함으로 옮김 + ④(a) v10 쪽 하네스 추가 1 → 7, 신규: (c)를 발생 과제 수 대신 합계로 바꿈, v31 완주 하한 적용 제거). 출력 `analysis/actbatch_mutation.out`.
- 잡음 참고(`--noise-ref`, `analysis/actbatch_noise_ref.{txt,json}`) 추가 행 — v23 / v24 / v28 비교의 v10: **깨진 인수 발생 과제 수 4 / 2 / 3**(범위 2–4, 2.0배; 같은 실행의 깨진 인수 합계는 24 / 5 / 20), **cross_call_absorb 0 / 0 / 0**, 파서 오류 1 / 0 / 2.

- 설계의 정의·①~⑤·최종 문구를 수치를 바꾸지 않고 구현했다: v31 `0.5 / 0.8 / 1.3(참고) / 0.90 / 하네스 0·대조 ≥ v10−1`, v32 `0.20 / 0.85 / 0.90 / 오류 0·깨진 인수 ≤ v10·대조 ≥ v10−1`. 최종: `DISCARD: 지시 불이행`, `DISCARD: <항목>`, `PASS`.
- **해석으로 정한 것(숫자 아님)**: (a) v31 "①②가 둘 다 미달이면 지시 불이행, ①②가 아니고 ④나 ⑤가 미달이면 DISCARD: <항목>, 그 밖이면 PASS" → ①②가 **둘 다** FAIL일 때만 지시 불이행, **하나만** FAIL이면 ④⑤로 판정(보고서 참고란에 "①② 중 하나만 미달" 메모); (b) "시간"·모든 합은 번들 3개가 모두 `done`인 **완주 과제**만; (c) LLM 턴 = records `total_llm_calls`; (d) 파서 오류 = records `parse_error_hits` 합, 하네스 오류 = status `exception`/`cut_by_task_wall_cap`(budget_summary와 같음); (e) python 실행 = 명령 조각(`&&`, `;`, `|`, 줄바꿈으로 분할)의 첫 낱말이 `python*`이거나 `*.py`(`python3 -m pytest …`도 포함, `cat > x.py <<EOF`는 제외); (f) 설계가 정하지 않은 상태 추가: M5 입력이 없거나 행이 빠졌으면 그 항목은 `보류`, FAIL이 없을 때 최종은 `보류 → M5(V4 채점) 입력 후 다시 판정`, 완주 0이면 `측정 불가`. **완주 과제 수의 하한은 두지 않았다**(sibling/budget 때 추가한 6 같은 설계 밖 숫자를 넣지 않음) — 보고서가 `완주 N/11`을 항상 맨 앞에 출력한다. 하한을 둘지는 reviewer-bot 결정.
- 단위 시험 **27/27 통과**(`tests/run_tests.sh tests/actbatch_summary -q`): v31 ①~⑤ 각각의 FAIL·경계(기준값 그대로 통과, 한 단계 위 FAIL), PASS 경로, ①②는 하나만/둘 다 미달, 지시 불이행·항목 DISCARD 문구 분기, 항목 여러 개 나열, 보류(M5 없음/행 누락)와 FAIL 우선, 측정 불가, ③ 참고(1.3x 경계, 최종에 영향 없음); v32 ①~④ 각각(깨진 인수 ≤ v10 경계, 파서 오류, v10 쪽 오류, 대조 v10−1 경계), 호출 턴 0, 편집 묶음 수 참고; `is_python_exec` 판별 16건; `run_metrics`(heavy 2000 경계, 60초 경계(61>60, 60 아님), 다중 호출, 편집 묶음); 가짜 번들 폴더 전체 흐름 2종(완주/미완주·하네스 오류).
- **변이 시험** `tests/actbatch_summary/mutation_check.py`(출력 `analysis/actbatch_mutation.out`): 기준값 **0.5, 0.8, 0.90(v31 ④), 0.90(v32 ③), 0.20, 0.85** 를 위·아래로 바꾼 복사본에서 모두 테스트 실패 → 설계의 5개 기준값 **5/5 잡힘**(0.90은 두 곳 각각 잡혀 총 6/6). 참고 상수 1.3, 2000, 60, 대조 슬랙 1 도 4/4, 판정 규칙 변이 6/6. 합계 기준값 위·아래 변이 10/10 상수 모두 잡힘. 원본은 27 passed.
- **잡음 참고** (`python3 analysis/actbatch_summary.py --noise-ref`, 출력 `analysis/actbatch_noise_ref.txt`; v23·v24·v28 비교의 v10_temp10 세 번 실행, 각 11과제 모두 done; 과제 집합이 달라 판정에는 쓰지 않음):

| 지표 | v23 비교 v10 | v24 비교 v10 | v28 비교 v10 | 범위 (min–max) | max÷min |
|---|---|---|---|---|---|
| 평균 시간 T (s) | 235.2 | 257.7 | 247.0 | 235.2–257.7 | 1.096 |
| heavy 스텝 합 / 실행당 | 6 / 0.55 | 11 / 1.00 | 5 / 0.45 | 5–11 / 0.45–1.00 | 2.20 |
| 스텝당 completion 토큰 | 295.5 | 377.3 | 282.9 | 282.9–377.3 | 1.334 |
| 실행당 python 실행 수 | 2.45 | 2.45 | 3.00 | 2.45–3.00 | 1.224 |
| 다중 호출 턴 / 비율 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 | – |
| 실행당 LLM 턴 | 23.27 | 19.45 | 25.64 | 19.45–25.64 | 1.318 |
| 60초 스텝 합 | 7 | 10 | 6 | 6–10 | 1.667 |
| 깨진 인수 | 24 | 5 | 20 | 5–24 | 4.8 |
| 하네스 오류 / 파서 오류 | 0 / 1 | 0 / 0 | 0 / 2 | 0 / 0–2 | – |

  읽는 법(해석 아님, 수치 비교): v31 ① 기준(0.5×v10)과 ② 기준(0.8×v10)은 v10 자신의 세 번 실행 사이 변동(heavy 합 2.2배, 스텝당 토큰 1.33배)과 같은 크기이거나 작다. 같은 11과제가 아니어도 v10끼리 heavy 합이 5~11로 흔들리므로 ① 0.5× 기준은 v10의 같은 커널 실행값에 대한 상대 비교임을 기억해야 한다(커널 안에서 v10을 같이 돌린다). v32 ② LLM 턴 0.85×는 v10 실행 간 1.318배 변동보다 작은 15% 이므로 v10 한 번의 잡음으로도 넘나들 수 있다. 시간 ③ 0.90×는 v10 간 1.096배 변동(약 9%)과 비슷하다. v10의 다중 호출 턴은 3번 모두 0이어서 v32 ①(≥ 0.20)은 잡음과 무관하게 지시 이행만 본다. 깨진 인수 v10 5~24는 편차가 커서 v32 ④의 `≤ v10`은 같은 커널의 v10 값에 의존한다.

## 10. 재현

```bash
python3 src/make_actbatch_bundles.py                                # 번들 폴더 2개(이미 만든 뒤에는 채점·제출 전에만)
python3 src/build_zip.py submissions/v31_act submissions/v31_act.zip
python3 src/presubmit_check.py v31_act                              # 1~5·8 PASS (6·7은 push·제출 단계라 FAIL 표시)
.venv_h0211/bin/python analysis/l1_probe/actbatch_probe.py all      # P1~P3 (10 시나리오 × 2)
.venv_h0211/bin/python analysis/l1_probe/actbatch_p4.py             # P4
python3 analysis/l1_probe/actbatch_p1.py; python3 analysis/l1_probe/actbatch_parser_check.py
python3 src/actbatch_pick.py                                        # CORE 8
python3 src/make_compare2_kernel.py actbatch                        # 커널
tests/run_tests.sh tests/actbatch_summary -q; .venv/bin/python tests/actbatch_summary/mutation_check.py
```
