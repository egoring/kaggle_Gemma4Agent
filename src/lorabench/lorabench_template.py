# __NOTEBOOK__ : G-1 LoRA 어댑터 추론 속도 재생 + vLLM 부착 확인 (L4x4) — kanban t_3042a301 (설계 t_ab5c0cfd, 사용자 결정 2026-11-01)
#
# 목적: 31B LoRA v2 에 들어가기 전에 (1) 가짜 rank 16 어댑터(lora_B=0) 두 가지(A1=attention만, A2=attention+MLP)를 붙였을 때 요청 시간이 어댑터 없는 서버(A0) 대비
#   얼마나 늘어나는지 같은 요청을 재생해 짝지어 재고(R), (2) QAT w4a16 모델에 vLLM 이 LoRA 를 실제로 붙이고 하네스(Evaluator)가 어댑터 이름으로 요청하는지 확인한다(AGENTS §2 LoRA (a)).
#   판정은 analysis/lorabench_summary.py(내장): R, T = 1 + f·(R-1) <= 1.10. 판정 수치는 사전 등록이라 바꾸지 않는다.
# 실행 순서: S0(어댑터·LoRA 플래그 없음) 기동 -> A0 재생 -> (시간 되면) A0 반복 -> S0 종료 -> S1(어댑터 2개 마운트: --enable-lora --max-loras 2 --max-lora-rank 16) 기동
#   -> 부착 확인(Evaluator 로 v21_loradummy 를 V4 과제 2개에) -> 트레이스마다 A1/A2 번갈아 재생 -> (시간 되면) S1-base -> (시간 되면) A1 반복 -> 요약.
# 재생 요청: 트레이스에서 복원한 messages·tools 그대로, temperature 0, max_tokens = min_tokens = 기록된 completion_tokens(상한 8192), ignore_eos, 순차 전송, 요청별 벽시계.
#   prefix cache 가 arm 사이에서 공유되지 않도록 system 메시지 맨 앞에 한 줄 표식 "[lorabench <arm>-<round>]"을 붙인다(모든 arm 동일 길이, +약 8 토큰). 어댑터는 모델명(어댑터 이름)으로 선택한다.
#   각 arm(A0-m, A1-m, A2-m, S1base-m, A0-r, A1-r) 측정 직전에 실제 재생 요청 1개(그 arm 이 보낼 트레이스 중 prompt 가 가장 긴 요청, completion=min(기록,256), 태그 <arm>-w<round>)를 시간 측정 없이 보낸다(기록은 warmup=true, 판정 제외).
# min_tokens/ignore_eos 확인: S0 기동 직후 측정 A0 0개인 시점에 탐침(짧은 답 + thinking off + min=max=64 + ignore_eos) 대 대조(min_tokens 없음)를 보내 판별한다. vllm 모드에서 FAIL 이면 즉시 중단.
#   판별 불가면 A0 본 측정 첫 3요청 중 하나라도 completion 이 기록값과 다를 때 중단(예비 검사). ollama·dryrun 모드는 기록만 한다.
# 어댑터 파일: 내장하지 않는다. 커널 안에서 make_dummy_adapter(내장, numpy PCG64 seed 고정)로 같은 어댑터를 만들고 구조 digest(키·shape)를 로컬과 대조한다. 위치는 /tmp 라 산출물에 들어가지 않는다.
# 대회 데이터(트레이스에서 복원한 대화)가 내장되어 있으므로 이 커널은 private 로만 둔다. git 에 올리지 않는다. 이 데이터는 학습에 쓰지 않는다 — 속도 측정 전용(AGENTS §1-5 와 무관).
# 시간 가드: TOTAL_LIMIT 170분(S0 기동 포함). 남은 시간이 부족하면 S1-base 와 반복 확인을 먼저 건너뛴다(A0·A1·A2 본 측정과 부착 확인 우선).
# 모드: LORABENCH_MODE=vllm(기본, Kaggle) / ollama(로컬 e4b: 파이프라인·Evaluator 경로만, 어댑터 부착 시험 불가, 비교 불가) / dryrun(서버·모델 없이 가짜 응답; 가상 시계로 시간 가드 시험).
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
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

T0 = time.time()
MODE = os.environ.get("LORABENCH_MODE", "vllm")
assert MODE in ("vllm", "ollama", "dryrun"), MODE
SKIP_INFRA = MODE != "vllm"

TOTAL_LIMIT_DEFAULT = 170 * 60     # 노트북 시작 기준 벽시계 상한(초). S0 기동 포함
TOTAL_LIMIT = TOTAL_LIMIT_DEFAULT
if SKIP_INFRA and os.environ.get("LORABENCH_TOTAL_LIMIT_S"):     # DRYRUN/ollama 시험 전용: 상한 단축. 실제 실행에서는 읽지 않는다
    TOTAL_LIMIT = float(os.environ["LORABENCH_TOTAL_LIMIT_S"])
FAKE_START_S = float(os.environ.get("LORABENCH_FAKE_START_S", "0")) if MODE == "dryrun" else 0.0   # DRYRUN 전용: 서버 기동 1회당 가상 시간
CLOCK_SKEW = [0.0]
TASK_WALL_CAP = 15 * 60
REQ_TIMEOUT_CAP = 900

