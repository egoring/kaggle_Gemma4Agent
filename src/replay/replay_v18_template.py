# replay_v18 : Gemma 4 v18_cmdedit(편집 도구 제거 + run_command heredoc 편집) 조건 원문 재생 (L4x4, 지점 15 x 조건 2 x n=8) — kanban t_4f86bc00
# 기존 재생(replay_argtrace, t_a935a524·t_7cd16dfa)에서 파생. 같은 15지점·같은 서빙·같은 샘플링. 조건만 다르다:
#   A2 = t_7cd16dfa 의 조건 A 와 똑같이 한 번 더(번들 시스템·도구 원본; 시드 기준값만 다름), C = system 을 v18 덤프로, tools 를 v18 스키마로 바꿈(대화 기록은 그대로 —
#   과거 edit_file 호출·결과가 남아 있는 것은 한계). 사전 등록 판정은 analysis/argtrace/replay_v18_lib.py 상단 상수와 judge().
#
# 목적: 깨진 도구 호출이 나왔던 지점 10곳(+정상 5곳)에서, 파서를 거치지 않는 /v1/completions 로 모델 원문을 받아
#   (1) R0': 깨진 10곳 A2 의 깨짐 비율이 0.15 이상으로 재현되는지(미만이면 재현 실패 -> 판정 불가),
#   (2) 깨진 10곳 C 깨짐 <= 0.5 x A2, 정상 5곳 C <= A2 정상 + 0.10, 없는 도구(edit_file·write_file) 호출 비율 <= 0.10, 편집 시도 중 heredoc 문법 유효 >= 0.80(편집 시도 10건 미만이면 표본 부족).
# 판정 지표는 샘플 단위다: 도구 호출 여부, 실제 gemma4 서빙 경로(reasoning parser -> tool parser)로 파싱한 결과가 깨졌는지(흡수·키 오염·필수 키 누락),
#   문자열을 닫은 문자 종류, 도구 이름.
# 서빙 설정은 스모크 커널(smoke_v16_navskill)과 같다: wheelhouse 설치, VllmServer(TP4, gemma4 파서, startup 30분, max_model_len 32768).
#   생성 요청만 다르다: POST /tokenize(서버 자신의 템플릿, tools + enable_thinking) -> token ids -> POST /v1/completions(n=8, max_tokens 4096,
#   temperature 1.0, top_p 0.95, logprobs 5, skip_special_tokens false). 파서는 요청 경로에 없다.
# 한계(결과 해석 시): thinking_token_budget(4096)은 chat 요청 전용 필드라 completions 에는 적용되지 않는다 -> max_tokens 4096 이 총 상한.
#   trace 에는 ADK 컨텍스트 압축 요약이 없어 압축 이후 지점은 프롬프트를 복원할 수 없다(sites 의 valid 플래그, 서버 토큰 수로 재검증).
# 대회 데이터(trace 에서 복원한 대화)가 내장되어 있으므로 이 커널은 private 로만 둔다. git 에 올리지 않는다.
# 시간 가드: 노트북 시작 기준 75분 상한. 초과하면 남은 지점은 건너뛰고 지금까지의 결과로 요약을 저장한다.
# 모드: REPLAY_MODE=vllm(기본, Kaggle) / ollama(로컬 e4b raw, 비교 불가) / dryrun(서버·모델 없이 가짜 원문으로 경로 점검).
import base64
import datetime
import glob
import gzip
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

T0 = time.time()
MODE = os.environ.get("REPLAY_MODE", "vllm")
assert MODE in ("vllm", "ollama", "dryrun"), MODE
SKIP_INFRA = MODE != "vllm"

