# audit_cause : 샌드박스 차이 원인 확인 — Gemma 4 Developer Agent (kanban t_9ad31838)
#
# 목적: 감사(t_621917c8)에서 Kaggle subprocess 샌드박스와 로컬 Docker 판정이 갈린 과제 집합 S 를 Kaggle CPU 에서 다시 채점하고
#       (A) 감사와 같은 기본 설정, (B) SubprocessManager(system_site_packages=False) 를 Evaluator 에 주입한 설정으로 비교한다.
#       가설: Kaggle 샌드박스가 노트북 호스트 site-packages 를 상속해 대회 기본 휠의 결함을 가린다.
# 덤프: 샌드박스 1개의 venv/pyvenv.cfg, _host_env.pth, python sys.version/sys.path, pip list(샌드박스·호스트), 모듈 7종 __file__/버전.
#       그리고 채점 중인 각 과제 샌드박스가 정리되기 직전에 같은 모듈 프로브를 실행해 probes.jsonl 에 한 줄씩 남긴다.
# 채점: 공식 verify_task (audit_sandbox 와 같은 호출). 하네스 소스는 수정하지 않는다. B 는 EV.docker 에 새 SubprocessManager 를 주입한다.
# 출력: /kaggle/working/audit/{A,B}/{empty,gold}.jsonl (audit 키 + cond + test_tail[마지막 40줄]), probes.jsonl, dump_env.json, run_meta.json
#       test_tail 은 테스트 코드 조각을 포함할 수 있다 -> private 커널 출력에만 둔다.
# 시간 가드: 10.5h. 인터넷: 사용 안 함. 패키지는 대회 wheelhouse.
import asyncio
import contextvars
import datetime
import glob
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

T0 = time.time()
DRYRUN = os.environ.get("AUDIT_DRYRUN") == "1"   # 로컬 구성 검증용: 가짜 /kaggle/input, wheel 설치 없음, 가짜 채점(샌드박스 덤프·프로브는 진짜)

EMBED_INPUTS = __SRC_INPUTS__
EMBED_LIB = __SRC_LIB__
EMBED_CAUSE = __SRC_CAUSE__
S_IDS = __S_IDS__   # 대상 과제 집합 S (configs/audit_cause_S.txt, 판정 규칙대로 결과 보기 전에 고정)

INPUT_ROOT = os.environ.get("AUDIT_INPUT_ROOT", "/kaggle/input")
WORKING = Path(os.environ.get("AUDIT_WORKDIR", "/kaggle/working"))
WORKING.mkdir(parents=True, exist_ok=True)
SRC_DIR = WORKING / "src_audit"
SRC_DIR.mkdir(parents=True, exist_ok=True)
(SRC_DIR / "inputs.py").write_text(EMBED_INPUTS, encoding="utf-8")
(SRC_DIR / "audit_lib.py").write_text(EMBED_LIB, encoding="utf-8")
(SRC_DIR / "cause_lib.py").write_text(EMBED_CAUSE, encoding="utf-8")
sys.path.insert(0, str(SRC_DIR))
import inputs as P  # noqa: E402
import audit_lib as L  # noqa: E402
import cause_lib as C  # noqa: E402

