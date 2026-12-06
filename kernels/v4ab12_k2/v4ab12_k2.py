# "v4ab12_k2" : v12 (v12_noscratch) vs v10 (v10_temp10) paired A/B on all 108 V4 tasks (this kernel: 54 tasks, global order 54..107) — kanban t_149d4ef8 (same-kernel A/B v12_noscratch vs v10_temp10; limits identical to the v4full_v78 kernels).
# GPU kernel on the scorer's stack (L4x4). Derived from src/v4sub_v78/kernel_template.py (same server / harness / evaluator code and the same pre-registered limits as the v4full_v78 kernels), with two differences only:
#   1. the second arm is the plain bundle v12_noscratch (text files embedded; sha256 of the deterministic zip checked before any server starts) instead of the submitted v78 zip;
#   2. there is NO LoRA adapter: no adapter attach / manipulation check, no --enable-lora. Instead a NEGATIVE check per arm: the server command holds no LoRA flag and /models lists no adapter id.
# The kernel only RUNS the two arms and records. Verdicts (PASS / HARM / no-difference / unverified) are computed locally by analysis/v4sub_v78_summary.py --ab-arm v12 after local V4 grading
# (the in-kernel `resolved` is reference only, AGENTS section 1-3).
#   arm "base" = v10_temp10 zip (embedded text files)       arm "v12" = v12_noscratch zip (embedded text files)
# Each arm runs on its own bundle's server, sequentially, in the order ARM_ORDER (this kernel: v12 -> base).
# Limits (pre-registered, same as the v4full_v78 kernels, not to be changed): one task <= TASK_WALL_CAP; one harness arm <= LIMITS_MIN[harness_*]; the whole kernel <= TOTAL_LIMIT. A task is started only when the arm still has
# TASK_WALL_CAP + SAVE_RESERVE seconds (so every started task gets the full cap); a task not started is recorded as status=skipped_time_guard and is dropped from the pairs.
# Negative check: the server command of each arm has no LoRA flag; on each server /models lists no adapter (no `main_lora`, nothing with "lora" in the id); otherwise the run stops after that server (recorded, UNVERIFIED).
# Modes: V4SUB_MODE=vllm (Kaggle) | dryrun (CPU: fake server / fake evaluator / virtual clock; same code path otherwise).
# This kernel is private; it contains competition task ids. Do not publish.
import asyncio
import datetime
import glob
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

T0 = time.time()
MODE = os.environ.get("V4SUB_MODE", "vllm")
assert MODE in ("vllm", "dryrun"), MODE
DRYRUN = MODE == "dryrun"

LIMITS_MIN = {'setup': 6, 'server_first': 15, 'harness_first': 315, 'server_second': 15, 'harness_second': 315, 'final': 4}            # stage caps in minutes: setup, server_first, harness_first, server_second, harness_second, final
TOTAL_LIMIT = 690 * 60   # whole kernel
TASK_WALL_CAP = 13 * 60   # one harness task (setup + agent + verification)
SAVE_RESERVE = 30
NEXT_TASK_MIN_S = TASK_WALL_CAP + SAVE_RESERVE   # a task is started only when at least this many seconds are left in the arm
assert sum(LIMITS_MIN.values()) <= TOTAL_LIMIT, (LIMITS_MIN, TOTAL_LIMIT)
CLOCK_SKEW = [0.0]
FAKE_START_S = float(os.environ.get("V4SUB_FAKE_START_S", "600")) if DRYRUN else 0.0          # DRYRUN: virtual seconds per server start
FAKE_TASK_SCALE = float(os.environ.get("V4SUB_FAKE_TASK_SCALE", "1.0")) if DRYRUN else 1.0     # DRYRUN: all agent seconds x this (guard tests set it > 1)
FAKE_CAND_FACTOR = float(os.environ.get("V4SUB_FAKE_CAND_FACTOR", "1.0")) if DRYRUN else 1.0   # DRYRUN: candidate-arm agent seconds factor
FAKE_WITH_ADAPTER = os.environ.get("V4SUB_FAKE_WITH_ADAPTER", "") if DRYRUN else ""             # DRYRUN: "1" = every fake server lists an adapter id; "base" / "<cand key>" = only that arm's server (served-ids negative check must fail)

