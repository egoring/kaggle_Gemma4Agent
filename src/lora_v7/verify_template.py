# __NOTEBOOK__ : LoRA v7 adapter verification on the scorer's stack (L4x4) — kanban t_d166296b (design: reviewer-bot gemma4_lora_v7/design.md, GPU section). GPU kernel; push only after the TPU kernel produced the adapter.
# Derived from src/lora_v6/verify_template.py (the v6 kernel; commit 3f2b71a): same 12 harness tasks, same two arms, same gate table (TIME REPORT-ONLY) plus a first-tool probe P0 in FRONT, evaluated before any harness task.
# OVERRIDE (card t_cc8766a1, user decision 2026-11-25: LoRA v7 P0 FAIL (metric defect) ignored, 12-task check proceeds): P0 is MEASURED and REPORTED ONLY; a miss does not stop the run and is not a gate. The 12 tasks always run.
# Differences vs v6 (all pre-registered, none changes a v6 gate):
#   (1) stage ORDER: the LoRA server comes first (it serves base AND adapter): attach check -> P0 (50 initial prompts, base + adapter + a report-only second base draw as noise control; REPORT ONLY) -> the 30 mid prompts (G1/G2)
#       -> harness adapter arm -> stop -> plain server -> harness base arm. Each arm still runs on its own bundle's server.
#   (2) the report-only budget-40 offline copies are NOT run (RUN_BUDGET40 = False; not requested by the v7 card; saves ~15 minutes of GPU).
#   (3) names, the pinned adapter (ckpt_final of the v7 TPU kernel) and verify_summary (P0 added).
#
# What it does (pre-registered, fixed before any result; verdict code = embedded verify_summary.py (v7) + verify_summary_v4.py (measurement helpers)):
#   S2  v10 bundle + ONE adapter (kernel_sources = TPU kernel output, sha256 checked)  -> attach check, offline P0 then G1/G2 (+G5 info) (base and adapter on the SAME server,
#       v10 sampling: temperature 1.0, top_p 0.95, thinking 4096) -> real harness on 12 tasks (adapter arm)
#   S1  plain v10_temp10 bundle (no adapter, the scorer's configuration)  -> real harness on the same 12 tasks (time per task, harness errors)
#   Verdict (src/lora_v7/verify_summary.py): PASS iff G1, G2 (initial, mid), G6, behavior, calls, SAFE (>= 6 of 7); else FAIL + missed items. P0 and TIME (mean agent s ratio) are REPORTED only, not gates.
# Stage caps (minutes, sum <= 240): see LIMITS_MIN. The adapter file is never embedded: it comes from kernel_sources and is verified by sha256 before any server starts.
# Embedded eval prompts: 50 first states of kit episodes (repos disjoint from training) + 30 mid states cut from our own v10 GPU traces of public tasks (eval only, never training).
# Modes: LORA_V7_VERIFY_MODE=vllm (Kaggle) | dryrun (CPU: fake server / fake evaluator / virtual clock; same code path otherwise).
# This kernel is private; it contains competition-derived prompts. Do not publish.
import asyncio
import base64
import datetime
import glob
import gzip
import hashlib
import importlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

T0 = time.time()
MODE = os.environ.get("LORA_V7_VERIFY_MODE", "vllm")
assert MODE in ("vllm", "dryrun"), MODE
DRYRUN = MODE == "dryrun"

LIMITS_MIN = __LIMITS_MIN__            # stage caps in minutes; the sum is the kernel's upper bound (<= 240)
TASK_WALL_CAP = __TASK_WALL_CAP_MIN__ * 60   # one harness task (setup + 8 min agent + verification)
TOTAL_LIMIT = sum(LIMITS_MIN.values()) * 60
SAVE_RESERVE = 30
CLOCK_SKEW = [0.0]
FAKE_START_S = float(os.environ.get("LORA_V7_FAKE_START_S", "600")) if DRYRUN else 0.0     # DRYRUN: virtual seconds per server start
FAKE_OFFLINE_S = float(os.environ.get("LORA_V7_FAKE_OFFLINE_S", "1200")) if DRYRUN else 0.0
FAKE_TASK_FACTOR = float(os.environ.get("LORA_V7_FAKE_TASK_FACTOR", "1.05")) if DRYRUN else 1.0   # DRYRUN: adapter-arm time factor (negative tests set it > 1.15)
FAKE_THINK_FACTOR = float(os.environ.get("LORA_V7_FAKE_THINK_FACTOR", "1.0")) if DRYRUN else 1.0
FAKE_NOTHOUGHT_FRAC = float(os.environ.get("LORA_V7_FAKE_NOTHOUGHT_FRAC", "0.0")) if DRYRUN else 0.0   # DRYRUN: share of adapter-arm calls without thought (G6 negative test)
FAKE_CALLS_FACTOR = float(os.environ.get("LORA_V7_FAKE_CALLS_FACTOR", "1.0")) if DRYRUN else 1.0       # DRYRUN: adapter-arm tool-call factor (calls negative test)
FAKE_UNSOLVED = int(os.environ.get("LORA_V7_FAKE_UNSOLVED", "0")) if DRYRUN else 0                       # DRYRUN: number of always-solved tasks the adapter arm fails (SAFE negative test)
FAKE_SFT = int(os.environ.get("LORA_V7_FAKE_SFT", "0")) if DRYRUN else 0                                 # DRYRUN: 1 = adapter arm emits a `__public_sft` command (behavior negative test)
FAKE_FIRST_TOOL = os.environ.get("LORA_V7_FAKE_FIRST_TOOL", "") if DRYRUN else ""                          # DRYRUN: first tool the adapter arm calls on the first K initial prompts (P0 negative test), "" = read_file
FAKE_FIRST_TOOL_K = int(os.environ.get("LORA_V7_FAKE_FIRST_TOOL_K", "50")) if DRYRUN else 0
RUN_BUDGET40 = False       # report-only v5/v6 item, not requested by the v7 card (~15 min of GPU saved). The generator keeps BUDGET_VARIANTS so the verdict script can still read old runs.

