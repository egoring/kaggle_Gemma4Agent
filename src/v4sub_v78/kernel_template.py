# __NOTEBOOK__ : v78 (LoRA v7) vs v10 paired A/B on __SCOPE_TEXT__ (this kernel: __N_TASKS__ tasks, global order __ORDER_FIRST__..__ORDER_LAST__) — kanban __CARD_TEXT__.
# GPU kernel on the scorer's stack (L4x4). Derived from src/lora_v7/verify_template.py (commit 49ed89e): same server / harness / evaluator code, but WITHOUT the offline stages
# (P0, G1/G2, budget40) and without a verdict: the kernel only RUNS the two arms and records. Verdicts (PASS / HARM / no-difference / unverified) are computed locally by
# analysis/v4sub_v78_summary.py after local V4 grading (the in-kernel `resolved` is reference only, AGENTS section 1-3).
#   arm "base" = v10_temp10 zip (embedded text files; sha256 checked before any server starts)
#   arm "v78"  = the SUBMITTED zip, unchanged (kernel_sources = the v78 submit notebook; its output submission.zip, sha256 checked before any server starts)
# Each arm runs on its own bundle's server (plain vs --enable-lora), sequentially, in the order ARM_ORDER (this kernel: __ARM_ORDER_TEXT__).
# Limits (pre-registered, not to be changed): one task <= TASK_WALL_CAP; one harness arm <= LIMITS_MIN[harness_*]; the whole kernel <= TOTAL_LIMIT. A task is started only when the arm still has
# TASK_WALL_CAP + SAVE_RESERVE seconds (so every started task gets the full cap); a task not started is recorded as status=skipped_time_guard and is dropped from the pairs.
# Manipulation check: on the v78 server the adapter id must be listed on /models and 2 of 2 temperature-0 prompts must differ base vs adapter; otherwise the run stops after that server (recorded, UNVERIFIED).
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

LIMITS_MIN = __LIMITS_MIN__            # stage caps in minutes: setup, server_first, harness_first, server_second, harness_second, final
TOTAL_LIMIT = __TOTAL_LIMIT_MIN__ * 60   # whole kernel
TASK_WALL_CAP = __TASK_WALL_CAP_MIN__ * 60   # one harness task (setup + agent + verification)
SAVE_RESERVE = 30
NEXT_TASK_MIN_S = TASK_WALL_CAP + SAVE_RESERVE   # a task is started only when at least this many seconds are left in the arm
assert sum(LIMITS_MIN.values()) <= TOTAL_LIMIT, (LIMITS_MIN, TOTAL_LIMIT)
CLOCK_SKEW = [0.0]
FAKE_START_S = float(os.environ.get("V4SUB_FAKE_START_S", "600")) if DRYRUN else 0.0          # DRYRUN: virtual seconds per server start
FAKE_TASK_SCALE = float(os.environ.get("V4SUB_FAKE_TASK_SCALE", "1.0")) if DRYRUN else 1.0     # DRYRUN: all agent seconds x this (guard tests set it > 1)
FAKE_V78_FACTOR = float(os.environ.get("V4SUB_FAKE_V78_FACTOR", "1.135")) if DRYRUN else 1.0    # DRYRUN: v78-arm agent seconds factor
FAKE_NO_ADAPTER = int(os.environ.get("V4SUB_FAKE_NO_ADAPTER", "0")) if DRYRUN else 0            # DRYRUN: 1 = the fake server does not list the adapter (manipulation-check negative test)
FAKE_SAME_OUTPUT = int(os.environ.get("V4SUB_FAKE_SAME_OUTPUT", "0")) if DRYRUN else 0          # DRYRUN: 1 = adapter and base answer identically (outputs_differ 0/2)
FAKE_UNSOLVED_V78 = int(os.environ.get("V4SUB_FAKE_UNSOLVED_V78", "0")) if DRYRUN else 0        # DRYRUN: number of tasks (first ones) the v78 arm does not solve in the fake evaluator
FAKE_EMPTY_PATCH_V78 = int(os.environ.get("V4SUB_FAKE_EMPTY_PATCH_V78", "0")) if DRYRUN else 0  # DRYRUN: number of first tasks with an empty v78 patch