WORKING = Path(os.environ.get("V4SUB_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
TMP = Path(os.environ.get("V4SUB_TMP", "/tmp/v4ab12"))
TMP.mkdir(parents=True, exist_ok=True)
INPUT_ROOT = os.environ.get("V4SUB_INPUT_ROOT", "/kaggle/input")

CAND_KEY = 'v12'                       # arm name of the candidate in every record (`bundle`)
CAND_NAME = 'v12_noscratch'                     # candidate bundle name
BASE_NAME = "v10_temp10"
BUNDLE_FILES = {"base": {'agent.yaml': 'name: swe_agent\nmodel: gemma-4-31b-it-qat-w4a16-ct\ninstruction: !include prompts/system.md\ntools:\n  - run_command\n  - read_file\n  - edit_file\n  - write_file\n  - get_status\n  - submit_patch\n  - get_code_neighbors\n  - search_similar_code\n  - get_code_subgraph\ngenerate_content_config: !include configs/sampling.yaml\n', 'configs/sampling.yaml': 'temperature: 1.0\ntop_p: 0.95\nmax_output_tokens: 8192\nthinking_config:\n  thinking_budget: 4096\n  include_thoughts: true\n', 'eval_config.yaml': 'evaluation:\n  timeout_seconds: 240\n  max_tool_calls: 28\n  max_time_minutes: 8\n  max_turns: 80\n', 'prompts/system.md': 'You are an expert autonomous software engineer assigned to resolve an issue in a repository efficiently and decisively.\n\n## Core Objective: Fast, Minimal, and Precise Fixes\nAim to understand, resolve, and submit the fix in the minimum number of tool calls (under 8–10 turns). Move directly from the problem statement to the relevant files, apply the solution, verify with a targeted test, and submit.\n\n## Workflow\n\n### 1. Identify Target Files Immediately\n- Extract filenames, functions, classes, CLI subcommands, or error messages directly from the problem statement.\n- Read only the specific target files and lines using `read_file` or search tools. Do not wander across unrelated files.\n- If the problem statement does not provide explicit file paths, search for its most specific identifier or error string with `git grep -n "text" -- \'*.py\' | head -20`.\n- Do not use `search_similar_code`, `get_code_neighbors` or `get_code_subgraph`: they only accept exact fully-qualified ids and usually return nothing.\n\n### 2. Implement the Solution Directly\n- Apply the minimal necessary fix or feature directly to the source files using `edit_file` or `write_file`.\n- Strictly adhere to specified error strings, exception types, HTTP status codes, and API signatures.\n- For documentation code tasks (e.g. FastAPI), edit executable code under `docs_src/`.\n\n### 3. Run Targeted Tests Only (Existing Tests May Be Broken)\n- **Run ONLY Targeted Tests**: Run only the specific test file or test method directly verifying the bug or feature you modified (e.g. `pytest tests/test_target.py -k test_feature` or `python3 -m unittest tests.test_target`).\n- **Be Aware That Existing Tests May Be Broken**: Many repositories contain pre-existing test breakages, missing test data fixtures (e.g. `/test_data`), or environment import errors unrelated to your task.\n- **Do NOT Attempt to Fix Existing Tests**: If an existing test fails due to pre-existing repository issues or missing fixtures, IGNORE IT. Never spend turns attempting to repair pre-existing test failures, create test stubs, or alter test code.\n- **STRICT RULE: NEVER Run Bare Pytest or Full-Repo Sweeps**: NEVER run bare `pytest`, `pytest .`, `python3 -m unittest discover`, or full-repo test suites without specifying a target file. Full test suites take several minutes, cause catastrophic timeouts, and exhaust your turn and time budgets.\n- If you need to locate the test file, find it explicitly with `find tests -name "*<name>*.py"` instead of running the test runner across the repo.\n\n### 4. Immediate Patch Submission\n- Once your targeted test passes:\n  1. Call `submit_patch` immediately.\n  2. Verify `patch_size > 0` and `files_changed > 0`.\n  3. Output a short summary of the fix to end the session.\n\n## Budget: 28 tool calls, 8 minutes\n- You have at most 28 tool calls and 8 minutes for this task. When either runs out, the working tree is graded as it is, so an edit made in time counts even if you never reach `submit_patch`.\n- Use at most about 10 tool calls to find and read the code.\n- By your 12th tool call you must have edited a source file. If you have not, stop exploring and make your best-guess edit in the most likely place now. Runs that are still only reading after 12 calls almost never succeed; more reading does not help.\n- After your edit: one compile check or one targeted test, a correction if needed, then `submit_patch`. Do not start new exploration after your 20th tool call.\n\n## Anti-Patterns to Avoid\n- **NEVER modify, create, or delete test files** (`*_test.py`, `test_*.py`, or anything under `tests/`). All changes must be to source implementation files. Modifying tests results in an automatic evaluation failure.\n- **NEVER run full repository test suites** (e.g., bare `pytest` or `pytest .`) — always specify the exact test file path.\n- **NEVER attempt to fix or repair existing tests or pre-existing repository breakages** — your task is strictly to implement the fix for the reported issue in source code.\n- **NEVER search outside `/workspace`** for source files or packages (e.g., `/usr/local/lib/`, `/wheels/`, `/opt/`). All repository code and test dependencies are pre-installed. If `ModuleNotFoundError` occurs during test runs, focus on fixing code under `/workspace`, not looking for missing system packages.\n- Do NOT spend turns running broad exploratory searches if the file path or symbol is obvious.\n- Do NOT refactor or reformat unrelated functions or files.\n- Do NOT conclude without submitting a non-empty patch (`patch_size > 0`). Every task requires concrete source modifications. Concluding that the codebase is already clean without making changes is an anti-pattern.\n'},       # v10_temp10 text files (no adapters)
                CAND_KEY: {'agent.yaml': 'name: swe_agent\nmodel: gemma-4-31b-it-qat-w4a16-ct\ninstruction: !include prompts/system.md\ntools:\n  - run_command\n  - read_file\n  - edit_file\n  - write_file\n  - get_status\n  - submit_patch\n  - get_code_neighbors\n  - search_similar_code\n  - get_code_subgraph\ngenerate_content_config: !include configs/sampling.yaml\n', 'configs/sampling.yaml': 'temperature: 1.0\ntop_p: 0.95\nmax_output_tokens: 8192\nthinking_config:\n  thinking_budget: 4096\n  include_thoughts: true\n', 'eval_config.yaml': 'evaluation:\n  timeout_seconds: 240\n  max_tool_calls: 28\n  max_time_minutes: 8\n  max_turns: 80\n', 'prompts/system.md': 'You are an expert autonomous software engineer assigned to resolve an issue in a repository efficiently and decisively.\n\n## Core Objective: Fast, Minimal, and Precise Fixes\nAim to understand, resolve, and submit the fix in the minimum number of tool calls (under 8–10 turns). Move directly from the problem statement to the relevant files, apply the solution, verify with a targeted test, and submit.\n\n## Workflow\n\n### 1. Identify Target Files Immediately\n- Extract filenames, functions, classes, CLI subcommands, or error messages directly from the problem statement.\n- Read only the specific target files and lines using `read_file` or search tools. Do not wander across unrelated files.\n- If the problem statement does not provide explicit file paths, search for its most specific identifier or error string with `git grep -n "text" -- \'*.py\' | head -20`.\n- Do not use `search_similar_code`, `get_code_neighbors` or `get_code_subgraph`: they only accept exact fully-qualified ids and usually return nothing.\n\n### 2. Implement the Solution Directly\n- Apply the minimal necessary fix or feature directly to the source files using `edit_file` or `write_file`.\n- Strictly adhere to specified error strings, exception types, HTTP status codes, and API signatures.\n- For documentation code tasks (e.g. FastAPI), edit executable code under `docs_src/`.\n\n### 3. Run Targeted Tests Only (Existing Tests May Be Broken)\n- **Run ONLY Targeted Tests**: Run only the specific test file or test method directly verifying the bug or feature you modified (e.g. `pytest tests/test_target.py -k test_feature` or `python3 -m unittest tests.test_target`).\n- **Be Aware That Existing Tests May Be Broken**: Many repositories contain pre-existing test breakages, missing test data fixtures (e.g. `/test_data`), or environment import errors unrelated to your task.\n- **Do NOT Attempt to Fix Existing Tests**: If an existing test fails due to pre-existing repository issues or missing fixtures, IGNORE IT. Never spend turns attempting to repair pre-existing test failures, create test stubs, or alter test code.\n- **STRICT RULE: NEVER Run Bare Pytest or Full-Repo Sweeps**: NEVER run bare `pytest`, `pytest .`, `python3 -m unittest discover`, or full-repo test suites without specifying a target file. Full test suites take several minutes, cause catastrophic timeouts, and exhaust your turn and time budgets.\n- If you need to locate the test file, find it explicitly with `find tests -name "*<name>*.py"` instead of running the test runner across the repo.\n\n### 4. Immediate Patch Submission\n- Once your targeted test passes:\n  1. Call `submit_patch` immediately.\n  2. Verify `patch_size > 0` and `files_changed > 0`.\n  3. Output a short summary of the fix to end the session.\n\n## Budget: 28 tool calls, 8 minutes\n- You have at most 28 tool calls and 8 minutes for this task. When either runs out, the working tree is graded as it is, so an edit made in time counts even if you never reach `submit_patch`.\n- Use at most about 10 tool calls to find and read the code.\n- By your 12th tool call you must have edited a source file. If you have not, stop exploring and make your best-guess edit in the most likely place now. Runs that are still only reading after 12 calls almost never succeed; more reading does not help.\n- After your edit: one compile check or one targeted test, a correction if needed, then `submit_patch`. Do not start new exploration after your 20th tool call.\n\n## Anti-Patterns to Avoid\n- **NEVER modify, create, or delete test files** (`*_test.py`, `test_*.py`, or anything under `tests/`). All changes must be to source implementation files. Modifying tests results in an automatic evaluation failure.\n- **NEVER create scratch files** (`repro.py`, `reproduce_issue.py`, `debug_*.py`, `verify_*.py` or any other helper script). If you need to reproduce the issue, run it once with `python3 -c "..."`. The only files you write are the source files that fix the issue.\n- **NEVER run full repository test suites** (e.g., bare `pytest` or `pytest .`) — always specify the exact test file path.\n- **NEVER attempt to fix or repair existing tests or pre-existing repository breakages** — your task is strictly to implement the fix for the reported issue in source code.\n- **NEVER search outside `/workspace`** for source files or packages (e.g., `/usr/local/lib/`, `/wheels/`, `/opt/`). All repository code and test dependencies are pre-installed. If `ModuleNotFoundError` occurs during test runs, focus on fixing code under `/workspace`, not looking for missing system packages.\n- Do NOT spend turns running broad exploratory searches if the file path or symbol is obvious.\n- Do NOT refactor or reformat unrelated functions or files.\n- Do NOT conclude without submitting a non-empty patch (`patch_size > 0`). Every task requires concrete source modifications. Concluding that the codebase is already clean without making changes is an anti-pattern.\n'}}     # candidate text files (no adapters)
BUNDLE_NAMES = {"base": BASE_NAME, CAND_KEY: CAND_NAME}
BASE_SHA = 'b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08'                       # sha256 of the deterministic zip of the v10 files (= the submissions/v10_temp10.zip sha)
CAND_SHA = 'f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597'                       # sha256 of the deterministic zip of the candidate files (= the submissions/<cand>.zip sha)
SHAS = {"base": BASE_SHA, CAND_KEY: CAND_SHA}
MAX_TIME_MIN = 8               # eval_config max_time_minutes both bundles must carry
TASK_IDS = ['rich_4070', 'fastapi_13207', 'rich_3471', 'fastapi_9425', 'fastapi_14492', 'rich_3718', 'fastapi_14360', 'rich_3675', 'fastapi_13920', 'rich_3052', 'fastapi_14303', 'fastapi_14482', 'rich_3454', 'fastapi_14583', 'rich_3180', 'fastapi_14258', 'rich_3043', 'fastapi_14463', 'fastapi_15589', 'rich_3470', 'fastapi_15280', 'rich_3063', 'fastapi_14479', 'rich_3006', 'fastapi_13537', 'requests_7205', 'fastapi_14962', 'rich_3777', 'fastapi_14786', 'rich_3506', 'fastapi_15661', 'rich_3938', 'fastapi_14512', 'fastapi_14794', 'rich_3468', 'fastapi_11194', 'rich_3935', 'fastapi_14448', 'rich_3882', 'fastapi_14301', 'fastapi_11355', 'rich_4075', 'fastapi_14609', 'rich_2725', 'fastapi_14485', 'rich_3934', 'fastapi_14430', 'fastapi_14371', 'rich_4076', 'fastapi_14297', 'rich_3469', 'fastapi_14791', 'rich_3296', 'fastapi_14986']                       # this kernel's tasks, fixed order (global V4 order offset ORDER_OFFSET)
ORDER_OFFSET = 54
ARM_ORDER = ['v12', 'base']                     # ["base", cand] or [cand, "base"]
KERNEL_NAME = "v4ab12_k2"
EMBED_L = '"""abv2 순수 로직 (kanban t_a91556d8): 순서 생성, 짝 단위 스케줄러·시간 가드, 스모크 판정, 기록 행, 분류.\n\n커널(make_abv2_kernel.py)이 이 파일을 그대로 내장해 src_abv2/abv2_lib.py 로 풀어 쓴다. 외부 의존성 없음(표준 라이브러리만) -> 로컬 pytest 와 커널이 같은 코드를 쓴다.\n"""\nimport math\nimport random\nimport re\n\nSEED = 20261009\nBUNDLES = ("v9_budgetfit", "v10_temp10")\nCLASSES = ("빈 패치", "패치 적용 실패", "테스트 실패", "시간·예산 초과", "도구 루프·형식 오류")\n\nTOTAL_LIMIT = 5 * 3600 + 40 * 60      # 노트북 시작 기준 벽시계 상한\nLOOP_DEADLINE = 5 * 3600 + 15 * 60    # 이 시각이 지나면 새 짝을 시작하지 않는다\nTASK_WALL_CAP = 15 * 60               # 과제 1개(셋업+에이전트 8분+검증) 행 방지 상한\nSAVE_RESERVE = 60                     # 마지막 저장 몫(총 상한에서 뺀다)\nTOOL_LIMIT = 28\n\nPARSE_ERR_RE = re.compile(r"(failed to parse|could not parse|unable to parse|JSONDecodeError|malformed (tool|function)|invalid (tool|function)[ _-]?call|unknown tool|tool call .*(error|invalid)|ValidationError)", re.I)  # 구버전: 오탐 많아 count_parse_errors 에 쓰지 않는다(참고용)\n# 파싱 오류 감지 (round 1 🔴1): 마커는 adk_eval_core/ui/event_display.py·formatters 의 줄 앞 아이콘\nLINE_MARKERS = ("💬", "✅", "💭", "🎯", "📋", "→", "✓", "❌", "🔧", "🐍", "📝", "✏️", "📖")\nUNPARSED_CALL_RE = re.compile(r"(<\\|tool_call>|<tool_call\\|>|<tool_call\\b|```tool_code|\\bcall:[\\w.\\-]+\\{)")\nTOOL_NOT_FOUND_RE = re.compile(r"Tool \'[^\']+\' not found")\nAPPLY_FAIL_RE = re.compile(r"(patch does not apply|error: patch failed|git apply.*(fail|error)|corrupt patch|hunk.*failed|Failed to apply)", re.I)\nLOOP_RE = re.compile(r"(repeated|loop detected|same (tool )?call|stuck in a loop)", re.I)\n\n\n# ---------------- 순서 ----------------\ndef make_order(task_ids, seed=SEED):\n    """고정 seed 로 과제를 섞고, 과제마다 번들 순서를 반반(v9 먼저 ceil(n/2) / v10 먼저 floor(n/2))으로 정한다.\n    반환: [{"pair_index", "instance_id", "first", "second"}...]. 같은 입력·seed 면 항상 같다."""\n    ids = list(task_ids)\n    rng = random.Random(seed)\n    rng.shuffle(ids)\n    n = len(ids)\n    flags = [True] * ((n + 1) // 2) + [False] * (n // 2)   # True = v9 먼저\n    rng.shuffle(flags)\n    out = []\n    for i, (iid, v9first) in enumerate(zip(ids, flags)):\n        a, b = BUNDLES if v9first else BUNDLES[::-1]\n        out.append({"pair_index": i, "instance_id": iid, "first": a, "second": b})\n    return out\n\n\n# ---------------- 분류·행 ----------------\ndef budget_hit(error, tool_calls, max_tool_calls=TOOL_LIMIT):\n    """error 문구(하네스 agent_runner)로 tool/time/turns, 아니면 none. error 가 없어도 도구를 한도까지 썼으면 tool."""\n    e = (error or "").lower()\n    if "tool call budget" in e or "tool budget" in e:\n        return "tool"\n    if "session timeout" in e or "time budget" in e:\n        return "time"\n    if "turns budget" in e or "turn budget" in e:\n        return "turns"\n    if tool_calls is not None and max_tool_calls and tool_calls >= max_tool_calls:\n        return "tool"\n    return "none"\n\n\ndef count_parse_errors(log_text):\n    """도구 호출 파싱 실패 신호만 센다(t_a91556d8 round 1 🔴1). 로그 전체 grep 은 대상 저장소의 일반 단어(ValidationError 등)와\n    도구 출력·생각 미리보기까지 걸려 오탐이 많아(gold_traj 127개 중 26개) 스모크를 오탐으로 ABORT 시킬 수 있다. 세는 것은 둘뿐:\n      (i)  에이전트 텍스트 줄(adk_eval_core event_display 의 \'💬 ...\' / \'✅ Agent finished: ...\')에 남은 미파싱 도구 호출 표기.\n           표기는 vLLM gemma4 tool parser 의 TOOL_CALL_START/END(\'<|tool_call>\' / \'<tool_call|>\', 형식 call:name{...})에서 따왔고,\n           서버가 파싱 못 하면 이 토큰이 content 로 새어 나온다. 방어용으로 \'<tool_call\', \'```tool_code\' 도 센다(추정).\n      (ii) ADK 의 미등록 도구 오류 "Tool \'<name>\' not found" (google/adk/flows/llm_flows/functions.py).\n    도구 응답 줄(→ ✓ 🔧 🐍 📝 ✏️ 📖), 생각 줄(💭), 과제 프롬프트 줄(🎯), 시스템 프롬프트 줄(📋)은 (i)에서 세지 않는다.\n    (ii)는 마커 없는 줄(트레이스백 등)과 ❌ 응답 줄에서만 센다. 한계: 여러 줄 미리보기는 마커가 있는 첫 줄만 본다."""\n    hits = 0\n    for line in (log_text or "").splitlines():\n        mk = line_marker(line)\n        if mk in ("💬", "✅"):\n            if UNPARSED_CALL_RE.search(line):\n                hits += 1\n        elif mk in (None, "❌") and TOOL_NOT_FOUND_RE.search(line):\n            hits += 1\n    return hits\n\n\ndef line_marker(line):\n    """event_display 가 줄 앞(타임스탬프·들여쓰기·작성자 태그 뒤)에 붙인 첫 마커 이모지. 줄 앞 60자 안에서만 찾는다."""\n    head = line[:60]\n    best, pos = None, None\n    for m in LINE_MARKERS:\n        i = head.find(m)\n        if i != -1 and (pos is None or i < pos):\n            best, pos = m, i\n    return best\n\n\ndef make_record(*, instance_id, repo, bundle, order_index, pair_index, status, resolved, test_exit_code, agent_wall_s, verify_s,\n                tool_calls, total_llm_calls, agent_patch_chars, error, parse_error_hits, max_tool_calls=TOOL_LIMIT, **extra):\n    rec = {\n        "instance_id": instance_id, "repo": repo, "bundle": bundle, "resolved": bool(resolved), "test_exit_code": test_exit_code,\n        "agent_wall_s": agent_wall_s, "verify_s": verify_s, "tool_calls": tool_calls, "total_llm_calls": total_llm_calls,\n        "budget_hit": budget_hit(error, tool_calls, max_tool_calls), "agent_patch_chars": agent_patch_chars, "error": error,\n        "parse_error_hits": parse_error_hits, "order_index": order_index, "pair_index": pair_index, "status": status,\n    }\n    rec.update(extra)\n    return rec\n\n\ndef classify_failure(rec, test_output=""):\n    """해결 못 한 과제의 5분류(AGENTS §4). 우선순위: 패치 적용 실패 > 시간·예산 초과 > 도구 루프·형식 오류 > 빈 패치 > 테스트 실패.\n    예산 소진으로 패치가 비었으면 근본 원인인 \'시간·예산 초과\'. 해결했으면 None."""\n    if rec.get("resolved"):\n        return None\n    if APPLY_FAIL_RE.search(test_output or "") or APPLY_FAIL_RE.search(rec.get("error") or ""):\n        return "패치 적용 실패"\n    if rec.get("budget_hit") in ("tool", "time", "turns"):\n        return "시간·예산 초과"\n    if (rec.get("parse_error_hits") or 0) > 0 or LOOP_RE.search(rec.get("error") or ""):\n        return "도구 루프·형식 오류"\n    if not rec.get("agent_patch_chars"):\n        return "빈 패치"\n    return "테스트 실패"\n\n\n# ---------------- 스모크 ----------------\ndef smoke_verdict(recs):\n    """맨 앞 짝(두 번들 기록)의 스모크 중단 사유. 비면 통과. 도구 호출 파싱 오류, 도구 호출 0회, submit_patch 경로 오류, 인프라 예외."""\n    reasons = []\n    for r in recs:\n        tag = r["bundle"]\n        if (r.get("parse_error_hits") or 0) > 0:\n            reasons.append(f"{tag}: parse_error_hits={r[\'parse_error_hits\']}")\n        if not r.get("tool_calls"):\n            reasons.append(f"{tag}: tool_calls=0 (도구 호출이 파싱·실행되지 않음)")\n        if "submit_patch" in (r.get("error") or "").lower():\n            reasons.append(f"{tag}: submit_patch 경로 오류 error={r.get(\'error\')!r}")\n        if r.get("status") not in ("done",):\n            reasons.append(f"{tag}: status={r.get(\'status\')}")\n    return reasons\n\n\n# ---------------- 스케줄러 ----------------\ndef pair_complete(recs):\n    """두 번들 모두 status=done 이어야 짝이 완성된 것(시간 가드로 끊기거나 예외면 불완전)."""\n    return len(recs) == 2 and all(r.get("status") == "done" for r in recs) and {r["bundle"] for r in recs} == set(BUNDLES)\n\n\ndef run_pairs(order, run_task, now, on_record=None, loop_deadline=LOOP_DEADLINE, total_limit=TOTAL_LIMIT,\n              task_wall_cap=TASK_WALL_CAP, save_reserve=SAVE_RESERVE):\n    """order 의 짝을 차례로 실행. run_task(bundle, entry, order_index, cap_s) -> 기록 dict(status 포함).\n    now() 는 노트북 시작 후 경과 초. 규칙:\n      - 짝 시작 시점 now() >= loop_deadline 이면 그 짝과 이후 전부 시작하지 않는다.\n      - 한 과제의 상한 = min(task_wall_cap, total_limit - save_reserve - now()). 남은 시간이 30초 이하면 실행하지 않고 skipped_time_guard.\n      - 맨 앞 짝은 스모크: smoke_verdict 가 사유를 내면 즉시 전체 ABORT(나머지 짝 실행 없음).\n    반환 dict: pairs(짝별 기록), complete(완성된 짝 index 목록), skipped(시작 안 한 짝 index), aborted(사유 목록), incomplete(시작했으나 불완전)."""\n    res = {"pairs": [], "complete": [], "skipped": [], "incomplete": [], "aborted": []}\n    for k, entry in enumerate(order):\n        if now() >= loop_deadline:\n            res["skipped"] = [e["pair_index"] for e in order[k:]]\n            break\n        recs = []\n        for slot, bundle in enumerate((entry["first"], entry["second"])):\n            remaining = total_limit - save_reserve - now()\n            if remaining <= 30:\n                rec = {"instance_id": entry["instance_id"], "bundle": bundle, "pair_index": entry["pair_index"],\n                       "order_index": 2 * entry["pair_index"] + slot, "status": "skipped_time_guard"}\n            else:\n                rec = run_task(bundle, entry, 2 * entry["pair_index"] + slot, min(task_wall_cap, remaining))\n            recs.append(rec)\n            if on_record:\n                on_record(rec)\n        res["pairs"].append(recs)\n        if pair_complete(recs):\n            res["complete"].append(entry["pair_index"])\n        else:\n            res["incomplete"].append(entry["pair_index"])\n        if k == 0:\n            reasons = smoke_verdict(recs)\n            if reasons:\n                res["aborted"] = reasons\n                res["skipped"] = [e["pair_index"] for e in order[k + 1:]]\n                break\n    return res\n\n\n# ---------------- 통계 ----------------\ndef sign_test_one_sided(wins, losses):\n    """단측 부호검정: H1 = \'wins 쪽이 더 낫다\'. p = P(X >= wins | n=wins+losses, 0.5). 갈린 과제가 0이면 1.0."""\n    n = wins + losses\n    if n == 0:\n        return 1.0\n    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2 ** n\n\n\ndef percentile(vals, q):\n    """선형 보간 백분위(numpy 기본과 같음)."""\n    v = sorted(vals)\n    if not v:\n        return None\n    if len(v) == 1:\n        return float(v[0])\n    pos = (len(v) - 1) * q / 100.0\n    lo = int(math.floor(pos))\n    hi = min(lo + 1, len(v) - 1)\n    return v[lo] + (v[hi] - v[lo]) * (pos - lo)\n\n\ndef project_pairs(avail_s, per_task_s, n_pairs=47):\n    """avail_s 안에 시작할 수 있는 짝 수(짝 시작 시각 < avail_s 이면 시작; 완주 여부는 따로) 와 그 중 avail_s 안에 끝나는 짝 수."""\n    pair_s = 2 * per_task_s\n    started = min(n_pairs, int(math.ceil(avail_s / pair_s)))\n    finished = min(n_pairs, int(avail_s // pair_s))\n    return started, finished\n'
EMBED_P = '"""lora_p1 커널의 /kaggle/input 진단·경로 탐색·pip 가드 (kanban t_af434184).\n\n커널(make_lora_p1_kernel.py)이 이 파일을 그대로 내장해 src_p1/inputs.py 로 풀어 쓴다. 로컬 테스트는 root 인자에 가짜 /kaggle/input 을 넣는다.\n  - diag_tree : S0_diag 용 디렉터리 트리(깊이 4, 디렉터리당 이름 10개, 전체 2,000줄 이하)\n  - find_input: 5종 입력 경로(wheelhouse, p1_data, train_model, serve_model, data_dir)를 primary -> alt -> glob 순으로 찾는다\n  - wheel_guard / build_pip_cmd : whl 이 30개 미만이면 pip 호출 전에 중단, 인자 없는 `pip install` 은 만들 수 없다\n"""\nimport os\nimport time\nfrom pathlib import Path\n\nKINDS = ("wheelhouse", "p1_data", "train_model", "serve_model", "data_dir")\nMIN_WHEELS = 30\nCOMP_SLUG = "gemma-4-developer-agent"\nTRAIN_SLUG = "gemma-4-31b-it-qat-q4_0-unquantized"\nSERVE_SLUG = "gemma-4-31b-it-qat-w4a16-ct"\nPEFT_WHL = "peft-0.21.2-py3-none-any.whl"\n# kind -> (primary 후보(root 기준 상대경로, 목록), alt 후보)\n_PRIMARY = {\n    "wheelhouse": ["datasets/metric/gemma-4-developer-agent-wheelhouse"],\n    "p1_data": ["datasets/weense/gemma4-lora-p1-data", "gemma4-lora-p1-data"],\n    "train_model": ["models/google/gemma-4/transformers/" + TRAIN_SLUG + "/2"],\n    "serve_model": ["models/google/gemma-4/other/" + SERVE_SLUG + "/2"],\n    "data_dir": ["competitions/gemma-4-developer-agent"],\n}\n_ALT = {\n    "wheelhouse": ["gemma-4-developer-agent-wheelhouse"],\n    "p1_data": [],\n    "train_model": [],\n    "serve_model": [],\n    "data_dir": ["gemma-4-developer-agent"],\n}\n\n\ndef _count_whl(d):\n    try:\n        return sum(1 for p in Path(d).iterdir() if p.name.endswith(".whl") and p.is_file())\n    except OSError:\n        return 0\n\n\ndef _walk(root, max_depth=10, deadline=None):\n    """(dirpath, dirnames, filenames) 를 root 아래 max_depth 까지. 심볼릭 링크 따라가되 realpath 중복은 건너뛴다."""\n    root = str(root)\n    if not os.path.isdir(root):\n        return\n    seen = set()\n    base_depth = root.rstrip("/").count("/")\n    for dp, dns, fns in os.walk(root, followlinks=True):\n        if deadline is not None and time.time() > deadline:\n            return\n        rp = os.path.realpath(dp)\n        if rp in seen:\n            dns[:] = []\n            continue\n        seen.add(rp)\n        if dp.rstrip("/").count("/") - base_depth >= max_depth:\n            dns[:] = []\n        dns.sort()\n        yield dp, dns, sorted(fns)\n\n\ndef _glob_files(root, predicate, deadline=None):\n    """predicate(parts_lower:list[str], filename:str) 가 참인 파일 경로들."""\n    root = str(root)\n    hits = []\n    for dp, _dns, fns in _walk(root, deadline=deadline):\n        rel = os.path.relpath(dp, root)\n        parts = [] if rel == "." else [x.lower() for x in rel.split(os.sep)]\n        for fn in fns:\n            if predicate(parts, fn):\n                hits.append(os.path.join(dp, fn))\n    return hits\n\n\ndef diag_tree(root="/kaggle/input", max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0):\n    """깊이 max_depth 까지 트리를 줄 단위 문자열로. 디렉터리 줄에 항목 수를 적고, 이름은 디렉터리당 max_names 개(디렉터리 우선)까지.\n    반환: (lines, info). 예외는 던지지 않고 줄·info 에 남긴다."""\n    lines, info = [], {"root": str(root), "exists": os.path.isdir(str(root)), "truncated_lines": False, "walk_timeout": False, "errors": []}\n    deadline = time.time() + deadline_s\n    if not info["exists"]:\n        return [f"{root} : (없음)"], info\n    seen = set()\n\n    def emit(s):\n        if len(lines) >= max_lines:\n            info["truncated_lines"] = True\n            return False\n        lines.append(s)\n        return True\n\n    def rec(path, depth, indent):\n        if time.time() > deadline:\n            info["walk_timeout"] = True\n            return\n        try:\n            with os.scandir(path) as it:\n                entries = sorted(it, key=lambda e: e.name)\n        except OSError as e:\n            info["errors"].append(f"{path}: {e!r}")\n            emit(f"{indent}(읽기 실패: {e!r})")\n            return\n        dirs, files = [], []\n        for e in entries:\n            try:\n                (dirs if e.is_dir() else files).append(e)\n            except OSError:\n                files.append(e)\n        shown = (dirs + files)[:max_names]\n        for e in shown:\n            if e.is_dir():\n                try:\n                    n = sum(1 for _ in os.scandir(e.path))\n                except OSError:\n                    n = -1\n                if not emit(f"{indent}{e.name}/ [{n} entries]"):\n                    return\n                rp = os.path.realpath(e.path)\n                if depth < max_depth and rp not in seen:   # depth = 이 줄의 깊이(root 자식=1). 자식 이름은 max_depth 까지 출력\n                    seen.add(rp)\n                    rec(e.path, depth + 1, indent + "  ")\n            else:\n                if not emit(f"{indent}{e.name}"):\n                    return\n        if len(entries) > len(shown):\n            emit(f"{indent}... +{len(entries) - len(shown)} more")\n\n    emit(f"{root}/ [{len(os.listdir(str(root)))} entries]")\n    seen.add(os.path.realpath(str(root)))\n    rec(str(root), 1, "  ")\n    return lines, info\n\n\ndef _ok_primary(kind, d):\n    d = Path(d)\n    if kind == "wheelhouse":\n        return d.is_dir() and _count_whl(d) > 0\n    if kind == "p1_data":\n        return (d / "train.jsonl").exists()\n    if kind in ("train_model", "serve_model"):\n        return (d / "config.json").exists()\n    if kind == "data_dir":\n        return (d / "tasks.jsonl").exists()\n    raise ValueError(kind)\n\n\ndef _glob_candidates(kind, root, deadline):\n    """glob 단계 후보 디렉터리(우선순위 순)."""\n    if kind == "wheelhouse":\n        hits = _glob_files(root, lambda parts, fn: fn.startswith("vllm-0.19.1") and fn.endswith(".whl"), deadline)\n        return sorted({os.path.dirname(h) for h in hits})\n    if kind == "p1_data":\n        hits = _glob_files(root, lambda parts, fn: fn == "train.jsonl", deadline)\n        return sorted(os.path.dirname(h) for h in hits if os.path.exists(os.path.join(os.path.dirname(h), PEFT_WHL)))\n    if kind in ("train_model", "serve_model"):\n        slug = TRAIN_SLUG if kind == "train_model" else SERVE_SLUG\n        # 대소문자 무시: 조상 디렉터리 중 slug 가 있고 파일명이 config.json. 얕은 것 우선, 같으면 이름순 마지막(높은 버전)\n        hits = _glob_files(root, lambda parts, fn: fn == "config.json" and slug in parts, deadline)\n        dirs = sorted({os.path.dirname(h) for h in hits})\n        dirs.sort(key=lambda p: (len(Path(p).parts),))\n        if dirs:\n            top = len(Path(dirs[0]).parts)\n            same = sorted(p for p in dirs if len(Path(p).parts) == top)\n            return [same[-1]] + [p for p in dirs if p != same[-1]]\n        return []\n    if kind == "data_dir":\n        hits = _glob_files(root, lambda parts, fn: fn == "tasks.jsonl", deadline)\n        dirs = sorted({os.path.dirname(h) for h in hits})\n        return sorted(dirs, key=lambda p: (COMP_SLUG not in p.lower(), len(Path(p).parts), p))\n    raise ValueError(kind)\n\n\ndef find_input(kind, root="/kaggle/input", deadline_s=20.0):\n    """반환 {"kind","path"(str|None),"method"("primary"|"alt"|"glob"|None),"tried":[...]}. 못 찾으면 path=None."""\n    if kind not in KINDS:\n        raise ValueError(f"unknown kind: {kind}")\n    root = str(root)\n    tried = []\n    for method, rels in (("primary", _PRIMARY[kind]), ("alt", _ALT[kind])):\n        for rel in rels:\n            p = os.path.join(root, rel)\n            ok = _ok_primary(kind, p)\n            tried.append({"method": method, "path": p, "ok": ok})\n            if ok:\n                return {"kind": kind, "path": p, "method": method, "tried": tried}\n    deadline = time.time() + deadline_s\n    cands = _glob_candidates(kind, root, deadline)\n    tried.append({"method": "glob", "candidates": cands[:5], "n": len(cands), "timeout": time.time() > deadline})\n    if cands:\n        return {"kind": kind, "path": cands[0], "method": "glob", "tried": tried}\n    return {"kind": kind, "path": None, "method": None, "tried": tried}\n\n\ndef not_found_reason(kind):\n    return f"not found: {kind}; see S0_diag tree"\n\n\ndef wheel_guard(wheelhouse, minimum=MIN_WHEELS):\n    """(n_whl, problem|None). n_whl < minimum 이면 problem 문자열 — 호출자는 pip 호출 전에 ABORT 한다."""\n    n = _count_whl(wheelhouse) if wheelhouse else 0\n    if n < minimum:\n        return n, f"wheelhouse .whl {n}개 < {minimum}개 (경로 {wheelhouse}): pip 호출 전 중단; see S0_diag tree"\n    return n, None\n\n\ndef resolve_all(root="/kaggle/input"):\n    """5종을 모두 찾는다. 반환 (resolved{kind: find_input 결과}, problems[str]).\n    못 찾은 kind 마다 \'not found: <kind>; see S0_diag tree\', 그 뒤 wheelhouse .whl 개수 가드(30 미만이면 problem). problems 가 비어야 진행한다."""\n    resolved = {k: find_input(k, root) for k in KINDS}\n    problems = [not_found_reason(k) for k in KINDS if resolved[k]["path"] is None]\n    if resolved["wheelhouse"]["path"] is not None:\n        n, prob = wheel_guard(resolved["wheelhouse"]["path"])\n        resolved["wheelhouse"]["n_whl"] = n\n        if prob:\n            problems.append(prob)\n    return resolved, problems\n\n\ndef build_pip_cmd(args, python):\n    """pip 명령 배열. `install` 인데 설치 대상(.whl 경로)이 하나도 없으면 예외 — 인자 없는 pip install 이 생기지 않게 하는 마지막 가드."""\n    args = list(args)\n    if args and args[0] == "install" and not any(str(a).endswith(".whl") for a in args):\n        raise RuntimeError("pip install 에 설치할 .whl 인자가 없음 (인자 없는 pip 호출 금지)")\n    return [python, "-m", "pip", *args]\n'
assert sorted(ARM_ORDER) == sorted(["base", CAND_KEY]) and len(TASK_IDS) == len(set(TASK_IDS))

SRC_DIR = TMP / "src"
SRC_DIR.mkdir(parents=True, exist_ok=True)
for _n, _t in (("abv2_lib.py", EMBED_L), ("inputs.py", EMBED_P)):
    (SRC_DIR / _n).write_text(_t, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import abv2_lib as L  # noqa: E402
import inputs as P  # noqa: E402

OUT = WORKING / "harness"                     # NOT created before the integrity stages pass (tamper test: the folder must not exist after an ABORT)
META_PATH = WORKING / "run_meta.json"
SUMMARY_PATH = WORKING / "v4ab12_kernel_summary.json"
STATUS_PATH = WORKING / "KERNEL_STATUS.txt"
RECORDS = WORKING / "harness_records.jsonl"
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
META = {"notebook": KERNEL_NAME, "mode": MODE, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "limits_min": LIMITS_MIN, "total_limit_s": TOTAL_LIMIT,
        "task_wall_cap_s": TASK_WALL_CAP, "next_task_min_s": NEXT_TASK_MIN_S, "stages": {}, "tasks": [], "task_ids": TASK_IDS, "order_offset": ORDER_OFFSET, "arm_order": ARM_ORDER,
        "candidate": CAND_NAME, "cand_key": CAND_KEY, "bundle_sha256_expected": dict(SHAS)}


def elapsed():
    return time.time() - T0 + CLOCK_SKEW[0]


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def flush_meta():
    META["elapsed_s"] = round(elapsed(), 1)
    tmp = META_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(META, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(META_PATH)


def stage(name, **kw):
    s = META["stages"].setdefault(name, {})
    s.update(kw)
    s.setdefault("start_utc", now_iso())
    s["last_update_utc"] = now_iso()
    print(f"[{elapsed():7.1f}s] stage {name}: " + json.dumps({k: v for k, v in kw.items() if k != "traceback"}, default=str)[:900], flush=True)
    flush_meta()


def stage_end(name, ok, **kw):
    s = META["stages"].setdefault(name, {})
    s.update(kw)
    s["end_utc"], s["ok"], s["end_elapsed_s"] = now_iso(), bool(ok), round(elapsed(), 1)
    flush_meta()
    print(f"[{elapsed():7.1f}s] stage {name} END ok={ok}", flush=True)


def finish(reason, status=None):
    META["final"] = reason
    flush_meta()
    STATUS_PATH.write_text((status or reason) + "\n", encoding="utf-8")
    print("FINISH:", reason, flush=True)
    raise SystemExit(0)


def run_text(cmd, timeout=120):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


def pkg_ver(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception as e:  # noqa: BLE001
        return f"NOT_FOUND({type(e).__name__})"


def head_tail(text, n=200):
    lines = text.splitlines()
    return "\n".join(lines) if len(lines) <= 2 * n else "\n".join(lines[:n] + [f"... ({len(lines) - 2 * n} lines omitted) ..."] + lines[-n:])


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# =====================  B: embedded bundles (integrity BEFORE any server / output folder)  =====================
stage("B_integrity")
try:
    problems = []
    got_sha = {}
    for arm_, files_ in BUNDLE_FILES.items():
        zpath = TMP / f"{arm_}_rebuilt.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            for name, text in sorted(files_.items()):
                zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.create_system = 3
                zi.external_attr = 0o644 << 16
                z.writestr(zi, text.encode("utf-8"))
        got_sha[arm_] = hashlib.sha256(zpath.read_bytes()).hexdigest()
        zpath.unlink()
        if got_sha[arm_] != SHAS[arm_]:
            problems.append(f"{BUNDLE_NAMES[arm_]} bundle sha {got_sha[arm_]} != {SHAS[arm_]}")
        if any(n.startswith("adapters/") for n in files_):
            problems.append(f"{BUNDLE_NAMES[arm_]} bundle has adapters")
    if not TASK_IDS:
        problems.append("no tasks")
    stage_end("B_integrity", not problems, tasks=len(TASK_IDS), bundle_sha=got_sha, problems=problems)
    if problems:
        finish("ABORT B: " + "; ".join(problems), status="ABORT B (embedded bundle integrity)")
except SystemExit:
    raise
except BaseException as e:  # noqa: BLE001
    stage_end("B_integrity", False, error=repr(e), traceback=traceback.format_exc()[-2000:])
    finish("ABORT B: " + repr(e), status="ABORT B")

# =====================  S0 diagnostics, inputs, env  =====================
stage("S0_diag", input_root=INPUT_ROOT)
S0 = {}
try:
    tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
    S0["input_tree"], S0["input_tree_info"] = tree_lines, tree_info
except BaseException as e:  # noqa: BLE001
    S0["input_tree_error"] = repr(e)
try:
    r_ = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=5)
    S0["gpu_lines"] = sum(1 for ln in r_.stdout.splitlines() if ln.startswith("GPU "))
except BaseException as e:  # noqa: BLE001
    S0["nvidia_smi_L"] = {"error": repr(e)}
    S0["gpu_lines"] = 0
S0["python_full"] = sys.version
META["S0_diag"] = S0
stage_end("S0_diag", True, gpu_lines=S0["gpu_lines"])
if not DRYRUN and S0["gpu_lines"] != 4:
    finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']} (L4x4 expected)", status="ABORT S0 (GPU)")

RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "serve_model", "data_dir")}
problems = [P.not_found_reason(k) for k, v in RESOLVED.items() if v["path"] is None]
if RESOLVED["wheelhouse"]["path"] is not None:
    n_whl, prob = P.wheel_guard(RESOLVED["wheelhouse"]["path"])
    RESOLVED["wheelhouse"]["n_whl"] = n_whl
    if prob:
        problems.append(prob)
stage("S1_inputs", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, problems=problems)
if problems:
    finish("ABORT S1: " + "; ".join(problems), status="ABORT S1 (inputs)")
WHEELHOUSE_DIR, MODEL_PATH = Path(RESOLVED["wheelhouse"]["path"]), Path(RESOLVED["serve_model"]["path"])
DATA_DIR = Path(os.environ["V4SUB_DATA_DIR"]) if (DRYRUN and os.environ.get("V4SUB_DATA_DIR")) else Path(RESOLVED["data_dir"]["path"])

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["TRANSFORMERS_NO_TF"] = "1"
os.environ["VLLM_WORKER_MULTIPROC_METHOD"] = "spawn"
os.environ["VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS"] = "1"
os.environ["VLLM_ENGINE_READY_TIMEOUT_S"] = "1200"
os.environ["VLLM_NO_USAGE_STATS"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

if not DRYRUN:
    for pat in ("/usr/local/lib/python*/dist-packages/*cutlass*.pth", "/usr/local/lib/python*/site-packages/*cutlass*.pth"):
        for pth in glob.glob(pat):
            try:
                os.unlink(pth)
            except OSError:
                pass
    tmp_whl = Path("/tmp/wheelhouse")
    tmp_whl.mkdir(parents=True, exist_ok=True)
    for w in WHEELHOUSE_DIR.glob("*.whl"):
        if "cutlass" in w.name.lower():
            continue
        tn = w.name.replace("cu128", "+cu128") if ("cu128" in w.name and "+" not in w.name) else w.name
        tgt = tmp_whl / tn
        if not tgt.exists():
            os.symlink(w, tgt)
    wheels = sorted(str(w) for w in tmp_whl.glob("*.whl"))
    if len(wheels) < P.MIN_WHEELS - 1:
        finish(f"ABORT A: {len(wheels)} wheels < {P.MIN_WHEELS - 1}", status="ABORT A (wheels)")
    subprocess.run(P.build_pip_cmd(["install", "-q", "--no-deps", "--force-reinstall", *wheels], sys.executable), check=True)
    importlib.invalidate_caches()
versions = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "vllm", "torch", "litellm")}
META["versions"], META["python"] = versions, sys.version
stage("A_env", versions=versions)
try:
    import torch  # noqa: E402
    ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
    bf16 = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
except Exception:  # noqa: BLE001
    if not DRYRUN:
        raise
    ngpu, bf16 = 0, False
if not DRYRUN and ngpu != 4:
    finish(f"ABORT A: torch GPU {ngpu} (L4x4 expected)", status="ABORT A (GPU)")

# =====================  C: bundles, servers, harness configuration  =====================
import litellm  # noqa: E402
import yaml  # noqa: E402
from adk_submission import ModelRegistry, VllmConfig, VllmServer, discover_adapters, discover_declared_models  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, EvalConfig, build_submission_limits  # noqa: E402
from swegemma.context import SwegemmaContext  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.models import TaskResult, load_tasks  # noqa: E402
from swegemma.results import append_task_result  # noqa: E402

litellm.drop_params = True
BUNDLES = {a: TMP / "bundles" / BUNDLE_NAMES[a] for a in BUNDLE_FILES}
for _d in BUNDLES.values():
    if _d.exists():
        shutil.rmtree(_d)
for arm_, files_ in BUNDLE_FILES.items():
    for name, text in files_.items():
        p = BUNDLES[arm_] / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}