WORKING = Path(os.environ.get("LORA_V7_VERIFY_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
TMP = Path(os.environ.get("LORA_V7_VERIFY_TMP", "/tmp/lora_v7_verify"))
TMP.mkdir(parents=True, exist_ok=True)
INPUT_ROOT = os.environ.get("LORA_V7_VERIFY_INPUT_ROOT", "/kaggle/input")

EVAL_GZ_B64 = __EVAL_GZ_B64__
EVAL_SHA = __EVAL_SHA__
V10_REQUEST = __V10_REQUEST__                 # {"tools": [...9], "sampling": {...}}  (json text)
BUNDLE_FILES = __BUNDLE_FILES__               # v10_temp10 text files (no adapters)
BUNDLE_SHA = __BUNDLE_SHA__                   # sha256 of the deterministic zip of those files
TASK_IDS = __TASK_IDS__                       # 12 real-harness tasks, fixed order (always-solved 7 first)
ALWAYS_IDS = __ALWAYS_IDS__                   # SAFE gate: the 7 always-solved tasks
ADAPTER_NAME = __ADAPTER_NAME__
ADAPTER_SUBDIR = __ADAPTER_SUBDIR__
TPU_KERNEL_SLUG = __TPU_KERNEL_SLUG__
EXPECTED_ADAPTER_SHA = __ADAPTER_SHA__        # None = unpinned (kernel refuses to run outside DRYRUN)
EMBED_OE = __SRC_OE__
EMBED_VS = __SRC_VS__
EMBED_VS4 = __SRC_VS4__
EMBED_L = __SRC_ABV2__
EMBED_P = __SRC_INPUTS__
STAGE_NAMES = __STAGE_NAMES__
BUDGET_VARIANTS = __BUDGET_VARIANTS__         # report-only offline copies of the 50 initial prompts: [{"name", "replacements": [[old, new, count_per_prompt], ...]}]

SRC_DIR = WORKING / "src_verify"
SRC_DIR.mkdir(parents=True, exist_ok=True)
for _n, _t in (("offline_eval.py", EMBED_OE), ("verify_summary.py", EMBED_VS), ("verify_summary_v4.py", EMBED_VS4), ("abv2_lib.py", EMBED_L), ("inputs.py", EMBED_P)):
    (SRC_DIR / _n).write_text(_t, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import abv2_lib as L  # noqa: E402
import inputs as P  # noqa: E402
import offline_eval as OE  # noqa: E402
import verify_summary as VS  # noqa: E402

OUT = WORKING / "harness"
META_PATH = WORKING / "run_meta.json"
SUMMARY_PATH = WORKING / "lora_v7_verify_summary.json"
OFFLINE_JSON = WORKING / "offline_eval.json"
OFFLINE_TEXTS = WORKING / "offline_texts.jsonl"      # raw reasoning/content/calls of every offline response (28 baseline + noise-control draw), for the report-only analysis
P0_JSON = WORKING / "p0_probe.json"                  # P0 gate numbers + the report-only noise control (base draw 2)
THINK_JSON = WORKING / "think_stats.json"
RECORDS = WORKING / "harness_records.jsonl"
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
META = {"notebook": __NOTEBOOK__, "mode": MODE, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "limits_min": LIMITS_MIN,
        "limits_sum_min": sum(LIMITS_MIN.values()), "task_wall_cap_s": TASK_WALL_CAP, "stages": {}, "tasks": [], "task_ids": TASK_IDS,
        "expected_adapter_sha256": EXPECTED_ADAPTER_SHA, "bundle_sha256_expected": BUNDLE_SHA, "eval_prompts_sha256_expected": EVAL_SHA}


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


def finish(reason, verdict=None):
    META["final"] = reason
    if verdict is not None:
        META["verdict"] = verdict
    flush_meta()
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


# =====================  B: embedded data / bundle / adapter integrity (before any server)  =====================
stage("B_integrity")
try:
    EVAL_BYTES = gzip.decompress(base64.b64decode(EVAL_GZ_B64))
    eval_sha = hashlib.sha256(EVAL_BYTES).hexdigest()
    EVAL_RECS = [json.loads(ln) for ln in EVAL_BYTES.decode("utf-8").splitlines() if ln.strip()]
    REQ0 = json.loads(V10_REQUEST)
    TOOLS, SAMPLING = REQ0["tools"], REQ0["sampling"]
    zpath = TMP / "v10_rebuilt.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for name, text in sorted(BUNDLE_FILES.items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    bundle_sha = hashlib.sha256(zpath.read_bytes()).hexdigest()
    zpath.unlink()
    problems = []
    if eval_sha != EVAL_SHA:
        problems.append(f"eval prompts sha {eval_sha} != {EVAL_SHA}")
    if bundle_sha != BUNDLE_SHA:
        problems.append(f"v10 bundle sha {bundle_sha} != {BUNDLE_SHA}")
    if sum(1 for r in EVAL_RECS if r["kind"] == "initial") + sum(1 for r in EVAL_RECS if r["kind"] == "mid") != len(EVAL_RECS):
        problems.append("unexpected eval prompt kinds")
    stage_end("B_integrity", not problems, eval_prompts=len(EVAL_RECS), n_initial=sum(r["kind"] == "initial" for r in EVAL_RECS),
              n_mid=sum(r["kind"] == "mid" for r in EVAL_RECS), eval_sha=eval_sha, bundle_sha=bundle_sha, problems=problems)
    if problems:
        finish("ABORT B: " + "; ".join(problems), verdict="FAIL: ABORT B (embedded data integrity)")
except SystemExit:
    raise
except BaseException as e:  # noqa: BLE001
    stage_end("B_integrity", False, error=repr(e), traceback=traceback.format_exc()[-2000:])
    finish("ABORT B: " + repr(e), verdict="FAIL: ABORT B")


def find_adapter(root, slug, subdir):
    """Locate the TPU kernel's adapter (kernel_sources mount): <root>/**/<slug>/**/<subdir>/{adapter_model.safetensors,adapter_config.json}."""
    cands = []
    for dp, dns, fns in os.walk(root, followlinks=True):
        if dp.rstrip("/").count("/") - str(root).rstrip("/").count("/") > 6:
            dns[:] = []
            continue
        if os.path.basename(dp) == subdir and "adapter_model.safetensors" in fns and "adapter_config.json" in fns:
            cands.append(dp)
    pref = [c for c in cands if slug in c]
    return (pref or cands)[:1], cands


stage("B_adapter")
AD = {"found": None, "candidates": None, "sha256": None, "ok": False, "pinned": EXPECTED_ADAPTER_SHA is not None}
ad_found, ad_all = find_adapter(INPUT_ROOT, TPU_KERNEL_SLUG, ADAPTER_SUBDIR)
AD["candidates"] = ad_all
if ad_found:
    AD["found"] = ad_found[0]
    AD["sha256"] = sha256_file(Path(ad_found[0]) / "adapter_model.safetensors")
    AD["config"] = json.loads((Path(ad_found[0]) / "adapter_config.json").read_text(encoding="utf-8"))
    AD["config_sha256"] = sha256_file(Path(ad_found[0]) / "adapter_config.json")      # recorded only (the verdict script compares it with the card value 9c569980...)
    AD["ok"] = (EXPECTED_ADAPTER_SHA is None and DRYRUN) or AD["sha256"] == EXPECTED_ADAPTER_SHA
stage_end("B_adapter", AD["ok"], found=AD["found"], sha256=AD["sha256"], config_sha256=AD.get("config_sha256"), pinned=AD["pinned"], n_candidates=len(AD["candidates"] or []),
          rank=(AD.get("config") or {}).get("r"), alpha=(AD.get("config") or {}).get("lora_alpha"))
META["adapter"] = AD
if not AD["ok"]:
    why = ("adapter not found in kernel_sources (looked for %s/**/%s)" % (TPU_KERNEL_SLUG, ADAPTER_SUBDIR)) if not ad_found else (
        "kernel built unpinned (regenerate with --adapter-sha256)" if EXPECTED_ADAPTER_SHA is None else f"adapter sha256 {AD['sha256']} != expected {EXPECTED_ADAPTER_SHA}")
    finish("ABORT B: " + why, verdict="FAIL: ABORT B (" + why + ")")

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
    finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']} (L4x4 expected)", verdict="FAIL: ABORT S0 (GPU)")

RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "serve_model", "data_dir")}
problems = [P.not_found_reason(k) for k, v in RESOLVED.items() if v["path"] is None]
if RESOLVED["wheelhouse"]["path"] is not None:
    n_whl, prob = P.wheel_guard(RESOLVED["wheelhouse"]["path"])
    RESOLVED["wheelhouse"]["n_whl"] = n_whl
    if prob:
        problems.append(prob)
stage("S1_inputs", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, problems=problems)
if problems:
    finish("ABORT S1: " + "; ".join(problems), verdict="FAIL: ABORT S1 (inputs)")
WHEELHOUSE_DIR, MODEL_PATH = Path(RESOLVED["wheelhouse"]["path"]), Path(RESOLVED["serve_model"]["path"])
DATA_DIR = Path(os.environ["LORA_V7_VERIFY_DATA_DIR"]) if (DRYRUN and os.environ.get("LORA_V7_VERIFY_DATA_DIR")) else Path(RESOLVED["data_dir"]["path"])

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
        finish(f"ABORT A: {len(wheels)} wheels < {P.MIN_WHEELS - 1}", verdict="FAIL: ABORT A (wheels)")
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
    finish(f"ABORT A: torch GPU {ngpu} (L4x4 expected)", verdict="FAIL: ABORT A (GPU)")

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
BUNDLE_PLAIN, BUNDLE_LORA = TMP / "bundles" / "v10_temp10", TMP / "bundles" / f"v10_temp10_{ADAPTER_NAME}"
for _d in (BUNDLE_PLAIN, BUNDLE_LORA):
    if _d.exists():
        shutil.rmtree(_d)
    for name, text in BUNDLE_FILES.items():
        p = _d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
_ay = (BUNDLE_LORA / "agent.yaml").read_text(encoding="utf-8")
_line = "model: gemma-4-31b-it-qat-w4a16-ct\n"
assert _line in _ay, "v10 agent.yaml has no `model:` line to hang the adapter line on"
(BUNDLE_LORA / "agent.yaml").write_text(_ay.replace(_line, _line + f"adapter: {ADAPTER_NAME}\n", 1), encoding="utf-8")
(BUNDLE_LORA / "adapters" / ADAPTER_NAME).mkdir(parents=True, exist_ok=True)
for f in ("adapter_model.safetensors", "adapter_config.json"):
    shutil.copy2(Path(AD["found"]) / f, BUNDLE_LORA / "adapters" / ADAPTER_NAME / f)

DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
_raw = yaml.safe_load((BUNDLE_PLAIN / "eval_config.yaml").read_text(encoding="utf-8")) or {}
_sec = _raw.get("evaluation", _raw)
EVAL_USED = {k: (_sec[k] if k in _sec and _sec[k] is not None else d) for k, d in DEFAULTS.items()}
EVAL_USED["max_time_minutes"] = float(EVAL_USED["max_time_minutes"])
ADAPTERS_PLAIN = discover_adapters(str(BUNDLE_PLAIN), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
ADAPTERS_LORA = discover_adapters(str(BUNDLE_LORA), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
DECLARED = sorted(discover_declared_models(BUNDLE_PLAIN))
problems = []
if DECLARED != [TARGET_MODEL_NAME]:
    problems.append(f"declared model {DECLARED}")
if ADAPTERS_PLAIN.adapters:
    problems.append("plain bundle has adapters")
if sorted(ADAPTERS_LORA.adapters) != [ADAPTER_NAME]:
    problems.append(f"lora bundle adapters {sorted(ADAPTERS_LORA.adapters)}")


def make_vllm_cfg(startup_timeout):
    # scorer-like: TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True. LoRA flags are added by VllmServer only when the manifest has adapters.
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[])


STARTUP_S = LIMITS_MIN["server_plain"] * 60 - 60
server_plain = VllmServer(make_vllm_cfg(STARTUP_S), adapter_manifest=ADAPTERS_PLAIN)
server_lora = VllmServer(make_vllm_cfg(STARTUP_S), adapter_manifest=ADAPTERS_LORA)
cmd_plain, cmd_lora = server_plain.build_cmd(), server_lora.build_cmd()
LORA_FLAGS = {n: {f: c.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")} for n, c in (("plain", cmd_plain), ("lora", cmd_lora))}
if "--enable-lora" in cmd_plain or "--lora-modules" in cmd_plain:
    problems.append("plain server command has LoRA flags")
if "--enable-lora" not in cmd_lora or not any(c.startswith(f"{ADAPTER_NAME}=") for c in cmd_lora):
    problems.append("lora server command lacks --enable-lora / --lora-modules")
stage("C_plan", declared_model=DECLARED, eval_used=EVAL_USED, lora_flags=LORA_FLAGS, vllm_cmd_plain=cmd_plain, vllm_cmd_lora=cmd_lora, problems=problems,
      adapter_rank=ADAPTERS_LORA.adapters[ADAPTER_NAME].rank if ADAPTER_NAME in ADAPTERS_LORA.adapters else None)
if problems:
    finish("ABORT C: " + "; ".join(problems), verdict="FAIL: ABORT C (" + "; ".join(problems) + ")")


def build_eval_config(models, bundle_dir, adapters, results_dir):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    limits, gen_constraints = build_submission_limits()
    ev = EVAL_USED
    return EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=results_dir, submission_dir=bundle_dir,
        models=models, sandbox="subprocess", timeout_seconds=int(ev["timeout_seconds"]), max_time_minutes=float(ev["max_time_minutes"]),
        max_tool_calls=int(ev["max_tool_calls"]), max_turns=int(ev["max_turns"]), limits=limits, generation_constraints=gen_constraints,
        adapter_manifest=adapters,
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / "graphs"), embeddings_dir=str(DATA_DIR / "embeddings"), wheels_dir=DATA_DIR / "wheels", verbose=False)


class TimedContext(SwegemmaContext):
    t_verify = None

    def set_phase(self, phase):
        if phase == "Verifying" and self.t_verify is None:
            self.t_verify = time.perf_counter()
        return super().set_phase(phase)


class FakeEvaluator:
    """DRYRUN: deterministic fake TaskResult; agent seconds advance the virtual clock (adapter arm x FAKE_TASK_FACTOR)."""
    docker = None

    def __init__(self, arm):
        self.arm = arm

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        h = int(hashlib.sha256(task.instance_id.encode()).hexdigest(), 16)
        agent_s = (120 + h % 200) * (FAKE_TASK_FACTOR if self.arm == "lora" else 1.0)
        CLOCK_SKEW[0] += agent_s + 90
        tools = 8 + h % 15
        if self.arm == "lora":
            tools = max(1, int(round(tools * FAKE_CALLS_FACTOR)))
        if context is not None:
            context.tool_calls_used, context.llm_calls_used = tools, tools + 3
            context.agent_start_time = time.perf_counter() - agent_s
            context.agent_end_time = time.perf_counter()
            context.set_phase("Verifying")
        tp = OUT / self.arm / "traces" / f"trace_{task.instance_id}.json"
        tp.parent.mkdir(parents=True, exist_ok=True)
        nsteps = tools + 3
        bare = int(nsteps * FAKE_NOTHOUGHT_FRAC) if self.arm == "lora" else 0       # negative tests: adapter arm drops the thought on this many calls after the first
        steps = [{"step_id": str(k), "source": "agent", "message": None if k >= nsteps - bare else "think " * (3 if k else 12), "tool_calls": [{"tool_call_id": f"c{k}", "function_name": "read_file", "arguments": {}}],
                  "metrics": {"completion_tokens": 40 + k}, "extra": ({"event_type": "thinking"} if k < nsteps - bare else {"elapsed_s": 1.0})} for k in range(nsteps)]
        if self.arm == "lora" and FAKE_SFT:
            steps[0]["tool_calls"] = [{"tool_call_id": "c0", "function_name": "run_command", "arguments": {"command": "echo __public_sft_output"}}]
        tp.write_text(json.dumps({"steps": steps, "final_metrics": {"total_completion_tokens": sum(s["metrics"]["completion_tokens"] for s in steps)}}), encoding="utf-8")
        solved = not (self.arm == "lora" and task.instance_id in ALWAYS_IDS[:FAKE_UNSOLVED])
        res = TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=solved, agent_patch="diff --git a/x b/x\n+fake\n", test_output="FAKE", test_exit_code=0 if solved else 1,
                         duration_seconds=agent_s + 90, error=None, tool_calls=tools, total_llm_calls=nsteps, task_index=task_index)
        try:
            res.trace_path = str(tp)
        except Exception:  # noqa: BLE001
            pass
        return res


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
    finish(f"ABORT E: tasks.jsonl lacks {missing}", verdict=f"FAIL: ABORT E (tasks {missing})")
OUT.mkdir(parents=True, exist_ok=True)
if RECORDS.exists():
    RECORDS.unlink()
HARNESS = {"base": [], "lora": []}
OFFLINE = {"result": None}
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


def start_server(name, srv, limit_min):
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
        instance_id=iid, repo=task.repo, bundle=arm, order_index=k, pair_index=k, status=status, resolved=bool(res.resolved), test_exit_code=res.test_exit_code,
        agent_wall_s=round(ctx.agent_elapsed_seconds, 1), verify_s=None, tool_calls=ctx.tool_calls_used or getattr(res, "tool_calls", None),
        total_llm_calls=ctx.llm_calls_used or getattr(res, "total_llm_calls", None), agent_patch_chars=len(res.agent_patch or ""), error=err,
        parse_error_hits=L.count_parse_errors(log_txt), max_tool_calls=int(EVAL_USED["max_tool_calls"]), task_wall_s=round(time.time() - t0, 1),
        start_elapsed_s=round(start_elapsed, 1), start_utc=now_iso(), trace_path=str(getattr(res, "trace_path", None) or ""), log_path=str(logp) if log_txt else "")


