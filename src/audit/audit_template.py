# audit_sandbox : 공식 채점 샌드박스 감사 — Gemma 4 Developer Agent (kanban t_621917c8)
#
# 목적: Kaggle CPU 노트북(sandbox="subprocess", 대회 기본 wheels/)에서 공개 129과제를 {빈 패치, 정답 패치} x 2회
#       공식 swegemma verify_task 로 채점해 로컬 V3 판정과 비교한다(가짜 통과/가짜 실패). GPU·vLLM·에이전트 없음.
# 설치·경로 탐색·S0 진단은 abv2_v9v10 노트북과 같은 코드(find_input, wheel_guard, wheelhouse 설치)를 쓴다.
# 채점 설정은 abv2 의 EvalConfig 와 같다: sandbox=subprocess, wheels_dir=DATA_DIR/wheels(추가 휠 없음), tasks/snapshots 는 대회 입력 그대로,
#   build_submission_limits() 기본 limits. timeout_seconds 는 swegemma 기본값 300(번들에 묶이지 않는 채점기 기본).
# 출력: /kaggle/working/audit/{r1,r2}/{empty,gold}.jsonl, /kaggle/working/audit/run_meta.json (과제 ID·exit code·오류 한 줄만; 대회 데이터 없음)
# 시간 가드: 10.5h 안에서 스스로 멈춘다(새 검증은 10.5h - 20분 이후 시작 안 함, 검증 1건 상한 20분).
# 인터넷: 사용 안 함(enable_internet=false). 패키지는 대회 wheelhouse.
import asyncio
import datetime
import glob
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

T0 = time.time()
DRYRUN = os.environ.get("AUDIT_DRYRUN") == "1"   # 로컬 구성 검증용: 가짜 /kaggle/input, wheel 설치 없음, 가짜 채점

EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__

