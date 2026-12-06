# abv2_v9v10 : V2 47과제 짝지은 A/B (v9_budgetfit vs v10_temp10) — Gemma 4 Developer Agent (kanban t_a91556d8)
#
# 목적: 과제별 실제 에이전트 시간·도구 호출 수·실패 분류를 채점기와 같은 조건(L4x4 + w4a16-ct + vLLM)에서 얻는다.
#   (a) v9 과제당 평균 시간 x 120 으로 런타임 게이트(8.4h)를 실측 확인  (b) 짝지은 과제에서 v10 - v9 해결 수.
# 한 과제의 v9 와 v10 을 연달아 돌려 "짝" 단위로 진행한다. 과제마다 번들 순서는 고정 seed 로 반반(시간 흐름 편향 감소).
# 분석 전용: V2 과제이므로 학습 데이터·few-shot·스킬 리소스로 쓰지 않는다(AGENTS §1-5). 번들은 수정하지 않는다(sha256 대조).
#
# 출처(환경/서빙/실행 방식은 traj12_v5 노트북과 같다. 그 노트북은 공식 스타터를 따른다):
#   https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent
#   컨텍스트 설정은 README §7.2 값(compaction 5/2/14336/5, ContextCache 2048/1800/10). LoRA 없음(어댑터 없음 -> LoRA 플래그 0).
#
# 단계: S0 진단(입력 트리, GPU 수) -> B 번들 sha256 대조 -> A 환경(wheelhouse 설치) -> C vLLM 기동 -> 스모크(맨 앞 1짝) -> 짝 루프 -> G 마무리
# 시간 가드: LOOP_DEADLINE(5h15m) 이후 새 짝을 시작하지 않는다. TOTAL_LIMIT(5h40m). 과제 1개 상한 15분.
# 인터넷: 사용 안 함(enable_internet=false). 패키지는 대회 wheelhouse, 모델은 model_sources.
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
import zipfile
from pathlib import Path

T0 = time.time()
DRYRUN = os.environ.get("ABV2_DRYRUN") == "1"   # 로컬 CPU 구성 검증용: 가짜 /kaggle/input, 서버·GPU·wheel 설치 없음, 가짜 TaskResult

EXPECTED_SHA = __EXPECTED__
TASK_IDS = __TASKS__
FILES = __FILES__
EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__