WORKING = Path(os.environ.get("LORABENCH_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
TMP = Path(os.environ.get("LORABENCH_TMP", "/tmp/lorabench"))
TMP.mkdir(parents=True, exist_ok=True)
INPUT_ROOT = os.environ.get("LORABENCH_INPUT_ROOT", "/kaggle/input")

SITES_GZ_B64 = __SITES_GZ_B64__
EXPECTED_SITES_SHA = __SITES_SHA__
TOOLS_JSON = __TOOLS__
SELECTION = __SELECTION__
BUNDLE_FILES = __BUNDLE_FILES__          # v21_loradummy 의 텍스트 파일(어댑터 제외)
BUNDLE_SHAS = __BUNDLE_SHAS__
ADAPTER_DIGESTS = __ADAPTER_DIGESTS__    # 변형별 (키·shape) 구조 digest
ATTACH_TASKS = __ATTACH_TASKS__
EMBED_LIB = __SRC_LIB__
EMBED_ADAPTER = __SRC_ADAPTER__
EMBED_INPUTS = __SRC_INPUTS__
EMBED_ABV2 = __SRC_ABV2__
EMBED_SUMMARY = __SRC_SUMMARY__

SRC_DIR = WORKING / "src_lorabench"
SRC_DIR.mkdir(parents=True, exist_ok=True)
for _n, _t in (("lorabench_lib.py", EMBED_LIB), ("make_dummy_adapter.py", EMBED_ADAPTER), ("inputs.py", EMBED_INPUTS), ("abv2_lib.py", EMBED_ABV2), ("lorabench_summary.py", EMBED_SUMMARY)):
    (SRC_DIR / _n).write_text(_t, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import lorabench_lib as LB  # noqa: E402
import make_dummy_adapter as MA  # noqa: E402
import inputs as P  # noqa: E402
import abv2_lib as L  # noqa: E402
import lorabench_summary as LS  # noqa: E402

OUT_REC = WORKING / "lorabench_requests.jsonl"
OUT_ATTACH = WORKING / "lorabench_attach.json"
OUT_SUM = WORKING / "lorabench_summary.json"
META_PATH = WORKING / "run_meta.json"
VLLM_LOG_S0 = WORKING / "vllm_server_S0.log"
VLLM_LOG_S1 = WORKING / "vllm_server_S1.log"
TARGET_MODEL_NAME = "gemma-4-31b-it-qat-w4a16-ct"
META = {"notebook": __NOTEBOOK__, "mode": MODE, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "limits_s": {"total": TOTAL_LIMIT, "save_reserve": LB.SAVE_RESERVE_S, "task_wall_cap": TASK_WALL_CAP}, "selection": SELECTION, "stages": {}, "guards": {},
        "note": "G-1 어댑터 속도 측정 + 부착 확인. 재생 대화는 속도 측정 전용(학습 금지)."}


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


def guard(name, ok, **kw):
    META["guards"][name] = dict(run=bool(ok), at_elapsed_s=round(elapsed(), 1), **kw)
    print(f"[{elapsed():7.1f}s] guard {name}: {'RUN' if ok else 'SKIP'} " + json.dumps(kw, default=str), flush=True)
    flush_meta()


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


# =====================  (B) 데이터·번들 무결성 (서버·GPU·설치 단계 전)  =====================
stage("B_data")
_sites_bytes = gzip.decompress(base64.b64decode(SITES_GZ_B64))
_sha = hashlib.sha256(_sites_bytes).hexdigest()
if _sha != EXPECTED_SITES_SHA:
    finish(f"ABORT B: sites sha256 불일치 {_sha} != {EXPECTED_SITES_SHA}")
TRACES = [json.loads(ln) for ln in _sites_bytes.decode("utf-8").splitlines() if ln.strip()]
TOOLS = json.loads(TOOLS_JSON)
if MODE != "vllm":      # 로컬 시험 전용 축소(실제 실행에서는 읽지 않는다)
    _nt, _ns = int(os.environ.get("LORABENCH_TRACES", len(TRACES))), int(os.environ.get("LORABENCH_MAX_STEPS", 10 ** 6))
    TRACES = TRACES[:_nt]
    for _t in TRACES:
        _t["requests"] = _t["requests"][:_ns]
TRACE_IDS = [t["trace"] for t in TRACES]
BY_TRACE = {t["trace"]: t for t in TRACES}
PLAN = {"traces": [{"trace": t["trace"], "repo": t["repo"], "agent_wall_s": t["agent_wall_s"], "n_requests": len(t["requests"]), "steps": [r["step"] for r in t["requests"]]} for t in TRACES]}
PLAN["requests_per_arm"] = sum(len(t["requests"]) for t in TRACES)
PLAN["arms"] = {"A0": PLAN["requests_per_arm"], "A1": PLAN["requests_per_arm"], "A2": PLAN["requests_per_arm"], "S1base(참고)": PLAN["requests_per_arm"],
                "A0 반복(트레이스 1)": len(TRACES[0]["requests"]), "A1 반복(트레이스 1)": len(TRACES[0]["requests"])}
(WORKING / "lorabench_plan.json").write_text(json.dumps(PLAN, indent=1, ensure_ascii=False), encoding="utf-8")
stage_end("B_data", True, sites_sha256=_sha, plan=PLAN)

stage("B_bundle")
BUNDLE_DIR = TMP / "bundles" / "v21_loradummy"
if BUNDLE_DIR.exists():
    shutil.rmtree(BUNDLE_DIR)
_bad = {}
for _name, _text in BUNDLE_FILES.items():
    _p = BUNDLE_DIR / _name
    _p.parent.mkdir(parents=True, exist_ok=True)
    _p.write_text(_text, encoding="utf-8")
    _got = hashlib.sha256(_p.read_bytes()).hexdigest()
    if _got != BUNDLE_SHAS[_name]:
        _bad[_name] = {"expected": BUNDLE_SHAS[_name], "got": _got}
stage_end("B_bundle", not _bad, files=sorted(BUNDLE_FILES), mismatched=_bad)
if _bad:
    finish(f"ABORT B: 번들 파일 sha256 불일치 {json.dumps(_bad)}")

# =====================  가짜 어댑터 생성 (서버 기동 전; /tmp)  =====================
STAGE_DIR = TMP / "stage"          # S1 이 마운트하는 어댑터 2개: STAGE_DIR/adapters/{attn,attnmlp}
ADAPTER_REPORT = {}
if MODE == "vllm" or os.environ.get("LORABENCH_MAKE_ADAPTERS") == "1":
    stage("B_adapters")
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    for _v in MA.VARIANTS:
        MA.write_adapter(STAGE_DIR / "adapters" / _v, _v)
        _rep = MA.verify_adapter(STAGE_DIR / "adapters" / _v, _v)
        _rep["structure_digest_matches_local"] = _rep["structure_digest"] == ADAPTER_DIGESTS[_v]
        ADAPTER_REPORT[_v] = _rep
    (BUNDLE_DIR / "adapters" / "attnmlp").mkdir(parents=True, exist_ok=True)
    for _f in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copy(STAGE_DIR / "adapters" / "attnmlp" / _f, BUNDLE_DIR / "adapters" / "attnmlp" / _f)
    _ok = all(r["rank"] == 16 and r["lora_B_max_abs"] == 0.0 and r["shapes_match_spec"] and r["structure_digest_matches_local"] and r["modules"] == r["modules_expected"] for r in ADAPTER_REPORT.values())
    META["adapters"] = ADAPTER_REPORT
    stage_end("B_adapters", _ok, report=ADAPTER_REPORT)
    if not _ok:
        finish("ABORT B: 가짜 어댑터 검증 실패(rank/lora_B/모듈 수/구조 digest)")

# =====================  (A) 환경 (vllm 모드만 설치)  =====================
server = None
BASE_ROOT, MODEL_NAME, MODEL_PATH, DATA_DIR = None, None, None, None
bf16 = False
DECLARED = TARGET_MODEL_NAME
if MODE == "vllm":
    stage("S0_diag", input_root=INPUT_ROOT)
    S0 = {}
    try:
        tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
        S0["input_tree"], S0["input_tree_info"] = tree_lines, tree_info
        print("S0_diag input tree:\n" + "\n".join(tree_lines), flush=True)
    except BaseException as e:  # noqa: BLE001
        S0["input_tree_error"] = repr(e)
    try:
        r_ = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=5)
        S0["nvidia_smi_L"] = r_.stdout[-2000:]
        S0["gpu_lines"] = sum(1 for ln in r_.stdout.splitlines() if ln.startswith("GPU "))
    except BaseException as e:  # noqa: BLE001
        S0["nvidia_smi_L"], S0["gpu_lines"] = repr(e), 0
    META["S0_diag"] = S0
    stage_end("S0_diag", True, gpu_lines=S0["gpu_lines"])
    if S0["gpu_lines"] != 4:
        finish(f"ABORT S0: nvidia-smi -L GPU {S0['gpu_lines']}개 (L4x4 기대). 서버 기동 안 함.")
    RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "serve_model", "data_dir")}
    problems = [P.not_found_reason(k) for k, v in RESOLVED.items() if v["path"] is None]
    if RESOLVED["wheelhouse"]["path"] is not None:
        n_whl, prob = P.wheel_guard(RESOLVED["wheelhouse"]["path"])
        RESOLVED["wheelhouse"]["n_whl"] = n_whl
        if prob:
            problems.append(prob)
    stage("S1_inputs", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, problems=problems)
    if problems:
        finish("ABORT S1: " + "; ".join(problems))
    WHEELHOUSE_DIR, MODEL_PATH, DATA_DIR = Path(RESOLVED["wheelhouse"]["path"]), Path(RESOLVED["serve_model"]["path"]), Path(RESOLVED["data_dir"]["path"])

    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["TRANSFORMERS_NO_TF"] = "1"
    os.environ["VLLM_WORKER_MULTIPROC_METHOD"] = "spawn"
    os.environ["VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS"] = "1"
    os.environ["VLLM_ENGINE_READY_TIMEOUT_S"] = "1200"
    os.environ["VLLM_NO_USAGE_STATS"] = "1"
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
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
    META["versions"] = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "vllm", "torch", "litellm", "numpy", "safetensors")}
    (WORKING / "nvidia_smi.txt").write_text(run_text(["nvidia-smi"]), encoding="utf-8")
    stage("A_env", versions=META["versions"])
    import torch  # noqa: E402
    ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
    bf16 = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
    if ngpu != 4:
        finish(f"ABORT A: torch GPU {ngpu}개 (L4x4 기대). 서버 기동 안 함.")
