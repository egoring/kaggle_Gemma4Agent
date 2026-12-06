"""make_lora_v3_kernel.py : kernels/lora_v3_s1/ 생성 (kanban t_9540641e, 파일만 만든다 — push 금지).

노트북 1개로 S1 환경 → S2 스모크 → S3 본 학습 → S4 어댑터 검사 → S5 vLLM 부착 → S6 오프라인 G1~G5 → S8 산출물(S7 하네스 과제 실행은 없다).
서버 부분은 lora_p1 커널(= make_traj12_kernel.py 315fe51)의 make_vllm_cfg/VllmServer 코드를 그대로 가져왔다.
내장하는 소스: src/lora_v3/{train,run_train,offline_eval}.py (그대로), submissions/v8_lora_c1 번들 파일(어댑터 제외), data/valset/traj12.txt, 기준 12과제 결과.

사용: .venv/bin/python src/make_lora_v3_kernel.py            -> kernels/lora_v3_s1/lora_v3_s1.py + kernel-metadata.json
DRYRUN(로컬 CPU): LORA_V3_DRYRUN=1 LORA_V3_DATA_DIR=... .cache/venv_p1/bin/python kernels/lora_v3_s1/lora_v3_s1.py  (GPU·vLLM·모델 다운로드 없음)
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "submissions" / "v10_temp10"

files = {str(p.relative_to(BUNDLE)): p.read_text(encoding="utf-8") for p in sorted(BUNDLE.rglob("*")) if p.is_file()}
assert not any(k.startswith("adapters/") for k in files), "v10 번들에는 어댑터가 없어야 한다"
src_train = (ROOT / "src/lora_v3/train.py").read_text(encoding="utf-8")
src_run = (ROOT / "src/lora_v3/run_train.py").read_text(encoding="utf-8")
src_eval = (ROOT / "src/lora_v3/offline_eval.py").read_text(encoding="utf-8")
src_inputs = (ROOT / "src/lora_v3/inputs.py").read_text(encoding="utf-8")   # S0 진단·경로 탐색·pip 가드 (t_af434184)
bundle_sha = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()

TEMPLATE = r'''# lora_v3_s1 : LoRA v3 1단계 — v10 단일 에이전트 SFT 어댑터. L4x4 학습 -> 같은 커널에서 vLLM 부착 -> 오프라인 G1~G5 (kanban t_101c783c). 해결률은 판정하지 않는다.
#
# 목적: coder 단계의 "정확한 수정 형식" 을 학습한 LoRA 가 w4a16 서빙 모델에 붙어 나아지는지, LB 로 이어질 가능성이 있는지 제출 1회 전에 확인.
# 커널 1개. 단계마다 산출물을 디스크에 바로 쓰고, 어느 단계가 실패해도 앞 단계 결과는 남는다.
#
#   S1 환경  S2 학습 스모크(<=45m)  S3 본 학습(<=5.5h, N 축소로 1 epoch 완주)  S4 어댑터 변환·검사  S5 vLLM 서빙+부착(<=30m)  S6 오프라인 G1~G5(<=90m)  S8 산출물
#
# 출처: 서버/하네스 코드는 kernels/traj12_v5 (공식 스타터 ryanholbrook/getting-started-gemma-4-developer-agent 기반) 와 같다.
# 인터넷: 쓰지 않는다(enable_internet=false; 대회 연결 커널은 L4x4 에서 인터넷을 켤 수 없다). peft/accelerate 는 데이터셋 최상위 *.whl 에서 --no-index 로 설치, bnb 재설치 폴백 없음.
import asyncio
import datetime
import glob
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
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

T0 = time.time()
DRYRUN = os.environ.get("LORA_V3_DRYRUN") == "1"   # 로컬 CPU: GPU·vLLM·4bit·모델 다운로드 없음

# ---- 상수 (근거: 카드 본문 §2-4) ----
TOTAL_LIMIT = 9 * 3600       # 설계: 상한 합 <= 9h (Kaggle 12h 한도 안)
S1_LIMIT = 20 * 60
S2_LIMIT = 45 * 60           # 로드 포함
S3_LIMIT = int(5.5 * 3600)   # 설계: 학습 <= 5.5h, sched-fit 은 N 을 줄여 1 epoch 완주
S4_LIMIT = 10 * 60
S5_LIMIT = 30 * 60           # 서버 기동 포함
S6_LIMIT = 90 * 60           # 오프라인 G1~G5 (G4 시간 측정 포함)
SUM_STAGE_LIMITS = S1_LIMIT + S2_LIMIT + S3_LIMIT + S4_LIMIT + S5_LIMIT + S6_LIMIT
TRAIN_KILL_AT_S = TOTAL_LIMIT - (S4_LIMIT + S5_LIMIT + S6_LIMIT + 10 * 60)   # 후속 단계 몫 + 10분 여유를 남기고 학습 강제 종료
S3_NATURAL_END_MAX_S = S1_LIMIT + S2_LIMIT + S3_LIMIT   # S3 가 끝나는 가장 늦은 시점(run_train 이 S2 초과분만큼 S3 를 줄인다)
G4_RESERVE_S = 8 * 60
ADAPTER_NAME = "coder_lora"
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
BUNDLE_FILES_SHA = "__BUNDLE_SHA__"

DATA_DIR = Path(os.environ.get("LORA_V3_DATA_DIR", "/kaggle/input/competitions/gemma-4-developer-agent"))   # 대회 데이터(tasks.jsonl 등)
WORKING = Path(os.environ.get("LORA_V3_WORKDIR", "/kaggle/working"))
INPUT_ROOT = os.environ.get("LORA_V3_INPUT_ROOT", "/kaggle/input")   # 테스트는 가짜 루트를 넣는다
# WHEELHOUSE_DIR, SERVE_MODEL_PATH, TRAIN_MODEL_PATH, DATA_DIR 은 "기대값"일 뿐이다. S1 에서 inputs.find_input 으로 실제 경로를 찾아 덮어쓴다(방법은 run_meta.resolved).
WHEELHOUSE_DIR = Path("/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse")
SERVE_MODEL_PATH = Path("/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2")
TRAIN_MODEL_PATH = Path("/kaggle/input/models/google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2")

SRC_DIR = WORKING / "src_v3"
OUT_ADAPTER_ROOT = WORKING / "lora_out"            # run_train 산출(어댑터, 체크포인트)
FINAL_ADAPTER = WORKING / "adapters" / ADAPTER_NAME
BUNDLE_DIR = WORKING / "v10_bundle"
META_PATH = WORKING / "run_meta.json"
STATUS_PATH = WORKING / "train_status.json"
TRAIN_LOG = WORKING / "train.log"
VLLM_LOG_OUT = WORKING / "vllm_server.log"
OFFLINE_JSON = WORKING / "offline_eval.json"
WORKING.mkdir(parents=True, exist_ok=True)

EMBED_TRAIN = __SRC_TRAIN__
EMBED_RUN = __SRC_RUN__
EMBED_EVAL = __SRC_EVAL__
EMBED_INPUTS = __SRC_INPUTS__
FILES = __FILES__

META = {
    "notebook": "lora_v3_s1", "dryrun": DRYRUN, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "limits_s": {"total": TOTAL_LIMIT, "S1": S1_LIMIT, "S2": S2_LIMIT, "S3": S3_LIMIT, "S4": S4_LIMIT, "S5": S5_LIMIT, "S6": S6_LIMIT,
                 "sum_of_stage_limits": SUM_STAGE_LIMITS,
                 "train_kill_at_s": TRAIN_KILL_AT_S, "s3_natural_end_max_s": S3_NATURAL_END_MAX_S, "sched_fit_to_limit": True},
    "stages": {}, "bundle_files_sha256": BUNDLE_FILES_SHA,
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
    s["elapsed_at_update_s"] = round(elapsed(), 1)
    print(f"[{elapsed():7.1f}s] stage {name}: " + json.dumps({k: v for k, v in kw.items() if k not in ('traceback',)}, default=str)[:900], flush=True)
    flush_meta()


def stage_end(name, ok, **kw):
    s = META["stages"].setdefault(name, {})
    s.update(kw)
    s["end_utc"] = now_iso()
    s["ok"] = bool(ok)
    s["end_elapsed_s"] = round(elapsed(), 1)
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


# ===================== 소스 풀기 =====================
SRC_DIR.mkdir(parents=True, exist_ok=True)
(SRC_DIR / "train.py").write_text(EMBED_TRAIN, encoding="utf-8")
(SRC_DIR / "run_train.py").write_text(EMBED_RUN, encoding="utf-8")
(SRC_DIR / "offline_eval.py").write_text(EMBED_EVAL, encoding="utf-8")
(SRC_DIR / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import inputs as P  # noqa: E402  (S0 진단·경로 탐색·pip 가드)

# ===================== S0 진단 (설치 전, 10초 이내; 예외는 기록만 한다) =====================
# 2026-10-07 첫 push 는 wheelhouse 경로에서 .whl 0개를 찾고 3.8초 만에 죽었는데 마운트 상태가 남지 않아 원인을 알 수 없었다. 그래서 설치 전에 입력 트리를 남긴다.
stage("S0_diag", limit_s=10, input_root=INPUT_ROOT)
S0 = {}
try:
    tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
    S0["input_tree"], S0["input_tree_info"] = tree_lines, tree_info
    print("S0_diag input tree (depth<=4, <=10 names/dir):\n" + "\n".join(tree_lines), flush=True)
except BaseException as e:  # noqa: BLE001
    S0["input_tree_error"] = repr(e)
try:
    r_ = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=2)
    S0["nvidia_smi_L"] = {"rc": r_.returncode, "stdout": r_.stdout[-2000:], "stderr": r_.stderr[-500:]}
    S0["gpu_lines"] = sum(1 for ln in r_.stdout.splitlines() if ln.startswith("GPU "))
except BaseException as e:  # noqa: BLE001
    S0["nvidia_smi_L"] = {"error": repr(e)}
    S0["gpu_lines"] = 0
S0["python_V"] = "Python " + sys.version.split()[0]
S0["python_full"] = sys.version
S0["kaggle_env_keys"] = sorted(k for k in os.environ if k.startswith("KAGGLE_"))   # 값은 쓰지 않는다
print("S0_diag nvidia-smi -L:", json.dumps(S0.get("nvidia_smi_L")), "| gpu_lines:", S0["gpu_lines"], "|", S0["python_V"], "| KAGGLE_* keys:", S0["kaggle_env_keys"], flush=True)
META["S0_diag"] = S0
stage_end("S0_diag", True, gpu_lines=S0["gpu_lines"], python=S0["python_V"], kaggle_env_keys=S0["kaggle_env_keys"], tree_lines=len(S0.get("input_tree", [])))
# GPU 가드(S1 후반의 torch.cuda.device_count 검사를 앞당김): L4x4 가 아니면 설치·학습 전에 중단해 쿼터를 아낀다.
if not DRYRUN and S0["gpu_lines"] != 4:
    finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']}개 (L4x4 기대)")

# ===================== S1 환경 =====================
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["TRANSFORMERS_NO_TF"] = "1"
os.environ["VLLM_WORKER_MULTIPROC_METHOD"] = "spawn"
os.environ["VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS"] = "1"
os.environ["VLLM_ENGINE_READY_TIMEOUT_S"] = "1200"
os.environ["VLLM_NO_USAGE_STATS"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
os.environ["TOKENIZERS_PARALLELISM"] = "false"


def pip(*args, timeout=900, check=True):
    cmd = P.build_pip_cmd(args, sys.executable)   # 설치 대상 .whl 이 없는 install 은 여기서 예외
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    tail = (r.stdout + r.stderr)[-1500:]
    if check and r.returncode != 0:
        raise RuntimeError(f"pip {' '.join(args)} failed rc={r.returncode}: {tail}")
    return r.returncode, tail


def bnb_selftest():
    """GPU 에서 bitsandbytes 4bit Linear 한 번 돌려 본다(설치/CUDA 호환 확인)."""
    code = ("import torch,bitsandbytes as bnb;"
            "l=bnb.nn.Linear4bit(256,256,compute_dtype=torch.bfloat16,quant_type='nf4').cuda();"
            "x=torch.randn(2,256,dtype=torch.bfloat16,device='cuda');y=l(x);y.sum().backward() if False else None;"
            "print('BNB_OK',bnb.__version__,tuple(y.shape))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    return ("BNB_OK" in r.stdout), (r.stdout + r.stderr)[-800:]


stage("S1_env", limit_s=S1_LIMIT)
try:
    # (0) 입력 경로 5종 탐색(primary -> alt -> glob) + wheelhouse .whl 30개 가드. pip 보다 먼저, 설치 전에 끝낸다.
    RESOLVED, resolve_problems = P.resolve_all(INPUT_ROOT)
    META["resolved"] = {k: {"path": v["path"], "method": v["method"], "n_whl": v.get("n_whl"), "tried": v["tried"]} for k, v in RESOLVED.items()}
    stage("S1_env", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, wheelhouse_n_whl=RESOLVED["wheelhouse"].get("n_whl"))
    if resolve_problems:
        stage_end("S1_env", False, problems=resolve_problems)
        finish("ABORT S1: " + "; ".join(resolve_problems))
    WHEELHOUSE_DIR = Path(RESOLVED["wheelhouse"]["path"])
    SERVE_MODEL_PATH = Path(RESOLVED["serve_model"]["path"])
    TRAIN_MODEL_PATH = Path(RESOLVED["train_model"]["path"])
    if not DRYRUN:   # DRYRUN 은 로컬 데이터(env)를 쓴다. 해석 결과는 위에 기록만 한다.
        DATA_DIR = Path(RESOLVED["data_dir"]["path"])
    if not DRYRUN:
        for pat in ("/usr/local/lib/python*/dist-packages/*cutlass*.pth", "/usr/local/lib/python*/site-packages/*cutlass*.pth"):
            for pth in glob.glob(pat):
                try:
                    os.unlink(pth)
                except OSError:
                    pass
        # (1) 대회 wheelhouse: traj12 와 같은 방식(--no-deps --force-reinstall). vllm 0.19.1 / transformers 5.13.1 / bitsandbytes 0.46.1 포함.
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
        if len(wheels) < P.MIN_WHEELS - 1:   # cutlass 휠 1개를 뺀 뒤에도 가드(.pth 만 제거하는 쪽이라 보통 같은 수)
            raise RuntimeError(f"설치 대상 휠 {len(wheels)}개 < {P.MIN_WHEELS - 1}: pip 호출 전 중단")
        stage("S1_env", installing_wheels=len(wheels))
        pip("install", "-q", "--no-index", "--no-deps", "--force-reinstall", *wheels)
        importlib.invalidate_caches()
    # (2) 학습 의존성(오프라인): 데이터셋 최상위 *.whl(peft, accelerate; Kaggle CLI dir-mode 기본 skip 이라 하위 폴더는 업로드에서 빠진다) 만 --no-index --no-deps 로. torch/transformers 는 건드리지 않는다. 로컬 사전검증과 같은 peft 0.21.2.
    offline_problems = []
    v3_pre = Path(os.environ["LORA_V3_DATASET_DIR"]) if DRYRUN else Path(RESOLVED["v3_data"]["path"])
    offline_whls = sorted(str(w) for w in v3_pre.glob("*.whl")) if v3_pre is not None else []
    offline_names = sorted(Path(w).name.split("-")[0] for w in offline_whls)
    stage("S1_env", offline_wheels=[Path(w).name for w in offline_whls])
    if offline_names != ["accelerate", "peft"]:
        offline_problems.append(f"데이터셋 최상위 *.whl 이 정확히 peft+accelerate 2개가 아님: {offline_names}")
    else:
        pip_args = ["install", "-q", "--no-index", "--no-deps"]
        if DRYRUN:   # 로컬: 임시 디렉터리에 실제 설치 후 sys.path 맨 앞에 둔다
            tgt = os.environ["LORA_V3_OFFLINE_TARGET"]
            pip_args += ["--target", tgt]
            sys.path.insert(0, tgt)
        rc, tail = pip(*pip_args, *offline_whls, check=False)
        stage("S1_env", pip_peft_accelerate_rc=rc, pip_tail=tail[-300:])
        importlib.invalidate_caches()
        if rc != 0:
            offline_problems.append(f"peft/accelerate 오프라인 설치 실패 rc={rc}")
    import_ok = {}
    for mod_, want_ in (("peft", "0.21.2"), ("accelerate", "1.15.0")):
        try:
            m_ = importlib.import_module(mod_)
            import_ok[mod_] = {"version": getattr(m_, "__version__", None), "file": getattr(m_, "__file__", None)}
            if import_ok[mod_]["version"] != want_:
                offline_problems.append(f"{mod_} {import_ok[mod_]['version']} != {want_}")
        except Exception as e:  # noqa: BLE001
            import_ok[mod_] = {"error": repr(e)}
            offline_problems.append(f"import {mod_} 실패: {e!r}")
    stage("S1_env", offline_import=import_ok)
    versions = {n: pkg_ver(n) for n in ("torch", "transformers", "peft", "bitsandbytes", "accelerate", "safetensors", "tokenizers", "vllm", "swegemma",
                                        "adk-submission", "google-adk", "litellm", "huggingface-hub", "psutil", "tqdm", "numpy")}
    META["versions"] = versions
    META["python"] = sys.version
    META["pip_list_head"] = run_text([sys.executable, "-m", "pip", "list", "--format=freeze"])[:20000]
    (WORKING / "pip_freeze.txt").write_text(META["pip_list_head"], encoding="utf-8")
    nvsmi = run_text(["nvidia-smi"])
    (WORKING / "nvidia_smi.txt").write_text(nvsmi, encoding="utf-8")
    META["nvidia_smi"] = nvsmi
    META["cpu_count"] = os.cpu_count()
    try:
        META["mem_total_gib"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except Exception:  # noqa: BLE001
        META["mem_total_gib"] = None
    stage("S1_env", versions=versions)
    import torch  # noqa: E402

    ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
    META["gpu_count"] = ngpu
    META["gpu_names"] = [torch.cuda.get_device_name(i) for i in range(ngpu)]
    stage("S1_env", gpu_count=ngpu, gpu_names=META["gpu_names"])
    problems = list(offline_problems)
    if not DRYRUN:
        if ngpu != 4:
            problems.append(f"GPU {ngpu}개 (L4x4 기대)")
        if versions["vllm"] != "0.19.1":
            problems.append(f"vllm {versions['vllm']} != 0.19.1")
        for pkg in ("peft", "transformers", "bitsandbytes", "accelerate"):
            if versions[pkg].startswith("NOT_FOUND"):
                problems.append(f"{pkg} 없음")
        if not problems:
            ok, out = bnb_selftest()
            stage("S1_env", bnb_selftest_ok=ok, bnb_selftest_out=out[-300:])
            if not ok:  # 인터넷이 없으므로 재설치 폴백 없음: 바로 ABORT, 원인(bnb 버전·CUDA·출력)을 run_meta 에 남긴다
                bnb_ver = pkg_ver("bitsandbytes")
                cuda_ver = torch.version.cuda
                stage("S1_env", bnb_selftest_failed=True, bnb_version=bnb_ver, torch_cuda=cuda_ver, bnb_out_full=out[-800:])
                problems.append(f"bitsandbytes 4bit 자체시험 실패 (bnb {bnb_ver}, torch CUDA {cuda_ver}): {out[-200:]}")
    # 데이터/모델 경로: 위 (0)에서 이미 해석함(없으면 거기서 ABORT)
    v3_dir = Path(os.environ["LORA_V3_DATASET_DIR"]) if DRYRUN else Path(RESOLVED["v3_data"]["path"])
    train_model = TRAIN_MODEL_PATH
    META["paths"] = {"v3_data": str(v3_dir), "train_model": str(train_model), "serve_model": str(SERVE_MODEL_PATH), "competition_data": str(DATA_DIR)}
    stage_end("S1_env", not problems, problems=problems, paths=META["paths"])
    if problems:
        finish("ABORT S1: " + "; ".join(problems))
except SystemExit:
    raise
except BaseException as e:  # noqa: BLE001
    stage_end("S1_env", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
    finish("ABORT S1: " + repr(e))

# 데이터셋 manifest 요약
try:
    dm = json.loads((v3_dir / "manifest.json").read_text())
    META["dataset_manifest"] = {k: dm.get(k) for k in ("n_train", "n_eval_prompts", "train_sha256", "eval_prompts_sha256", "tokens", "git_commit")}
    flush_meta()
except Exception as e:  # noqa: BLE001
    META["dataset_manifest_error"] = repr(e)

# ===================== S2/S3 학습 (subprocess run_train.py) =====================
def read_status():
    try:
        return json.loads(STATUS_PATH.read_text())
    except Exception:  # noqa: BLE001
        return {}


def run_training():
    s2_start = time.time()
    cmd = [sys.executable, str(SRC_DIR / "run_train.py"), "--model-dir", str(train_model), "--train-jsonl", str(v3_dir / "train.jsonl"),
           "--out-dir", str(OUT_ADAPTER_ROOT), "--status", str(STATUS_PATH), "--smoke-limit-s", str(S2_LIMIT), "--train-limit-s", str(S3_LIMIT), "--sched-fit-to-limit", "1"]
    if DRYRUN:
        cmd += ["--tiny-config-dir", os.environ["LORA_V3_TINY_CONFIG_DIR"], "--limit", os.environ.get("LORA_V3_LIMIT", "6"), "--smoke-steps", "1", "--smoke-accum", "1",
                "--accum", "2", "--train-limit-s", "900", "--smoke-limit-s", "900"]
    # 학습 로드/로깅 환경: 4장 모두 보이게. 학습은 부모와 분리된 프로세스라 끝나면 GPU 메모리가 완전히 해제된다.
    stage("S2_smoke", cmd=cmd, limit_s=S2_LIMIT)
    stage("S3_train", limit_s=S3_LIMIT, note="S2 스모크 통과 후 같은 프로세스에서 이어서 진행(31B 를 두 번 읽지 않음)")
    logf = open(TRAIN_LOG, "w")
    proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT)
    last_phase, smoke_reported, last_print = None, False, 0
    hard_deadline = s2_start + S2_LIMIT + S3_LIMIT + 20 * 60
    while True:
        rc = proc.poll()
        st = read_status()
        ph = st.get("phase")
        if ph != last_phase:
            last_phase = ph
            print(f"[{elapsed():7.1f}s] train phase -> {ph}", flush=True)
        if st.get("smoke") and not smoke_reported and st["smoke"].get("steps_done") is not None:
            smoke_reported = True
            sm = st["smoke"]
            stage_end("S2_smoke", bool(sm.get("ok")), smoke={k: sm.get(k) for k in ("ok", "steps_done", "stop_reason", "oom", "finite", "mean_step_seconds", "seconds_total",
                                                                                     "gpu_peak_gib", "longest_tokens", "seconds_per_1k_tokens", "elapsed_since_start_s",
                                                                                     "smoke_overtime", "smoke_overtime_s", "smoke_over_hard_limit", "warning")},
                      smoke_curve=sm.get("curve"), load_seconds=st.get("load_seconds"), device_map=st.get("hf_device_map_summary"),
                      mem_after_load_gib=st.get("mem_after_load_gib"), n_linear4bit=st.get("n_linear4bit"), lora=st.get("lora"), versions=st.get("versions"))
        if time.time() - last_print > 300:
            last_print = time.time()
            tr = st.get("train", {})
            c = tr.get("curve") or []
            stage("S3_train", progress_phase=ph, steps_done=(c[-1]["step"] if c else None), last_loss=(c[-1]["loss"] if c else None),
                  checkpoints=tr.get("checkpoints"), est=tr.get("est_full_epoch_seconds"))
        if rc is not None:
            break
        if ph in ("load", "start") and time.time() - s2_start > S2_LIMIT + 5 * 60:
            proc.kill()
            st = read_status()
            st.setdefault("events", []).append({"msg": "parent killed: load/smoke exceeded S2 limit"})
            break
        if time.time() > hard_deadline or elapsed() > TRAIN_KILL_AT_S:   # 후속 단계(S4~S6) 몫을 남긴다
            proc.kill()
            break
        time.sleep(15)
    logf.close()
    return proc.returncode, read_status()


train_rc, st = None, {}
try:
    train_rc, st = run_training()
    tr = st.get("train", {})
    sm = st.get("smoke", {})
    if not sm.get("ok"):
        stage_end("S2_smoke", False, abort_reason=st.get("abort_reason") or st.get("error"), train_rc=train_rc, tail=head_tail(TRAIN_LOG.read_text(errors="replace"), 40)[-3000:])
        stage_end("S3_train", False, skipped=True, reason="S2 실패 -> ABORT")
        shutil.copy(TRAIN_LOG, WORKING / "train_failed.log") if TRAIN_LOG.exists() else None
        finish("ABORT S2: 학습 스모크 실패 — LoRA 학습 경로 보고 후 중단(외부 GPU 사용 여부는 사용자에게 묻는다)")
    curve = tr.get("curve") or []
    (WORKING / "loss_curve.json").write_text(json.dumps({"smoke": sm.get("curve"), "train": curve, "schedule": tr.get("schedule"),
                                                          "steps_done": tr.get("steps_done"), "full_epoch_steps": tr.get("full_epoch_steps"),
                                                          "stop_reason": tr.get("stop_reason"), "partial": tr.get("partial")}, indent=2), encoding="utf-8")
    stage_end("S3_train", tr.get("steps_done", 0) >= 1, stop_reason=tr.get("stop_reason"), steps_done=tr.get("steps_done"), full_epoch_steps=tr.get("full_epoch_steps"),
              samples_trained=tr.get("samples_trained"), micro=f"{tr.get('micro_done')}/{tr.get('micro_total')}", partial=tr.get("partial"),
              seconds_total=tr.get("seconds_total"), mean_step_seconds=tr.get("mean_step_seconds"), gpu_peak_gib=tr.get("gpu_peak_gib"),
              oom_skipped=tr.get("oom_skipped"), schedule=tr.get("schedule"), checkpoints=tr.get("checkpoints"),
              sched_fit_to_limit=tr.get("sched_fit_to_limit"), planned_steps=tr.get("planned_steps"), sched_fit_applied=tr.get("sched_fit_applied"),
              est_steps_within_limit=tr.get("est_steps_within_limit"), effective_train_limit_s=tr.get("effective_train_limit_s"), samples_processed=tr.get("samples_processed"),
              samples_processed_ratio=tr.get("samples_processed_ratio"), train_kill_at_s=TRAIN_KILL_AT_S, s3_natural_end_max_s=S3_NATURAL_END_MAX_S,
              first_losses=[c["loss"] for c in curve[:5]], last_losses=[c["loss"] for c in curve[-5:]], train_rc=train_rc)
except SystemExit:
    raise
except BaseException as e:  # noqa: BLE001
    stage_end("S3_train", False, error=repr(e), traceback=traceback.format_exc()[-3000:])

# ===================== S4 어댑터 변환·검사 =====================
stage("S4_adapter", limit_s=S4_LIMIT)
adapter_ok = False
try:
    import torch  # noqa: E402
    import train as T  # noqa: E402  (src_v3/train.py)

    src_ad = OUT_ADAPTER_ROOT / "adapters" / ADAPTER_NAME
    from_ckpt = None
    if not (src_ad / "adapter_model.safetensors").exists():   # 학습 프로세스가 export 전에 죽었으면 마지막 체크포인트 사용
        ck = sorted((OUT_ADAPTER_ROOT / "adapters_ckpt").glob("step*"), key=lambda p: int(re.sub(r"\D", "", p.name) or 0)) if (OUT_ADAPTER_ROOT / "adapters_ckpt").exists() else []
        if ck:
            src_ad, from_ckpt = ck[-1], ck[-1].name
    if not (src_ad / "adapter_model.safetensors").exists():
        raise RuntimeError("어댑터 산출물 없음(최종·체크포인트 모두)")
    rep = T.check_adapter_dir(src_ad)
    if DRYRUN:
        exp_note = "DRYRUN: 2-layer 모델이라 모듈 수 기대값은 7"
    else:   # 서빙 모델(w4a16) config 로 기대 모듈 계산: 60층, full_attention 층은 v_proj 없음(attention_k_eq_v) -> 230개
        from transformers import AutoConfig
        scfg = AutoConfig.from_pretrained(str(SERVE_MODEL_PATH)).get_text_config()
        rep.update({k: v for k, v in T.check_adapter_dir(src_ad, scfg).items() if k in ("expected_modules", "missing_vs_expected", "unexpected_vs_expected")})
    FINAL_ADAPTER.parent.mkdir(parents=True, exist_ok=True)
    if FINAL_ADAPTER.exists():
        shutil.rmtree(FINAL_ADAPTER)
    shutil.copytree(src_ad, FINAL_ADAPTER)
    # 번들 구성: v8 초안 파일(어댑터 제외) + 어댑터. check: 하네스 validate/discover
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    for name, text in FILES.items():
        p = BUNDLE_DIR / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    shutil.copytree(FINAL_ADAPTER, BUNDLE_DIR / "adapters" / ADAPTER_NAME)
    from adk_submission import discover_adapters, validate_directory
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, build_submission_limits

    limits_, gen_ = build_submission_limits()
    validate_directory(BUNDLE_DIR, limits_)
    man = discover_adapters(str(BUNDLE_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    unpacked = sum(p.stat().st_size for p in BUNDLE_DIR.rglob("*") if p.is_file())
    adapter_ok = (rep["key_pattern_match_pct"] == 100.0 and rep["config_ok"] and ADAPTER_NAME in man.adapters and man.adapters[ADAPTER_NAME].rank == 16
                  and not rep.get("missing_vs_expected") and not rep.get("unexpected_vs_expected") and unpacked < 3 * 1024**3)
    # 수치 건전성: lora_B 가 0 이 아니어야(학습됨), NaN/Inf 없음
    from safetensors import safe_open
    nb, nz, bad = 0, 0, 0
    with safe_open(str(FINAL_ADAPTER / "adapter_model.safetensors"), "pt") as f:
        for k in f.keys():
            t = f.get_tensor(k).float()
            if not torch.isfinite(t).all():
                bad += 1
            if "lora_B" in k:
                nb += 1
                nz += int(t.abs().sum() > 0)
    rep.update({"lora_B_tensors": nb, "lora_B_nonzero": nz, "non_finite_tensors": bad})
    adapter_ok = adapter_ok and bad == 0 and nz > 0
    stage_end("S4_adapter", adapter_ok, report={k: v for k, v in rep.items() if k not in ("first_keys",)}, from_checkpoint=from_ckpt, discovered_rank=man.adapters[ADAPTER_NAME].rank,
              bundle_unpacked_bytes=unpacked, adapter_bytes=rep["bytes"], note=exp_note if DRYRUN else None)
except BaseException as e:  # noqa: BLE001
    stage_end("S4_adapter", False, error=repr(e), traceback=traceback.format_exc()[-3000:])
if not adapter_ok:
    finish("STOP S4: 어댑터 검사 실패 — S5~S6 건너뜀(앞 단계 산출물 보존)")

# ===================== 서버/하네스 구성 (traj12 코드 그대로) =====================
import litellm  # noqa: E402
import yaml  # noqa: E402
from adk_submission import VllmConfig, VllmServer, discover_adapters  # noqa: E402,F811
from adk_submission import validate_directory  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, build_submission_limits  # noqa: E402,F811

litellm.drop_params = True
import torch  # noqa: E402,F811


def make_vllm_cfg(startup_timeout, extra_args=None):
    # TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 parsers, enable_thinking True. LoRA 플래그는 여기서 강제하지 않는다:
    # VllmServer.build_cmd()(채점기 server.py L781-791)가 어댑터가 있을 때만 --enable-lora/--max-loras(어댑터 수)/--max-lora-rank(실제 rank 올림)를 붙인다.
    return VllmConfig(
        model=str(SERVE_MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768,
        dtype="bfloat16" if (torch.cuda.is_available() and torch.cuda.is_bf16_supported()) else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=list(extra_args or []))


def _declared_model(d):
    try:   # 0.2.11+: swegemma.models.discovery was removed -> adk_submission.discover_declared_models
        from adk_submission import discover_declared_models
        ms = sorted(set(discover_declared_models(d)))
    except Exception:  # noqa: BLE001
        m = re.search(r"^model:\s*(\S+)", (Path(d) / "agent.yaml").read_text(encoding="utf-8"), re.M)
        ms = [m.group(1)] if m else []
    return ms[0] if len(ms) == 1 else ms


declared_model = _declared_model(BUNDLE_DIR)
adapters = discover_adapters(str(BUNDLE_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
server = VllmServer(make_vllm_cfg(25 * 60), adapter_manifest=adapters)
server_cmd = server.build_cmd()
eval_used = yaml.safe_load((BUNDLE_DIR / "eval_config.yaml").read_text(encoding="utf-8")) or {}   # v10: max_time_minutes 8 etc. (기록용; 이 커널은 하네스 과제를 돌리지 않는다)


KV_RE = re.compile(r"GPU KV cache size:\s*([\d,]+)\s*tokens", re.I)
DIAG_RE = re.compile(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", re.I)


def parse_kv_tokens(log_text):
    vals = [int(m.replace(",", "")) for m in KV_RE.findall(log_text)]
    return (vals[0] if vals else None), vals


def diag_lines(log_text):
    return [ln.strip()[-300:] for ln in log_text.splitlines() if DIAG_RE.search(ln)]


VLLM_LOG_SECTIONS = []


def save_server_log(label, srv):
    try:
        txt = srv._read_captured_output()
    except Exception as e:  # noqa: BLE001
        txt = f"(log read error {e})"
    VLLM_LOG_SECTIONS.append(f"===== {label} (log_path={srv.log_path}) first/last 200 lines =====\n{head_tail(txt)}\n")
    VLLM_LOG_OUT.write_text("\n".join(VLLM_LOG_SECTIONS), encoding="utf-8")
    return txt


stage("S5_plan", declared_model=declared_model, adapters_in_bundle={k: {"rank": v.rank} for k, v in adapters.adapters.items()}, vllm_cmd=server_cmd,
      lora_flags={f: server_cmd.count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")},
      eval_used=eval_used)
if DRYRUN:
    META["dryrun_server_cmd_ok"] = ("--enable-lora" in server_cmd and server_cmd[server_cmd.index("--max-loras") + 1] == "1"
                                   and server_cmd[server_cmd.index("--max-lora-rank") + 1] == "16" and any(c.startswith(f"{ADAPTER_NAME}=") for c in server_cmd))
    flush_meta()

# ===================== S5 vLLM 서빙 + 부착 확인 =====================
import offline_eval as OE  # noqa: E402

LORA = {"server_started": False, "adapter_loaded": False, "served_model_ids": None, "kv_cache_tokens": None, "server_diag": None, "error": None}
srv_up = False
s5_t0 = time.time()
if DRYRUN:
    stage_end("S5_serve", True, skipped="DRYRUN: 서버 기동 없음", cmd_ok=META.get("dryrun_server_cmd_ok"))
else:
    stage("S5_serve", limit_s=S5_LIMIT)
    try:
        for _ in range(60):   # 학습 프로세스 종료 후 GPU 메모리 해제 대기
            used = [int(x) for x in run_text(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]).split() if x.isdigit()]
            if used and max(used) < 2000:
                break
            time.sleep(5)
        META["gpu_mem_used_before_server_mib"] = used
        server.start()
        srv_up = True
        LORA["server_started"] = True
        slog = server._read_captured_output()
        LORA["kv_cache_tokens"], LORA["kv_cache_tokens_all"] = parse_kv_tokens(slog)
        LORA["server_diag"] = diag_lines(slog)
        import urllib.request

        def http_json(path, payload=None, timeout=600):
            req = urllib.request.Request(server.base_url + path, data=None if payload is None else json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())

        ids = [m["id"] for m in http_json("/models", timeout=60)["data"]]
        LORA["served_model_ids"] = ids
        LORA["adapter_loaded"] = ADAPTER_NAME in ids
        # 다른 출력 확인(base vs coder_lora, 같은 서버)
        outs = []
        for p in ("Write a Python function that returns the n-th Fibonacci number, with a short docstring.", "Explain in two sentences what a git rebase does."):
            row = {"prompt": p}
            for tag, model in (("base", str(SERVE_MODEL_PATH)), ("lora", ADAPTER_NAME)):
                r = http_json("/chat/completions", {"model": model, "messages": [{"role": "user", "content": p}], "temperature": 0, "max_tokens": 96, "seed": 0,
                                                    "chat_template_kwargs": {"enable_thinking": False}})
                row[tag] = r["choices"][0]["message"].get("content")
            row["differ"] = row["base"] != row["lora"]
            outs.append(row)
        LORA["outputs"] = outs
        LORA["outputs_differ"] = f"{sum(o['differ'] for o in outs)}/{len(outs)}"
        (WORKING / "lora_check.json").write_text(json.dumps(LORA, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        ok = LORA["adapter_loaded"] and LORA["outputs_differ"] != f"0/{len(outs)}"
        stage_end("S5_serve", ok, served_model_ids=ids, kv_cache_tokens=LORA["kv_cache_tokens"], server_diag=LORA["server_diag"], outputs_differ=LORA["outputs_differ"],
                  seconds=round(time.time() - s5_t0, 1))
        srv_up = srv_up and ok
    except BaseException as e:  # noqa: BLE001
        LORA["error"] = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-2500:]}"
        try:
            txt = save_server_log("server (S5)", server)
            LORA["server_diag"] = diag_lines(txt)
        except Exception:  # noqa: BLE001
            pass
        (WORKING / "lora_check.json").write_text(json.dumps(LORA, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        stage_end("S5_serve", False, error=LORA["error"][-800:], server_diag=LORA.get("server_diag"))
        srv_up = False
        try:
            server.stop()
        except Exception:  # noqa: BLE001
            pass

# ===================== S6 오프라인 G1~G5 (결과 보기 전에 고정한 규칙: src/lora_v3/offline_eval.py 머리말) =====================
import urllib.request


def http_chat(payload, timeout=1800):
    t = time.time()
    req = urllib.request.Request(server.base_url + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read())
    return j, time.time() - t


def fake_chat(payload):
    """DRYRUN: 서버 없이 지표 코드 경로만. base/lora 응답 모양은 같고 lora 는 사고가 조금 길다(값에는 의미 없음)."""
    lora = payload["model"] == ADAPTER_NAME
    msg = {"role": "assistant", "content": "", "reasoning_content": "think " * (12 if lora else 10),
           "tool_calls": [{"function": {"name": "read_file", "arguments": json.dumps({"filepath": "a.py"})}}]}
    return {"choices": [{"message": msg, "finish_reason": "tool_calls"}], "usage": {"completion_tokens": 40 if lora else 38}}, 0.01


def n_tokens(tok, text):
    if not text:
        return 0
    return len(tok.encode(text, add_special_tokens=False).ids) if tok is not None else len(text.split())


s6 = None
stage("S6_offline", limit_s=S6_LIMIT)
try:
    recs = [json.loads(l) for l in (v3_dir / "eval_prompts.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    req0 = json.loads((v3_dir / "v10_request.json").read_text())
    tools = req0["tools"]
    sampling = {k: v for k, v in req0.items() if k not in ("messages", "tools")}
    tok = None
    try:
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(str(SERVE_MODEL_PATH / "tokenizer.json")) if not DRYRUN else None
    except Exception as e:  # noqa: BLE001
        META["s6_tokenizer_error"] = repr(e)
    chat = fake_chat if DRYRUN else http_chat
    if DRYRUN:
        recs = recs[:int(os.environ.get("LORA_V3_EVAL_N", "8"))]
    if not (DRYRUN or srv_up):
        stage_end("S6_offline", False, skipped="서버/어댑터 부착 실패로 건너뜀")
    else:
        s6_t0 = time.time()
        deadline = s6_t0 + S6_LIMIT - G4_RESERVE_S
        arms = {"base": str(SERVE_MODEL_PATH), "lora": ADAPTER_NAME}
        res = {"base": {}, "lora": {}}
        skipped, lock = [], threading.Lock()

        def work(rec):
            if time.time() > deadline:
                skipped.append(rec["id"])
                return
            for tag, model in arms.items():
                try:
                    j, dt = chat(OE.build_payload(model, rec, tools, sampling))
                    parsed = OE.parse_choice(j["choices"][0])
                    sc = OE.score(rec, parsed, n_tokens(tok, parsed["reasoning"]), int((j.get("usage") or {}).get("completion_tokens") or 0))
                    sc["seconds"] = round(dt, 2)
                    sc["error"] = None
                except BaseException as e:  # noqa: BLE001
                    sc = OE.score(rec, {"calls": [], "content": "", "reasoning": "", "finish": None, "parse_ok": False, "reason": f"request_error:{type(e).__name__}"}, 0, 0)
                    sc["error"] = repr(e)[:300]
                with lock:
                    res[tag][rec["id"]] = sc

        with ThreadPoolExecutor(max_workers=int(os.environ.get("LORA_V3_EVAL_THREADS", "12"))) as ex:
            list(ex.map(work, recs))
        done_ids = [r["id"] for r in recs if r["id"] in res["base"] and r["id"] in res["lora"]]
        agg = {t: OE.aggregate_arm([res[t][i] for i in done_ids]) for t in arms}
        # G4: 같은 서버, 동시성 1, 고정 길이 생성(ignore_eos)의 토큰당 초. 요청마다 캐시 분리 표식.
        g4 = {"base": [], "lora": []}
        for n_, rec in enumerate([r for r in recs if r["kind"] == "mid"][:6]):
            for tag, model in arms.items():
                pl = OE.build_payload(model, rec, tools, sampling)
                pl.pop("thinking_token_budget", None)
                pl.pop("max_completion_tokens", None)
                pl.update({"max_tokens": 192, "min_tokens": 192, "ignore_eos": True, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}})
                pl["messages"][0]["content"] = f"[g4 {tag}-{n_}]\n" + pl["messages"][0]["content"]
                try:
                    j, dt = chat(pl, timeout=600)
                    nt = int((j.get("usage") or {}).get("completion_tokens") or 0)
                    if nt:
                        g4[tag].append(dt / nt)
                except BaseException as e:  # noqa: BLE001
                    META.setdefault("g4_errors", []).append(repr(e)[:200])
        med = lambda xs: statistics.median(xs) if xs else None  # noqa: E731
        g4_ratio = round(med(g4["lora"]) / med(g4["base"]), 3) if g4["base"] and g4["lora"] else None
        cmp_ = OE.compare(agg["base"], agg["lora"], g4_ratio) if done_ids else None
        with open(WORKING / "offline_eval_per_prompt.jsonl", "w", encoding="utf-8") as f:
            for i in done_ids:
                f.write(json.dumps({"id": i, "base": res["base"][i], "lora": res["lora"][i]}, ensure_ascii=False) + "\n")
        out = {"conditions": {"n_prompts": len(recs), "n_scored_both": len(done_ids), "skipped_by_deadline": skipped, "sampling": sampling,
                              "served_model_base": str(SERVE_MODEL_PATH), "adapter": ADAPTER_NAME, "dryrun": DRYRUN,
                              "server": "same vLLM server for base and lora (w4a16-ct, --max-loras 1 --max-lora-rank 16)",
                              "g4": "sequential, 6 mid prompts, 192 tokens ignore_eos, includes prefill",
                              "eval_prompts_sha256": hashlib.sha256((v3_dir / "eval_prompts.jsonl").read_bytes()).hexdigest()},
               "base": agg["base"], "lora": agg["lora"], "g4_seconds_per_token": {k: med(v) for k, v in g4.items()}, "compare": cmp_}
        OFFLINE_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        stage_end("S6_offline", True, n=len(done_ids), compare=cmp_, seconds=round(time.time() - s6_t0, 1))
        s6 = out
except BaseException as e:  # noqa: BLE001
    stage_end("S6_offline", False, error=repr(e), traceback=traceback.format_exc()[-3000:])

# ===================== S8 산출물 =====================
if srv_up or (not DRYRUN and LORA.get("server_started")):
    try:
        save_server_log("server (S5-S6)", server)
        META["server_diag"] = diag_lines(server._read_captured_output())
        server.stop()
    except Exception:  # noqa: BLE001
        pass
META["final"] = "completed"
META["total_elapsed_s"] = round(elapsed(), 1)
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "v10_bundle" not in str(p) and "src_v3" not in str(p) and "adapters_ckpt" not in str(p))
flush_meta()
print("DONE", META["total_elapsed_s"], "s", flush=True)
'''

src = (TEMPLATE.replace("__BUNDLE_SHA__", bundle_sha)
       .replace("__SRC_TRAIN__", repr(src_train)).replace("__SRC_RUN__", repr(src_run)).replace("__SRC_EVAL__", repr(src_eval)).replace("__SRC_INPUTS__", repr(src_inputs)).replace("__FILES__", repr(files)))
k = ROOT / "kernels" / "lora_v3_s1"
k.mkdir(parents=True, exist_ok=True)
(k / "lora_v3_s1.py").write_text(src, encoding="utf-8")
meta = {
    "id": "weense/gemma4-lora-v3-s1",
    "title": "gemma4-lora-v3-s1",
    "code_file": "lora_v3_s1.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": True,
    "enable_tpu": False,
    "enable_internet": False,
    "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse", "weense/gemma4-lora-v3-s1-data"],
    "competition_sources": ["gemma-4-developer-agent"],
    "kernel_sources": [],
    "model_sources": ["google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2", "google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"],
    "machine_shape": "NvidiaL4",
    "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
}
json.dump(meta, open(k / "kernel-metadata.json", "w"), indent=2)
print("wrote", k, len(src), "bytes; bundle files sha", bundle_sha[:12])