INPUT_ROOT = os.environ.get("ABV2_INPUT_ROOT", "/kaggle/input")
WORKING = Path(os.environ.get("ABV2_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
SRC_DIR = WORKING / "src_abv2"
SRC_DIR.mkdir(parents=True, exist_ok=True)
(SRC_DIR / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
(SRC_DIR / "abv2_lib.py").write_text(EMBED_LIB, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import inputs as P  # noqa: E402  (경로 탐색·S0 트리·휠 가드)
import abv2_lib as L  # noqa: E402  (순서·스케줄러·분류)

TOTAL_LIMIT, LOOP_DEADLINE, TASK_WALL_CAP, SAVE_RESERVE = L.TOTAL_LIMIT, L.LOOP_DEADLINE, L.TASK_WALL_CAP, L.SAVE_RESERVE
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
OUT = WORKING / "abv2"                      # 번들별 폴더: OUT/<bundle>/{logs,patches,test_outputs,traces...}
RECORDS = OUT / "records.jsonl"
META_PATH = WORKING / "run_meta.json"
VLLM_LOG_OUT = WORKING / "vllm_server.log"
BUNDLE_DIRS = {b: WORKING / "bundles" / b for b in L.BUNDLES}

META = {
    "notebook": "abv2_v9v10", "dryrun": DRYRUN, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "limits_s": {"total": TOTAL_LIMIT, "loop_deadline": LOOP_DEADLINE, "task_wall_cap": TASK_WALL_CAP, "save_reserve": SAVE_RESERVE},
    "seed": L.SEED, "bundles": list(L.BUNDLES), "expected_sha256": EXPECTED_SHA,
    "analysis_only_note": "V2 과제 — 학습/few-shot/스킬 리소스 사용 금지(AGENTS §1-5). 짝이 완성된 과제만 비교한다.",
    "stages": {}, "tasks": [],
}


def elapsed():
    return time.time() - T0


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


def finish(reason):
    META["final"] = reason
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


# =====================  S0 진단 (설치 전)  =====================
# 10/7 에 마운트 경로가 바뀐 적이 있어 설치 전에 입력 트리를 남기고 경로는 find_input 으로 찾는다.
stage("S0_diag", input_root=INPUT_ROOT)
S0 = {}
try:
    tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
    S0["input_tree"], S0["input_tree_info"] = tree_lines, tree_info
    print("S0_diag input tree (depth<=4, <=10 names/dir):\n" + "\n".join(tree_lines), flush=True)
except BaseException as e:  # noqa: BLE001
    S0["input_tree_error"] = repr(e)
try:
    r_ = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=5)
    S0["nvidia_smi_L"] = {"rc": r_.returncode, "stdout": r_.stdout[-2000:], "stderr": r_.stderr[-500:]}
    S0["gpu_lines"] = sum(1 for ln in r_.stdout.splitlines() if ln.startswith("GPU "))
except BaseException as e:  # noqa: BLE001
    S0["nvidia_smi_L"] = {"error": repr(e)}
    S0["gpu_lines"] = 0
S0["python_full"] = sys.version
S0["kaggle_env_keys"] = sorted(k for k in os.environ if k.startswith("KAGGLE_"))
META["S0_diag"] = S0
stage_end("S0_diag", True, gpu_lines=S0["gpu_lines"], tree_lines=len(S0.get("input_tree", [])))
if not DRYRUN and S0["gpu_lines"] != 4:
    finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']}개 (L4x4 기대). 서버 기동 안 함.")

# 입력 경로 3종 (wheelhouse, serve_model, data_dir): primary -> alt -> glob
RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "serve_model", "data_dir")}
META["resolved"] = {k: {"path": v["path"], "method": v["method"], "tried": v["tried"]} for k, v in RESOLVED.items()}
problems = [P.not_found_reason(k) for k, v in RESOLVED.items() if v["path"] is None]
if RESOLVED["wheelhouse"]["path"] is not None:
    n_whl, prob = P.wheel_guard(RESOLVED["wheelhouse"]["path"])
    RESOLVED["wheelhouse"]["n_whl"] = n_whl
    if prob:
        problems.append(prob)
stage("S1_inputs", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, wheelhouse_n_whl=RESOLVED["wheelhouse"].get("n_whl"), problems=problems)
if problems:
    finish("ABORT S1: " + "; ".join(problems))
WHEELHOUSE_DIR = Path(RESOLVED["wheelhouse"]["path"])
MODEL_PATH = Path(RESOLVED["serve_model"]["path"])
DATA_DIR = Path(os.environ["ABV2_DATA_DIR"]) if (DRYRUN and os.environ.get("ABV2_DATA_DIR")) else Path(RESOLVED["data_dir"]["path"])

# =====================  (B) 번들 sha256 대조 (GPU 단계 전)  =====================
sha_report = {}
for bname in L.BUNDLES:
    zpath = WORKING / f"{bname}_rebuilt.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for name, text in sorted(FILES[bname].items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    got = hashlib.sha256(zpath.read_bytes()).hexdigest()
    sha_report[bname] = {"expected": EXPECTED_SHA[bname], "got": got, "match": got == EXPECTED_SHA[bname], "zip_bytes": zpath.stat().st_size}
    if BUNDLE_DIRS[bname].exists():
        shutil.rmtree(BUNDLE_DIRS[bname])
    with zipfile.ZipFile(zpath) as z:
        z.extractall(BUNDLE_DIRS[bname])
    zpath.unlink()   # 산출물에 zip 을 남기지 않는다(제출물 아님)
stage("B_bundles", sha=sha_report, all_match=all(v["match"] for v in sha_report.values()))
if not all(v["match"] for v in sha_report.values()):
    finish("ABORT B: 번들 sha256 불일치 — " + ", ".join(k for k, v in sha_report.items() if not v["match"]) + " (서버·GPU 단계 전 중단)")

# =====================  (A) 환경  =====================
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
        finish(f"ABORT A: 설치 대상 휠 {len(wheels)}개 < {P.MIN_WHEELS - 1} (pip 호출 전 중단)")
    print(f"Installing {len(wheels)} wheels from {WHEELHOUSE_DIR} ...", flush=True)
    subprocess.run(P.build_pip_cmd(["install", "-q", "--no-deps", "--force-reinstall", *wheels], sys.executable), check=True)
    importlib.invalidate_caches()

versions = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "vllm", "torch", "litellm")}
nvsmi = run_text(["nvidia-smi"])
(WORKING / "nvidia_smi.txt").write_text(nvsmi, encoding="utf-8")
META["versions"], META["python"], META["cpu_count"] = versions, sys.version, os.cpu_count()
META["vllm_expected"], META["vllm_version_matches_expected"] = "0.19.1", versions["vllm"] == "0.19.1"
stage("A_env", versions=versions)