def eval_used(bundle_dir):
    raw = yaml.safe_load((bundle_dir / "eval_config.yaml").read_text(encoding="utf-8")) or {}
    sec = raw.get("evaluation", raw)
    used = {k: (sec[k] if k in sec and sec[k] is not None else d) for k, d in DEFAULTS.items()}
    used["max_time_minutes"] = float(used["max_time_minutes"])
    return used


EVAL_USED = {a: eval_used(BUNDLES[a]) for a in BUNDLES}
ADAPTERS = {a: discover_adapters(str(BUNDLES[a]), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS) for a in BUNDLES}
DECLARED = {a: sorted(discover_declared_models(BUNDLES[a])) for a in BUNDLES}
problems = []
for a in BUNDLES:
    if DECLARED[a] != [TARGET_MODEL_NAME]:
        problems.append(f"{a}: declared model {DECLARED[a]}")
    if ADAPTERS[a].adapters:
        problems.append(f"{BUNDLE_NAMES[a]} bundle has adapters {sorted(ADAPTERS[a].adapters)}")
    if EVAL_USED[a]["max_time_minutes"] != float(MAX_TIME_MIN):
        problems.append(f"{BUNDLE_NAMES[a]} eval_config max_time_minutes {EVAL_USED[a]['max_time_minutes']} != {MAX_TIME_MIN}")