else:
    META["versions"] = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "litellm")}
    stage("A_env_nonvllm", versions=META["versions"], mode=MODE)
    DATA_DIR = Path(os.environ["LORABENCH_DATA_DIR"]) if os.environ.get("LORABENCH_DATA_DIR") else None
    if MODE == "ollama":
        BASE_ROOT = os.environ.get("OLLAMA_URL", "http://localhost:11434")
        MODEL_NAME = os.environ.get("OLLAMA_MODEL", "gemma4:e4b")

# =====================  서버 구성 (S0 / S1)  =====================
from adk_submission import ModelRegistry, VllmConfig, VllmServer, discover_adapters, discover_declared_models  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS  # noqa: E402

_declared = sorted(discover_declared_models(BUNDLE_DIR))      # swegemma 0.2.11 / adk_submission 0.2.13 API
if _declared != [TARGET_MODEL_NAME]:
    finish(f"ABORT C: v21 번들 선언 모델 {_declared} != [{TARGET_MODEL_NAME}] (서버 기동 전 중단)")


def make_vllm_cfg(startup_timeout):
    # S0·S1 공통: TP=4, gpu_mem 0.80, max_model_len 32768, gemma4 파서, enable_thinking (채점기 하네스 기본 설정과 같음). LoRA 플래그는 어댑터 매니페스트가 있을 때만 VllmServer 가 붙인다.
    return VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=startup_timeout, extra_args=[],
    )


def lora_flags(cmd):
    return {"--enable-lora": cmd.count("--enable-lora"), "--max-loras": cmd.count("--max-loras"), "--max-lora-rank": cmd.count("--max-lora-rank"), "--lora-modules": cmd.count("--lora-modules")}


def wait_gpu_free(max_s=120):
    """S0 종료 후 GPU 메모리가 비워질 때까지(각 GPU 1 GiB 미만) 기다린다. 반환: 마지막 측정(MiB 리스트)."""
    last = []
    t = time.time()
    while time.time() - t < max_s:
        out = run_text(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], timeout=20)
        try:
            last = [int(x) for x in out.split()]
        except ValueError:
            last = []
        if last and max(last) < 1024:
            break
        time.sleep(3)
    return last