TAGS = ("A", "B")   # A = 감사와 같은 기본(system_site_packages=True), B = system_site_packages=False
OUT = WORKING / "audit"
OUT.mkdir(parents=True, exist_ok=True)
META_PATH = OUT / "run_meta.json"
PROBES_PATH = OUT / "probes.jsonl"
META = {
    "notebook": "audit_cause", "dryrun": DRYRUN, "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "limits_s": {"total": L.TOTAL_LIMIT_S, "job_cap": L.JOB_CAP_S, "launch_deadline": L.launch_deadline()},
    "tags": list(TAGS), "conditions": list(L.CONDS), "n_S": len(S_IDS), "S_sha256": hashlib.sha256("\n".join(S_IDS).encode()).hexdigest(),
    "stages": {}, "round_stats": {},
    "note": "jsonl 에는 과제 ID, resolved, exit code, 오류 한 줄, cond, test_tail(마지막 40줄) 이 있다. test_tail 은 private 출력 전용.",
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

# =====================  (A) 환경 (audit_sandbox 와 같은 wheelhouse 설치)  =====================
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

versions = {n: pkg_ver(n) for n in ("swegemma", "adk-submission", "google-adk", "adk-eval-core")}
META["versions"], META["python"], META["cpu_count"] = versions, sys.version, os.cpu_count()
CONCURRENCY = L.pick_concurrency(os.cpu_count())
META["concurrency"] = CONCURRENCY
stage("A_env", versions=versions, cpu_count=os.cpu_count(), concurrency=CONCURRENCY)   # 하네스 버전은 run_meta.versions 에 기록

# =====================  (C) 채점 구성 (audit_sandbox 와 같다)  =====================
from swegemma.config import EvalConfig  # noqa: E402
from swegemma.deduplication import resolve_task_snapshot_paths  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.harness.verification import verify_task  # noqa: E402
from swegemma.models import load_tasks  # noqa: E402
from swegemma.sandbox import SubprocessManager  # noqa: E402
from adk_submission import ModelRegistry  # noqa: E402

WHEELS_DIR = DATA_DIR / "wheels"   # 대회 기본 휠. 추가 휠 없음.
t_wk = time.time()
WKEY, N_WHEELS = wheels_key(WHEELS_DIR)
META["wheels_key"], META["wheels_count"], META["wheels_dir"] = WKEY, N_WHEELS, str(WHEELS_DIR)
META["wheels_key_seconds"] = round(time.time() - t_wk, 1)
SUB_DIR = DATA_DIR / "sample_submission"
if not SUB_DIR.is_dir():
    SUB_DIR = WORKING / "audit_empty_submission"
    SUB_DIR.mkdir(parents=True, exist_ok=True)
CFG = EvalConfig(
    tasks_path=DATA_DIR / "tasks.jsonl", snapshots_dir=DATA_DIR / "snapshots", results_dir=WORKING / "swegemma_results",
    submission_dir=SUB_DIR, models=ModelRegistry(), sandbox="subprocess", wheels_dir=WHEELS_DIR,
    concurrency=CONCURRENCY, display_mode="quiet",
)
EV = Evaluator(CFG)
# Evaluator.__init__ 이 SubprocessManager 에 넘기는 timeout 과 같은 식(감사와 같은 값)
CMD_TIMEOUT = CFG.harness.command_timeout_seconds if CFG.harness.command_timeout_seconds is not None else 300
MGR = {"A": EV.docker}   # A: 감사와 같은 기본 매니저 그대로
MGR["B"] = SubprocessManager(timeout_seconds=CMD_TIMEOUT, system_site_packages=False)   # B: 생성자 인자만 다르다. 하네스 파일은 그대로.
assert MGR["A"].system_site_packages is True and MGR["B"].system_site_packages is False
META["applied_settings"] = {"sandbox": CFG.sandbox, "wheels_dir": str(CFG.wheels_dir), "command_timeout_seconds": CFG.harness.command_timeout_seconds,
                            "cmd_timeout_used": CMD_TIMEOUT, "concurrency": CFG.concurrency, "evaluator_sandbox": type(EV.docker).__name__,
                            "A_system_site_packages": MGR["A"].system_site_packages, "B_system_site_packages": MGR["B"].system_site_packages,
                            "A_timeout": MGR["A"].timeout_seconds, "B_timeout": MGR["B"].timeout_seconds}
ALL_TASKS = load_tasks(DATA_DIR / "tasks.jsonl")
BY_ALL = {t.instance_id: t for t in ALL_TASKS}
if DRYRUN:
    TASKS = sorted(ALL_TASKS, key=lambda t: t.instance_id)[: int(os.environ.get("AUDIT_DRYRUN_N", "2"))]
else:
    miss = [i for i in S_IDS if i not in BY_ALL]
    if miss:
        finish(f"ABORT C: S 의 과제 {len(miss)}개가 tasks.jsonl 에 없음: {miss[:5]}")
    TASKS = sorted((BY_ALL[i] for i in S_IDS), key=lambda t: t.instance_id)
BY_ID = {t.instance_id: t for t in TASKS}
META["n_tasks"], META["expected_jobs"] = len(TASKS), len(TASKS) * len(L.CONDS) * len(TAGS)
stage("C_plan", n_tasks=len(TASKS), expected_jobs=META["expected_jobs"], applied=META["applied_settings"], wheels_key=WKEY, wheels_count=N_WHEELS)

# =====================  덤프 + 프로브  =====================
CUR = contextvars.ContextVar("audit_cause_cur", default=None)   # (tag, instance_id, cond) — 채점 코루틴이 설정, 샌드박스 정리 시점에 읽는다
PROBE_LOCK = __import__("threading").Lock()


def add_probe_row(rec):
    with PROBE_LOCK:
        with open(PROBES_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()


def probe_sandbox(mgr, sid):
    """샌드박스 venv python 으로 프로브를 실행한다. 반환 (probe dict, exec exit code)."""
    tmp_dir = mgr.sandboxes[sid]["tmp"]
    (tmp_dir / "probe.py").write_text(C.PROBE_SRC, encoding="utf-8")
    r = mgr.exec(sid, "python /tmp/probe.py", timeout=120)
    return C.parse_probe(r.stdout), r.exit_code


def install_probe_hook(mgr):
    """mgr.stop 을 인스턴스 단위로 감싼다(클래스·하네스 파일은 그대로). 채점 컨텍스트가 있으면 정리 직전에 프로브를 한 줄 남긴다."""
    orig_stop = mgr.stop

    def stop(sandbox_id):
        ctx = CUR.get()
        if ctx is not None:
            tag, iid, cond = ctx
            rec = {"tag": tag, "instance_id": iid, "cond": cond}
            try:
                probe, code = probe_sandbox(mgr, sandbox_id)
                rec.update(probe=probe, probe_exit=code, origins=C.probe_origins(probe))
            except Exception as e:  # noqa: BLE001
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
            add_probe_row(rec)
        return orig_stop(sandbox_id)

    mgr.stop = stop


def run_cmd_text(cmd, timeout=240):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"exit": r.returncode, "stdout": r.stdout, "stderr": r.stderr[-1500:]}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def read_text_or(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        return f"<unreadable: {type(e).__name__}: {e}>"


def pip_json(res):
    if "stdout" not in res:
        return {"error": res.get("error")}
    try:
        return json.loads(res["stdout"])
    except Exception:  # noqa: BLE001
        return {"error": "bad json", "exit": res.get("exit"), "stderr": res.get("stderr")}


def dump_env():
    """호스트 1회 + 조건(A/B)마다 샌드박스 1개의 환경 덤프. dump_env.json 에 쓴다(대회 데이터 없음)."""
    d = {"host": {"executable": sys.executable, "version": sys.version, "sys_path": list(sys.path)}}
    d["host"]["pip_list"] = pip_json(run_cmd_text([sys.executable, "-m", "pip", "list", "--format=json"]))
    for tag in TAGS:
        mgr = MGR[tag]
        e = {"system_site_packages": mgr.system_site_packages}
        sid = None
        try:
            sid = mgr.start()
            paths = mgr.sandboxes[sid]
            venv = paths["venv"]
            e["pyvenv_cfg"] = read_text_or(venv / "pyvenv.cfg")
            pths = sorted(venv.glob("lib/python*/site-packages/_host_env.pth"))
            e["host_env_pth_files"] = [str(p.relative_to(paths["root"])) for p in pths]
            e["host_env_pth"] = read_text_or(pths[0]) if pths else None
            probe, code = probe_sandbox(mgr, sid)
            e["probe"], e["probe_exit"], e["origins"] = probe, code, C.probe_origins(probe)
            e["python_version"], e["python_sys_path"] = probe.get("version"), probe.get("path")
            e["venv_pip_list"] = pip_json(run_cmd_text([str(venv / "bin" / "python"), "-m", "pip", "list", "--format=json"]))
            e["venv_pip_list_local"] = pip_json(run_cmd_text([str(venv / "bin" / "python"), "-m", "pip", "list", "--local", "--format=json"]))
        except Exception as ex:  # noqa: BLE001
            e["error"] = f"{type(ex).__name__}: {ex}"[:500]
        finally:
            if sid is not None:
                try:
                    mgr.stop(sid)   # CUR 는 비어 있어 프로브 행은 남지 않는다
                except Exception:  # noqa: BLE001
                    pass
        d[tag] = e
    (OUT / "dump_env.json").write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return d


stage("D_dump")
for _t in TAGS:
    install_probe_hook(MGR[_t])
try:
    DUMP = dump_env()
    summ = {t: {"ssp": DUMP[t].get("system_site_packages"), "origins": DUMP[t].get("origins"), "error": DUMP[t].get("error")} for t in TAGS}
    stage_end("D_dump", True, summary=summ)
    print("host typing_inspection/attr:", {k: DUMP["A"].get("probe", {}).get("mods", {}).get(k) for k in ("typing_inspection", "attr")}, flush=True)
    print("A pyvenv.cfg:\n" + str(DUMP["A"].get("pyvenv_cfg")), flush=True)
except BaseException as e:  # noqa: BLE001
    stage_end("D_dump", False, error=f"{type(e).__name__}: {e}")   # 덤프 실패가 채점을 막지 않는다
if DRYRUN:   # 프로브 훅이 실제 샌드박스에서 한 줄 남기는지 확인 (가짜 채점은 샌드박스를 안 쓰므로)
    for _t in TAGS:
        _sid = MGR[_t].start()
        _tok = CUR.set((_t, "dryrun_hook_check", "gold"))
        MGR[_t].stop(_sid)
        CUR.reset(_tok)


async def grade_real(tag, iid, cond):
    task = BY_ID[iid]
    mgr = MGR[tag]
    snap, base_snap, patch_path = resolve_task_snapshot_paths(CFG.snapshots_dir, task.instance_id, task.repo)
    agent_patch = "" if cond == "empty" else task.patch
    start = time.perf_counter()
    if not snap.exists():
        row = L.make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.perf_counter() - start, harness_error=True, error=f"Snapshot file not found: {snap}")
        row.update(cond=tag, test_tail="")
        return row
    tok = CUR.set((tag, iid, cond))
    try:
        res = await verify_task(mgr, CFG, task, snap, base_snapshot_path=base_snap, patch_path=patch_path, agent_patch=agent_patch, start_time=start)
        err = res.error
        row = L.make_row(instance_id=iid, resolved=res.resolved, test_exit_code=res.test_exit_code, duration_s=time.perf_counter() - start,
                         harness_error=bool(err) and str(err).startswith("Evaluation error"), error=err)
        row.update(cond=tag, test_tail=C.tail_lines(res.test_output))
        return row
    except Exception as e:  # noqa: BLE001
        row = L.make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.perf_counter() - start, harness_error=True, error=f"{type(e).__name__}: {e}")
        row.update(cond=tag, test_tail="")
        return row
    finally:
        CUR.reset(tok)


