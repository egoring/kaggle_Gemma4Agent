# SFT 데이터 변환 파이프라인 (궤적 → 대화 jsonl)

`src/sft/trace_to_sft.py` — CPU 전용, 학습·GPU·외부 다운로드 없음. 데이터 출처와 무관하게 하네스 궤적 형식만 입력으로 받는다. **실제 궤적으로는 아직 한 번도 돌려 보지 않았다**(합성 픽스처만 검증, 아래 "한계").

## 실행
```
python src/sft/trace_to_sft.py RESULTS_DIR [RESULTS_DIR ...] --out out/sft.jsonl [옵션]
```
Python 3.13(`/opt/anaconda3/bin/python`)에서 검증. 필요한 것: `jinja2`, `transformers`(파서 규칙 사용). `adk_eval_core`는 import하지 않는다(JSON을 직접 읽음).

## 입력
`swegemma eval --results-dir` 폴더(HARNESS_README §9.2):
- `task_results.jsonl` — 줄마다 `instance_id`, `resolved` …
- `traces/trace_<instance_id>.json` — `SessionTrace.save()`가 쓴 ATIF-v1.7(`steps`). 구 형식(`entries`)도 읽는다.
  스키마 출처: `.venv/lib/python3.12/site-packages/adk_eval_core/tracing/{trace,atif_converter}.py` (adk-eval-core 0.1.0).
  하네스가 `system_instruction`, `task_prompt`를 trace에 기록한다(`swegemma/harness/agent_runner.py` L446~470).

## 출력
- `out.jsonl`: 한 줄 = 한 궤적 `{"instance_id", "messages", "tools", "meta"}`. messages는 OpenAI 스타일
  (system → user → assistant{tool_calls: [{id, function:{name, arguments(dict)}}]} → tool{tool_call_id, name, content} … → submit_patch 호출).
- `manifest.json`: 입력 경로, 행 수(전체/해결/제외 사유별), 출력·스크립트·템플릿·valset sha256, 생성 시각, `excluded_v2_overlap`(+사유 detail), `kept_instances`, 라운드트립 통과 수.
- 출력은 임시 파일에 쓴 뒤 교체한다. 오염 검사가 실패하면 아무것도 쓰지 않는다.

## 옵션
| 옵션 | 기본 | 설명 |
|---|---|---|
| `--keep-thoughts` | 끔 | thinking을 assistant `reasoning`으로 포함(기준선 v5는 생각 OFF) |
| `--include-unresolved` | 끔 | **분석 전용.** 미해결 궤적도 포함. V2 제외는 그대로 적용 |
| `--max-tokens` | 32768 | 초과 궤적 제외(manifest `too_long`) |
| `--valset` | 없음(반복 가능) | **추가** 제외 목록. 기본 `data/valset/valset_v2.txt`는 항상 읽고 이 옵션은 합집합만 한다(대체 불가) |
| `--tasks-jsonl` | `data/raw/tasks.jsonl` | **필수.** V2 과제 problem_statement의 `#N`·`issues/N`·`pull/N` 참조를 읽는다. 경로가 없거나 읽을 수 없거나 V2 47개 id 중 하나라도 없으면 exit 1(출력·manifest 없음). id만 비교하는 폴백과 끄는 옵션은 없다 |
| `--tools-json` | 없음 | OpenAI 스타일 도구 선언 리스트(trace에는 도구 선언이 없음) |

V2 과제를 학습 데이터에 넣는 옵션은 **없다**(오염 검사를 끄는 CLI 옵션 없음).

## 필터 순서와 제외 사유
1. `duplicate_instance` (같은 id가 여러 폴더/줄에 있으면 첫 번째만)
2. `v2_overlap` — **모든 과제에 먼저 적용**(해결 여부 무관). 같은 id / 같은 저장소 + 같은 번호 / 후보 prompt가 V2 과제가 가진 `#N`·issues/N·pull/N과 같은 저장소에서 같은 번호를 참조
3. `unresolved` (`--include-unresolved`가 아니면)
4. `missing_trace`, `malformed_trace`(task_prompt·tool_call·submit_patch 없음, 응답 짝 불일치 등)
5. `too_long`
6. `roundtrip_mismatch`