INPUT_ROOT = os.environ.get("AUDIT_INPUT_ROOT", "/kaggle/input")
WORKING = Path(os.environ.get("AUDIT_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
SRC_DIR = WORKING / "src_audit"
SRC_DIR.mkdir(parents=True, exist_ok=True)
(SRC_DIR / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
(SRC_DIR / "audit_lib.py").write_text(EMBED_LIB, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import inputs as P  # noqa: E402  (경로 탐색·S0 트리·휠 가드)
import audit_lib as L  # noqa: E402  (회차 실행기·기록 행)

OUT = WORKING / "audit"
OUT.mkdir(parents=True, exist_ok=True)
META_PATH = OUT / "run_meta.json"
META = {
    "notebook": "audit_sandbox", "dryrun": DRYRUN, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "limits_s": {"total": L.TOTAL_LIMIT_S, "job_cap": L.JOB_CAP_S, "launch_deadline": L.launch_deadline()},
    "rounds": list(L.ROUNDS), "conditions": list(L.CONDS), "stages": {}, "round_stats": {},
    "note": "결과 파일에는 과제 ID, resolved, exit code, 오류 한 줄(500자)만 있다. 대회 데이터 없음.",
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


def pkg_ver(name):
    try:
        from importlib.metadata import version
        return version(name)
    except Exception as e:  # noqa: BLE001
        return f"NOT_FOUND({type(e).__name__})"


def wheels_key(wheels_dir):
    """sorted (파일명 + 파일 sha256) 이어붙인 문자열의 sha256[:12] 와 휠 개수 (src/control_grade.py 와 같은 정의)."""
    parts = []
    for w in sorted(Path(wheels_dir).glob("*.whl"), key=lambda p: p.name):
        h = hashlib.sha256()
        with open(w, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        parts.append(f"{w.name}{h.hexdigest()}")
    return hashlib.sha256("".join(parts).encode()).hexdigest()[:12], len(parts)


# =====================  S0 진단 (설치 전)  =====================
stage("S0_diag", input_root=INPUT_ROOT)
S0 = {}
try:
    tree_lines, tree_info = P.diag_tree(INPUT_ROOT, max_depth=4, max_names=10, max_lines=2000, deadline_s=8.0)
    S0["input_tree"], S0["input_tree_info"] = tree_lines, tree_info
    print("S0_diag input tree (depth<=4, <=10 names/dir):\n" + "\n".join(tree_lines), flush=True)
except BaseException as e:  # noqa: BLE001
    S0["input_tree_error"] = repr(e)
S0["python_full"] = sys.version
S0["kaggle_env_keys"] = sorted(k for k in os.environ if k.startswith("KAGGLE_"))
S0["cpu_count"] = os.cpu_count()
META["S0_diag"] = S0
stage_end("S0_diag", True, tree_lines=len(S0.get("input_tree", [])), cpu_count=S0["cpu_count"])

# 입력 경로 2종 (wheelhouse, data_dir): primary -> alt -> glob
RESOLVED = {k: P.find_input(k, INPUT_ROOT) for k in ("wheelhouse", "data_dir")}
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
DATA_DIR = Path(os.environ["AUDIT_DATA_DIR"]) if (DRYRUN and os.environ.get("AUDIT_DATA_DIR")) else Path(RESOLVED["data_dir"]["path"])

# =====================  (A) 환경 (abv2 와 같은 wheelhouse 설치)  =====================
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["TRANSFORMERS_NO_TF"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"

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
    t_inst = time.time()
    subprocess.run(P.build_pip_cmd(["install", "-q", "--no-deps", "--force-reinstall", *wheels], sys.executable), check=True)
    importlib.invalidate_caches()
    META["pip_install_seconds"] = round(time.time() - t_inst, 1)

versions = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk")}
META["versions"], META["python"], META["cpu_count"] = versions, sys.version, os.cpu_count()
CONCURRENCY = L.pick_concurrency(os.cpu_count())
META["concurrency"] = CONCURRENCY
stage("A_env", versions=versions, cpu_count=os.cpu_count(), concurrency=CONCURRENCY)

# =====================  (C) 채점 구성  =====================
from swegemma.config import EvalConfig  # noqa: E402
from swegemma.deduplication import resolve_task_snapshot_paths  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.harness.verification import verify_task  # noqa: E402
from swegemma.models import load_tasks  # noqa: E402
from adk_submission import ModelRegistry  # noqa: E402  (swegemma 0.2.11 에는 setup_gemma_model_registry 가 없다; 채점은 모델을 쓰지 않는다)

WHEELS_DIR = DATA_DIR / "wheels"   # 대회 기본 휠. 추가 휠 없음.
t_wk = time.time()
WKEY, N_WHEELS = wheels_key(WHEELS_DIR)
META["wheels_key"], META["wheels_count"], META["wheels_dir"] = WKEY, N_WHEELS, str(WHEELS_DIR)
META["wheels_key_seconds"] = round(time.time() - t_wk, 1)
SUB_DIR = DATA_DIR / "sample_submission"
if not SUB_DIR.is_dir():
    SUB_DIR = WORKING / "audit_empty_submission"   # verify_task 는 제출 폴더를 읽지 않는다
    SUB_DIR.mkdir(parents=True, exist_ok=True)
CFG = EvalConfig(
    tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=WORKING / "swegemma_results",
    submission_dir=SUB_DIR, models=ModelRegistry(), sandbox="subprocess", wheels_dir=WHEELS_DIR,
    concurrency=CONCURRENCY, display_mode="quiet",
)   # limits / generation_constraints 는 EvalConfig 가 build_submission_limits() 기본값을 채운다(abv2 와 같은 값)
EV = Evaluator(CFG)
META["applied_settings"] = {"sandbox": CFG.sandbox, "wheels_dir": str(CFG.wheels_dir), "command_timeout_seconds": CFG.harness.command_timeout_seconds,
                            "concurrency": CFG.concurrency, "evaluator_sandbox": type(EV.docker).__name__}
ALL_TASKS = load_tasks(DATA_DIR / "tasks.jsonl")
TASKS = sorted(ALL_TASKS, key=lambda t: t.instance_id)
if DRYRUN:
    TASKS = TASKS[: int(os.environ.get("AUDIT_DRYRUN_N", "2"))]
BY_ID = {t.instance_id: t for t in TASKS}
META["n_tasks"], META["expected_jobs"] = len(TASKS), len(TASKS) * len(L.CONDS) * len(L.ROUNDS)
stage("C_plan", n_tasks=len(TASKS), expected_jobs=META["expected_jobs"], applied=META["applied_settings"], wheels_key=WKEY, wheels_count=N_WHEELS)


async def grade_real(iid, cond):
    """src/control_grade.py grade_one 과 같은 호출(공식 verify_task). 출력은 버린다(오류 한 줄만 기록)."""
    task = BY_ID[iid]
    snap, base_snap, patch_path = resolve_task_snapshot_paths(CFG.snapshots_dir, task.instance_id, task.repo)
    agent_patch = "" if cond == "empty" else task.patch
    start = time.perf_counter()
    if not snap.exists():
        return L.make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.perf_counter() - start,
                          harness_error=True, error=f"Snapshot file not found: {snap}")
    try:
        res = await verify_task(EV.docker, CFG, task, snap, base_snapshot_path=base_snap, patch_path=patch_path,
                                agent_patch=agent_patch, start_time=start)
        err = res.error
        return L.make_row(instance_id=iid, resolved=res.resolved, test_exit_code=res.test_exit_code,
                          duration_s=time.perf_counter() - start, harness_error=bool(err) and str(err).startswith("Evaluation error"), error=err)
    except Exception as e:  # noqa: BLE001  (ContainerSetupError 등은 verify_task 밖으로 나온다)
        return L.make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.perf_counter() - start,
                          harness_error=True, error=f"{type(e).__name__}: {e}")


async def grade_fake(iid, cond):
    """DRYRUN 전용: 서버·샌드박스 없이 결정적 가짜 결과."""
    await asyncio.sleep(0.01)
    h = int(hashlib.sha256((iid + cond).encode()).hexdigest(), 16)
    resolved = (cond == "gold") or (h % 5 == 0)
    return L.make_row(instance_id=iid, resolved=resolved, test_exit_code=0 if resolved else 1, duration_s=0.01 + h % 3, harness_error=False, error=None)


def on_row(rnd, cond, row):
    print(f"[{elapsed():7.1f}s] {rnd} {cond} {row['instance_id']} resolved={row['resolved']} exit={row['test_exit_code']} {row['duration_s']}s he={row['harness_error']}", flush=True)


# =====================  채점 루프: 회차 r1 -> r2  =====================
grade = grade_fake if DRYRUN else grade_real
try:
    for rnd in L.ROUNDS:
        stage(f"E_{rnd}", n_jobs=len(TASKS) * len(L.CONDS))
        st = asyncio.run(L.run_round(rnd, [t.instance_id for t in TASKS], grade, OUT, CONCURRENCY, elapsed, on_row=on_row))
        META["round_stats"][rnd] = st
        stage_end(f"E_{rnd}", True, **st)
finally:
    try:
        EV.docker.cleanup_all()
    except Exception:  # noqa: BLE001
        pass
    flush_meta()

# =====================  (G) 마무리  =====================
done = {}
for rnd in L.ROUNDS:
    for cond in L.CONDS:
        p = OUT / rnd / f"{cond}.jsonl"
        done[f"{rnd}/{cond}"] = sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()) if p.exists() else 0
META["rows_done"], META["rows_done_total"] = done, sum(done.values())
META["final"] = "completed" if META["rows_done_total"] == META["expected_jobs"] else f"partial {META['rows_done_total']}/{META['expected_jobs']}"
META["total_elapsed_s"] = round(elapsed(), 1)
flush_meta()
print("DONE", META["total_elapsed_s"], "s", META["final"], flush=True)