def run_harness_arm(arm, evaluator, cfg, deadline_elapsed):
    """12 tasks, fixed order (always-solved first), sequential. A task that cannot get >= 180 s before the stage deadline is recorded as cut_by_time_guard (counts as a harness error)."""
    results_dir = OUT / arm
    stage(f"H_{arm}", tasks=TASK_IDS, deadline_elapsed_s=round(deadline_elapsed, 1))
    for k, iid in enumerate(TASK_IDS):
        cap = min(TASK_WALL_CAP, deadline_elapsed - elapsed() - SAVE_RESERVE)
        if cap < 180:
            rec = L.make_record(instance_id=iid, repo=ALL_TASKS[iid].repo, bundle=arm, order_index=k, pair_index=k, status="cut_by_time_guard", resolved=False, test_exit_code=None,
                                agent_wall_s=0.0, verify_s=None, tool_calls=0, total_llm_calls=0, agent_patch_chars=0, error="not started: stage time guard", parse_error_hits=0)
        else:
            rec = run_task(arm, evaluator, cfg, results_dir, iid, k, cap)
        HARNESS[arm].append(rec)
        with open(RECORDS, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        META["tasks"].append({k_: rec.get(k_) for k_ in ("instance_id", "bundle", "status", "resolved", "agent_wall_s", "tool_calls", "budget_hit", "error")})
        flush_meta()
        print(f"[{elapsed():7.1f}s] rec {arm} {iid} status={rec['status']} wall={rec['agent_wall_s']} tools={rec['tool_calls']} hit={rec['budget_hit']} err={str(rec['error'])[:80]}", flush=True)
    stage_end(f"H_{arm}", all(r["status"] == "done" for r in HARNESS[arm]), n=len(HARNESS[arm]))


def make_registry(srv):
    if DRYRUN:
        return ModelRegistry()
    return srv.create_model_registry(aliases=[DECLARED[0], TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")


def http_json(srv, path, payload=None, timeout=600):
    req = urllib.request.Request(srv.base_url + path, data=None if payload is None else json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def fake_chat(payload, adapter=False, rec=None):
    """DRYRUN: shape-correct response; the adapter arm 'thinks' FAKE_THINK_FACTOR times longer (negative tests set it). FAKE_FIRST_TOOL: the adapter arm's first call on the first K initial prompts (P0 negative test)."""
    f = FAKE_THINK_FACTOR if adapter else 1.0
    fn = {"name": "read_file", "arguments": json.dumps({"filepath": "a.py"})}
    if adapter and FAKE_FIRST_TOOL and rec is not None and rec["kind"] == "initial" and FAKE_INITIAL_IDS.index(rec["id"]) < FAKE_FIRST_TOOL_K:
        fn = {"name": FAKE_FIRST_TOOL, "arguments": json.dumps({"filepath": "a.py"})}
    if adapter and FAKE_SFT and rec is not None and rec["kind"] == "mid":          # mid prompts only: the initial prompts must stay clean so that P0 (judged first) passes and the later gate is reached
        fn = {"name": "run_command", "arguments": json.dumps({"command": "echo __public_sft_output"})}
    msg = {"role": "assistant", "content": "", "reasoning_content": "think " * int(10 * f), "tool_calls": [{"function": fn}]}
    return {"choices": [{"message": msg, "finish_reason": "tool_calls"}], "usage": {"completion_tokens": int(40 * f)}}, 0.01


def public_sft_flag(parsed):
    """True when a run_command call of this response carries `__public_sft` in its command (the v3 training wrapper)."""
    for c in parsed["calls"]:
        a = c.get("args") or {}
        if c.get("name") == "run_command" and VS.PUBLIC_SFT in str(a.get("command") or ""):
            return True
    return False


TEXTS = []                    # raw offline responses (reasoning, content, calls) of every variant; written to OFFLINE_TEXTS
SERVED = {}                   # arm -> served model id
FAKE_INITIAL_IDS = sorted(r["id"] for r in EVAL_RECS if r["kind"] == "initial")      # DRYRUN only: index of an initial prompt (P0 negative test)


def write_texts():
    with open(OFFLINE_TEXTS, "w", encoding="utf-8") as f:
        for t in TEXTS:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")


def offline_requests(srv, tok, recs, arms, deadline_elapsed, variant):
    """One chat request per (prompt, arm) on the SAME server (v10 sampling). -> (res {arm: {id: score}}, skipped ids). Raw outputs are appended to TEXTS."""
    res, skipped, lock = {t: {} for t in arms}, [], threading.Lock()

    def chat(payload, rec):
        if DRYRUN:
            return fake_chat(payload, adapter=payload["model"] == ADAPTER_NAME, rec=rec)
        t = time.time()
        req = urllib.request.Request(srv.base_url + "/chat/completions", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
        with urllib.request.urlopen(req, timeout=900) as r:
            j = json.loads(r.read())
        return j, time.time() - t

    def ntok(text):
        if not text:
            return 0
        return len(tok.encode(text, add_special_tokens=False).ids) if tok is not None else len(text.split())

    def work(rec):
        if elapsed() > deadline_elapsed - 60:
            skipped.append(rec["id"])
            return
        for tag, model in arms.items():
            parsed = None
            try:
                j, dt = chat(OE.build_payload(model, rec, TOOLS, SAMPLING), rec)
                parsed = OE.parse_choice(j["choices"][0])
                sc = OE.score(rec, parsed, ntok(parsed["reasoning"]), int((j.get("usage") or {}).get("completion_tokens") or 0))
                sc["seconds"], sc["error"] = round(dt, 2), None
            except BaseException as e:  # noqa: BLE001
                sc = OE.score(rec, {"calls": [], "content": "", "reasoning": "", "finish": None, "parse_ok": False, "reason": f"request_error:{type(e).__name__}"}, 0, 0)
                sc["error"] = repr(e)[:300]
            sc["public_sft"] = bool(parsed and public_sft_flag(parsed))
            with lock:
                res[tag][rec["id"]] = sc
                TEXTS.append({"variant": variant, "arm": tag, "id": rec["id"], "kind": rec["kind"], "reasoning": (parsed or {}).get("reasoning", ""), "content": (parsed or {}).get("content", ""),
                              "calls": [{"name": c["name"], "args": c["args"]} for c in (parsed or {}).get("calls", [])], "finish": sc.get("finish"), "think_tokens": sc["think_tokens"],
                              "completion_tokens": sc["completion_tokens"], "parse_ok": sc["parse_ok"], "error": sc.get("error")})

    with ThreadPoolExecutor(max_workers=int(os.environ.get("LORA_V7_EVAL_THREADS", "12"))) as ex:
        list(ex.map(work, recs))
    return res, skipped


def offline_eval(srv, tok, deadline_elapsed):
    """P0 first, then G1/G2 (+G5 info) on the embedded prompts; base and adapter requests go to the SAME server (v10 sampling).
    Phase 1 = the 50 initial prompts (base + adapter, plus a report-only second base draw as the P0 noise control) -> P0 gate; phase 2 (only when P0 passed) = the 30 mid prompts.
    -> (out dict of the latest write, P0 dict)."""
    stage("O_offline", n_prompts=len(EVAL_RECS), deadline_elapsed_s=round(deadline_elapsed, 1))
    ids = [] if DRYRUN else [m["id"] for m in http_json(srv, "/models", timeout=60)["data"]]
    base_id = next((i for i in ids if i != ADAPTER_NAME), str(MODEL_PATH))
    META["served_model_ids"] = ids
    arms = {"base": base_id, "lora": ADAPTER_NAME}
    SERVED.update(arms)
    res = {"base": {}, "lora": {}}
    skipped_all = []

    def write_outputs(recs):
        done_ids = [r["id"] for r in recs if r["id"] in res["base"] and r["id"] in res["lora"]]
        agg = {t: OE.aggregate_arm([res[t][i] for i in done_ids]) for t in arms}
        cmp_ = OE.compare(agg["base"], agg["lora"], None) if done_ids else None
        with open(WORKING / "offline_eval_per_prompt.jsonl", "w", encoding="utf-8") as f:
            for i in done_ids:
                f.write(json.dumps({"id": i, "base": res["base"][i], "lora": res["lora"][i]}, ensure_ascii=False) + "\n")
        out = {"conditions": {"n_prompts": len(recs), "n_scored_both": len(done_ids), "skipped_by_deadline": skipped_all, "sampling": SAMPLING, "served_base": base_id, "adapter": ADAPTER_NAME,
                              "server": "same vLLM server for base and adapter (w4a16-ct, adapter via --lora-modules)", "eval_prompts_sha256": EVAL_SHA, "dryrun": DRYRUN,
                              "request_errors": sum(1 for t in res for s in res[t].values() if s.get("error"))},
               "base": agg["base"], "lora": agg["lora"], "compare": cmp_,
               "per_prompt": [{"id": i, "base": res["base"][i], "lora": res["lora"][i]} for i in done_ids]}
        OFFLINE_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        write_texts()
        return out, done_ids

    # ---- phase 1: P0 (50 initial prompts, budget wording 28)
    init = sorted((r for r in EVAL_RECS if r["kind"] == "initial"), key=lambda r: r["id"])
    stage("P0_probe", n_prompts=len(init))
    r1, sk1 = offline_requests(srv, tok, init, arms, deadline_elapsed, "b28")
    res["base"].update(r1["base"])
    res["lora"].update(r1["lora"])
    skipped_all += sk1
    if DRYRUN:
        CLOCK_SKEW[0] += FAKE_OFFLINE_S * 0.4
    out, done_ids = write_outputs(init)
    p0 = VS.p0_gate(out["per_prompt"])
    noise = None
    try:                                                   # report-only noise control: a second, independent base draw of the same 50 prompts (base vs base TV). Never part of the verdict.
        r2, sk2 = offline_requests(srv, tok, init, {"base2": base_id}, deadline_elapsed, "b28_base2")
        c2 = {}
        for s_ in r2["base2"].values():
            k_ = s_.get("first_call") or "none"
            c2[k_] = c2.get(k_, 0) + 1
        cb = p0.get("first_tool_base") or {}
        noise = {"n_base2": sum(c2.values()), "first_tool_base2": dict(sorted(c2.items())), "skipped": len(sk2),
                 "tv_base_vs_base2": VS._tv(cb, c2) if cb and c2 and sum(cb.values()) == sum(c2.values()) else None,
                 "tv_lora_vs_base2": VS._tv(p0.get("first_tool_lora") or {}, c2) if p0.get("first_tool_lora") and c2 and sum(p0["first_tool_lora"].values()) == sum(c2.values()) else None,
                 "note": "report only: how far two independent base draws of the same 50 prompts differ (the sampling-noise floor of the TV statistic)"}
    except BaseException as e:  # noqa: BLE001
        noise = {"error": repr(e)[:300]}
    write_texts()
    P0_JSON.write_text(json.dumps({"p0": p0, "noise_control_report_only": noise, "passes": p0["pass"]}, indent=2, ensure_ascii=False), encoding="utf-8")
    META["p0"] = {"p0": p0, "noise": noise}
    stage_end("P0_probe", p0["pass"], tv=p0.get("tv"), editlike_base_pct=p0.get("editlike_base_pct"), editlike_lora_pct=p0.get("editlike_lora_pct"), editlike_diff_pp=p0.get("editlike_diff_pp"),
              first_tool_base=p0.get("first_tool_base"), first_tool_lora=p0.get("first_tool_lora"), noise=noise)
    # card t_cc8766a1 override (user decision 2026-11-25): P0 is REPORT ONLY; a miss no longer ends the run (the mid prompts and both harness arms always run)
    # ---- phase 2: the 30 mid prompts (G1/G2 are judged over all 80)
    mid = sorted((r for r in EVAL_RECS if r["kind"] == "mid"), key=lambda r: r["id"])
    r3, sk3 = offline_requests(srv, tok, mid, arms, deadline_elapsed, "b28")
    res["base"].update(r3["base"])
    res["lora"].update(r3["lora"])
    skipped_all += sk3
    if DRYRUN:
        CLOCK_SKEW[0] += FAKE_OFFLINE_S * 0.6
    recs = [r for r in EVAL_RECS if r["kind"] in ("initial", "mid")]
    recs.sort(key=lambda r: (r["kind"] != "mid", r["id"]))
    out, done_ids = write_outputs(recs)
    stage_end("O_offline", bool(done_ids), n=len(done_ids), compare=out["compare"])
    return out, p0


def variant_rec(rec, variant):
    """Copy of an initial prompt with only the budget wording changed (28 -> 40). Returns None when a replacement does not match exactly."""
    new = json.loads(json.dumps(rec))
    for role, old, nw, expect in variant["replacements"]:
        n = 0
        for m in new["prompt_messages"]:
            c = m.get("content")
            if m.get("role") == role and isinstance(c, str):
                n += c.count(old)
                m["content"] = c.replace(old, nw)
        if n != expect:
            return None
    new["id"] = rec["id"]
    return new


def budget_extras(srv, tok, deadline_elapsed):
    """REPORT ONLY (card item 10): the 50 initial prompts with the budget wording 40 instead of 28, both arms, same server/session. Skipped when the offline stage has no time left."""
    init = [r for r in EVAL_RECS if r["kind"] == "initial"]
    out = {"jobs": {}, "variants": [v["name"] for v in BUDGET_VARIANTS]}
    stage("O_budget40", deadline_elapsed_s=round(deadline_elapsed, 1), n_prompts=len(init))
    jobs = [(v, arm) for arm in ("lora", "base") for v in BUDGET_VARIANTS]           # adapter arm first: it is the one the card asks about
    for v, arm in jobs:
        key = f"{v['name']}/{arm}"
        if elapsed() > deadline_elapsed - 120:
            out["jobs"][key] = {"status": "not_run (offline stage time)", "n": 0}
            continue
        vr = [variant_rec(r, v) for r in init]
        if any(x is None for x in vr):
            out["jobs"][key] = {"status": "not_run (budget wording did not match)", "n": 0}
            continue
        res, skipped = offline_requests(srv, tok, vr, {arm: SERVED.get(arm) or (ADAPTER_NAME if arm == "lora" else str(MODEL_PATH))}, deadline_elapsed, v["name"])
        if DRYRUN:
            CLOCK_SKEW[0] += float(os.environ.get("LORA_V7_FAKE_BUDGET_JOB_S", "100"))
        out["jobs"][key] = {"status": "done" if not skipped else "partial (deadline)", "n": len(res[arm]), "skipped": len(skipped)}
        write_texts()
    META["budget40"] = out
    stage_end("O_budget40", any(j["n"] for j in out["jobs"].values()), jobs=out["jobs"])
    return out


def attach_check(srv):
    """Adapter id visible on /models and (temperature 0) different outputs base vs adapter for two plain prompts."""
    if DRYRUN:
        return {"adapter_loaded": True, "outputs_differ": "2/2 (fake)", "served_model_ids": [ADAPTER_NAME]}
    out = {"adapter_loaded": False}
    ids = [m["id"] for m in http_json(srv, "/models", timeout=60)["data"]]
    out["served_model_ids"] = ids
    out["adapter_loaded"] = ADAPTER_NAME in ids
    base_id = next((i for i in ids if i != ADAPTER_NAME), str(MODEL_PATH))
    diffs = []
    for p in ("Write a Python function that returns the n-th Fibonacci number, with a short docstring.", "Explain in two sentences what a git rebase does."):
        row = {}
        for tag, model in (("base", base_id), ("lora", ADAPTER_NAME)):
            r = http_json(srv, "/chat/completions", {"model": model, "messages": [{"role": "user", "content": p}], "temperature": 0, "max_tokens": 96, "seed": 0,
                                                     "chat_template_kwargs": {"enable_thinking": False}})
            row[tag] = r["choices"][0]["message"].get("content")
        diffs.append(row["base"] != row["lora"])
    out["outputs_differ"] = f"{sum(diffs)}/{len(diffs)}"
    return out


def get_tokenizer():
    if DRYRUN:
        return None
    try:
        from tokenizers import Tokenizer
        return Tokenizer.from_file(str(MODEL_PATH / "tokenizer.json"))
    except Exception as e:  # noqa: BLE001
        META["tokenizer_error"] = repr(e)
        return None


# =====================  S2 FIRST: adapter server, attach check, P0 (+ offline G1/G2/G5), harness adapter arm;  then S1: plain bundle (no adapter), harness base arm  =====================
# P0 missed (or not measurable) -> the kernel ends after the adapter server: no harness arm, no plain server (VERDICT `FAIL(P0)`).
STOP_AFTER_P0 = False
STOP_WHY = None
try:
    # ---- stage 2 (adapter server): attach -> P0 -> mid prompts -> adapter harness arm
    stage("S2_server_lora", cap_min=LIMITS_MIN["server_lora"])
    ok, info = start_server("lora", server_lora, LIMITS_MIN["server_lora"])
    stage_end("S2_server_lora", ok, **info)
    if not ok:
        STOP_AFTER_P0, STOP_WHY = True, "technical: adapter server did not start"
    else:
        try:
            ATT = attach_check(server_lora)
            META["attach_check"] = ATT
            stage("S2_attach", **ATT)
            if not ATT.get("adapter_loaded"):
                stage_end("O_offline", False, skipped="adapter not served")
                STOP_AFTER_P0, STOP_WHY = True, "technical: adapter not served"
            else:
                TOK = get_tokenizer()
                OFF_DEADLINE = elapsed() + LIMITS_MIN["offline"] * 60
                try:
                    OFFLINE["result"], P0_RES = offline_eval(server_lora, TOK, OFF_DEADLINE)
                    # P0 is report only (override): no stop on a P0 miss
                except BaseException as e:  # noqa: BLE001
                    stage_end("O_offline", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
                    p0_done = ((META.get("p0") or {}).get("p0") or {}).get("measured")
                    if p0_done:                                              # error after P0 was measured (mid prompts): G1/G2 end up unmeasured, the harness still runs
                        OFFLINE["result"] = json.loads(OFFLINE_JSON.read_text(encoding="utf-8")) if OFFLINE_JSON.exists() else None
                    else:
                        STOP_AFTER_P0, STOP_WHY = True, "technical: offline stage failed before P0 was measured"
                if RUN_BUDGET40 and not STOP_AFTER_P0:
                    try:
                        budget_extras(server_lora, TOK, OFF_DEADLINE)        # report only; never blocks the harness stage
                    except BaseException as e:  # noqa: BLE001
                        stage_end("O_budget40", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
                if not STOP_AFTER_P0:
                    models = make_registry(server_lora)
                    cfg = build_eval_config(models, BUNDLE_LORA, ADAPTERS_LORA, OUT / "lora")
                    real_ev = Evaluator(cfg)
                    evaluator = FakeEvaluator("lora") if DRYRUN else real_ev
                    META["applied_settings_lora"] = {"budget_time_minutes": cfg.budget.time_minutes, "budget_tool_calls": cfg.budget.tool_calls,
                                                     "budget_turns": cfg.budget.turns, "sandbox": cfg.sandbox}
                    run_harness_arm("lora", evaluator, cfg, elapsed() + LIMITS_MIN["harness_lora"] * 60)
                    try:
                        evaluator.docker.cleanup_all()
                    except Exception:  # noqa: BLE001
                        pass
        except BaseException as e:  # noqa: BLE001
            stage_end("S2_attach", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
            if not HARNESS["lora"]:
                STOP_AFTER_P0, STOP_WHY = True, "technical: " + repr(e)[:200]
        finally:
            stop_server("lora", server_lora)
    META["stop_after_p0"], META["stop_why"] = STOP_AFTER_P0, STOP_WHY
    # ---- stage 1 (plain server, scorer configuration): harness base arm. Skipped when P0 stopped the run.
    if STOP_AFTER_P0:
        stage("S1_server_plain", skipped=f"stopped after P0 ({STOP_WHY}): no plain server, no harness arm")
        stage_end("S1_server_plain", True, skipped=True)
    else:
        stage("S1_server_plain", cap_min=LIMITS_MIN["server_plain"])
        ok, info = start_server("plain", server_plain, LIMITS_MIN["server_plain"])
        stage_end("S1_server_plain", ok, **info)
        if ok:
            try:
                models = make_registry(server_plain)
                cfg = build_eval_config(models, BUNDLE_PLAIN, ADAPTERS_PLAIN, OUT / "base")
                real_ev = Evaluator(cfg)                      # also in DRYRUN: validates the configuration objects
                evaluator = FakeEvaluator("base") if DRYRUN else real_ev
                META["applied_settings_plain"] = {"budget_time_minutes": cfg.budget.time_minutes, "budget_tool_calls": cfg.budget.tool_calls,
                                                  "budget_turns": cfg.budget.turns, "sandbox": cfg.sandbox}
                run_harness_arm("base", evaluator, cfg, elapsed() + LIMITS_MIN["harness_base"] * 60)
                try:
                    evaluator.docker.cleanup_all()
                except Exception:  # noqa: BLE001
                    pass
            except BaseException as e:  # noqa: BLE001
                stage_end("H_base", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
            finally:
                stop_server("plain", server_plain)
        else:
            stage_end("H_base", False, skipped="plain server did not start")
finally:
    flush_meta()

# =====================  verdict  =====================
stage("F_verdict")
def load_traces():
    out, fm = {}, {}
    for arm, recs in HARNESS.items():
        out[arm], fm[arm] = {}, {}
        for r in recs:
            tp = r.get("trace_path")
            try:
                if tp:
                    j = json.loads(Path(tp).read_text(encoding="utf-8"))
                    out[arm][r["instance_id"]] = j["steps"]
                    fm[arm][r["instance_id"]] = j.get("final_metrics")
            except Exception as e:  # noqa: BLE001
                META.setdefault("trace_load_errors", []).append(f"{arm}/{r['instance_id']}: {e!r}")
    return out, fm


TRACES, FINAL_METRICS = load_traces()
VERDICT = VS.judge((OFFLINE["result"] or {}).get("per_prompt"), HARNESS["base"], HARNESS["lora"], TRACES, len(TASK_IDS), len(EVAL_RECS), L.budget_hit, L.APPLY_FAIL_RE, ALWAYS_IDS)
if STOP_WHY and STOP_WHY.startswith("technical"):          # the run could not measure P0 for a technical reason: say so (not a P0 result; the card allows a re-push for technical errors)
    VERDICT["verdict"] = "FAIL(TECHNICAL, P0 not measured): " + STOP_WHY
    VERDICT["technical_stop"] = STOP_WHY
EXTRAS = None
try:                                                     # report only (card item 9 + time decomposition); a failure here never changes the verdict
    TOK_F = get_tokenizer()
    ntok_f = (lambda t: len(TOK_F.encode(t, add_special_tokens=False).ids)) if TOK_F is not None else (lambda t: len(t.split()))
    EXTRAS = VS.extras(HARNESS["base"], HARNESS["lora"], TRACES, FINAL_METRICS, ntok_f)
    EXTRAS["tokenizer"] = "gemma tokenizer.json" if TOK_F is not None else "whitespace words (dryrun / tokenizer missing)"
    THINK_JSON.write_text(json.dumps(EXTRAS, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
except BaseException as e:  # noqa: BLE001
    META["extras_error"] = repr(e)
total_elapsed = round(elapsed(), 1)
SUMMARY = {"verdict": VERDICT["verdict"], "detail": VERDICT, "offline": {k: v for k, v in VERDICT["gates"].items() if k.startswith(("P0", "G1", "G2", "G5"))}, "gates": VERDICT["gates"], "total_elapsed_s": total_elapsed,
           "p0": (META.get("p0") or {}).get("p0"), "p0_noise_control_report_only": (META.get("p0") or {}).get("noise"), "stopped_after_p0": bool(STOP_AFTER_P0), "stop_why": STOP_WHY,
           "extras": EXTRAS, "budget40": META.get("budget40"),
           "limits_min": LIMITS_MIN, "limits_sum_min": sum(LIMITS_MIN.values()), "within_4h": total_elapsed <= 4 * 3600, "adapter": {k: AD.get(k) for k in ("found", "sha256", "pinned")},
           "adapter_rank_alpha": [(AD.get("config") or {}).get("r"), (AD.get("config") or {}).get("lora_alpha")], "dryrun": DRYRUN,
           "harness_records": {a: [{k: r.get(k) for k in ("instance_id", "status", "agent_wall_s", "tool_calls", "total_llm_calls", "budget_hit", "error", "resolved", "agent_patch_chars", "parse_error_hits")} for r in HARNESS[a]]
                               for a in HARNESS},
           "notes": ["in-kernel harness `resolved` feeds only the SAFE gate (resolved AND non-empty patch); V4 grading is local Docker and is reference only", "base and adapter arms run on different servers (plain vs --enable-lora), the scorer's configuration for each bundle; v7 runs the adapter server (attach, P0, mid prompts, adapter arm) FIRST and the plain server (base arm) second", "P0 missed -> no harness arm and no plain server (stopped_after_p0)"]}
SUMMARY_PATH.write_text(json.dumps(SUMMARY, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
(WORKING / "VERDICT.txt").write_text(VERDICT["verdict"] + "\n", encoding="utf-8")
stage_end("F_verdict", True, verdict=VERDICT["verdict"], time_ratio=(VERDICT["gates"].get("TIME") or {}).get("ratio_of_means"), harness_errors=VERDICT["harness_errors"], time_only_miss=VERDICT["time_only_miss"])
print("VERDICT:", VERDICT["verdict"], flush=True)
META["final"] = "completed"
META["verdict"] = VERDICT["verdict"]
META["total_elapsed_s"] = total_elapsed
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "src_verify" not in str(p))[:3000]
flush_meta()
print("DONE", total_elapsed, "s", flush=True)
