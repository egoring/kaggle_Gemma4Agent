# __NOTEBOOK__ : v20_complete6 비교 — v10_temp10 / v20_complete6 x V4 과제 11개 (L4x4, 번들 2개 순차) (kanban t_8f588c0f)
#
# 사용자 결정(override) 2026-11-01: "읽어보고 추천대로 진행해보자". AGENTS §3.5 "한 종류만" 예외로 세 변경(완결 수정 프롬프트 / 조기 편집·빈 diff 금지 /
#   그래프 도구 3개 선언 제거)을 v20_complete6 한 번들에 묶는다. 기반은 v10_temp10. 이 노트북의 GPU push 는 별도 카드에서 한다(이 카드는 준비만).
# 번들 2개를 내장하고, 서버·GPU 단계 전에 번들별 sha256 을 대조한다. 하나라도 다르면 ABORT B.
# 과제 k(0부터)마다 두 번들을 연달아 돌린다. 번들 순서: k 가 짝수면 [v10, v20], 홀수면 [v20, v10].
# 시간 가드: 노트북 시작 기준 TOTAL_LIMIT 170분(vLLM 기동 포함). 남은 시간이 18분(=2x9분) 미만이면 새 과제를 시작하지 않는다(시작한 과제는 두 번들 모두 돈다).
# 번들별 출력 폴더: OUT/<bundle>/{logs,patches,test_outputs,traces,task_results.jsonl}, 공통 OUT/records.jsonl. 해결 수(M5)는 V4 채점기로 따로 낸다.
# 판정 ①~④는 analysis/compare2_summary.py(내장) 가 낸다. 사전 등록 판정과 완주 규칙은 그 파일 머리말.
# 서빙·평가 경로는 compare_editpath 커널과 같다. V4 과제이므로 학습·few-shot·스킬 리소스로 쓰지 않는다. 인터넷: 사용 안 함.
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
LOCAL = os.environ.get("SMOKE_LOCAL_OPENAI") == "1" and os.environ.get("SMOKE_DRYRUN") != "1"   # 로컬 검증 모드(기본 꺼짐): vLLM·GPU·wheel 설치 없이 로컬 OpenAI 호환 서버(ollama 별칭)로 실제 Evaluator 실행
DRYRUN = os.environ.get("SMOKE_DRYRUN") == "1"   # 로컬 CPU 구성 검증용: 가짜 /kaggle/input, 서버·GPU·wheel 설치 없음, 가짜 TaskResult
SKIP_INFRA = DRYRUN or LOCAL   # 서버·GPU·wheel 설치 단계를 건너뛰는 모드

BUNDLES = __BUNDLES__          # [(이름, 기대 zip sha256)] 정규 순서 v10, v20
BUNDLE_NAMES = [b[0] for b in BUNDLES]
TASK_IDS = __TASKS__           # V4 과제 11개 (CORE 8 + 대조 3), 고정 순서
FILES_ALL = __FILES__          # 번들 이름 -> {번들 상대경로: 텍스트}
EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__
EMBED_SUMMARY = __SRC_SUMMARY__
EMBED_MALFORMED = __SRC_MALFORMED__
EMBED_COMPARE = __SRC_COMPARE__
EMBED_COMPARE2 = __SRC_COMPARE2__
if LOCAL and os.environ.get("SMOKE_LOCAL_TASKS"):   # LOCAL 모드 전용: 과제 부분집합(쉼표 구분). 기본 모드에서는 쓰이지 않는다
    TASK_IDS = [t for t in TASK_IDS if t in os.environ["SMOKE_LOCAL_TASKS"].split(",")]

TOTAL_LIMIT = 170 * 60       # 노트북 시작 기준 벽시계 상한(초). vLLM 기동 30분 포함
NEXT_TASK_MIN_S = 18 * 60    # 남은 시간이 이보다 적으면 새 과제(번들 2개 짝)를 시작하지 않는다
if SKIP_INFRA and os.environ.get("COMPARE_TOTAL_LIMIT_S"):   # DRYRUN/LOCAL 시험 전용: 상한 단축. 실제 실행에서는 읽지 않는다
    TOTAL_LIMIT = float(os.environ["COMPARE_TOTAL_LIMIT_S"])