async def grade_fake(tag, iid, cond):
    await asyncio.sleep(0.01)
    h = int(hashlib.sha256((iid + cond + tag).encode()).hexdigest(), 16)
    resolved = (cond == "gold") or (h % 5 == 0)
    row = L.make_row(instance_id=iid, resolved=resolved, test_exit_code=0 if resolved else 1, duration_s=0.01 + h % 3, harness_error=False, error=None)
    row.update(cond=tag, test_tail="fake tail line\n" * 2)
    return row


def on_row(rnd, cond, row):
    print(f"[{elapsed():7.1f}s] {rnd} {cond} {row['instance_id']} resolved={row['resolved']} exit={row['test_exit_code']} {row['duration_s']}s he={row['harness_error']}", flush=True)


# =====================  채점 루프: A -> B  =====================
grade_impl = grade_fake if DRYRUN else grade_real
try:
    for tag in TAGS:
        stage(f"E_{tag}", n_jobs=len(TASKS) * len(L.CONDS))

        async def _g(iid, cond, _tag=tag):
            return await grade_impl(_tag, iid, cond)

        st = asyncio.run(L.run_round(tag, [t.instance_id for t in TASKS], _g, OUT, CONCURRENCY, elapsed, on_row=on_row))
        META["round_stats"][tag] = st
        stage_end(f"E_{tag}", True, **st)
finally:
    for _t in TAGS:
        try:
            MGR[_t].cleanup_all()
        except Exception:  # noqa: BLE001
            pass
    flush_meta()

# =====================  (G) 마무리  =====================
done = {}
for tag in TAGS:
    for cond in L.CONDS:
        p = OUT / tag / f"{cond}.jsonl"
        done[f"{tag}/{cond}"] = sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()) if p.exists() else 0
META["rows_done"], META["rows_done_total"] = done, sum(done.values())
META["probe_rows"] = sum(1 for ln in PROBES_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()) if PROBES_PATH.exists() else 0
META["final"] = "completed" if META["rows_done_total"] == META["expected_jobs"] else f"partial {META['rows_done_total']}/{META['expected_jobs']}"
META["total_elapsed_s"] = round(elapsed(), 1)
flush_meta()
print("DONE", META["total_elapsed_s"], "s", META["final"], flush=True)