try:
    import torch  # noqa: E402
    ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
    bf16 = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
except Exception as e:  # noqa: BLE001  (DRYRUN 에 torch 가 없을 수 있다)
    if not DRYRUN:
        raise
    ngpu, bf16 = 0, False
META["gpu_count"] = ngpu
if not DRYRUN and ngpu != 4:
    finish(f"ABORT A: torch GPU {ngpu}개 (L4x4 기대). 서버 기동 안 함.")

# =====================  (C) 서버 / 설정 구성  =====================
import litellm  # noqa: E402
import yaml  # noqa: E402
from adk_submission import VllmConfig, VllmServer, discover_adapters  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, EvalConfig, build_submission_limits  # noqa: E402
from swegemma.context import SwegemmaContext  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.models import TaskResult, load_tasks  # noqa: E402
from swegemma.models.discovery import validate_single_declared_model  # noqa: E402
from swegemma.results import append_task_result  # noqa: E402

litellm.drop_params = True


def make_vllm_cfg(startup_timeout):
    # TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True (traj12_v5 와 같음). 어댑터가 없으므로 LoRA 플래그는 붙지 않는다.
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[],
    )


declared, ADAPTERS, EVAL_USED, SAMPLING = {}, {}, {}, {}
DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
for b in L.BUNDLES:
    bd = BUNDLE_DIRS[b]
    declared[b] = validate_single_declared_model(bd)
    ADAPTERS[b] = discover_adapters(str(bd), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    raw = yaml.safe_load((bd / "eval_config.yaml").read_text(encoding="utf-8")) or {}
    sec = raw.get("evaluation", raw)
    EVAL_USED[b] = {k: (sec[k] if k in sec and sec[k] is not None else d) for k, d in DEFAULTS.items()}   # 각 번들 값을 그대로 쓴다
    EVAL_USED[b]["max_time_minutes"] = float(EVAL_USED[b]["max_time_minutes"])
    SAMPLING[b] = (bd / "configs" / "sampling.yaml").read_text(encoding="utf-8").strip()   # 번들 값 그대로(서버 요청마다 하네스가 적용)
if any(ADAPTERS[b].adapters for b in L.BUNDLES):
    finish("ABORT C: 번들에 어댑터가 있음 (이 실험은 어댑터 없음)")
server = VllmServer(make_vllm_cfg(20 * 60), adapter_manifest=ADAPTERS[L.BUNDLES[0]])
server_cmd = server.build_cmd()
lora_counts = {f: server_cmd.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")}
stage("C_plan", declared_model=declared, eval_used=EVAL_USED, sampling=SAMPLING, vllm_cmd=server_cmd, lora_flag_counts=lora_counts)


def build_eval_config(bundle, models):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig

    limits, gen_constraints = build_submission_limits()
    ev = EVAL_USED[bundle]
    return EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=OUT / bundle, submission_dir=BUNDLE_DIRS[bundle],
        models=models, sandbox="subprocess", timeout_seconds=int(ev["timeout_seconds"]), max_time_minutes=float(ev["max_time_minutes"]),
        max_tool_calls=int(ev["max_tool_calls"]), max_turns=int(ev["max_turns"]), limits=limits, generation_constraints=gen_constraints,
        adapter_manifest=ADAPTERS[bundle],
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / "graphs"), embeddings_dir=str(DATA_DIR / "embeddings"), wheels_dir=DATA_DIR / "wheels", verbose=False,
    )