def start_server(name, adapter_manifest, log_path):
    srv = VllmServer(make_vllm_cfg(30 * 60), adapter_manifest=adapter_manifest)
    cmd = srv.build_cmd()
    info = dict(vllm_cmd=cmd, vllm_cmd_str=" ".join(cmd), lora_flag_counts=lora_flags(cmd))
    stage(f"C_plan_{name}", **info)
    try:
        t = time.time()
        srv.start()
        info["start_seconds"] = round(time.time() - t, 1)
        stage(f"C_server_start_{name}", seconds=info["start_seconds"], base_url=srv.base_url)
    except BaseException as e:  # noqa: BLE001
        try:
            log_path.write_text(head_tail(srv._read_captured_output(), 400), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        stage(f"C_server_start_{name}", error=repr(e), traceback=traceback.format_exc()[-3000:])
        info["error"] = repr(e)
        return srv, info, False
    log = srv._read_captured_output()
    m = re.findall(r"GPU KV cache size:\s*([\d,]+)\s*tokens", log, re.I)
    info["kv_cache_tokens"] = [int(x.replace(",", "")) for x in m]
    info["server_diag"] = [ln.strip()[-300:] for ln in log.splitlines() if re.search(r"(Model loading took|Available KV cache memory|Estimated CUDA graph memory)", ln, re.I)]
    return srv, info, True


# =====================  HTTP / 요청  =====================
def http_post(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=max(5.0, timeout)) as r:
        return json.load(r)


def http_get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fake_chat(body):
    """DRYRUN 전용 결정적 가짜 응답. 시간은 완료 토큰 수·프롬프트 길이에 비례, arm 별 배율, 요청별 +-1% 잡음, A1 은 일부 요청에서 완료 토큰 -1 (불일치 경로 시험)."""
    n = body["max_tokens"]
    ignore_min = os.environ.get("LORABENCH_FAKE_IGNORE_MIN") == "1"      # 시험: 서버가 min_tokens/ignore_eos 를 무시하고 자연 길이로 끝남
    m = re.match(r"\[lorabench ([^\]]+)\]", body["messages"][0]["content"])
    if m is None:       # 탐침 요청(태그 없음): 자연 길이 1토큰. min_tokens 가 먹으면 n, 무시되면 1. LORABENCH_FAKE_PROBE_INDET=1 이면 자연 길이도 n(판별 불가 시험)
        natural = n if os.environ.get("LORABENCH_FAKE_PROBE_INDET") == "1" else 1
        comp = n if ("min_tokens" in body and not ignore_min) else min(natural, n)
        return {"model": body["model"], "usage": {"prompt_tokens": 12, "completion_tokens": comp, "total_tokens": 12 + comp}}, 0.05
    tag = m.group(1)
    arm, rnd = tag.split("-")
    plen = sum(len(json.dumps(m)) for m in body["messages"]) // 4
    h = int(hashlib.sha256((tag + str(plen) + str(n)).encode()).hexdigest(), 16)
    factor = {"A0": 1.0, "A1": float(os.environ.get("LORABENCH_FAKE_R1", "1.05")), "A2": float(os.environ.get("LORABENCH_FAKE_R2", "1.08")), "S1base": 1.01}[arm]
    sec = (0.03 * n + 0.0002 * plen + 0.5) * factor * (1 + ((h % 201) - 100) / 10000.0)
    comp = n - 1 if (arm == "A1" and h % 41 == 0 and os.environ.get("LORABENCH_FAKE_MISMATCH") == "1") else n
    if ignore_min or (arm == "A0" and os.environ.get("LORABENCH_FAKE_MISMATCH_A0") == "1"):     # min_tokens 무시(자연 길이 n//2) / A0 만 전부 불일치(예비 검사 시험)
        comp = max(1, n // 2)
    return {"model": body["model"], "usage": {"prompt_tokens": plen + 8, "completion_tokens": comp, "total_tokens": plen + 8 + comp}}, sec


def post_chat(body, timeout):
    """-> (응답 json, 초(가상이면 가짜 값, 아니면 벽시계))"""
    if MODE == "dryrun":
        return fake_chat(body)
    t0 = time.perf_counter()
    resp = http_post(f"{BASE_ROOT}/v1/chat/completions", body, timeout)
    return resp, time.perf_counter() - t0


RECORDS, TRACE_SEC, STOP = [], {}, [False]


def write_rec(rec):
    RECORDS.append(rec)
    with open(OUT_REC, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def warmup(arm, rnd, model, trace_ids):
    """arm 측정 직전 실제 재생 요청 1개를 시간 측정 없이(판정 제외) 보낸다 — JIT·첫 shape·어댑터 첫 로드 비용이 측정 요청에 실리지 않게.
    대상 = 이 arm 이 보낼 트레이스 중 prompt 가 가장 긴 요청, completion = min(기록, 256), 태그 `<arm>-w<round>`(측정 요청과 prefix cache 를 공유하지 않는다). 기록 warmup=true."""
    tid, rq = LB.pick_warm_request([BY_TRACE[t] for t in trace_ids])
    tr = BY_TRACE[tid]
    tag = LB.tag_for(arm, "w" + rnd)
    body, n = LB.request_body(model, tr["messages"][: rq["n_msgs"]], TOOLS, LB.warm_tokens(rq["completion_tokens"]), tag)
    try:
        resp, sec = post_chat(body, 300)
        if MODE == "dryrun":
            CLOCK_SKEW[0] += sec
        rec = LB.make_record(arm, rnd, tid, rq["step"], n, resp.get("usage"), sec, True, None, model, rq["trace_prompt_tokens"], seq=-1)
    except BaseException as e:  # noqa: BLE001
        rec = LB.make_record(arm, rnd, tid, rq["step"], n, None, 0.0, False, repr(e)[:300], model, rq["trace_prompt_tokens"], seq=-1)
    rec["warmup"], rec["tag"] = True, tag
    write_rec(rec)
    return rec


ENFORCE = MODE == "vllm" or os.environ.get("LORABENCH_ENFORCE_ABORT") == "1"      # 탐침·예비 검사 실패 시 중단. ollama·dryrun 은 기본 기록만(LORABENCH_ENFORCE_ABORT=1 은 시험 전용)
PRELIM = {"n": 0}


def min_tokens_probe(model):
    """S0 기동 직후, 측정 A0 0개인 시점에 min_tokens/ignore_eos 가 실제로 적용되는지 판별한다. 반환 dict(verdict, ...). 기록: META['min_tokens_probe'], ATTACH['min_tokens_probe']."""
    pb, cb = LB.probe_bodies(model)
    out = {}
    for name, b in (("probe", pb), ("control", cb)):
        try:
            resp, sec = post_chat(b, 300)
            out[name] = dict(ok=True, completion_tokens=(resp.get("usage") or {}).get("completion_tokens"), seconds=round(sec, 3))
        except BaseException as e:  # noqa: BLE001
            out[name] = dict(ok=False, completion_tokens=None, error=repr(e)[:300])
    out["n"] = LB.PROBE_TOKENS
    out["verdict"] = LB.judge_min_tokens_probe(LB.PROBE_TOKENS, out["probe"]["completion_tokens"], out["control"]["completion_tokens"], out["probe"]["ok"], out["control"]["ok"])
    out["enforced"] = ENFORCE
    META["min_tokens_probe"], ATTACH["min_tokens_probe"] = out, out
    stage("P_min_tokens_probe", **{k: out[k] for k in ("verdict", "probe", "control", "enforced")})
    return out


def run_trace(arm, rnd, model, trace_id, seq0):
    """한 트레이스의 요청을 궤적 순서대로 순차 전송. 반환: 이 트레이스 총 초(요청 벽시계 합), 보낸 요청 수."""
    tr = BY_TRACE[trace_id]
    total, sent = 0.0, 0
    for j, rq in enumerate(tr["requests"]):
        if STOP[0] or elapsed() > TOTAL_LIMIT - LB.SAVE_RESERVE_S:
            STOP[0] = True
            print(f"[{elapsed():7.1f}s] time limit: {arm}-{rnd} {trace_id} 에서 중단", flush=True)
            break
        body, n = LB.request_body(model, tr["messages"][: rq["n_msgs"]], TOOLS, rq["completion_tokens"], LB.tag_for(arm, rnd))
        try:
            resp, sec = post_chat(body, min(REQ_TIMEOUT_CAP, TOTAL_LIMIT - elapsed()))
            if MODE == "dryrun":
                CLOCK_SKEW[0] += sec
            rec = LB.make_record(arm, rnd, trace_id, rq["step"], n, resp.get("usage"), sec, True, None, resp.get("model", model), rq["trace_prompt_tokens"], seq0 + j)
        except BaseException as e:  # noqa: BLE001
            rec = LB.make_record(arm, rnd, trace_id, rq["step"], n, None, 0.0, False, repr(e)[:300], model, rq["trace_prompt_tokens"], seq0 + j)
        write_rec(rec)
        total += rec["seconds"]
        sent += 1
        if ENFORCE and arm == "A0" and rnd == "m":      # 예비 검사: A0 본 측정 첫 3요청 중 completion 불일치가 있으면 즉시 중단(min_tokens 미적용을 쿼터 소모 전에 잡는다)
            PRELIM["n"] += 1
            if PRELIM["n"] <= LB.PRELIM_N and LB.prelim_violation(rec):
                META["prelim_abort"] = dict(trace=trace_id, step=rq["step"], expect=rec["expect_completion"], completion=rec["completion_tokens"], n_measured_a0=PRELIM["n"])
                OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
                finish(f"ABORT: A0 본 측정 첫 {PRELIM['n']}번째 요청의 completion={rec['completion_tokens']} != 기록값 {rec['expect_completion']} — min_tokens/ignore_eos 미적용 의심 (탐침 verdict={(META.get('min_tokens_probe') or {}).get('verdict')})")
    TRACE_SEC[(arm, rnd, trace_id)] = total
    return total, sent


def run_arm(arm, rnd, model, trace_ids):
    stage(f"R_{arm}_{rnd}", model=model, traces=trace_ids)
    w = warmup(arm, rnd, model, trace_ids)
    seq = 0
    tot = 0.0
    for tid in trace_ids:
        s, n = run_trace(arm, rnd, model, tid, seq)
        seq += n
        tot += s
        print(f"[{elapsed():7.1f}s]   {arm}-{rnd} {tid}: {s:.1f}s over {n} requests", flush=True)
        if STOP[0]:
            break
    stage_end(f"R_{arm}_{rnd}", not STOP[0], seconds=round(tot, 1))
    return tot


def current_summary(attach):
    return LS.summarize(RECORDS, attach)


# =====================  부착 확인 (Evaluator 경로)  =====================
ATTACH = {"server_started": None, "lora_loaded": False, "adapter_name_used": False, "harness_errors": 0, "tasks": [], "mode": MODE}


def build_attach_eval(models):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    import yaml
    from swegemma.config import EvalConfig, build_submission_limits
    from swegemma.evaluate import Evaluator

    adapters = discover_adapters(str(BUNDLE_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS) if (BUNDLE_DIR / "adapters").exists() else discover_adapters(str(TMP / "no_such"), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    raw = yaml.safe_load((BUNDLE_DIR / "eval_config.yaml").read_text(encoding="utf-8")) or {}
    sec = raw.get("evaluation", raw)
    defaults = {"timeout_seconds": 300, "max_tool_calls": 100, "max_time_minutes": 60.0, "max_turns": 500}
    ev = {k: (sec[k] if k in sec and sec[k] is not None else d) for k, d in defaults.items()}
    limits, gen_constraints = build_submission_limits()
    results_dir = WORKING / "attach"
    cfg = EvalConfig(
        tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=results_dir, submission_dir=BUNDLE_DIR,
        models=models, sandbox="subprocess", timeout_seconds=int(ev["timeout_seconds"]), max_time_minutes=float(ev["max_time_minutes"]),
        max_tool_calls=int(ev["max_tool_calls"]), max_turns=int(ev["max_turns"]), limits=limits, generation_constraints=gen_constraints,
        adapter_manifest=adapters,
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / "graphs"), embeddings_dir=str(DATA_DIR / "embeddings"), wheels_dir=DATA_DIR / "wheels", verbose=False,
    )
    return cfg, Evaluator(cfg), adapters, ev


class FakeEvaluator:
    """DRYRUN 전용: 서버 없이 결정적 가짜 TaskResult."""
    docker = None

    async def evaluate_task(self, task, task_index=1, total_tasks=1, context=None, **kw):
        from swegemma.models import TaskResult
        if context is not None:
            context.tool_calls_used, context.llm_calls_used = 11, 14
        CLOCK_SKEW[0] += 30
        return TaskResult(instance_id=task.instance_id, repo=task.repo, resolved=False, agent_patch="diff --git a/x b/x\n+fake\n", test_output="FAKE", test_exit_code=1,
                          duration_seconds=30.0, error=None, tool_calls=11, total_llm_calls=14, task_index=task_index)


MODEL_SEEN, METRICS_SEEN = {}, {"samples": 0, "adapters_running": {}, "adapters_waiting": {}, "errors": 0}
_LABEL_RE = re.compile(r'(running_lora_adapters|waiting_lora_adapters)="([^"]*)"')


def install_model_logger():
    """하네스(ADK LiteLlm -> litellm)가 실제로 부르는 모델명을 센다."""
    import litellm
    from litellm.integrations.custom_logger import CustomLogger

    class ModelLogger(CustomLogger):
        def _note(self, kwargs):
            m = str(kwargs.get("model"))
            MODEL_SEEN[m] = MODEL_SEEN.get(m, 0) + 1

        def log_success_event(self, kwargs, response_obj, start_time, end_time):
            self._note(kwargs)

        async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
            self._note(kwargs)

        def log_failure_event(self, kwargs, response_obj, start_time, end_time):
            self._note(kwargs)

        async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
            self._note(kwargs)

    litellm.callbacks = [ModelLogger()]


def metrics_sampler(stop_evt):
    while not stop_evt.is_set():
        try:
            txt = http_get(f"{BASE_ROOT}/metrics", 5)
            METRICS_SEEN["samples"] += 1
            for ln in txt.splitlines():
                if ln.startswith("vllm:lora_requests_info"):
                    for key, val in _LABEL_RE.findall(ln):
                        bucket = METRICS_SEEN["adapters_running" if key.startswith("running") else "adapters_waiting"]
                        for nm in [x for x in val.split(",") if x]:
                            bucket[nm] = bucket.get(nm, 0) + 1
        except Exception:  # noqa: BLE001
            METRICS_SEEN["errors"] += 1
        stop_evt.wait(1.0)


def attach_check(srv, s1_info):
    """S1 위에서 하네스 Evaluator 로 v21_loradummy(adapter: attnmlp)를 V4 과제 2개에 돌려 로드·이름·오류·도구 호출을 기록한다."""
    stage("H_attach", tasks=ATTACH_TASKS)
    ATTACH.update(server_started=True, server_cmd=s1_info.get("vllm_cmd_str"), lora_flag_counts=s1_info.get("lora_flag_counts"), adapters_expected=sorted(MA.VARIANTS))
    log = srv._read_captured_output() if srv is not None else ""
    ATTACH["lora_log_lines"] = [ln.strip()[:300] for ln in log.splitlines() if re.search(r"lora", ln, re.I)][:80]
    ATTACH["server_diag"] = s1_info.get("server_diag")
    if MODE == "vllm":
        try:
            ATTACH["v1_models"] = [m.get("id") for m in json.loads(http_get(f"{BASE_ROOT}/v1/models"))["data"]]
        except Exception as e:  # noqa: BLE001
            ATTACH["v1_models_error"] = repr(e)
        # 직접 시험: 어댑터 이름으로 요청이 가는지, 없는 이름은 거절되는지
        probes = {}
        for nm in ("attn", "attnmlp", "no_such_adapter"):
            try:
                r = http_post(f"{BASE_ROOT}/v1/chat/completions", {"model": nm, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 4, "temperature": 0}, 120)
                probes[nm] = {"status": 200, "response_model": r.get("model"), "completion_tokens": (r.get("usage") or {}).get("completion_tokens")}
            except urllib.error.HTTPError as e:
                probes[nm] = {"status": e.code}
            except Exception as e:  # noqa: BLE001
                probes[nm] = {"error": repr(e)[:200]}
        ATTACH["probes"] = probes
    # 하네스 구성
    import yaml  # noqa: F401
    from swegemma.models import load_tasks
    from swegemma.context import SwegemmaContext
    from swegemma.models import TaskResult
    from swegemma.results import append_task_result

    if MODE == "vllm":
        models = srv.create_model_registry(aliases=[DECLARED, TARGET_MODEL_NAME], model_prefix="openai/", api_key="EMPTY")
    elif MODE == "ollama":
        from google.adk.models.lite_llm import LiteLlm
        from swegemma.cli import _normalize_api_endpoint
        ep = _normalize_api_endpoint(os.environ.get("OPENAI_BASE_URL") or "http://localhost:11434/v1")
        models = ModelRegistry()
        for alias in (DECLARED, TARGET_MODEL_NAME):
            models.register(alias, LiteLlm(model=f"openai/{alias}", api_base=ep, api_key="EMPTY", num_retries=5))
        for alias in ("attnmlp", "attn", "adapter:attnmlp", "adapter:attn"):      # 로컬: 어댑터 별칭을 같은 ollama 모델로(부착 시험은 불가)
            models.register(alias, LiteLlm(model=f"openai/{TARGET_MODEL_NAME}", api_base=ep, api_key="EMPTY", num_retries=5))
    else:
        models = ModelRegistry()
    cfg, evaluator, adapters, ev = build_attach_eval(models)
    ATTACH["bundle_adapters_discovered"] = {k: dict(rank=a.rank, size_bytes=a.size_bytes) for k, a in adapters.adapters.items()}
    ATTACH["eval_used"] = ev
    if sorted(adapters.adapters) != ["attnmlp"]:
        ATTACH["harness_errors"] += 1
        ATTACH["error"] = f"번들에서 발견된 어댑터 {sorted(adapters.adapters)} != ['attnmlp']"
    if MODE != "dryrun":
        install_model_logger()
    all_tasks = {t.instance_id: t for t in load_tasks(DATA_DIR / "tasks.jsonl")} if DATA_DIR and (DATA_DIR / "tasks.jsonl").exists() and (DATA_DIR / "tasks.jsonl").stat().st_size else {}
    task_ids = [t for t in ATTACH_TASKS if t in all_tasks] if all_tasks else (list(ATTACH_TASKS) if MODE == "dryrun" else [])
    if MODE == "dryrun" and not all_tasks:
        class _T:   # DRYRUN 에 tasks.jsonl 이 비어 있을 때의 가짜 과제
            def __init__(self, i):
                self.instance_id, self.repo, self.problem_statement, self.hints_text = i, "fake/repo", "fake", ""
        all_tasks = {i: _T(i) for i in ATTACH_TASKS}
    if os.environ.get("LORABENCH_ATTACH_TASKS"):
        task_ids = [t for t in os.environ["LORABENCH_ATTACH_TASKS"].split(",") if t in all_tasks]
    ATTACH["task_ids_planned"] = task_ids
    stop_evt = threading.Event()
    th = None
    if MODE == "vllm":
        th = threading.Thread(target=metrics_sampler, args=(stop_evt,), daemon=True)
        th.start()
    results_dir = WORKING / "attach"
    for k, iid in enumerate(task_ids):
        remaining = TOTAL_LIMIT - elapsed()
        cap = min(TASK_WALL_CAP, remaining - LB.SAVE_RESERVE_S)
        if cap < 120:
            ATTACH["tasks"].append(dict(instance_id=iid, status="skipped_time", tool_calls=0))
            continue
        task = all_tasks[iid]
        evl = FakeEvaluator() if MODE == "dryrun" else evaluator
        ctx = SwegemmaContext(docker_manager=getattr(evaluator, "docker", None), container_id="", problem_statement=task.problem_statement,
                              hints_text=getattr(task, "hints_text", "") or "", task=task, repo=task.repo, graph_dir=cfg.graph_dir,
                              embeddings_dir=cfg.embeddings_dir, budget=cfg.budget, harness=cfg.harness)
        t0, status, res = time.time(), "done", None
        try:
            res = asyncio.run(asyncio.wait_for(evl.evaluate_task(task=task, task_index=k + 1, total_tasks=len(task_ids), context=ctx), timeout=cap))
        except asyncio.TimeoutError:
            status = "cut_by_wall_cap"
        except BaseException as e:  # noqa: BLE001
            status = "exception"
            results_dir.mkdir(parents=True, exist_ok=True)
            (results_dir / f"{iid}.exception.txt").write_text(traceback.format_exc()[-6000:], encoding="utf-8")
        err = None if res is None else (getattr(res, "error", None) or getattr(res, "error_message", None))
        if res is not None and MODE != "dryrun":
            try:
                append_task_result(res, results_dir, None)
            except Exception as e:  # noqa: BLE001
                print("append_task_result error", repr(e), flush=True)
        logp = results_dir / "logs" / f"{iid}.log"
        log_txt = logp.read_text(errors="replace") if logp.exists() else ""
        hit = L.budget_hit(err, ctx.tool_calls_used)
        harness_error = status in ("exception", "cut_by_wall_cap") or (bool(err) and hit == "none")
        ATTACH["tasks"].append(dict(instance_id=iid, status=status, resolved=bool(getattr(res, "resolved", False)), error=err, budget_hit=hit, harness_error=bool(harness_error),
                                    tool_calls=ctx.tool_calls_used or getattr(res, "tool_calls", None) or 0, llm_calls=ctx.llm_calls_used or getattr(res, "total_llm_calls", None),
                                    parse_error_hits=L.count_parse_errors(log_txt), patch_chars=len(getattr(res, "agent_patch", "") or ""), seconds=round(time.time() - t0, 1)))
        ATTACH["harness_errors"] += int(harness_error)
        OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    stop_evt.set()
    if th is not None:
        th.join(timeout=5)
    ATTACH["litellm_models_seen"] = dict(MODEL_SEEN)
    ATTACH["metrics_lora_requests_info"] = dict(METRICS_SEEN)
    if MODE == "vllm":
        pr = ATTACH.get("probes", {})
        ATTACH["lora_loaded"] = bool(pr.get("attn", {}).get("status") == 200 and pr.get("attnmlp", {}).get("status") == 200 and pr.get("attnmlp", {}).get("response_model") == "attnmlp"
                                      and pr.get("no_such_adapter", {}).get("status") in (400, 404) and {"attn", "attnmlp"} <= set(ATTACH.get("v1_models") or []))
        ATTACH["adapter_name_used"] = bool(any(m.split("/")[-1] == "attnmlp" for m in MODEL_SEEN) or METRICS_SEEN["adapters_running"].get("attnmlp"))
    else:
        ATTACH["lora_loaded"] = None          # 로컬에서는 시험 불가(결과를 True 로 만들지 않는다)
        ATTACH["adapter_name_used"] = bool(any(m.split("/")[-1] == "attnmlp" for m in MODEL_SEEN)) if MODE == "ollama" else None
        ATTACH["note"] = "로컬 모드: 어댑터 부착은 시험할 수 없다. 이 기록의 lora_loaded 는 판정에 쓸 수 없다."
    OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    stage_end("H_attach", True, tasks=ATTACH["tasks"], lora_loaded=ATTACH["lora_loaded"], adapter_name_used=ATTACH["adapter_name_used"], harness_errors=ATTACH["harness_errors"])


# =====================  본 실행  =====================
if OUT_REC.exists():
    OUT_REC.unlink()
final_server = None
try:
    # ---- S0: 어댑터·플래그 없음 ----
    stage("S0_phase")
    if MODE == "vllm":
        server, s0_info, ok0 = start_server("S0", None, VLLM_LOG_S0)
        META["S0_server"] = s0_info
        if not ok0:
            finish("ABORT: S0 vLLM 기동 실패")
        flags0 = s0_info["lora_flag_counts"]
        if any(flags0.values()):
            finish(f"ABORT: S0 명령에 LoRA 플래그가 있음 {flags0} (S0 은 v10 채점과 같아야 한다)")
        BASE_ROOT, MODEL_NAME = server.base_url[: -len("/v1")], str(MODEL_PATH)
    elif MODE == "dryrun":
        CLOCK_SKEW[0] += FAKE_START_S
        MODEL_NAME = TARGET_MODEL_NAME
    probe = min_tokens_probe(MODEL_NAME)
    if ENFORCE and probe["verdict"] == "FAIL":      # 측정 A0 0개 상태에서 중단: 서버가 min_tokens/ignore_eos 를 적용하지 않으면 재생이 무효(스펙 재해석 금지: 보고)
        OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        finish(f"ABORT: min_tokens/ignore_eos 미적용 — 탐침 completion={probe['probe']['completion_tokens']} (기대 {probe['n']}), 대조 completion={probe['control']['completion_tokens']}, 측정 A0 요청 0개")
    D_A0 = run_arm("A0", "m", MODEL_NAME, TRACE_IDS)
    t1_a0 = TRACE_SEC.get(("A0", "m", TRACE_IDS[0]), 0.0)
    META["A0_seconds"] = round(D_A0, 1)
    run_rep0 = (not STOP[0]) and LB.guard_s0_repeat(TOTAL_LIMIT, elapsed(), D_A0, t1_a0)
    guard("S0_repeat_A0", run_rep0, d_a0_s=round(D_A0, 1), t_trace1_s=round(t1_a0, 1))
    if run_rep0:
        run_arm("A0", "r", MODEL_NAME, TRACE_IDS[:1])
    if MODE == "vllm":
        try:
            VLLM_LOG_S0.write_text(head_tail(server._read_captured_output(), 300), encoding="utf-8")
            server.stop()
        except Exception as e:  # noqa: BLE001
            print("S0 stop error", repr(e), flush=True)
        META["gpu_mem_after_S0_stop_mib"] = wait_gpu_free()
        stage("S0_stopped", gpu_mem_mib=META["gpu_mem_after_S0_stop_mib"])
        server = None
    elif MODE == "dryrun":
        CLOCK_SKEW[0] += 0
    stage_end("S0_phase", not STOP[0])

    # ---- S1: 어댑터 2개 마운트 ----
    if STOP[0]:
        finish("TIME LIMIT in S0 phase")
    stage("S1_phase")
    if MODE == "vllm":
        manifest = discover_adapters(str(STAGE_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
        META["S1_adapters_discovered"] = {k: dict(rank=a.rank, size_bytes=a.size_bytes, path=str(a.path)) for k, a in manifest.adapters.items()}
        if sorted(manifest.adapters) != ["attn", "attnmlp"] or any(a.rank != 16 for a in manifest.adapters.values()):
            finish(f"ABORT: discover_adapters 결과 이상 {META['S1_adapters_discovered']}")
        server, s1_info, ok1 = start_server("S1", manifest, VLLM_LOG_S1)
        META["S1_server"] = s1_info
        if not ok1:
            ATTACH.update(server_started=False, server_error=s1_info.get("error"), server_cmd=s1_info.get("vllm_cmd_str"), lora_flag_counts=s1_info.get("lora_flag_counts"))
            OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
            finish("ABORT: S1 vLLM 기동 실패(부착 실패) — vllm_server_S1.log 확인")
        fl = s1_info["lora_flag_counts"]
        cmd = s1_info["vllm_cmd"]
        max_loras = int(cmd[cmd.index("--max-loras") + 1]) if "--max-loras" in cmd else 0
        max_rank = int(cmd[cmd.index("--max-lora-rank") + 1]) if "--max-lora-rank" in cmd else 0
        if not (fl["--enable-lora"] == 1 and max_loras >= 2 and max_rank >= 16 and fl["--lora-modules"] == 1):
            finish(f"ABORT: S1 명령이 기대와 다름 flags={fl} max_loras={max_loras} max_rank={max_rank}")
        BASE_ROOT, MODEL_NAME = server.base_url[: -len("/v1")], str(MODEL_PATH)
    else:
        s1_info = {"vllm_cmd_str": f"({MODE} 모드: 서버 기동 없음)", "lora_flag_counts": {}}
        if MODE == "dryrun":
            CLOCK_SKEW[0] += FAKE_START_S
    final_server = server
    try:
        attach_check(server, s1_info)
    except BaseException as e:  # noqa: BLE001
        ATTACH["harness_errors"] += 1
        ATTACH["error"] = repr(e)[:500]
        OUT_ATTACH.write_text(json.dumps(ATTACH, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        stage("H_attach", error=repr(e), traceback=traceback.format_exc()[-3000:])

    # ---- A1 / A2 본 측정 (트레이스 k 가 짝수면 A1 먼저) ----
    arm_model = {"A1": "attn", "A2": "attnmlp"} if MODE == "vllm" else {"A1": MODEL_NAME, "A2": MODEL_NAME}
    stage("M_pairs")
    for arm in ("A1", "A2"):
        warmup(arm, "m", arm_model[arm], TRACE_IDS)
    seq = {"A1": 0, "A2": 0}
    done_pairs = []
    for k, tid in enumerate(TRACE_IDS):
        est = 2 * TRACE_SEC.get(("A0", "m", tid), 0.0)
        ok = LB.guard_pair(TOTAL_LIMIT, elapsed(), est)
        guard(f"pair_{tid}", ok, est_s=round(est, 1))
        if not ok or STOP[0]:
            break
        for arm in (("A1", "A2") if k % 2 == 0 else ("A2", "A1")):
            s, n = run_trace(arm, "m", arm_model[arm], tid, seq[arm])
            seq[arm] += n
            print(f"[{elapsed():7.1f}s]   {arm}-m {tid}: {s:.1f}s over {n} requests", flush=True)
        done_pairs.append(tid)
    META["pairs_done"] = done_pairs
    stage_end("M_pairs", len(done_pairs) == len(TRACE_IDS), done=done_pairs)

    # ---- 참고: S1-base, 반복 A1 (시간이 남을 때만; 부족하면 S1-base 부터 건너뜀) ----
    run_base = (not STOP[0]) and LB.guard_s1_base(TOTAL_LIMIT, elapsed(), D_A0, t1_a0)
    guard("S1_base", run_base, d_a0_s=round(D_A0, 1), t_trace1_s=round(t1_a0, 1))
    if run_base:
        run_arm("S1base", "m", MODEL_NAME, TRACE_IDS)
    t1_a1 = TRACE_SEC.get(("A1", "m", TRACE_IDS[0]), t1_a0)
    run_rep1 = (not STOP[0]) and LB.guard_s1_repeat(TOTAL_LIMIT, elapsed(), t1_a1)
    guard("S1_repeat_A1", run_rep1, t_trace1_s=round(t1_a1, 1))
    if run_rep1:
        run_arm("A1", "r", arm_model["A1"], TRACE_IDS[:1])
    stage_end("S1_phase", True)
finally:
    try:
        if final_server is not None:
            VLLM_LOG_S1.write_text(head_tail(final_server._read_captured_output(), 400), encoding="utf-8")
            final_server.stop()
        elif server is not None:
            server.stop()
    except Exception:  # noqa: BLE001
        pass
    flush_meta()

# =====================  (G) 요약  =====================
try:
    attach_obj = json.loads(OUT_ATTACH.read_text(encoding="utf-8")) if OUT_ATTACH.exists() else None
    S = current_summary(attach_obj)
    S["meta"] = dict(mode=MODE, comparable_to_competition=MODE == "vllm", guards=META["guards"], plan=PLAN, total_elapsed_s=round(elapsed(), 1), n_records=sum(1 for r in RECORDS if not r.get("warmup")),
                     versions=META.get("versions"), adapters=ADAPTER_REPORT or None)
    OUT_SUM.write_text(json.dumps(S, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    LS.print_report(S)
except Exception:  # noqa: BLE001
    META["summary_error"] = traceback.format_exc()[-3000:]
    print("summary error", META["summary_error"], flush=True)
META["final"] = "completed" if not STOP[0] else "completed(time limit hit)"
META["total_elapsed_s"] = round(elapsed(), 1)
META["outputs"] = sorted(str(p.relative_to(WORKING)) for p in WORKING.rglob("*") if p.is_file() and "src_lorabench" not in str(p))[:3000]
flush_meta()
print("DONE", META["total_elapsed_s"], "s", META["final"], flush=True)