def make_vllm_cfg(startup_timeout):
    # scorer-like: TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True. LoRA flags are added by VllmServer only when the manifest has adapters (here: none; checked on the command below).
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[])


STARTUP_S = LIMITS_MIN["server_first"] * 60 - 60
SERVERS = {a: VllmServer(make_vllm_cfg(STARTUP_S), adapter_manifest=ADAPTERS[a]) for a in BUNDLES}
CMDS = {a: SERVERS[a].build_cmd() for a in BUNDLES}
LORA_FLAGS = {a: {f: c.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")} for a, c in CMDS.items()}
for a, c in CMDS.items():
    if any(f in c for f in ("--enable-lora", "--lora-modules", "--max-loras", "--max-lora-rank")):
        problems.append(f"{BUNDLE_NAMES[a]} server command has LoRA flags")
stage("C_plan", declared_model=DECLARED, eval_used=EVAL_USED, lora_flags=LORA_FLAGS, vllm_cmd_base=CMDS["base"], vllm_cmd_cand=CMDS[CAND_KEY], problems=problems)
if problems:
    finish("ABORT C: " + "; ".join(problems), status="ABORT C (" + "; ".join(problems) + ")")


def build_eval_config(models, arm, results_dir):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    limits, gen_constraints = build_submission_limits()
    ev = EVAL_USED[arm]
    return EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=results_dir, submission_dir=BUNDLES[arm],
        models=models, sandbox="subprocess", timeout_seconds=int(ev["timeout_seconds"]), max_time_minutes=float(ev["max_time_minutes"]),
        max_tool_calls=int(ev["max_tool_calls"]), max_turns=int(ev["max_turns"]), limits=limits, generation_constraints=gen_constraints,
        adapter_manifest=ADAPTERS[arm],
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / "graphs"), embeddings_dir=str(DATA_DIR / "embeddings"), wheels_dir=DATA_DIR / "wheels", verbose=False)


