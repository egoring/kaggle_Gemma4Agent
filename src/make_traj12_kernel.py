"""make_traj12_kernel.py : kernels/traj12_v5/ 생성 (kanban t_b5139446, 파일만 만든다 — push 금지).

v5 번들은 submissions/v5_hsiaosuan013.zip 에서 바이트 그대로 읽어 노트북 코드에 내장한다(수정 없음).
노트북은 실행 시 같은 결정적 zip 을 재구성해 sha256 을 대조하고, 불일치하면 GPU 단계 전에 중단한다.
"""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZIP = ROOT / "submissions" / "v5_hsiaosuan013.zip"
EXPECTED = "3dffd6adb51745d9d3bacacf7f48aa0f1afb1e06b81ad67908b819f8a316e678"
TASKS = (ROOT / "data" / "valset" / "traj12.txt").read_text().split()

zb = ZIP.read_bytes()
assert hashlib.sha256(zb).hexdigest() == EXPECTED, "v5 zip sha256 불일치"
with zipfile.ZipFile(ZIP) as z:
    files = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
body = "{\n" + "".join(f"    {k!r}: {v!r},\n" for k, v in files.items()) + "}"

TEMPLATE = r'''# traj12_v5 : 궤적 12과제(v5 번들) + LoRA 부착 확인 — Gemma 4 Developer Agent (kanban t_b5139446)
#
# 목적: 실제 모델이 과제를 푸는 기록(궤적) 12개 수집 + QAT w4a16 모델에 vLLM 이 LoRA 를 실제로 붙이는지 확인.
# 분석 전용: 이 12과제는 V2(valset_v2) 과제이므로 학습 데이터/few-shot/스킬 리소스로 쓰지 않는다(AGENTS §1-5).
# 해결률 측정용 아님(1~2과제 해결 예상). 실패 분류·시간 분포 용도.
#
# 출처(환경/서빙/실행 방식은 공식 스타터를 그대로 따름):
#   - https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent
#       wheelhouse 설치(셀2), 모델 경로(셀8), VllmServer/VllmConfig, EvalConfig+Evaluator(subprocess 샌드박스, 셀10)
#   - 컨텍스트 설정은 스타터의 compaction_interval=15 가 아니라 하네스 문서 README §7.2 값(5/2/14336/5)을 쓴다.
#     (reviewer-bot 결정, 채점기 inference.py 가 쓰는 값. ContextCache 2048/1800/10, ModelRetryPlugin 은 agent_runner 가 항상 붙임)
#   - 번들 = submissions/v5_hsiaosuan013.zip (공개 hsiaosuan 0.13 원문). 내용 수정 금지, sha256 대조 후 중단 규칙 있음.
#
# 단계: (A) 환경  (B) 번들 sha256 대조  (C) vLLM 기동(채점기 adk_submission/server.py L781-791 과 같은 명령)  (D) 스모크 rich_3063  (E) 12과제  (F) LoRA 확인  (G) 산출물
# 시간 가드: 시작부터 TOTAL_LIMIT(2h15m) 초과 시 진행 중 단계를 끊고 그때까지 결과를 저장한다.
# 인터넷: 사용 안 함(enable_internet=false). 패키지는 대회 wheelhouse, 모델은 model_sources 로 마운트.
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
DRYRUN = os.environ.get("TRAJ12_DRYRUN") == "1"   # 로컬 Mac CPU 구성 검증용(서버·GPU·wheel 설치 없음)

# ---- 상수 (근거: 카드 본문 + reviewer-bot 결정 코멘트) ----
EXPECTED_SHA = "__SHA__"
TASK_IDS = __TASKS__
SMOKE_ID = "rich_3063"
TOTAL_LIMIT = 135 * 60          # 2h15m, 노트북 시작 기준
TASK_WALL_CAP = 15 * 60         # 과제 1개 안전 상한(셋업+에이전트 5분+검증). 행(hang) 방지용 — 카드 외 추가 가드
LORA_MAX = 40 * 60              # LoRA 확인 단계 상한(2차 실행 기동 실측 13.5분+: 모델 로드 405s + compile 94s + 기타)
LORA_RESERVE = 40 * 60          # LoRA 단계(서버 재기동 실측 13.5분+ 및 확인) 몫. 12과제 루프는 TOTAL_LIMIT-LORA_RESERVE(=1h35m) 에서 끊는다(전체 2h15m 유지)
LOOP_DEADLINE = TOTAL_LIMIT - LORA_RESERVE
ADAPTER_NAME = "check_lora"

DATA_DIR = Path(os.environ.get("TRAJ12_DATA_DIR", "/kaggle/input/competitions/gemma-4-developer-agent"))
WORKING = Path(os.environ.get("TRAJ12_WORKDIR", "/kaggle/working"))
WHEELHOUSE_DIR = Path("/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse")
MODEL_PATH = Path("/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2")
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"

TRAJ_DIR = WORKING / "traj12"
BUNDLE_DIR = WORKING / "v5_bundle"
META_PATH = WORKING / "run_meta.json"
LORA_JSON = WORKING / "lora_check.json"
VLLM_LOG_OUT = WORKING / "vllm_server.log"
WORKING.mkdir(parents=True, exist_ok=True)

FILES = __FILES__

META = {
    "notebook": "traj12_v5",
    "dryrun": DRYRUN,
    "started_utc": datetime.datetime.utcfromtimestamp(T0).isoformat() + "Z",
    "limits": {"total_limit_s": TOTAL_LIMIT, "task_wall_cap_s": TASK_WALL_CAP, "loop_deadline_s": LOOP_DEADLINE, "lora_max_s": LORA_MAX},
    "analysis_only_note": "12과제는 V2 과제 — 학습/few-shot/스킬 리소스 사용 금지(AGENTS §1-5). 해결률 측정용 아님.",
    "stages": {},
    "tasks": [],
}


def elapsed():
    return time.time() - T0


def now_iso():
    return datetime.datetime.utcnow().isoformat() + "Z"


def flush_meta():
    META["elapsed_s"] = round(elapsed(), 1)
    META_PATH.write_text(json.dumps(META, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def stage(name, **kw):
    META["stages"].setdefault(name, {}).update(kw)
    print(f"[{elapsed():7.1f}s] stage {name}: {kw}", flush=True)
    flush_meta()


def finish(reason):
    """즉시 종료(산출물은 이미 디스크에 있음)."""
    META["final"] = reason
    flush_meta()
    print("FINISH:", reason, flush=True)
    raise SystemExit(0)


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
    print(f"Installing {len(wheels)} wheels from {WHEELHOUSE_DIR} ...", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--force-reinstall", *wheels], check=True)
    importlib.invalidate_caches()


def pkg_ver(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception as e:  # noqa: BLE001
        return f"NOT_FOUND({type(e).__name__})"


def run_text(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


versions = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "vllm", "torch", "google-adk", "litellm", "safetensors")}
nvsmi = run_text(["nvidia-smi"])
(WORKING / "nvidia_smi.txt").write_text(nvsmi, encoding="utf-8")
META["versions"] = versions
META["nvidia_smi"] = nvsmi
META["python"] = sys.version
META["cpu_count"] = os.cpu_count()
try:
    META["mem_total_gib"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
except Exception:  # noqa: BLE001
    META["mem_total_gib"] = None
META["vllm_expected"] = "0.19.1"
META["vllm_version_matches_expected"] = versions["vllm"] == "0.19.1"
stage("A_env", versions=versions)

import torch  # noqa: E402

ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
META["gpu_count"] = ngpu
META["gpu_names"] = [torch.cuda.get_device_name(i) for i in range(ngpu)]
if not DRYRUN and ngpu != 4:
    # L4x4 가 아니면 쿼터 낭비 — 서버를 띄우지 않고 종료
    finish(f"ABORT: GPU {ngpu}개 (L4x4 기대). 서버 기동 안 함.")

# =====================  (B) 번들 sha256 대조  =====================
zpath = WORKING / "v5_rebuilt.zip"
with zipfile.ZipFile(zpath, "w") as z:
    for name, text in sorted(FILES.items()):
        zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.create_system = 3
        zi.external_attr = 0o644 << 16
        z.writestr(zi, text.encode("utf-8"))
zbytes = zpath.read_bytes()
got_sha = hashlib.sha256(zbytes).hexdigest()
stage("B_bundle", expected_sha256=EXPECTED_SHA, got_sha256=got_sha, zip_bytes=len(zbytes), match=(got_sha == EXPECTED_SHA))
if got_sha != EXPECTED_SHA:
    finish("ABORT: v5 zip sha256 불일치 — 이후 단계 전부 건너뜀")
if BUNDLE_DIR.exists():
    shutil.rmtree(BUNDLE_DIR)
with zipfile.ZipFile(zpath) as z:
    z.extractall(BUNDLE_DIR)
zpath.unlink()  # 산출물에 zip 을 남기지 않는다(제출물 아님)

# =====================  (C) 서버 / 설정 구성  =====================
import litellm  # noqa: E402
import yaml  # noqa: E402
from adk_submission import VllmConfig, VllmServer, discover_adapters  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, EvalConfig, build_submission_limits  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.models import EvaluationResult, TaskResult, load_tasks  # noqa: E402
from swegemma.models.discovery import validate_single_declared_model  # noqa: E402
from swegemma.results import append_task_result, save_results  # noqa: E402

litellm.drop_params = True


def make_vllm_cfg(startup_timeout, extra_args=None):
    # TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True. LoRA 플래그는 여기서 강제하지 않는다:
    # VllmServer.build_cmd()(채점기 server.py L781-791)가 어댑터가 있을 때만 --enable-lora/--max-loras(어댑터 수)/--max-lora-rank(실제 rank 올림)를 붙인다.
    return VllmConfig(
        model=str(MODEL_PATH),
        port=8000,
        host="127.0.0.1",
        tool_call_parser="gemma4",
        reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True},
        max_model_len=32768,
        dtype="bfloat16" if (torch.cuda.is_available() and torch.cuda.is_bf16_supported()) else "auto",
        gpu_memory_utilization=0.80,
        enable_auto_tool_choice=True,
        enable_lora=True,
        max_loras=8,
        max_lora_rank=128,
        tensor_parallel_size=4,
        startup_timeout=startup_timeout,
        extra_args=list(extra_args or []),
    )


declared_model = validate_single_declared_model(BUNDLE_DIR)
adapters = discover_adapters(str(BUNDLE_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
# 기본 서버 = 채점기와 같은 명령: v5 번들엔 adapters/ 가 없으므로 VllmServer 가 LoRA 플래그를 붙이지 않는다(extra_args 없음).
traj_server = VllmServer(make_vllm_cfg(20 * 60), adapter_manifest=adapters)
traj_cmd = traj_server.build_cmd()
stage("C_server_plan", declared_model=declared_model, adapters_in_bundle=list(adapters.adapters.keys()),
      vllm_cmd=traj_cmd,
      lora_flag_counts={f: traj_cmd.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank")},
      note="채점기 server.py L781-791 과 같은 명령(어댑터 없음 -> LoRA 플래그 없음)")

# v5 eval_config.yaml 을 코드에서 읽는다(reviewer 결정 2). 키가 없으면 README §7.1 inference.py 기본값.
raw = yaml.safe_load((BUNDLE_DIR / "eval_config.yaml").read_text(encoding="utf-8")) or {}
sec = raw.get("evaluation", raw)
DEFAULTS = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
eval_used, eval_src = {}, {}
for k, d in DEFAULTS.items():
    if k in sec and sec[k] is not None:
        eval_used[k], eval_src[k] = sec[k], "v5 eval_config.yaml"
    else:
        eval_used[k], eval_src[k] = d, "default(README §7.1)"
eval_used["max_time_minutes"] = float(eval_used["max_time_minutes"])


def build_eval_config(models, adapter_manifest, results_dir):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig

    limits, gen_constraints = build_submission_limits()
    return EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl",
        snapshots_dir=DATA_DIR / "snapshots",
        results_dir=results_dir,
        submission_dir=BUNDLE_DIR,
        models=models,
        sandbox="subprocess",
        timeout_seconds=int(eval_used["timeout_seconds"]),
        max_time_minutes=float(eval_used["max_time_minutes"]),
        max_tool_calls=int(eval_used["max_tool_calls"]),
        max_turns=int(eval_used["max_turns"]),
        limits=limits,
        generation_constraints=gen_constraints,
        adapter_manifest=adapter_manifest,
        # README §7.2 (채점기 문서값). 스타터의 interval 15 는 쓰지 않는다.
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / "graphs"),
        embeddings_dir=str(DATA_DIR / "embeddings"),
        wheels_dir=DATA_DIR / "wheels",
        verbose=False,
    )


def applied_settings(cfg):
    """실제로 EvalConfig 에 들어간 값 (run_meta 용)."""
    cc, ec = cfg.context_cache_config, cfg.events_compaction_config
    return {
        "budget_time_minutes": cfg.budget.time_minutes,
        "budget_tool_calls": cfg.budget.tool_calls,
        "budget_turns": cfg.budget.turns,
        "harness_command_timeout_seconds": cfg.harness.command_timeout_seconds,
        "context_cache": None if cc is None else {"min_tokens": cc.min_tokens, "ttl_seconds": cc.ttl_seconds, "cache_intervals": cc.cache_intervals},
        "events_compaction": None if ec is None else {k: getattr(ec, k, None) for k in ("compaction_interval", "overlap_size", "token_threshold", "event_retention_size")},
        "sandbox": cfg.sandbox,
        "model_retry_plugin": "swegemma/harness/agent_runner.py 가 항상 ModelRetryPlugin() 을 plugins 에 추가 (설치본 소스 확인)",
        "context_cache_events_compaction_wiring": "agent_runner.py: config.context_cache_config / events_compaction_config 가 None 이 아니면 App 에 전달 (설치본 소스 확인)",
    }


META["eval_config_used"] = eval_used
META["eval_config_source"] = eval_src
META["sandbox_note"] = ("sandbox=subprocess (Kaggle 노트북에 Docker 없음). 채점기의 Docker 샌드박스와 차이: 4GiB RAM/2 vCPU 제한 없음, "
                        "network_mode=none 격리 없음(노트북 인터넷 off 라 외부 접속은 불가), 컨테이너 대신 임시 디렉터리+venv. "
                        "따라서 메모리 초과(137)·CPU 제한에 의한 시간 지연은 재현되지 않는다.")
stage("C_eval_cfg", eval_used=eval_used, eval_src=eval_src)

if DRYRUN:
    # 로컬 Mac: 서버 없이 EvalConfig/Evaluator 생성까지만 (완료 기준 4)
    from swegemma.models.registry import setup_gemma_model_registry

    cfg = build_eval_config(setup_gemma_model_registry(), adapters, TRAJ_DIR)
    ev = Evaluator(cfg)
    META["applied_settings"] = applied_settings(cfg)
    stage("DRYRUN", evaluator=type(ev).__name__, sandbox_manager=type(ev.sandbox).__name__, applied=META["applied_settings"])

# =====================  (F) LoRA 확인에 쓰는 함수들 (정의만, 호출은 (F)에서)  =====================
LORA_PROMPTS = [
    "Write a Python function that returns the n-th Fibonacci number, with a short docstring.",
    "Explain in two sentences what a git rebase does.",
    "List three common causes of a KeyError in Python and how to avoid each.",
]
LINEAR_TARGET_LEAVES = ("q_proj", "k_proj", "v_proj", "o_proj")   # 모델 실제 이름 중 attention 4종만 후보. 최종 선택은 모델 안에 존재하는 이름으로 제한


def find_linear_modules(model_dir):
    """model_dir 의 safetensors 인덱스에서 실제 선형층(prefix) 목록과 (out,in) shape 를 얻는다. 근거 출력용 통계 포함."""
    from collections import Counter
    from safetensors import safe_open

    model_dir = Path(model_dir)
    idx = model_dir / "model.safetensors.index.json"
    if idx.exists():
        wm = json.loads(idx.read_text())["weight_map"]
    else:
        wm = {}
        for f in sorted(model_dir.glob("*.safetensors")):
            with safe_open(str(f), "pt") as sf:
                for k in sf.keys():
                    wm[k] = f.name
    leaf_counter, mods = Counter(), {}
    for k, fn in wm.items():
        pref = None
        for suf in (".weight_packed", ".qweight", ".weight"):
            if k.endswith(suf):
                pref = k[: -len(suf)]
                break
        if pref is None:
            continue
        leaf = pref.rsplit(".", 1)[-1]
        leaf_counter[leaf] += 1
        if leaf not in LINEAR_TARGET_LEAVES:
            continue
        if any(x in pref for x in ("vision", "audio", "visual", "multi_modal", "embed_vision", "embed_audio")):
            continue
        mods[pref] = (fn, k)
    shapes = {}
    handles = {}
    for pref, (fn, k) in mods.items():
        if fn not in handles:
            handles[fn] = safe_open(str(model_dir / fn), "pt")
        h = handles[fn]
        shp_key = pref + ".weight_shape"
        if shp_key in wm:
            h2 = handles.setdefault(wm[shp_key], safe_open(str(model_dir / wm[shp_key]), "pt"))
            shp = [int(x) for x in h2.get_tensor(shp_key).tolist()]
        elif k.endswith(".weight"):
            shp = list(h.get_slice(k).get_shape())
        else:
            raise RuntimeError(f"packed 가중치 shape 를 알 수 없음: {k}")
        shapes[pref] = (shp[0], shp[1])   # (out, in)
    return mods, shapes, leaf_counter


def write_lora_adapter(out_dir, shapes, rank=8, alpha=16, seed=0, base_model_name=TARGET_MODEL_NAME):
    """PEFT 형식 어댑터 생성. lora_A: N(0,0.02)-ish, lora_B: 0 이 아닌 작은 난수(0 이면 무효 검사가 됨)."""
    from safetensors.torch import save_file

    g = torch.Generator().manual_seed(seed)
    tensors = {}
    for pref, (o, i) in shapes.items():
        tensors[f"base_model.model.{pref}.lora_A.weight"] = (torch.randn(rank, i, generator=g) * 0.02).to(torch.bfloat16).contiguous()
        tensors[f"base_model.model.{pref}.lora_B.weight"] = (torch.randn(o, rank, generator=g) * 0.02).to(torch.bfloat16).contiguous()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_file(tensors, str(out_dir / "adapter_model.safetensors"), metadata={"format": "pt"})
    leaves = sorted({p.rsplit(".", 1)[-1] for p in shapes})
    (out_dir / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "r": rank, "lora_alpha": alpha, "lora_dropout": 0.0,
        "bias": "none", "target_modules": leaves, "base_model_name_or_path": base_model_name,
        "inference_mode": True, "use_rslora": False, "fan_in_fan_out": False,
    }, indent=2))
    nz_b = sum(float(t.float().abs().sum()) > 0 for k, t in tensors.items() if "lora_B" in k)
    return {"num_modules": len(shapes), "target_leaves": leaves, "rank": rank, "lora_B_nonzero_tensors": nz_b,
            "lora_B_total_tensors": sum("lora_B" in k for k in tensors),
            "bytes": (out_dir / "adapter_model.safetensors").stat().st_size}


KV_RE = re.compile(r"GPU KV cache size:\s*([\d,]+)\s*tokens", re.I)


def parse_kv_tokens(log_text):
    vals = [int(m.replace(",", "")) for m in KV_RE.findall(log_text)]
    return (vals[0] if vals else None), vals


DIAG_RE = re.compile(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", re.I)


def diag_lines(log_text):
    """기동 진단: 로그에서 Model loading took / Available KV cache memory / Estimated CUDA graph memory 줄을 뽑는다(성공·실패 공통)."""
    return [ln.strip()[-300:] for ln in log_text.splitlines() if DIAG_RE.search(ln)]


def head_tail(text, n=200):
    lines = text.splitlines()
    if len(lines) <= 2 * n:
        return "\n".join(lines)
    return "\n".join(lines[:n] + [f"... ({len(lines) - 2 * n} lines omitted) ..."] + lines[-n:])


VLLM_LOG_SECTIONS = []


def save_server_log(label, server):
    try:
        txt = server._read_captured_output()
    except Exception as e:  # noqa: BLE001
        txt = f"(log read error {e})"
    VLLM_LOG_SECTIONS.append(f"===== {label} (log_path={server.log_path}) first/last 200 lines =====\n{head_tail(txt)}\n")
    VLLM_LOG_OUT.write_text("\n".join(VLLM_LOG_SECTIONS), encoding="utf-8")
    return txt


if DRYRUN:
    finish("DRYRUN 완료: 서버·GPU 단계 건너뜀")

# =====================  (C') 서버 기동 → 모델 레지스트리  =====================
try:
    t = time.time()
    traj_server.start()
    stage("C_server_start", seconds=round(time.time() - t, 1), base_url=traj_server.base_url)
except BaseException as e:  # noqa: BLE001
    log_txt = ""
    try:
        log_txt = save_server_log("traj12 server (failed start)", traj_server)
    except Exception:  # noqa: BLE001
        pass
    META["server_diag_traj"] = diag_lines(log_txt)
    stage("C_server_start", error=repr(e), traceback=traceback.format_exc()[-3000:], diag=META["server_diag_traj"])
    LORA_JSON.write_text(json.dumps({"server_started": False, "adapter_loaded": False, "outputs_differ": "0/3", "kv_cache_tokens_base": None,
                                     "kv_cache_tokens_lora": None, "server_diag_traj": META["server_diag_traj"],
                                     "error": "traj12 서버 기동 실패 — LoRA 단계도 건너뜀(서버 문제 선확인 필요): " + repr(e)}, indent=2, ensure_ascii=False))
    finish("ABORT: vLLM 기동 실패")

models = traj_server.create_model_registry(aliases=[declared_model, TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")
eval_config = build_eval_config(models, adapters, TRAJ_DIR)
META["applied_settings"] = applied_settings(eval_config)
evaluator = Evaluator(eval_config)
traj_base_log = traj_server._read_captured_output()
kv_base, kv_base_all = parse_kv_tokens(traj_base_log)
META["kv_cache_tokens_traj_server"] = {"first": kv_base, "all": kv_base_all}
META["server_diag_traj"] = diag_lines(traj_base_log)
stage("C_ready", applied=META["applied_settings"], kv_cache_tokens=kv_base, diag=META["server_diag_traj"])

# =====================  (D)(E) 스모크 + 12과제  =====================
all_tasks = {t.instance_id: t for t in load_tasks(DATA_DIR / "tasks.jsonl")}
missing = [i for i in TASK_IDS if i not in all_tasks]
if missing:
    stage("E_tasks", error=f"tasks.jsonl 에 없는 ID: {missing}")
    finish("ABORT: 과제 ID 없음")

PARSE_ERR_RE = re.compile(r"(failed to parse|could not parse|unable to parse|JSONDecodeError|malformed (tool|function)|invalid (tool|function)[ _-]?call|unknown tool|tool call .*(error|invalid)|ValidationError)", re.I)
ERR_LOG_RE = re.compile(r"(Traceback \(most recent call last\)|\bERROR\b|Exception)", re.I)
results, task_records = [], []
SMOKE_ABORT = False


def read_task_log(iid):
    p = TRAJ_DIR / "logs" / f"{iid}.log"
    return p.read_text(errors="replace") if p.exists() else ""


def run_one(task, idx, total, hard_deadline):
    rec = {"instance_id": task.instance_id, "start_utc": now_iso(), "start_elapsed_s": round(elapsed(), 1)}
    remaining = hard_deadline - elapsed()
    if remaining <= 30:
        rec.update(status="skipped_time_guard", end_utc=now_iso())
        return rec, None
    cap = min(TASK_WALL_CAP, remaining)
    t = time.time()
    res = None
    try:
        res = asyncio.run(asyncio.wait_for(evaluator.evaluate_task(task=task, task_index=idx, total_tasks=total), timeout=cap))
        rec["status"] = "done"
    except asyncio.TimeoutError:
        rec["status"] = "cut_by_time_guard" if cap == remaining else "cut_by_task_wall_cap"
        res = TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t, error=f"{rec['status']} after {cap:.0f}s", task_index=idx)
    except BaseException as e:  # noqa: BLE001
        rec["status"] = "exception"
        rec["traceback"] = traceback.format_exc()[-3000:]
        res = TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=False, agent_patch="", test_output="", test_exit_code=-1,
                         duration_seconds=time.time() - t, error=repr(e), task_index=idx)
    rec.update(end_utc=now_iso(), end_elapsed_s=round(elapsed(), 1), wall_seconds=round(time.time() - t, 1),
               resolved=bool(res.resolved), error=res.error, agent_patch_chars=len(res.agent_patch or ""),
               tool_calls=getattr(res, "tool_calls", None), total_llm_calls=getattr(res, "total_llm_calls", None),
               test_exit_code=res.test_exit_code)
    results.append(res)
    try:  # 과제마다 즉시 디스크에 남김(하네스 증분 저장 형식)
        append_task_result(res, TRAJ_DIR, list(results))
    except Exception as e:  # noqa: BLE001
        rec["persist_error"] = repr(e)
    return rec, res


def smoke_verdict(rec, res):
    """스모크 즉시 중단 조건: (1) 도구 호출 파싱 오류 로그 (2) 패치 0바이트 + 오류 로그. 휴리스틱 정규식 — 오탐 가능."""
    log = read_task_log(rec["instance_id"])
    reasons = []
    pe = PARSE_ERR_RE.findall(log)
    if pe:
        reasons.append(f"parse_error_pattern x{len(pe)}")
    if (res is None or not (res.agent_patch or "")) and (rec.get("error") or ERR_LOG_RE.search(log) or rec["status"] != "done"):
        reasons.append("empty_patch_with_error(status=%s, error=%r)" % (rec["status"], rec.get("error")))
    return reasons, len(log)


try:
    # ---- (D) 스모크 ----
    smoke_task = all_tasks[SMOKE_ID]
    rec, res = run_one(smoke_task, 1, 1, LOOP_DEADLINE)
    reasons, loglen = smoke_verdict(rec, res)
    rec["smoke"] = True
    rec["smoke_abort_reasons"] = reasons
    task_records.append(rec)
    META["tasks"] = task_records
    stage("D_smoke", record=rec, abort_reasons=reasons, log_chars=loglen)
    SMOKE_ABORT = bool(reasons)
    if SMOKE_ABORT:
        stage("E_tasks", skipped=True, reason="스모크 중단 조건 충족: " + "; ".join(reasons))

    # ---- (E) 12과제 (스모크 rich_3063 은 목록에 포함 -> 재실행하지 않고 스모크 결과를 그대로 사용) ----
    if not SMOKE_ABORT:
        rest = [i for i in TASK_IDS if i != SMOKE_ID]
        total = len(TASK_IDS)
        for n, iid in enumerate(rest, start=2):
            if elapsed() >= LOOP_DEADLINE:
                task_records.append({"instance_id": iid, "status": "skipped_time_guard", "at_elapsed_s": round(elapsed(), 1)})
                continue
            rec, res = run_one(all_tasks[iid], n, total, LOOP_DEADLINE)
            task_records.append(rec)
            META["tasks"] = task_records
            stage("E_task_done", **{iid: {k: rec.get(k) for k in ("status", "resolved", "wall_seconds", "agent_patch_chars", "error")}})
finally:
    META["tasks"] = task_records
    try:
        save_results(EvaluationResult(task_results=results), TRAJ_DIR)
    except Exception as e:  # noqa: BLE001
        META["save_results_error"] = repr(e)
    try:
        evaluator.docker.cleanup_all()
    except Exception:  # noqa: BLE001
        pass
    META["timing"] = {"loop_total_s": round(elapsed(), 1)}
    flush_meta()

# 서버 로그 보관 후 정지
save_server_log("traj12 server", traj_server)
traj_server.stop()
stage("E_done", tasks_recorded=len(task_records), total_elapsed_s=round(elapsed(), 1))
if SMOKE_ABORT:
    # 스모크 이상: 12과제 루프만 건너뛰고 (F) LoRA 확인은 그대로 실행한다(이번 실행의 1순위 목적, fable t_4504dd3f 🟡1).
    stage("E_done_smoke_abort", note="12과제 루프 생략, LoRA 단계 진행")

# =====================  (F) LoRA 부착 확인 (최대 30분, 실패해도 위 산출물 보존)  =====================
LORA = {"server_started": False, "adapter_loaded": False, "outputs_differ": "0/3", "kv_cache_tokens_base": kv_base,
        "kv_cache_tokens_lora": None, "server_diag_base": META.get("server_diag_traj"), "server_diag_lora": None, "error": None}


def lora_flush():
    LORA_JSON.write_text(json.dumps(LORA, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


lora_t0 = time.time()
lora_deadline = min(lora_t0 + LORA_MAX, T0 + TOTAL_LIMIT)
lora_server = None
try:
    lora_flush()
    if lora_deadline - time.time() < 5 * 60:
        raise RuntimeError(f"시간 부족으로 LoRA 단계 생략(남은 {lora_deadline - time.time():.0f}s < 300s)")
    LORA["base_model_for_shapes"] = str(MODEL_PATH)
    mods, shapes, leaf_counter = find_linear_modules(MODEL_PATH)
    if not shapes:
        raise RuntimeError(f"대상 선형층을 찾지 못함. 모델 안 선형층 이름 통계: {dict(leaf_counter.most_common(30))}")
    LORA["linear_leaf_name_stats"] = dict(leaf_counter.most_common(40))
    LORA["target_selection_evidence"] = (f"모델 safetensors 에서 attention 선형층 {sorted(set(p.rsplit('.',1)[-1] for p in shapes))} "
                                         f"{len(shapes)}개 확인 (텍스트 디코더만, vision/audio 제외)")
    ad_dir = WORKING / "lora_adapter" / ADAPTER_NAME
    LORA["adapter"] = write_lora_adapter(ad_dir, shapes, rank=16)
    lora_flush()

    # lora 서버 기동: 채점기와 같은 방식(일반 VllmServer, 어댑터 1개 rank 16 마운트) -> --max-loras 1 --max-lora-rank 16
    startup = int(max(120, min(25 * 60, lora_deadline - time.time() - 150)))
    sub = WORKING / "lora_adapter_sub"
    if sub.exists():
        shutil.rmtree(sub)
    (sub / "adapters").mkdir(parents=True)
    shutil.copytree(ad_dir, sub / "adapters" / ADAPTER_NAME)
    lora_manifest = discover_adapters(str(sub), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    LORA["discovered"] = {k: {"rank": v.rank, "path": str(v.path)} for k, v in lora_manifest.adapters.items()}
    lora_server = VllmServer(make_vllm_cfg(startup), adapter_manifest=lora_manifest)
    LORA["vllm_cmd"] = lora_server.build_cmd()
    # GPU 메모리 해제 대기(이전 서버 종료 직후)
    for _ in range(30):
        used = [int(x) for x in run_text(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]).split() if x.isdigit()]
        if used and max(used) < 2000:
            break
        time.sleep(2)
    lora_server.start()
    LORA["server_started"] = True
    lora_flush()
    lora_log = lora_server._read_captured_output()
    LORA["kv_cache_tokens_lora"], LORA["kv_cache_tokens_lora_all"] = parse_kv_tokens(lora_log)

    import urllib.request

    def http_json(path, payload=None, timeout=300):
        req = urllib.request.Request(lora_server.base_url + path, data=None if payload is None else json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    ids = [m["id"] for m in http_json("/models", timeout=60)["data"]]
    LORA["served_model_ids"] = ids
    LORA["adapter_loaded"] = ADAPTER_NAME in ids
    lora_flush()
    outs = []
    for p in LORA_PROMPTS:
        if time.time() > lora_deadline:
            raise RuntimeError("LoRA 단계 시간 초과(프롬프트 전송 중)")
        row = {"prompt": p}
        for tag, model in (("base", str(MODEL_PATH)), ("lora", ADAPTER_NAME)):
            r = http_json("/chat/completions", {"model": model, "messages": [{"role": "user", "content": p}], "temperature": 0, "max_tokens": 96,
                                                 "seed": 0, "chat_template_kwargs": {"enable_thinking": False}})
            row[tag] = r["choices"][0]["message"].get("content")
        row["differ"] = row["base"] != row["lora"]
        outs.append(row)
        LORA["outputs"] = outs
        LORA["outputs_differ"] = f"{sum(o['differ'] for o in outs)}/{len(outs)}"
        lora_flush()
    LORA["verdict_note"] = ("outputs_differ>=1/3 이면 어댑터가 적용됨(lora_B 비영). 0/3 이면 무효/미적용 가능 — 원인(미적용 vs 효과 미미) 구분 불가, 로그 확인 필요."
                            " 어댑터 가중치는 무작위(학습 아님): 출력 품질은 판단 대상이 아님.")
except BaseException as e:  # noqa: BLE001
    LORA["error"] = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-2500:]}"
finally:
    if lora_server is not None:
        try:
            save_server_log("lora server", lora_server)
            if LORA.get("kv_cache_tokens_lora") is None:
                LORA["kv_cache_tokens_lora"], LORA["kv_cache_tokens_lora_all"] = parse_kv_tokens(lora_server._read_captured_output())
            LORA["server_diag_lora"] = diag_lines(lora_server._read_captured_output())
            META["server_diag_lora"] = LORA["server_diag_lora"]
            flush_meta()
        except Exception:  # noqa: BLE001
            pass
        lora_server.stop()
    LORA["lora_step_seconds"] = round(time.time() - lora_t0, 1)
    lora_flush()
    stage("F_lora", **{k: LORA.get(k) for k in ("server_started", "adapter_loaded", "outputs_differ", "kv_cache_tokens_base", "kv_cache_tokens_lora", "error")})

# =====================  (G) 마무리  =====================
META["final"] = "completed"
META["total_elapsed_s"] = round(elapsed(), 1)
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "lora_adapter" not in str(p))
flush_meta()
print("DONE", META["total_elapsed_s"], "s", flush=True)
'''

src = (TEMPLATE.replace("__SHA__", EXPECTED).replace("__TASKS__", repr(TASKS)).replace("__FILES__", body))
k = ROOT / "kernels" / "traj12_v5"
k.mkdir(parents=True, exist_ok=True)
(k / "traj12_v5.py").write_text(src, encoding="utf-8")
json.dump({
    "id": "weense/gemma4-traj12-v5",
    "title": "gemma4-traj12-v5",
    "code_file": "traj12_v5.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": True,
    "enable_tpu": False,
    "enable_internet": False,
    "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"],
    "competition_sources": ["gemma-4-developer-agent"],
    "kernel_sources": [],
    "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"],
    "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    "machine_shape": "NvidiaL4",   # L4x4 전용 문자열 미확인 — selfcheck.md 참조 (push 전 reviewer-bot 확인)
}, open(k / "kernel-metadata.json", "w"), indent=2)
print("wrote", k, len(src), "bytes")