FAKE_ADVANCE_S = float(os.environ.get("COMPARE_FAKE_ADVANCE_S", "0")) if DRYRUN else 0.0   # DRYRUN 전용: 가짜 실행 1건마다 가상 시계를 앞당겨 시간 가드를 시험
CLOCK_SKEW = [0.0]
TASK_WALL_CAP = 15 * 60      # 과제 1개(셋업+에이전트 8분+검증) 행 방지 상한
SAVE_RESERVE = 60            # 마지막 저장 몫

INPUT_ROOT = os.environ.get("SMOKE_INPUT_ROOT", "/kaggle/input")
WORKING = Path(os.environ.get("SMOKE_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
SRC_DIR = WORKING / "src_smoke"
SRC_DIR.mkdir(parents=True, exist_ok=True)
(SRC_DIR / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
(SRC_DIR / "abv2_lib.py").write_text(EMBED_LIB, encoding="utf-8")
(SRC_DIR / "smoke_summary.py").write_text(EMBED_SUMMARY, encoding="utf-8")
(SRC_DIR / "malformed_args.py").write_text(EMBED_MALFORMED, encoding="utf-8")
(SRC_DIR / "compare_summary.py").write_text(EMBED_COMPARE, encoding="utf-8")
(SRC_DIR / "compare2_summary.py").write_text(EMBED_COMPARE2, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import inputs as P  # noqa: E402  (경로 탐색·S0 트리·휠 가드)
import abv2_lib as L  # noqa: E402  (기록 행·파싱 오류 계수)
import smoke_summary as SS  # noqa: E402  (과제별 표·smoke_summary.json)
import compare_summary as CS  # noqa: E402  (과제별 지표 per_bundle — compare2_summary 가 쓴다)
import compare2_summary as C2  # noqa: E402  (판정 ①~④·참고 지표·compare2_summary.json)

TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
OUT = WORKING / "compare"                    # OUT/<bundle>/{logs,patches,test_outputs,traces,task_results.jsonl}, OUT/records.jsonl
RESULTS_OF = {b: OUT / b for b in BUNDLE_NAMES}   # 번들별 출력 폴더
RECORDS = OUT / "records.jsonl"
META_PATH = WORKING / "run_meta.json"
VLLM_LOG_OUT = WORKING / "vllm_server.log"
BUNDLE_DIR_OF = {b: WORKING / "bundles" / b for b in BUNDLE_NAMES}


def rotated(k):
    """과제 k(0부터)의 번들 실행 순서: k 가 짝수면 [v10, v20], 홀수면 [v20, v10] (k%2 만큼 왼쪽 회전)."""
    r = k % len(BUNDLE_NAMES)
    return BUNDLE_NAMES[r:] + BUNDLE_NAMES[:r]


ORDER_PLAN = {iid: rotated(k) for k, iid in enumerate(TASK_IDS)}

META = {
    "notebook": __NOTEBOOK__, "dryrun": DRYRUN, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "limits_s": {"total": TOTAL_LIMIT, "next_task_min": NEXT_TASK_MIN_S, "task_wall_cap": TASK_WALL_CAP, "save_reserve": SAVE_RESERVE},
    "bundles": dict(BUNDLES), "task_ids": TASK_IDS, "order_plan": ORDER_PLAN,
    "note": "v20 비교(t_8f588c0f): 번들 2개 x V4 과제 11개. V4 과제 — 학습/few-shot/스킬 리소스 사용 금지.", "stages": {}, "tasks": [],
}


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


# =====================  (B) 번들 sha256 대조 — 서버·GPU·설치 단계 전  =====================
# 입력 트리 진단보다 먼저 한다: 번들 2개 중 하나라도 sha 가 다르면 아무것도 띄우지 않고 중단한다.
stage("B_bundle_sha")
SHA_GOT, SHA_BAD = {}, {}
for BNAME, EXPECTED_SHA in BUNDLES:
    zpath = WORKING / f"{BNAME}_rebuilt.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for name, text in sorted(FILES_ALL[BNAME].items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    SHA_GOT[BNAME] = hashlib.sha256(zpath.read_bytes()).hexdigest()
    if SHA_GOT[BNAME] != EXPECTED_SHA:
        SHA_BAD[BNAME] = {"expected": EXPECTED_SHA, "got": SHA_GOT[BNAME]}
    else:
        if BUNDLE_DIR_OF[BNAME].exists():
            shutil.rmtree(BUNDLE_DIR_OF[BNAME])
        with zipfile.ZipFile(zpath) as z:
            z.extractall(BUNDLE_DIR_OF[BNAME])
    zpath.unlink()   # 산출물에 zip 을 남기지 않는다(제출물 아님)
SHA_OK = not SHA_BAD
stage_end("B_bundle_sha", SHA_OK, expected=dict(BUNDLES), got=SHA_GOT, mismatched=SHA_BAD)
if not SHA_OK:
    finish(f"ABORT B: 번들 sha256 불일치 {json.dumps(SHA_BAD)} (서버·GPU 단계 전 중단)")

# =====================  S0 진단 (설치 전)  =====================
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
if not SKIP_INFRA and S0["gpu_lines"] != 4:
    finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']}개 (L4x4 기대). 서버 기동 안 함.")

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
DATA_DIR = Path(os.environ["SMOKE_DATA_DIR"]) if (SKIP_INFRA and os.environ.get("SMOKE_DATA_DIR")) else Path(RESOLVED["data_dir"]["path"])

# =====================  (A) 환경  =====================
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["TRANSFORMERS_NO_TF"] = "1"
os.environ["VLLM_WORKER_MULTIPROC_METHOD"] = "spawn"
os.environ["VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS"] = "1"
os.environ["VLLM_ENGINE_READY_TIMEOUT_S"] = "1200"
os.environ["VLLM_NO_USAGE_STATS"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

if not SKIP_INFRA:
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
    if not SKIP_INFRA:
        raise
    ngpu, bf16 = 0, False
META["gpu_count"] = ngpu
if not SKIP_INFRA and ngpu != 4:
    finish(f"ABORT A: torch GPU {ngpu}개 (L4x4 기대). 서버 기동 안 함.")

# =====================  (C) 서버 / 설정 구성  =====================
import litellm  # noqa: E402
import yaml  # noqa: E402
from adk_submission import ModelRegistry, VllmConfig, VllmServer, discover_adapters, discover_declared_models  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, EvalConfig, build_submission_limits  # noqa: E402
from swegemma.context import SwegemmaContext  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.models import TaskResult, load_tasks  # noqa: E402
from swegemma.results import append_task_result  # noqa: E402

litellm.drop_params = True


def make_vllm_cfg(startup_timeout):
    # TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True (traj12_v5·abv2 와 같음). 어댑터가 없으므로 LoRA 플래그는 붙지 않는다.
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[],
    )


DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
DECLARED_OF, ADAPTERS_OF, EVAL_USED_OF, SAMPLING_OF = {}, {}, {}, {}
for BNAME in BUNDLE_NAMES:
    _declared = sorted(discover_declared_models(BUNDLE_DIR_OF[BNAME]))   # swegemma 0.2.11 / adk_submission 0.2.13 API
    if len(_declared) != 1:
        finish(f"ABORT C: {BNAME} 선언 모델이 정확히 1개가 아님: {_declared} (서버 기동 전 중단)")
    DECLARED_OF[BNAME] = _declared[0]
    ADAPTERS_OF[BNAME] = discover_adapters(str(BUNDLE_DIR_OF[BNAME]), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    if ADAPTERS_OF[BNAME].adapters:
        finish(f"ABORT C: {BNAME} 에 어댑터가 있음 (이 비교는 어댑터 없음)")
    _raw = yaml.safe_load((BUNDLE_DIR_OF[BNAME] / "eval_config.yaml").read_text(encoding="utf-8")) or {}
    _sec = _raw.get("evaluation", _raw)
    EVAL_USED_OF[BNAME] = {k: (_sec[k] if k in _sec and _sec[k] is not None else d) for k, d in DEFAULTS.items()}   # 번들 값 그대로
    EVAL_USED_OF[BNAME]["max_time_minutes"] = float(EVAL_USED_OF[BNAME]["max_time_minutes"])
    SAMPLING_OF[BNAME] = (BUNDLE_DIR_OF[BNAME] / "configs" / "sampling.yaml").read_text(encoding="utf-8").strip()
if len(set(DECLARED_OF.values())) != 1:
    finish(f"ABORT C: 번들 간 선언 모델이 다름: {DECLARED_OF} (서버 기동 전 중단)")
if len({json.dumps(v, sort_keys=True) for v in EVAL_USED_OF.values()}) != 1:
    finish(f"ABORT C: 번들 간 eval_config 예산이 다름: {EVAL_USED_OF} (비교 조건 불일치, 서버 기동 전 중단)")
DECLARED = DECLARED_OF[BUNDLE_NAMES[0]]
EVAL_USED = EVAL_USED_OF[BUNDLE_NAMES[0]]
server = VllmServer(make_vllm_cfg(30 * 60), adapter_manifest=ADAPTERS_OF[BUNDLE_NAMES[0]])   # startup 30분
server_cmd = server.build_cmd()
lora_counts = {f: server_cmd.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")}
stage("C_plan", declared_model=DECLARED, eval_used=EVAL_USED, sampling=SAMPLING_OF, sampling_identical=len(set(SAMPLING_OF.values())) == 1, vllm_cmd=server_cmd, lora_flag_counts=lora_counts)


def build_eval_config(models, bname):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig

    limits, gen_constraints = build_submission_limits()
    ev = EVAL_USED
    return EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=RESULTS_OF[bname], submission_dir=BUNDLE_DIR_OF[bname],
        models=models, sandbox="subprocess", timeout_seconds=int(ev["timeout_seconds"]), max_time_minutes=float(ev["max_time_minutes"]),
        max_tool_calls=int(ev["max_tool_calls"]), max_turns=int(ev["max_turns"]), limits=limits, generation_constraints=gen_constraints,
        adapter_manifest=ADAPTERS_OF[bname],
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
                        "run_skill_script 의 cwd/PYTHONPATH 동작이 subprocess 와 Docker 에서 같다고 가정한 스모크다.")


class TimedContext(SwegemmaContext):
    """검증 단계 시작 시각을 남겨 verify_s 를 구한다."""

    t_verify = None

    def set_phase(self, phase):
        if phase == "Verifying" and self.t_verify is None:
            self.t_verify = time.perf_counter()
        return super().set_phase(phase)


# =====================  서버 기동 (DRYRUN 은 가짜 evaluator)  =====================
EVALUATORS, CFGS = {}, {}
if DRYRUN or LOCAL:
    if DRYRUN:
        models = ModelRegistry()   # 빈 레지스트리(0.2.11 에 setup_gemma_model_registry 없음). 구성 검증용
    else:
        # LOCAL: vLLM 대신 로컬 OpenAI 호환 서버(기본 ollama localhost:11434)를 같은 별칭으로 등록 (swegemma.cli._build_cli_model_registry 와 같은 방식)
        from google.adk.models.lite_llm import LiteLlm
        from swegemma.cli import _normalize_api_endpoint

        _ep = _normalize_api_endpoint(os.environ.get("OPENAI_BASE_URL") or "http://localhost:11434/v1")
        models = ModelRegistry()
        for _alias in (DECLARED, TARGET_MODEL_NAME):
            models.register(_alias, LiteLlm(model=f"openai/{_alias}", api_base=_ep, api_key=os.environ.get("OPENAI_API_KEY") or "EMPTY", num_retries=5))
        stage("C_local_registry", endpoint=_ep, aliases=[DECLARED, TARGET_MODEL_NAME])
    for BNAME in BUNDLE_NAMES:
        CFGS[BNAME] = build_eval_config(models, BNAME)
        EVALUATORS[BNAME] = Evaluator(CFGS[BNAME])   # 구성 검증(생성까지). DRYRUN 의 실제 실행은 아래 FakeEvaluator
    META["applied_settings"] = {b: applied_settings(c) for b, c in CFGS.items()}
    stage("C_dryrun_eval", evaluator=type(EVALUATORS[BUNDLE_NAMES[0]]).__name__, applied=META["applied_settings"])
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
    models = server.create_model_registry(aliases=[DECLARED, TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")
    for BNAME in BUNDLE_NAMES:
        CFGS[BNAME] = build_eval_config(models, BNAME)
        EVALUATORS[BNAME] = Evaluator(CFGS[BNAME])
    META["applied_settings"] = {b: applied_settings(c) for b, c in CFGS.items()}
    base_log = server._read_captured_output()
    m = re.findall(r"GPU KV cache size:\s*([\d,]+)\s*tokens", base_log, re.I)
    kv_tokens = [int(x.replace(",", "")) for x in m]
    META["kv_cache_tokens"] = {"first": kv_tokens[0] if kv_tokens else None, "all": kv_tokens}
    META["server_diag"] = [ln.strip()[-300:] for ln in base_log.splitlines() if re.search(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", ln, re.I)]
    stage("C_ready", applied=META["applied_settings"], kv_cache_tokens=META["kv_cache_tokens"].get("first"), diag=META["server_diag"])

# =====================  과제  =====================
all_tasks = {t.instance_id: t for t in load_tasks(DATA_DIR / "tasks.jsonl")}
missing = [i for i in TASK_IDS if i not in all_tasks]
if missing:
    stage("E_tasks", error=f"tasks.jsonl 에 없는 ID: {missing}")
    if not SKIP_INFRA:
        server.stop()
    finish("ABORT: 과제 ID 없음")
OUT.mkdir(parents=True, exist_ok=True)
stage("E_order", n_tasks=len(TASK_IDS), order=TASK_IDS)


class FakeEvaluator:
    """DRYRUN 전용: 서버 없이 결정적 가짜 TaskResult."""

    docker = None

    def __init__(self, bname):
        self.bname = bname

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        h = int(hashlib.sha256((task.instance_id + self.bname).encode()).hexdigest(), 16)
        CLOCK_SKEW[0] += FAKE_ADVANCE_S
        tools = 8 + h % 21
        err = "Agent exceeded tool call budget (28 calls)" if tools >= 28 else None
        if context is not None:
            context.tool_calls_used, context.llm_calls_used = tools, tools + 3
            context.agent_start_time = time.perf_counter() - (60 + h % 200)
            context.agent_end_time = time.perf_counter()
            context.set_phase("Verifying")
        return TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=False, agent_patch="diff --git a/x b/x\n+fake\n", test_output="FAKE pytest output\n",
                          test_exit_code=1, duration_seconds=100.0 + h % 150, error=err, tool_calls=tools, total_llm_calls=tools + 3, task_index=task_index)


def run_task(iid, bname, task_k, order_index, cap_s):
    """한 과제 x 한 번들 실행 -> 기록 dict. 어떤 실패도 예외로 올리지 않는다."""
    task = all_tasks[iid]
    cfg = CFGS[bname]
    RESULTS = RESULTS_OF[bname]
    evaluator = FakeEvaluator(bname) if DRYRUN else EVALUATORS[bname]
    ctx = TimedContext(docker_manager=getattr(EVALUATORS[bname], "docker", None), container_id="", problem_statement=task.problem_statement,
                       hints_text=getattr(task, "hints_text", "") or "", task=task, repo=task.repo, graph_dir=cfg.graph_dir,
                       embeddings_dir=cfg.embeddings_dir, budget=cfg.budget, harness=cfg.harness)
    t0, start_elapsed, res, status = time.time(), elapsed(), None, "done"
    try:
        res = asyncio.run(asyncio.wait_for(evaluator.evaluate_task(task=task, task_index=order_index + 1, total_tasks=len(TASK_IDS) * len(BUNDLE_NAMES), context=ctx), timeout=cap_s))
    except asyncio.TimeoutError:
        status = "cut_by_task_wall_cap" if cap_s >= TASK_WALL_CAP - 1e-6 else "cut_by_time_guard"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t0, error=f"{status} after {cap_s:.0f}s", task_index=order_index + 1)
    except BaseException as e:  # noqa: BLE001
        status = "exception"
        res = TaskResult(instance_id=iid, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t0, error=repr(e), task_index=order_index + 1)
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / f"{iid}.exception.txt").write_text(traceback.format_exc()[-6000:], encoding="utf-8")
    wall = time.time() - t0
    try:
        append_task_result(res, RESULTS, None)   # task_results.jsonl, summary.json, patches/, test_outputs/ (증분)
    except Exception as e:  # noqa: BLE001
        print("append_task_result error", repr(e), flush=True)
    logp = RESULTS / "logs" / f"{iid}.log"
    log_txt = logp.read_text(errors="replace") if logp.exists() else ""
    err = getattr(res, "error", None) or getattr(res, "error_message", None)
    verify_s = round(time.perf_counter() - ctx.t_verify, 1) if (ctx.t_verify is not None and status == "done" and not DRYRUN) else (round(max(0.0, res.duration_seconds - ctx.agent_elapsed_seconds), 1) if status == "done" else None)
    return L.make_record(
        instance_id=iid, repo=task.repo, bundle=bname, order_index=order_index, pair_index=task_k, status=status,
        resolved=bool(res.resolved), test_exit_code=res.test_exit_code, agent_wall_s=round(ctx.agent_elapsed_seconds, 1), verify_s=verify_s,
        tool_calls=ctx.tool_calls_used or getattr(res, "tool_calls", None), total_llm_calls=ctx.llm_calls_used or getattr(res, "total_llm_calls", None),
        agent_patch_chars=len(res.agent_patch or ""), error=err, parse_error_hits=L.count_parse_errors(log_txt),
        max_tool_calls=int(EVAL_USED["max_tool_calls"]), task_wall_s=round(wall, 1), start_elapsed_s=round(start_elapsed, 1),
        start_utc=now_iso(), rot_pos=ORDER_PLAN[iid].index(bname), trace_path=str(getattr(res, "trace_path", None) or ""), log_path=str(logp) if log_txt else "")


def on_record(rec):
    with open(RECORDS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    META["tasks"].append({k: rec.get(k) for k in ("instance_id", "bundle", "status", "resolved", "agent_wall_s", "tool_calls", "budget_hit")})
    flush_meta()
    print(f"[{elapsed():7.1f}s] rec {rec.get('instance_id')} {rec.get('bundle')} status={rec.get('status')} resolved={rec.get('resolved')} wall={rec.get('agent_wall_s')} tools={rec.get('tool_calls')} hit={rec.get('budget_hit')}", flush=True)


# =====================  과제 루프 (순차: 과제 k 마다 번들 2개를 k%2 순서로, 170분 상한, 18분 가드)  =====================
STARTED, SKIPPED, RUN_INDEX = [], [], 0
try:
    stage("E_loop", n_tasks=len(TASK_IDS), n_runs=len(TASK_IDS) * len(BUNDLE_NAMES), total_limit_s=TOTAL_LIMIT, next_task_min_s=NEXT_TASK_MIN_S)
    for k, iid in enumerate(TASK_IDS):
        remaining = TOTAL_LIMIT - elapsed()
        if remaining < NEXT_TASK_MIN_S:   # 170분 상한: 남은 시간이 18분(=2x9분) 미만이면 새 과제를 시작하지 않는다
            SKIPPED = TASK_IDS[k:]
            print(f"[{elapsed():7.1f}s] time guard: remaining {remaining:.0f}s < {NEXT_TASK_MIN_S}s -> skip {SKIPPED}", flush=True)
            break
        STARTED.append(iid)
        for bname in ORDER_PLAN[iid]:
            remaining = TOTAL_LIMIT - elapsed()
            cap = min(TASK_WALL_CAP, remaining - SAVE_RESERVE)   # 과제 단위 시간 가드: 실행 1건 상한 15분 또는 남은 시간-1분
            on_record(run_task(iid, bname, k, RUN_INDEX, cap))
            RUN_INDEX += 1
    stage("E_done", started=STARTED, skipped_time_guard=SKIPPED, n_runs=RUN_INDEX)
finally:
    try:
        if not SKIP_INFRA:
            VLLM_LOG_OUT.write_text(head_tail(server._read_captured_output()), encoding="utf-8")
            server.stop()
    except Exception:  # noqa: BLE001
        pass
    for _ev in EVALUATORS.values():
        try:
            _ev.docker.cleanup_all()
        except Exception:  # noqa: BLE001
            pass
    flush_meta()

# =====================  (G) 마무리: 번들별 smoke_summary + compare2_summary.json  =====================
# 해결 수(M5)는 커널 안에서 알 수 없다(V4 채점기는 로컬 Docker). 여기서 낸 판정 ②③은 "보류"이고, ①·④와 참고 지표만 의미가 있다.
try:
    per_bundle = {}
    for BNAME in BUNDLE_NAMES:
        summ = SS.summarize(RESULTS_OF[BNAME])
        summ["summary"]["bundle_sha256"] = SHA_GOT[BNAME]
        per_bundle[BNAME] = summ
        (WORKING / f"smoke_summary_{BNAME}.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    comp = C2.compare2({b: str(RESULTS_OF[b]) for b in BUNDLE_NAMES}, None)
    comp["skipped_time_guard"], comp["total_elapsed_s"], comp["bundle_sha256"] = SKIPPED, round(elapsed(), 1), SHA_GOT
    (WORKING / "compare2_summary.json").write_text(json.dumps(comp, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    C2.print_report(comp)
except Exception as e:  # noqa: BLE001
    META["summary_error"] = traceback.format_exc()[-3000:]
    print("compare2_summary error", repr(e), flush=True)
META["final"] = "completed" if not SKIPPED else f"completed(time_guard skipped {len(SKIPPED)})"
META["total_elapsed_s"] = round(elapsed(), 1)
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "src_smoke" not in str(p) and "bundles" not in str(p))[:3000]
flush_meta()
print("DONE", META["total_elapsed_s"], "s", META["final"], flush=True)