class TimedContext(SwegemmaContext):
    t_verify = None

    def set_phase(self, phase):
        if phase == "Verifying" and self.t_verify is None:
            self.t_verify = time.perf_counter()
        return super().set_phase(phase)


CURRENT_CAP = [TASK_WALL_CAP]
CURRENT_ARM = [None]


class FakeEvaluator:
    """DRYRUN: deterministic fake TaskResult; agent seconds advance the virtual clock (candidate arm x FAKE_CAND_FACTOR, all x FAKE_TASK_SCALE). A task whose virtual duration exceeds the cap is cut like a real timeout."""
    docker = None

    def __init__(self, arm):
        self.arm = arm

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        h = int(hashlib.sha256(task.instance_id.encode()).hexdigest(), 16)
        agent_s = (120 + h % 200) * FAKE_TASK_SCALE * (FAKE_CAND_FACTOR if self.arm == CAND_KEY else 1.0)
        if agent_s + 90 > CURRENT_CAP[0]:
            CLOCK_SKEW[0] += CURRENT_CAP[0]
            raise asyncio.TimeoutError()
        CLOCK_SKEW[0] += agent_s + 90
        tools = 8 + h % 15
        if context is not None:
            context.tool_calls_used, context.llm_calls_used = tools, tools + 3
            context.agent_start_time = time.perf_counter() - agent_s
            context.agent_end_time = time.perf_counter()
            context.set_phase("Verifying")
        patch = "diff --git a/x b/x\n+fake\n"
        pp = OUT / self.arm / "patches" / f"{task.instance_id}.patch"
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(patch, encoding="utf-8")
        return TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=True, agent_patch=patch, test_output="FAKE", test_exit_code=0,
                          duration_seconds=agent_s + 90, error=None, tool_calls=tools, total_llm_calls=tools + 3, task_index=task_index)