WORKING = Path(os.environ.get("V4SUB_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
TMP = Path(os.environ.get("V4SUB_TMP", "/tmp/v4sub_v78"))
TMP.mkdir(parents=True, exist_ok=True)
INPUT_ROOT = os.environ.get("V4SUB_INPUT_ROOT", "/kaggle/input")

BUNDLE_FILES = __BUNDLE_FILES__               # v10_temp10 text files (no adapters)
BASE_SHA = __BASE_SHA__                       # sha256 of the deterministic zip of those files (= the v10_temp10.zip sha)
V78_SHA = __V78_SHA__                         # sha256 of the submitted v78 zip (submission.zip of the submit notebook)
V78_SLUG = __V78_SLUG__                       # kernel slug under /kaggle/input
TASK_IDS = __TASK_IDS__                       # this kernel's tasks, fixed order (global V4 order offset ORDER_OFFSET)
ORDER_OFFSET = __ORDER_OFFSET__
ARM_ORDER = __ARM_ORDER__                     # ["base", "v78"] or ["v78", "base"]
ADAPTER_NAME = __ADAPTER_NAME__
KERNEL_NAME = __NOTEBOOK__
EMBED_L = __SRC_ABV2__
EMBED_P = __SRC_INPUTS__
assert sorted(ARM_ORDER) == ["base", "v78"] and len(TASK_IDS) == len(set(TASK_IDS))

SRC_DIR = TMP / "src"
SRC_DIR.mkdir(parents=True, exist_ok=True)
for _n, _t in (("abv2_lib.py", EMBED_L), ("inputs.py", EMBED_P)):
    (SRC_DIR / _n).write_text(_t, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import abv2_lib as L  # noqa: E402
import inputs as P  # noqa: E402

OUT = WORKING / "harness"                     # NOT created before the integrity stages pass (tamper test: the folder must not exist after an ABORT)
META_PATH = WORKING / "run_meta.json"
SUMMARY_PATH = WORKING / "v4sub_kernel_summary.json"
STATUS_PATH = WORKING / "KERNEL_STATUS.txt"
RECORDS = WORKING / "harness_records.jsonl"
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
META = {"notebook": KERNEL_NAME, "mode": MODE, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "limits_min": LIMITS_MIN, "total_limit_s": TOTAL_LIMIT,
        "task_wall_cap_s": TASK_WALL_CAP, "next_task_min_s": NEXT_TASK_MIN_S, "stages": {}, "tasks": [], "task_ids": TASK_IDS, "order_offset": ORDER_OFFSET, "arm_order": ARM_ORDER,
        "bundle_sha256_expected": {"base": BASE_SHA, "v78": V78_SHA}}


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


# =====================  B: embedded v10 bundle and the submitted v78 zip (integrity BEFORE any server / output folder)  =====================
stage("B_integrity")
try:
    zpath = TMP / "v10_rebuilt.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for name, text in sorted(BUNDLE_FILES.items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    base_sha = hashlib.sha256(zpath.read_bytes()).hexdigest()
    zpath.unlink()
    problems = []
    if base_sha != BASE_SHA:
        problems.append(f"v10 bundle sha {base_sha} != {BASE_SHA}")
    if any(n.startswith("adapters/") for n in BUNDLE_FILES):
        problems.append("v10 bundle has adapters")
    if not TASK_IDS:
        problems.append("no tasks")
    stage_end("B_integrity", not problems, tasks=len(TASK_IDS), base_sha=base_sha, problems=problems)
    if problems:
        finish("ABORT B: " + "; ".join(problems), status="ABORT B (embedded v10 bundle integrity)")
except SystemExit:
    raise
except BaseException as e:  # noqa: BLE001
    stage_end("B_integrity", False, error=repr(e), traceback=traceback.format_exc()[-2000:])
    finish("ABORT B: " + repr(e), status="ABORT B")


def find_submission_zips(root, slug):
    """Locate the v78 submit notebook's output (kernel_sources mount): every file called submission.zip under the input root; those whose path holds the slug first."""
    cands = []
    for dp, dns, fns in os.walk(root, followlinks=True):
        if dp.rstrip("/").count("/") - str(root).rstrip("/").count("/") > 6:
            dns[:] = []
            continue
        if "submission.zip" in fns:
            cands.append(os.path.join(dp, "submission.zip"))
    pref = [c for c in cands if slug in c]
    return pref or cands


stage("B_v78_zip")
V78 = {"candidates": [], "sha256_by_path": {}, "found": None, "ok": False}
try:
    V78["candidates"] = find_submission_zips(INPUT_ROOT, V78_SLUG)
    for c in V78["candidates"]:
        V78["sha256_by_path"][c] = sha256_file(c)
    ok_paths = [c for c, s in V78["sha256_by_path"].items() if s == V78_SHA]
    V78["found"] = ok_paths[0] if ok_paths else None
    V78["ok"] = bool(ok_paths)
except BaseException as e:  # noqa: BLE001
    V78["error"] = repr(e)
stage_end("B_v78_zip", V78["ok"], found=V78["found"], n_candidates=len(V78["candidates"]), sha256_by_path=V78["sha256_by_path"], expected=V78_SHA, error=V78.get("error"))
META["v78_zip"] = V78
if not V78["ok"]:
    why = (f"no submission.zip under {INPUT_ROOT} (looked for slug {V78_SLUG})" if not V78["candidates"] else
           f"submission.zip sha256 {sorted(set(V78['sha256_by_path'].values()))} != expected {V78_SHA}")
    finish("ABORT B: " + why, status="ABORT B (v78 zip)")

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
BUNDLES = {"base": TMP / "bundles" / "v10_temp10", "v78": TMP / "bundles" / "v78_submitted"}
for _d in BUNDLES.values():
    if _d.exists():
        shutil.rmtree(_d)
for name, text in BUNDLE_FILES.items():
    p = BUNDLES["base"] / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
with zipfile.ZipFile(V78["found"]) as _z:                     # the submitted zip, unchanged, only unpacked (its sha256 was verified above)
    for _n in _z.namelist():
        assert not _n.startswith("/") and ".." not in Path(_n).parts, f"unsafe path in the v78 zip: {_n}"
    _z.extractall(BUNDLES["v78"])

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
if ADAPTERS["base"].adapters:
    problems.append("v10 bundle has adapters")
if sorted(ADAPTERS["v78"].adapters) != [ADAPTER_NAME]:
    problems.append(f"v78 bundle adapters {sorted(ADAPTERS['v78'].adapters)} != [{ADAPTER_NAME!r}]")
V78_FILES = {str(p.relative_to(BUNDLES["v78"])): sha256_file(p) for p in sorted(BUNDLES["v78"].rglob("*")) if p.is_file() and p.relative_to(BUNDLES["v78"]).parts[0] == "adapters"}
META["v78_adapter_files_sha256"] = V78_FILES


def make_vllm_cfg(startup_timeout):
    # scorer-like: TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True. LoRA flags are added by VllmServer only when the manifest has adapters.
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[])


STARTUP_S = LIMITS_MIN["server_first"] * 60 - 60
SERVERS = {a: VllmServer(make_vllm_cfg(STARTUP_S), adapter_manifest=ADAPTERS[a]) for a in BUNDLES}
CMDS = {a: SERVERS[a].build_cmd() for a in BUNDLES}
LORA_FLAGS = {a: {f: c.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")} for a, c in CMDS.items()}
if "--enable-lora" in CMDS["base"] or "--lora-modules" in CMDS["base"]:
    problems.append("v10 server command has LoRA flags")
if "--enable-lora" not in CMDS["v78"] or not any(c.startswith(f"{ADAPTER_NAME}=") for c in CMDS["v78"]):
    problems.append("v78 server command lacks --enable-lora / --lora-modules")
stage("C_plan", declared_model=DECLARED, eval_used=EVAL_USED, lora_flags=LORA_FLAGS, vllm_cmd_base=CMDS["base"], vllm_cmd_v78=CMDS["v78"], problems=problems,
      adapter_rank=ADAPTERS["v78"].adapters[ADAPTER_NAME].rank if ADAPTER_NAME in ADAPTERS["v78"].adapters else None)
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


class FakeEvaluator:
    """DRYRUN: deterministic fake TaskResult; agent seconds advance the virtual clock (v78 arm x FAKE_V78_FACTOR, all x FAKE_TASK_SCALE). A task whose virtual duration exceeds the cap is cut like a real timeout."""
    docker = None

    def __init__(self, arm):
        self.arm = arm

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        h = int(hashlib.sha256(task.instance_id.encode()).hexdigest(), 16)
        agent_s = (120 + h % 200) * FAKE_TASK_SCALE * (FAKE_V78_FACTOR if self.arm == "v78" else 1.0)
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
        k_first = TASK_IDS.index(task.instance_id)
        solved = not (self.arm == "v78" and k_first < FAKE_UNSOLVED_V78)
        empty = self.arm == "v78" and k_first < FAKE_EMPTY_PATCH_V78
        patch = "" if empty else "diff --git a/x b/x\n+fake\n"
        if patch:
            pp = OUT / self.arm / "patches" / f"{task.instance_id}.patch"
            pp.parent.mkdir(parents=True, exist_ok=True)
            pp.write_text(patch, encoding="utf-8")
        return TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=solved and not empty, agent_patch=patch, test_output="FAKE", test_exit_code=0 if solved else 1,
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
HARNESS = {"base": [], "v78": []}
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
    if DRYRUN:                                                  # DRYRUN: the same attach_check code runs against a fake /models and /chat/completions
        if path == "/models":
            ids = ["fake-base"] + ([] if FAKE_NO_ADAPTER else [ADAPTER_NAME])
            return {"data": [{"id": i} for i in ids]}
        txt = "base answer" if (payload["model"] != ADAPTER_NAME or FAKE_SAME_OUTPUT) else "adapter answer"
        return {"choices": [{"message": {"content": txt}}]}
    req = urllib.request.Request(srv.base_url + path, data=None if payload is None else json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def attach_check(srv):
    """Manipulation check of the v78 arm: adapter id on /models AND (temperature 0) different outputs base vs adapter for 2 plain prompts (2/2)."""
    out = {"adapter_loaded": False}
    ids = [m["id"] for m in http_json(srv, "/models", timeout=60)["data"]]
    out["served_model_ids"] = ids
    out["adapter_loaded"] = ADAPTER_NAME in ids
    base_id = next((i for i in ids if i != ADAPTER_NAME), str(MODEL_PATH))
    diffs = []
    for p in ("Write a Python function that returns the n-th Fibonacci number, with a short docstring.", "Explain in two sentences what a git rebase does."):
        row = {}
        for tag, model in (("base", base_id), ("lora", ADAPTER_NAME)):
            if not out["adapter_loaded"] and tag == "lora":
                row[tag] = None
                continue
            r = http_json(srv, "/chat/completions", {"model": model, "messages": [{"role": "user", "content": p}], "temperature": 0, "max_tokens": 96, "seed": 0,
                                                     "chat_template_kwargs": {"enable_thinking": False}})
            row[tag] = r["choices"][0]["message"].get("content")
        diffs.append(row["lora"] is not None and row["base"] != row["lora"])
    out["n_outputs_differ"], out["n_prompts"] = sum(diffs), len(diffs)
    out["outputs_differ"] = f"{sum(diffs)}/{len(diffs)}"
    out["ok"] = bool(out["adapter_loaded"] and sum(diffs) == len(diffs) == 2)
    return out


# =====================  the two arms, each on its own bundle's server, in ARM_ORDER  =====================
STOP_WHY = None
ATTACH = None
try:
    for pos, arm in enumerate(ARM_ORDER):
        skey, hkey = ("server_first", "harness_first") if pos == 0 else ("server_second", "harness_second")
        srv = SERVERS[arm]
        stage(f"S{pos + 1}_server_{arm}", cap_min=LIMITS_MIN[skey])
        ok, info = start_server(arm, srv)
        stage_end(f"S{pos + 1}_server_{arm}", ok, **info)
        if not ok:
            STOP_WHY = f"technical: {arm} server did not start"
            break
        try:
            if arm == "v78":
                ATTACH = attach_check(srv)
                META["attach_check"] = ATTACH
                stage("S_attach_v78", **ATTACH)
                stage_end("S_attach_v78", ATTACH["ok"])
                if not ATTACH["ok"]:
                    STOP_WHY = "manipulation check failed: adapter not served or outputs identical"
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
SUMMARY = {
    "kernel": KERNEL_NAME, "task_ids": TASK_IDS, "order_offset": ORDER_OFFSET, "arm_order": ARM_ORDER, "dryrun": DRYRUN, "stop_why": STOP_WHY,
    "bundle_sha256": {"base": BASE_SHA, "v78": V78_SHA}, "v78_zip_found": V78["found"], "v78_adapter_files_sha256": V78_FILES,
    "manipulation_check": ATTACH, "manipulation_ok": bool(ATTACH and ATTACH.get("ok")),
    "limits_min": LIMITS_MIN, "total_limit_s": TOTAL_LIMIT, "task_wall_cap_s": TASK_WALL_CAP, "next_task_min_s": NEXT_TASK_MIN_S,
    "total_elapsed_s": total_elapsed, "within_total_limit": total_elapsed <= TOTAL_LIMIT,
    "arms": {a: {"n_records": len(HARNESS[a]), "status": {s: sum(r["status"] == s for r in HARNESS[a]) for s in sorted({r["status"] for r in HARNESS[a]})},
                 "skipped_time_guard": [r["instance_id"] for r in HARNESS[a] if r["status"] == "skipped_time_guard"],
                 "kernel_resolved_reference_only": sum(bool(r["resolved"]) for r in HARNESS[a])} for a in HARNESS},
    "note": "in-kernel `resolved` is reference only; the verdict comes from local V4 grading (analysis/v4sub_v78_summary.py)",
}
SUMMARY_PATH.write_text(json.dumps(SUMMARY, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
STATUS_PATH.write_text(("OK" if STOP_WHY is None else "STOPPED: " + STOP_WHY) + "\n", encoding="utf-8")
META["final"] = "completed" if STOP_WHY is None else "stopped"
META["total_elapsed_s"] = total_elapsed
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file())[:3000]
flush_meta()
print("DONE", total_elapsed, "s", "stop_why=", STOP_WHY, flush=True)