def applied_settings(cfg):
    cc, ec = cfg.context_cache_config, cfg.events_compaction_config
    return {"budget_time_minutes": cfg.budget.time_minutes, "budget_tool_calls": cfg.budget.tool_calls, "budget_turns": cfg.budget.turns,
            "harness_command_timeout_seconds": cfg.harness.command_timeout_seconds, "sandbox": cfg.sandbox,
            "context_cache": None if cc is None else {"min_tokens": cc.min_tokens, "ttl_seconds": cc.ttl_seconds, "cache_intervals": cc.cache_intervals},
            "events_compaction": None if ec is None else {k: getattr(ec, k, None) for k in ("compaction_interval", "overlap_size", "token_threshold", "event_retention_size")}}


META["sandbox_note"] = ("sandbox=subprocess (Kaggle 노트북에 Docker 없음). 채점기 Docker 샌드박스와 달리 4GiB RAM/2 vCPU 제한·network none 격리가 없다. "
                        "메모리 초과(137)·CPU 제한에 의한 시간 지연은 재현되지 않는다.")


class TimedContext(SwegemmaContext):
    """검증 단계 시작 시각을 남겨 verify_s 를 구한다."""

    t_verify = None

    def set_phase(self, phase):
        if phase == "Verifying" and self.t_verify is None:
            self.t_verify = time.perf_counter()
        return super().set_phase(phase)


# =====================  서버 기동 (DRYRUN 은 가짜 evaluator)  =====================
EVALUATORS, CFGS = {}, {}
kv_tokens = None
if DRYRUN:
    from swegemma.models.registry import setup_gemma_model_registry

    models = setup_gemma_model_registry()
    for b in L.BUNDLES:
        CFGS[b] = build_eval_config(b, models)
        EVALUATORS[b] = Evaluator(CFGS[b])           # 구성 검증(생성까지). 실제 실행은 아래 FakeEvaluator
    META["applied_settings"] = {b: applied_settings(CFGS[b]) for b in L.BUNDLES}
    stage("C_dryrun_eval", evaluators={b: type(EVALUATORS[b]).__name__ for b in L.BUNDLES}, applied=META["applied_settings"])