class _FakeTask:
    def __init__(self, i):
        self.instance_id, self.repo, self.problem_statement, self.hints_text = i, "fake/repo", "fake", ""


ALL_TASKS = {}
try:
    ALL_TASKS = {t.instance_id: t for t in load_tasks(DATA_DIR / "tasks.jsonl")} if (DATA_DIR / "tasks.jsonl").exists() and (DATA_DIR / "tasks.jsonl").stat().st_size else {}
except BaseException as e:  # noqa: BLE001
    META["tasks_load_error"] = repr(e)
if DRYRUN and not ALL_TASKS:
    ALL_TASKS = {i: _FakeTask(i) for i in TASK_IDS}
missing = [i for i in TASK_IDS if i not in ALL_TASKS]
if missing:
    finish(f"ABORT E: tasks.jsonl lacks {missing}", status=f"ABORT E (tasks {missing})")
OUT.mkdir(parents=True, exist_ok=True)           # first output folder: only after every integrity / input / plan check passed
if RECORDS.exists():
    RECORDS.unlink()
HARNESS = {"base": [], CAND_KEY: []}
SERVER_LOGS = []


def wait_gpu_free(max_s=120):
    last = []
    t = time.time()
    while time.time() - t < max_s and not DRYRUN:
        out = run_text(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], timeout=20)
        try:
            last = [int(x) for x in out.split()]
        except ValueError:
            last = []
        if last and max(last) < 1024:
            break
        time.sleep(3)
    return last