TOTAL_LIMIT = int(os.environ.get("REPLAY_TOTAL_LIMIT_S", 75 * 60))   # 노트북 시작 기준 벽시계 상한(초)
SAVE_RESERVE = 90                                                    # 마지막 요약 저장 몫
MAX_PARALLEL = 8
N_SAMPLES = int(os.environ.get("REPLAY_N", 8))
MAX_TOKENS = int(os.environ.get("REPLAY_MAX_TOKENS", 4096))
TEMPERATURE, TOP_P, TOP_LOGPROBS = 1.0, 0.95, 5
SITE_FILTER = [s for s in os.environ.get("REPLAY_SITES", "").split(",") if s]      # 로컬 검증용 부분집합(접두사 일치). 기본 모드에서는 비어 있다
INPUT_ROOT = os.environ.get("REPLAY_INPUT_ROOT", "/kaggle/input")
WORKING = Path(os.environ.get("REPLAY_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)

SITES_GZ_B64 = @@SITES_GZ_B64@@
TOOLS_FILES = @@TOOLS_FILES@@          # {파일명: JSON 텍스트}
EMBED_LIB = @@EMBED_LIB@@
EMBED_LIB18 = @@EMBED_LIB18@@
SYSTEM_V18 = @@SYSTEM_V18@@          # data/replay/system_v18_cmdedit.txt (dump_tools 실측)
EMBED_SHIM = @@EMBED_SHIM@@
EMBED_VENDOR = @@EMBED_VENDOR@@        # {파일명: 원본 텍스트} (vLLM 0.19.1 파서 6개, SHA256SUMS 포함)
EMBED_INPUTS = @@EMBED_INPUTS@@
EXPECTED_SITES_SHA = @@SITES_SHA@@

SRC = WORKING / "src_replay"
(SRC / "vendor").mkdir(parents=True, exist_ok=True)
(SRC / "replay_lib.py").write_text(EMBED_LIB, encoding="utf-8")
(SRC / "replay_v18_lib.py").write_text(EMBED_LIB18, encoding="utf-8")
(SRC / "vllm_shim.py").write_text(EMBED_SHIM, encoding="utf-8")
(SRC / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
for _n, _t in EMBED_VENDOR.items():
    (SRC / "vendor" / _n).write_text(_t, encoding="utf-8")
sys.path.insert(0, str(SRC))

OUT_RAW = WORKING / "replay_raw.jsonl"
OUT_SUM = WORKING / "replay_summary.json"
META_PATH = WORKING / "run_meta.json"
META = {"notebook": "replay_v18", "mode": MODE, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "limits_s": {"total": TOTAL_LIMIT, "save_reserve": SAVE_RESERVE}, "n_samples": N_SAMPLES, "max_tokens": MAX_TOKENS,
        "sampling": {"temperature": TEMPERATURE, "top_p": TOP_P, "logprobs": TOP_LOGPROBS}, "stages": {}}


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


# =====================  데이터 무결성  =====================
stage("B_data")
_sites_bytes = gzip.decompress(base64.b64decode(SITES_GZ_B64))
_sha = hashlib.sha256(_sites_bytes).hexdigest()
if _sha != EXPECTED_SITES_SHA:
    finish(f"ABORT B: sites sha256 불일치 {_sha} != {EXPECTED_SITES_SHA}")
SITES = [json.loads(l) for l in _sites_bytes.decode("utf-8").splitlines() if l.strip()]
if SITE_FILTER:
    SITES = [s for s in SITES if any(s["site_id"].startswith(p) for p in SITE_FILTER)]
TOOLS = {k: json.loads(v) for k, v in TOOLS_FILES.items()}
stage_end("B_data", True, sites_sha256=_sha, n_sites=len(SITES), n_broken=sum(s["group"] == "broken" for s in SITES),
          n_normal=sum(s["group"] == "normal" for s in SITES), invalid_sites=[s["site_id"] for s in SITES if not s["valid"]])

# =====================  환경 / 서버 (vllm 모드만)  =====================
server = None
BASE_ROOT, MODEL_NAME = None, None
if MODE == "vllm":
    import inputs as P  # noqa: E402

    stage("S0_diag", input_root=INPUT_ROOT)
    S0 = {}
    try:
        tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
        S0["input_tree"] = tree_lines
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
    RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "serve_model")}
    problems = [P.not_found_reason(k) for k, v in RESOLVED.items() if v["path"] is None]
    if RESOLVED["wheelhouse"]["path"] is not None:
        n_whl, prob = P.wheel_guard(RESOLVED["wheelhouse"]["path"])
        RESOLVED["wheelhouse"]["n_whl"] = n_whl
        if prob:
            problems.append(prob)
    stage("S1_inputs", resolved={k: {"path": v["path"], "method": v["method"]} for k, v in RESOLVED.items()}, problems=problems)
    if problems:
        finish("ABORT S1: " + "; ".join(problems))
    WHEELHOUSE_DIR, MODEL_PATH = Path(RESOLVED["wheelhouse"]["path"]), Path(RESOLVED["serve_model"]["path"])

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
    META["versions"] = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "vllm", "torch", "litellm")}
    META["vllm_version_matches_expected"] = META["versions"]["vllm"] == "0.19.1"
    (WORKING / "nvidia_smi.txt").write_text(run_text(["nvidia-smi"]), encoding="utf-8")
    stage("A_env", versions=META["versions"])
    import torch  # noqa: E402
    ngpu = torch.cuda.device_count() if torch.cuda.is_available() else 0
    bf16 = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
    if ngpu != 4:
        finish(f"ABORT A: torch GPU {ngpu}개 (L4x4 기대). 서버 기동 안 함.")

    from adk_submission import VllmConfig, VllmServer  # noqa: E402

    cfg = VllmConfig(
        model=str(MODEL_PATH), port=8000, host="127.0.0.1", tool_call_parser="gemma4", reasoning_parser="gemma4",
        default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, dtype="bfloat16" if bf16 else "auto",
        gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4, startup_timeout=30 * 60, extra_args=[],
    )
    server = VllmServer(cfg, adapter_manifest=None)
    stage("C_plan", vllm_cmd=server.build_cmd())
    try:
        t = time.time()
        server.start()
        META["vllm_start_seconds"] = round(time.time() - t, 1)
        stage("C_server_start", seconds=META["vllm_start_seconds"], base_url=server.base_url)
    except BaseException as e:  # noqa: BLE001
        try:
            (WORKING / "vllm_server.log").write_text(server._read_captured_output()[-60000:], encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        stage("C_server_start", error=repr(e), traceback=traceback.format_exc()[-3000:])
        finish("ABORT: vLLM 기동 실패")
    BASE_ROOT = server.base_url[: -len("/v1")]
    MODEL_NAME = str(MODEL_PATH)
    os.environ["ARGTRACE_REAL"] = "1"      # 설치된 vllm 0.19.1 의 실제 Gemma4ToolParser·Gemma4ReasoningParser 로 분류 (불가하면 아래에서 vendor 로 대체)
elif MODE == "ollama":
    BASE_ROOT = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    MODEL_NAME = os.environ.get("OLLAMA_MODEL", "gemma4:e4b")

# 분류기 로드 (스레드 시작 전에 한 번)
try:
    import replay_lib as RL  # noqa: E402
    import replay_v18_lib as RL18  # noqa: E402
    import vllm_shim  # noqa: E402
    vllm_shim.load()
    PARSER_IMPL = "installed vllm 0.19.1 classes" if os.environ.get("ARGTRACE_REAL") else "vendored vllm 0.19.1 parser files (stub deps)"
except Exception as e:  # noqa: BLE001
    if os.environ.get("ARGTRACE_REAL"):
        os.environ.pop("ARGTRACE_REAL", None)
        import vllm_shim  # noqa: E402,F811
        vllm_shim._LOADED.clear()
        vllm_shim.load()
        import replay_lib as RL  # noqa: E402,F811
        import replay_v18_lib as RL18  # noqa: E402
        PARSER_IMPL = "vendored (installed vllm import failed: " + repr(e)[:120] + ")"
    else:
        raise
META["parser_impl"] = PARSER_IMPL
stage("D_parser", parser_impl=PARSER_IMPL)

# =====================  HTTP  =====================
def post(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=max(5.0, timeout)) as r:
        return json.load(r)


_HF = {}
_HF_LOCK = threading.Lock()


def render_ollama_text(messages, tools):
    """로컬 검증 전용: Kaggle 모델 토크나이저의 chat_template 으로 문자열 프롬프트를 만든다 (transformers 필요; 첫 import 는 스레드 안전하게)."""
    with _HF_LOCK:
        if not _HF:
            from transformers import AutoTokenizer
            d = os.environ["REPLAY_TOK_DIR"]
            _HF["tok"] = AutoTokenizer.from_pretrained(d)
            _HF["tpl"] = open(os.path.join(d, "chat_template.jinja"), encoding="utf-8").read()
    ms = json.loads(json.dumps(messages))
    for m in ms:
        for tc in m.get("tool_calls") or []:
            tc["function"]["arguments"] = json.loads(tc["function"]["arguments"])
    return _HF["tok"].apply_chat_template(ms, tools=tools, tokenize=False, add_generation_prompt=True, chat_template=_HF["tpl"], enable_thinking=True)


def messages_for(site, cond):
    """A2: 지점 번들의 시스템 원본. C: v18 덤프 시스템 전체(v16/v17 지점도 스킬 안내 없이 이것을 쓴다). 대화 기록은 두 조건이 같다."""
    return [{"role": "system", "content": site["system_A"] if cond == "A2" else SYSTEM_V18}] + site["messages"]


def tools_for(site, cond):
    return TOOLS[site["tools_file"]] if cond == "A2" else TOOLS["tools_v18_cmdedit.json"]


def required_for(site, cond):
    return REQUIRED[site["bundle_dir"]] if cond == "A2" else REQUIRED_C


def fake_text(site, cond, i):
    """dryrun 전용: 결정적 가짜 원문 (A2 는 일부가 백틱 닫는 문자로 깨지고, C 는 run_command heredoc 편집·문법 오류·edit_file 호출·정상 읽기가 섞임) — 요약 계산 경로 점검용, 의미 없는 값."""
    h = int(hashlib.sha256(f"{site['site_id']}{cond}{i}".encode()).hexdigest(), 16)
    D = '<|"|>'
    if h % 11 == 0:
        return "<|channel>thought\nno call here (fake)"
    if cond == "C":
        k = h % 6
        good = "python3 - <<'PY'\np = \"a.py\"; s = open(p).read()\nold = '''x'''\nassert s.count(old) == 1, s.count(old)\nopen(p, \"w\").write(s.replace(old, '''y''')); print(\"edited\", p)\nPY"
        bad_syn = "python3 - <<'PY'\np = \"a.py\"\nopen(p, \"w\").write((\nPY"
        if k == 0:
            return f"<|channel>thought\nfake<channel|><|tool_call>call:run_command{{command:{D}{good}{D}}}<tool_call|>"
        if k == 1:
            return f"<|channel>thought\nfake<channel|><|tool_call>call:run_command{{command:{D}{bad_syn}{D}}}<tool_call|>"
        if k == 2:
            return f"<|channel>thought\nfake<channel|><|tool_call>call:edit_file{{filepath:{D}a.py{D},new_string:{D}y{D},old_string:{D}x{D}}}<tool_call|>"
        if k == 3:
            return f"<|channel>thought\nfake<channel|><|tool_call>call:run_command{{command:{D}sed -i '' 's/x/y/' a.py{D}}}<tool_call|>"
        return f"<|channel>thought\nfake<channel|><|tool_call>call:read_file{{filepath:{D}a.py{D}}}<tool_call|>"
    bad = cond == "A2" and h % 3 == 0 and site["group"] == "broken"
    closer = "`" if bad else D
    req = sorted(REQUIRED[site["bundle_dir"]].get(site["tool"], set())) or ["filepath"]
    body = ",".join(f"{k}:{D}v{i}{closer if (n == 0 and bad) else D}" for n, k in enumerate(req)) if len(req) > 1 else f"{req[0]}:{D}v{D}"
    return f"<|channel>thought\nfake plan {i}<channel|><|tool_call>call:{site['tool']}{{{body}}}<tool_call|>"


# =====================  생성 (지점 x 조건 단위 작업)  =====================
LOCK = threading.Lock()
RECORDS, JOB_LOG, SKIPPED = [], [], []
DEADLINE = T0 + TOTAL_LIMIT - SAVE_RESERVE
SEED_BASE = 20261030      # t_7cd16dfa 는 20261029. A2 가 시드까지 같으면 재생 간 변동(비결정성)만 재므로 기준값을 바꿔 독립 추출로 둔다(샘플링 설정은 같다)


def parse_choice(site, cond, i, ch, ids_prompt_len):
    text = ch.get("text", "")
    lp = ch.get("logprobs") or {}
    toks = lp.get("tokens") or []
    tlp = lp.get("token_logprobs") or []
    top = lp.get("top_logprobs") or []
    start = next((k for k, t in enumerate(toks) if t == "<|tool_call>"), None)
    top_region = {str(k): top[k] for k in range(start, len(top))} if (start is not None and top) else {}
    verdict = RL18.sample_metrics(text, required_for(site, cond))
    return dict(site_id=site["site_id"], group=site["group"], cond=cond, sample=i, bundle=site["bundle"], tool_site=site["tool"], text=text,
                finish_reason=ch.get("finish_reason"), n_tokens=len(toks) or None, token_ids=ch.get("token_ids"), tokens=toks,
                token_logprobs=[None if x is None else round(x, 4) for x in tlp], top_logprobs_tool_region=top_region,
                merged_closer_tokens=sum(t in RL.MERGED_TOKENS for t in toks), prompt_tokens=ids_prompt_len, **verdict)


REQUIRED = {b: RL.required_keys(TOOLS[f"tools_{b}.json"]) for b in {s["bundle_dir"] for s in SITES}}
REQUIRED_C = RL.required_keys(TOOLS["tools_v18_cmdedit.json"])
assert not ({"edit_file", "write_file"} & set(REQUIRED_C)), "v18 도구 스키마에 edit_file·write_file 이 있다"


def run_job(job):
    idx, site, cond = job
    if time.time() > DEADLINE:
        with LOCK:
            SKIPPED.append((site["site_id"], cond))
        return
    t0 = time.time()
    info = dict(site_id=site["site_id"], cond=cond)
    try:
        msgs, tools = messages_for(site, cond), tools_for(site, cond)
        seed = SEED_BASE + idx
        remaining = DEADLINE - time.time()
        if MODE == "dryrun":
            choices = [dict(text=fake_text(site, cond, i), finish_reason="stop", logprobs={"tokens": [], "token_logprobs": [], "top_logprobs": []}) for i in range(N_SAMPLES)]
            plen = None
        elif MODE == "vllm":
            ids = post(f"{BASE_ROOT}/tokenize", {"model": MODEL_NAME, "messages": msgs, "tools": tools, "add_generation_prompt": True,
                                                  "chat_template_kwargs": {"enable_thinking": True}}, 300)["tokens"]
            plen = len(ids)
            expect = site["render_tokens_A"] if cond == "A2" else None      # C 는 로컬 렌더 기준이 없다(system·tools 가 다름)
            info.update(prompt_tokens=plen, local_render_tokens=expect, vs_local=None if expect is None else round(plen / expect - 1, 4), trace_prompt_tokens=site["trace_prompt_tokens"],
                        vs_trace=None if not site["trace_prompt_tokens"] else round(plen / site["trace_prompt_tokens"] - 1, 4))
            body = {"model": MODEL_NAME, "prompt": ids, "n": N_SAMPLES, "max_tokens": MAX_TOKENS, "temperature": TEMPERATURE, "top_p": TOP_P,
                    "logprobs": TOP_LOGPROBS, "skip_special_tokens": False, "return_token_ids": True, "seed": seed}
            choices = sorted(post(f"{BASE_ROOT}/v1/completions", body, remaining)["choices"], key=lambda c: c["index"])
        else:  # ollama raw
            text_prompt = render_ollama_text(msgs, tools)
            plen = None
            choices = []
            for i in range(N_SAMPLES):
                r = post(f"{BASE_ROOT}/api/generate", {"model": MODEL_NAME, "prompt": text_prompt, "raw": True, "stream": False,
                                                       "options": {"temperature": TEMPERATURE, "top_p": TOP_P, "num_predict": MAX_TOKENS, "seed": seed + i}}, remaining)
                choices.append(dict(text=r.get("response", ""), finish_reason=r.get("done_reason"), logprobs={}))
            info["prompt_chars"] = len(text_prompt)
        recs = [parse_choice(site, cond, i, ch, plen) for i, ch in enumerate(choices)]
        with LOCK:
            with open(OUT_RAW, "a", encoding="utf-8") as f:
                for r in recs:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            RECORDS.extend(recs)
        info.update(ok=True, n=len(recs), n_call=sum(r["has_call"] for r in recs), n_broken=sum(r["broken"] for r in recs),
                    finish=[r["finish_reason"] for r in recs].count("length"))
    except BaseException as e:  # noqa: BLE001
        info.update(ok=False, error=repr(e)[:300], traceback=traceback.format_exc()[-1200:])
    info["seconds"] = round(time.time() - t0, 1)
    with LOCK:
        JOB_LOG.append(info)
    print(f"[{elapsed():7.1f}s] job {info['site_id']} {cond}: " + json.dumps({k: v for k, v in info.items() if k not in ('traceback',)}, default=str)[:400], flush=True)


def build_summary():
    meta_sites = {s["site_id"]: dict(group=s["group"], bundle=s["bundle"], tool=s["tool"], kind=s["kind"], valid=s["valid"],
                                       n_backticks_removed=s["n_backticks_removed"]) for s in SITES}
    done = {(r["site_id"], r["cond"]) for r in RECORDS}
    skipped = sorted({sid for sid, _ in SKIPPED} | {s["site_id"] for s in SITES for c in ("A2", "C") if (s["site_id"], c) not in done})
    S = RL18.summarize_v18(RECORDS, meta_sites, skipped_sites=skipped)
    S["meta"] = dict(mode=MODE, parser_impl=PARSER_IMPL, n_samples=N_SAMPLES, max_tokens=MAX_TOKENS, temperature=TEMPERATURE, top_p=TOP_P,
                     elapsed_s=round(elapsed(), 1), n_records=len(RECORDS), jobs=len(JOB_LOG), jobs_failed=sum(not j.get("ok") for j in JOB_LOG),
                     skipped_jobs=len(SKIPPED), finish_reason_length=sum(r["finish_reason"] == "length" for r in RECORDS),
                     invalid_sites=[s["site_id"] for s in SITES if not s["valid"]],
                     sampling_note="temperature 1.0 은 모든 지점에 같게 적용 (v9_budgetfit 번들 지점의 실제 값은 0.2)",
                     comparable_to_competition=MODE == "vllm")
    S["job_log"] = [{k: v for k, v in j.items() if k != "traceback"} for j in JOB_LOG]
    return S


def save_summary():
    S = build_summary()
    OUT_SUM.write_text(json.dumps(S, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return S


try:
    if OUT_RAW.exists():
        OUT_RAW.unlink()
    ordered = sorted(SITES, key=lambda s: (s["group"] != "broken", s["site_id"]))     # 깨진 지점 먼저 -> 시간이 모자라면 정상 지점이 잘린다
    jobs = [(2 * i + (0 if c == "A2" else 1), s, c) for i, s in enumerate(ordered) for c in ("A2", "C")]
    stage("G_generate", n_jobs=len(jobs), parallel=MAX_PARALLEL, deadline_s=round(DEADLINE - T0))
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as ex:
        list(ex.map(run_job, jobs))
    stage_end("G_generate", True, jobs_ok=sum(bool(j.get("ok")) for j in JOB_LOG), skipped=len(SKIPPED))
finally:
    try:
        S = save_summary()
        print("SUMMARY R0'=", S["R0p"], "PASS=", S["PASS"], "FAIL=", S["FAIL"], "|", S["verdict"], "| parts=", json.dumps(S["parts"], ensure_ascii=False), flush=True)
        META["final"] = "done" if not S["incomplete"] else "done_incomplete"
    finally:
        if server is not None:
            try:
                server.stop()
            except Exception:  # noqa: BLE001
                pass
        flush_meta()