else:
    try:
        t = time.time()
        server.start()
        stage("C_server_start", seconds=round(time.time() - t, 1), base_url=server.base_url)
        META["vllm_start_seconds"] = round(time.time() - t, 1)
    except BaseException as e:  # noqa: BLE001
        log_txt = ""
        try:
            log_txt = server._read_captured_output()
            VLLM_LOG_OUT.write_text(head_tail(log_txt), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        stage("C_server_start", error=repr(e), traceback=traceback.format_exc()[-3000:])
        finish("ABORT: vLLM 기동 실패")
    for b in L.BUNDLES:
        models = server.create_model_registry(aliases=[declared[b], TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")
        CFGS[b] = build_eval_config(b, models)
        EVALUATORS[b] = Evaluator(CFGS[b])
    META["applied_settings"] = {b: applied_settings(CFGS[b]) for b in L.BUNDLES}
    base_log = server._read_captured_output()
    m = re.findall(r"GPU KV cache size:\s*([\d,]+)\s*tokens", base_log, re.I)
    kv_tokens = [int(x.replace(",", "")) for x in m]
    META["kv_cache_tokens"] = {"first": kv_tokens[0] if kv_tokens else None, "all": kv_tokens}
    META["server_diag"] = [ln.strip()[-300:] for ln in base_log.splitlines() if re.search(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", ln, re.I)]
    stage("C_ready", applied=META["applied_settings"], kv_cache_tokens=META["kv_cache_tokens"].get("first"), diag=META["server_diag"])

# =====================  과제·순서  =====================
all_tasks = {t.instance_id: t for t in load_tasks(DATA_DIR / "tasks.jsonl")}
missing = [i for i in TASK_IDS if i not in all_tasks]
if missing:
    stage("E_tasks", error=f"tasks.jsonl 에 없는 ID: {missing}")
    if not DRYRUN:
        server.stop()
    finish("ABORT: 과제 ID 없음")
ORDER = L.make_order(TASK_IDS, L.SEED)
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "order.json").write_text(json.dumps(ORDER, indent=2), encoding="utf-8")
META["order_v9_first"] = sum(1 for e in ORDER if e["first"] == L.BUNDLES[0])
stage("E_order", pairs=len(ORDER), v9_first=META["order_v9_first"], first_pair=ORDER[0])


class FakeEvaluator:
    """DRYRUN 전용: 서버 없이 결정적 가짜 TaskResult. 일부러 예산 소진·빈 패치·실패를 섞는다."""

    def __init__(self, bundle):
        self.bundle = bundle
        self.docker = None

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        h = int(hashlib.sha256((task.instance_id + self.bundle).encode()).hexdigest(), 16)
        tools = 8 + h % 21            # 8..28
        solved = (h >> 8) % 7 == 0
        empty = (h >> 12) % 6 == 0
        err = "Agent exceeded tool call budget (28 calls)" if tools >= 28 else None
        if context is not None:
            context.tool_calls_used, context.llm_calls_used = tools, tools + 3
            context.agent_start_time = time.perf_counter() - (60 + h % 200)
            context.agent_end_time = time.perf_counter()
            context.set_phase("Verifying")
        r = TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=solved, agent_patch="" if empty else "diff --git a/x b/x\n+fake\n",
                       test_output="FAKE pytest output\n", test_exit_code=0 if solved else 1, duration_seconds=100.0 + h % 150, error=err,
                       tool_calls=tools, total_llm_calls=tools + 3, task_index=task_index)
        return r


def run_task(bundle, entry, order_index, cap_s):
    """한 (과제, 번들) 실행 -> 기록 dict. 어떤 실패도 예외로 올리지 않는다."""
    iid = entry["instance_id"]
    task = all_tasks[iid]
    cfg = CFGS[bundle]
    evaluator = FakeEvaluator(bundle) if DRYRUN else EVALUATORS[bundle]
    ctx = TimedContext(docker_manager=getattr(EVALUATORS[bundle], "docker", None), container_id="", problem_statement=task.problem_statement,
                       hints_text=getattr(task, "hints_text", "") or "", task=task, repo=task.repo, graph_dir=cfg.graph_dir,
                       embeddings_dir=cfg.embeddings_dir, budget=cfg.budget, harness=cfg.harness)
    t0, start_elapsed, res, status = time.time(), elapsed(), None, "done"
    try:
        res = asyncio.run(asyncio.wait_for(evaluator.evaluate_task(task=task, task_index=order_index + 1, total_tasks=2 * len(ORDER), context=ctx), timeout=cap_s))
    except asyncio.TimeoutError:
        status = "cut_by_task_wall_cap" if cap_s >= TASK_WALL_CAP - 1e-6 else "cut_by_time_guard"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t0, error=f"{status} after {cap_s:.0f}s", task_index=order_index + 1)
    except BaseException as e:  # noqa: BLE001
        status = "exception"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t0, error=repr(e), task_index=order_index + 1)
        (OUT / bundle).mkdir(parents=True, exist_ok=True)
        (OUT / bundle / f"{iid}.exception.txt").write_text(traceback.format_exc()[-6000:], encoding="utf-8")
    wall = time.time() - t0
    try:
        append_task_result(res, OUT / bundle, None)   # task_results.jsonl, summary.json, patches/, test_outputs/ (증분)
    except Exception as e:  # noqa: BLE001
        print("append_task_result error", repr(e), flush=True)
    logp = OUT / bundle / "logs" / f"{iid}.log"
    log_txt = logp.read_text(errors="replace") if logp.exists() else ""
    err = getattr(res, "error", None) or getattr(res, "error_message", None)
    verify_s = round(time.perf_counter() - ctx.t_verify, 1) if (ctx.t_verify is not None and status == "done" and not DRYRUN) else (round(max(0.0, res.duration_seconds - ctx.agent_elapsed_seconds), 1) if status == "done" else None)
    rec = L.make_record(
        instance_id=iid, repo=task.repo, bundle=bundle, order_index=order_index, pair_index=entry["pair_index"], status=status,
        resolved=bool(res.resolved), test_exit_code=res.test_exit_code, agent_wall_s=round(ctx.agent_elapsed_seconds, 1), verify_s=verify_s,
        tool_calls=ctx.tool_calls_used or getattr(res, "tool_calls", None), total_llm_calls=ctx.llm_calls_used or getattr(res, "total_llm_calls", None),
        agent_patch_chars=len(res.agent_patch or ""), error=err, parse_error_hits=L.count_parse_errors(log_txt),
        max_tool_calls=int(EVAL_USED[bundle]["max_tool_calls"]), task_wall_s=round(wall, 1), start_elapsed_s=round(start_elapsed, 1),
        start_utc=now_iso(), trace_path=str(getattr(res, "trace_path", None) or ""), log_path=str(logp) if log_txt else "")
    return rec


def on_record(rec):
    with open(RECORDS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    META["tasks"].append({k: rec.get(k) for k in ("instance_id", "bundle", "status", "resolved", "agent_wall_s", "tool_calls", "budget_hit", "pair_index")})
    flush_meta()
    print(f"[{elapsed():7.1f}s] rec {rec.get('instance_id')} {rec.get('bundle')} status={rec.get('status')} resolved={rec.get('resolved')} wall={rec.get('agent_wall_s')} tools={rec.get('tool_calls')} hit={rec.get('budget_hit')}", flush=True)


# =====================  짝 루프 (맨 앞 1짝 = 스모크)  =====================
RES = {}
try:
    stage("E_loop", n_pairs=len(ORDER), loop_deadline_s=LOOP_DEADLINE)
    RES = L.run_pairs(ORDER, run_task, elapsed, on_record=on_record)
    META["pairs"] = {"complete": RES["complete"], "incomplete": RES["incomplete"], "skipped": RES["skipped"], "aborted": RES["aborted"]}
    stage("E_done", complete_pairs=len(RES["complete"]), incomplete=RES["incomplete"], skipped_pairs=len(RES["skipped"]), aborted=RES["aborted"])
finally:
    try:
        if not DRYRUN:
            VLLM_LOG_OUT.write_text(head_tail(server._read_captured_output()), encoding="utf-8")
            server.stop()
    except Exception:  # noqa: BLE001
        pass
    for b in L.BUNDLES:
        try:
            EVALUATORS[b].docker.cleanup_all()
        except Exception:  # noqa: BLE001
            pass
    flush_meta()

# =====================  (G) 마무리  =====================
META["final"] = "ABORT(smoke): " + "; ".join(RES["aborted"]) if RES.get("aborted") else "completed"
META["total_elapsed_s"] = round(elapsed(), 1)
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "src_abv2" not in str(p) and "bundles" not in str(p))[:3000]
flush_meta()
print("DONE", META["total_elapsed_s"], "s", META["final"], flush=True)