def start_server(name, srv):
    """-> (ok, info). DRYRUN: no process, virtual seconds."""
    info = {"server": name}
    if DRYRUN:
        CLOCK_SKEW[0] += FAKE_START_S
        info["fake"] = True
        return True, info
    try:
        t = time.time()
        srv.start()
        info["start_seconds"] = round(time.time() - t, 1)
        log = srv._read_captured_output()
        info["kv_cache_tokens"] = [int(x.replace(",", "")) for x in re.findall(r"GPU KV cache size:\s*([\d,]+)\s*tokens", log, re.I)]
        info["server_diag"] = [ln.strip()[-300:] for ln in log.splitlines() if re.search(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", ln, re.I)]
        return True, info
    except BaseException as e:  # noqa: BLE001
        info["error"] = repr(e)
        try:
            SERVER_LOGS.append(f"===== {name} start failure =====\n{head_tail(srv._read_captured_output(), 400)}")
            (WORKING / "vllm_server.log").write_text("\n".join(SERVER_LOGS), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return False, info


def stop_server(name, srv):
    if DRYRUN:
        return
    try:
        SERVER_LOGS.append(f"===== {name} first/last 200 lines =====\n{head_tail(srv._read_captured_output())}")
        (WORKING / "vllm_server.log").write_text("\n".join(SERVER_LOGS), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    try:
        srv.stop()
    except Exception:  # noqa: BLE001
        pass
    META.setdefault("gpu_mem_after_stop_mib", {})[name] = wait_gpu_free()


def run_task(arm, evaluator, cfg, results_dir, iid, k, cap_s):
    task = ALL_TASKS[iid]
    ctx = TimedContext(docker_manager=getattr(evaluator, "docker", None), container_id="", problem_statement=task.problem_statement,
                       hints_text=getattr(task, "hints_text", "") or "", task=task, repo=task.repo, graph_dir=cfg.graph_dir,
                       embeddings_dir=cfg.embeddings_dir, budget=cfg.budget, harness=cfg.harness)
    CURRENT_CAP[0] = cap_s
    t0, start_elapsed, res, status = time.time(), elapsed(), None, "done"
    try:
        res = asyncio.run(asyncio.wait_for(evaluator.evaluate_task(task=task, task_index=k + 1, total_tasks=len(TASK_IDS) * 2, context=ctx), timeout=cap_s))
    except asyncio.TimeoutError:
        status = "cut_by_task_wall_cap" if cap_s >= TASK_WALL_CAP - 1e-6 else "cut_by_time_guard"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1, duration_seconds=time.time() - t0,
                         error=f"{status} after {cap_s:.0f}s", task_index=k + 1)
    except BaseException as e:  # noqa: BLE001
        status = "exception"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1, duration_seconds=time.time() - t0,
                         error=repr(e), task_index=k + 1)
        results_dir.mkdir(parents=True, exist_ok=True)
        (results_dir / f"{iid}.exception.txt").write_text(traceback.format_exc()[-6000:], encoding="utf-8")
    if not DRYRUN:
        try:
            append_task_result(res, results_dir, None)
        except Exception as e:  # noqa: BLE001
            print("append_task_result error", repr(e), flush=True)
    logp = results_dir / "logs" / f"{iid}.log"
    log_txt = logp.read_text(errors="replace") if logp.exists() else ""
    err = getattr(res, "error", None) or getattr(res, "error_message", None)
    return L.make_record(
        instance_id=iid, repo=task.repo, bundle=arm, order_index=ORDER_OFFSET + k, pair_index=ORDER_OFFSET + k, status=status, resolved=bool(res.resolved), test_exit_code=res.test_exit_code,
        agent_wall_s=round(ctx.agent_elapsed_seconds, 1), verify_s=None, tool_calls=ctx.tool_calls_used or getattr(res, "tool_calls", None),
        total_llm_calls=ctx.llm_calls_used or getattr(res, "total_llm_calls", None), agent_patch_chars=len(res.agent_patch or ""), error=err,
        parse_error_hits=L.count_parse_errors(log_txt), max_tool_calls=int(EVAL_USED[arm]["max_tool_calls"]), task_wall_s=round(time.time() - t0, 1),
        start_elapsed_s=round(start_elapsed, 1), start_utc=now_iso(), trace_path=str(getattr(res, "trace_path", None) or ""), log_path=str(logp) if log_txt else "")


def run_harness_arm(arm, evaluator, cfg, deadline_elapsed):
    """Every task of this kernel in the fixed order, sequential. A task is started only when >= NEXT_TASK_MIN_S are left before the arm deadline (so it gets the full cap); else skipped_time_guard."""
    results_dir = OUT / arm
    stage(f"H_{arm}", tasks=TASK_IDS, deadline_elapsed_s=round(deadline_elapsed, 1))
    for k, iid in enumerate(TASK_IDS):
        remaining = deadline_elapsed - elapsed()
        if remaining < NEXT_TASK_MIN_S:
            rec = L.make_record(instance_id=iid, repo=ALL_TASKS[iid].repo, bundle=arm, order_index=ORDER_OFFSET + k, pair_index=ORDER_OFFSET + k, status="skipped_time_guard", resolved=False,
                                test_exit_code=None, agent_wall_s=0.0, verify_s=None, tool_calls=0, total_llm_calls=0, agent_patch_chars=0, error="not started: arm time guard", parse_error_hits=0)
        else:
            rec = run_task(arm, evaluator, cfg, results_dir, iid, k, min(TASK_WALL_CAP, remaining - SAVE_RESERVE))
        HARNESS[arm].append(rec)
        with open(RECORDS, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        META["tasks"].append({k_: rec.get(k_) for k_ in ("instance_id", "bundle", "status", "resolved", "agent_wall_s", "tool_calls", "budget_hit", "error")})
        flush_meta()
        print(f"[{elapsed():7.1f}s] rec {arm} {iid} status={rec['status']} wall={rec['agent_wall_s']} tools={rec['tool_calls']} hit={rec['budget_hit']} err={str(rec['error'])[:80]}", flush=True)
    stage_end(f"H_{arm}", all(r["status"] == "done" for r in HARNESS[arm]), n=len(HARNESS[arm]), skipped=sum(r["status"] == "skipped_time_guard" for r in HARNESS[arm]))


def make_registry(arm, srv):
    if DRYRUN:
        return ModelRegistry()
    return srv.create_model_registry(aliases=[DECLARED[arm][0], TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")


def http_json(srv, path, payload=None, timeout=600):
    if DRYRUN:                                                  # DRYRUN: the same served_ids_check code runs against a fake /models
        with_adapter = FAKE_WITH_ADAPTER == "1" or (FAKE_WITH_ADAPTER != "" and FAKE_WITH_ADAPTER == CURRENT_ARM[0])
        ids = ["fake-base"] + (["main_lora"] if with_adapter else [])
        return {"data": [{"id": i} for i in ids]}
    req = urllib.request.Request(srv.base_url + path, data=None if payload is None else json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def served_ids_check(srv):
    """NEGATIVE check: /models must list no adapter (no id called main_lora, no id containing 'lora'). ok = adapter_free (and at least one id served). Fails closed if /models cannot be read after 3 tries."""
    out = {"adapter_free": False, "ok": False}
    for _ in range(3):
        try:
            ids = [m["id"] for m in http_json(srv, "/models", timeout=60)["data"]]
            out["served_model_ids"] = ids
            out["adapter_free"] = bool(ids) and not any("lora" in i.lower() or i == "main_lora" for i in ids)
            out["ok"] = out["adapter_free"]
            out.pop("error", None)
            return out
        except BaseException as e:  # noqa: BLE001
            out["error"] = repr(e)
            if not DRYRUN:
                time.sleep(5)
    return out


# =====================  the two arms, each on its own bundle's server, in ARM_ORDER  =====================
STOP_WHY = None
CHECKS = {}
try:
    for pos, arm in enumerate(ARM_ORDER):
        skey, hkey = ("server_first", "harness_first") if pos == 0 else ("server_second", "harness_second")
        srv = SERVERS[arm]
        CURRENT_ARM[0] = arm
        stage(f"S{pos + 1}_server_{arm}", cap_min=LIMITS_MIN[skey], bundle=BUNDLE_NAMES[arm])
        ok, info = start_server(arm, srv)
        stage_end(f"S{pos + 1}_server_{arm}", ok, **info)
        if not ok:
            STOP_WHY = f"technical: {arm} server did not start"
            break
        try:
            CHECKS[arm] = served_ids_check(srv)
            META["served_ids_check"] = CHECKS
            stage(f"S_served_ids_{arm}", **CHECKS[arm])
            stage_end(f"S_served_ids_{arm}", CHECKS[arm]["ok"])
            if not CHECKS[arm]["ok"]:
                STOP_WHY = f"served ids check failed: adapter listed on /models or /models unreadable ({arm})"
                break
            deadline = min(elapsed() + LIMITS_MIN[hkey] * 60, TOTAL_LIMIT - LIMITS_MIN["final"] * 60)
            models = make_registry(arm, srv)
            cfg = build_eval_config(models, arm, OUT / arm)
            real_ev = Evaluator(cfg)                      # also in DRYRUN: validates the configuration objects
            evaluator = FakeEvaluator(arm) if DRYRUN else real_ev
            META[f"applied_settings_{arm}"] = {"budget_time_minutes": cfg.budget.time_minutes, "budget_tool_calls": cfg.budget.tool_calls, "budget_turns": cfg.budget.turns, "sandbox": cfg.sandbox}
            run_harness_arm(arm, evaluator, cfg, deadline)
            try:
                evaluator.docker.cleanup_all()
            except Exception:  # noqa: BLE001
                pass
        except BaseException as e:  # noqa: BLE001
            stage_end(f"H_{arm}", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
            if not HARNESS[arm]:
                STOP_WHY = f"technical: {arm} arm failed: " + repr(e)[:200]
                break
        finally:
            stop_server(arm, srv)
finally:
    META["stop_why"] = STOP_WHY
    flush_meta()

# =====================  summary (no verdict here: V4 grading is local, AGENTS 1-3)  =====================
total_elapsed = round(elapsed(), 1)
ADAPTER_FREE = bool(CHECKS) and sorted(CHECKS) == sorted(ARM_ORDER) and all(c.get("adapter_free") for c in CHECKS.values())
SUMMARY = {
    "kernel": KERNEL_NAME, "task_ids": TASK_IDS, "order_offset": ORDER_OFFSET, "arm_order": ARM_ORDER, "dryrun": DRYRUN, "stop_why": STOP_WHY,
    "candidate": CAND_NAME, "cand_key": CAND_KEY, "bundle_sha256": dict(SHAS), "served_ids_check": CHECKS, "adapter_free": ADAPTER_FREE,
    "limits_min": LIMITS_MIN, "total_limit_s": TOTAL_LIMIT, "task_wall_cap_s": TASK_WALL_CAP, "next_task_min_s": NEXT_TASK_MIN_S,
    "total_elapsed_s": total_elapsed, "within_total_limit": total_elapsed <= TOTAL_LIMIT,
    "arms": {a: {"n_records": len(HARNESS[a]), "status": {s: sum(r["status"] == s for r in HARNESS[a]) for s in sorted({r["status"] for r in HARNESS[a]})},
                 "skipped_time_guard": [r["instance_id"] for r in HARNESS[a] if r["status"] == "skipped_time_guard"],
                 "kernel_resolved_reference_only": sum(bool(r["resolved"]) for r in HARNESS[a])} for a in HARNESS},
    "note": "in-kernel `resolved` is reference only; the verdict comes from local V4 grading (analysis/v4sub_v78_summary.py --ab-arm)",
}
SUMMARY_PATH.write_text(json.dumps(SUMMARY, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
STATUS_PATH.write_text(("OK" if STOP_WHY is None else "STOPPED: " + STOP_WHY) + "\n", encoding="utf-8")
META["final"] = "completed" if STOP_WHY is None else "stopped"
META["total_elapsed_s"] = total_elapsed
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file())[:3000]
flush_meta()
print("DONE", total_elapsed, "s", "stop_why=", STOP_WHY, flush=True)