## 오염 검사 규칙 (끌 수 없음)
- AGENTS §1-5: V2(47개, `valset_v2.txt`)와 겹침 0. 기본 V2 목록은 항상 읽고(`--valset`은 추가 목록 합집합일 뿐 대체 불가), 파일이 없거나 정확히 47줄이 아니면 exit 1. manifest에 기본 목록 sha256 기록.
- **tasks.jsonl도 필수(fail closed).** (repo, #N) 키 81개 중 34개는 V2 problem statement에서만 나온다. 파일이 없으면(`data/`는 .gitignore라 새 clone·다른 머신에서 흔함) 예전엔 경고 없이 id만 비교해 n_keys가 47로 줄었다. 이제 경로가 없거나 읽을 수 없거나(JSON·UTF-8 오류) V2 47개 id 중 하나라도 없으면 `ContaminationError` → exit 1, 출력·manifest 없음. manifest `v2`에 `tasks_sha256`, `n_v2_found_in_tasks`(정상 47), `n_keys`(정상 81)를 적는다. 폴백·우회 옵션 없음.
- 필터와 별도로 **쓰기 직전 독립 재검사**(`assert_no_overlap`)를 두 번 한다(메모리상 항목, 쓸 바이트 재스캔). 하나라도 걸리면 exit 1, 출력·manifest 없음.
- 한계: "같은 PR/이슈" 판정은 id의 숫자와 텍스트 속 번호 참조로 한 근사다. 저장소 번호 체계가 PR/이슈 구분 없이 하나의 번호공간이라는 전제(GitHub 기준 맞음)이고, 번호 없이 서술만 겹치는 경우는 못 잡는다. 외부 데이터를 쓸 때는 AGENTS §2대로 별도 사용자 판단 필요.

## 변환 형식 (Gemma 4 채팅 템플릿)
- 템플릿: `src/sft/gemma4_chat_template.jinja` = https://huggingface.co/google/gemma-4-31B-it/raw/main/chat_template.jinja ("Google Gemma 4 Canonical Chat Template", 2026-07-09 게시, 2026-10-05 받음, sha256 `ae53464b…c6d4`, 테스트가 고정).
- 렌더 결과: `<|tool_call>call:NAME{k:<|"|>v<|"|>}<tool_call|><|tool_response>response:NAME{...}<tool_response|>`.
- 대회 서빙은 vLLM `tool_call_parser=gemma4`, `reasoning_parser=gemma4`(HARNESS_README §3.1). 로컬엔 vLLM이 없어 같은 형식을 정의하는 transformers의 `_RESPONSE_TEMPLATE_FALLBACKS[("gemma4",)]`로 다시 파싱한다.
- 토큰 수는 추정: `max(trace가 보고한 호출당 prompt+completion 최대값, ceil(렌더 글자 수 / 3.5))`. 토크나이저를 쓰지 않았다.

## 라운드트립 검사
궤적마다 렌더 → `<|turn>model … <turn|>` 구간 파싱 → 도구 호출 수·이름·인자(dict)가 원본과 같은지, `<|tool_response>` 블록 수가 tool 메시지 수와 같은지 확인. 다르면 `roundtrip_mismatch`로 제외한다(예: 인자 문자열에 `<|"|>` 구분자가 들어 있는 경우).

## 한계 (실제 궤적 미검증)
- 실제 궤적이 아직 없다. 테스트는 합성 픽스처(진짜 `SessionTrace` 클래스로 만든 가짜 내용)뿐이라, 실제 하네스 trace의 필드(예: 서브에이전트 author, `usage` 위치, 도구 결과의 JSON 형태)와 어긋날 수 있다. 1단계 궤적이 나오면 첫 실행에서 `malformed_trace`·`roundtrip_mismatch` 개수부터 본다.
- trace에는 루트 에이전트의 instruction과 첫 프롬프트만 있다. v5처럼 서브에이전트(explore/coder)가 있으면 각자의 instruction·도구 선언은 없고 한 대화로 이어 붙인다 → 모델이 실제로 본 컨텍스트와 다르다.
- 컨텍스트 압축(`compaction`) 항목은 재현하지 않는다. 압축이 있었던 궤적은 `meta.n_compactions>0`, manifest `with_compaction`에 표시.
- 같은 라운드의 도구 응답 짝짓기는 도구 이름 우선 FIFO다(병렬 호출이 같은 이름이면 순서 가정).
- 템플릿 렌더에서 `tools`를 넣지 않으면 시스템 턴에 도구 선언이 빠진다. SFT 전에 `--tools-json`을 정할 것.
- `--keep-thoughts`일 때 렌더는 템플릿 규칙(마지막 user 이후 턴의 reasoning만 출력)을 따른다. 템플릿 설명서의 "도구 호출 턴에서는 생각을 지우지 않는다" 규칙과 `preserve_thinking` 기본값 차이는 미검토.
- 학습 데이터로 써도 되는지(출처·라이선스·결과 분포)는 이 도구의 범위 밖이다. SWE-Gym §4.2: 자기 모델 궤적을 섞으면 떨어진 사례 있음.
- 테스트: `tests/sft/make_fixtures.py`(프로젝트 `.venv`로 실행)가 `tests/sft/fixtures/synth_run`를 만든다. pytest 실행 명령: `cd ~/kaggle/gemma4-agent && /opt/anaconda3/bin/python -m pytest tests/sft -q`(`.venv`에는 pytest 없음).
