"""audit_sandbox 준비 테스트 (kanban t_621917c8). CPU 전용. 실행: tests/run_tests.sh tests/audit -q"""
import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "audit"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
import audit_compare as C  # noqa: E402
import audit_lib as L  # noqa: E402
import make_audit_kernel as MK  # noqa: E402


# ---------- 생성기 ----------
def test_generator_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    MK.main(a)
    MK.main(b)
    for f in ("audit_sandbox.py", "kernel-metadata.json"):
        assert hashlib.sha256((a / f).read_bytes()).hexdigest() == hashlib.sha256((b / f).read_bytes()).hexdigest()
    # git 에 들어 있는 산출물과도 같아야 한다
    assert (a / "audit_sandbox.py").read_bytes() == (ROOT / "kernels/audit_sandbox/audit_sandbox.py").read_bytes()
    assert (a / "kernel-metadata.json").read_bytes() == (ROOT / "kernels/audit_sandbox/kernel-metadata.json").read_bytes()


def test_metadata_matches_abv2_except_gpu():
    m = json.loads((ROOT / "kernels/audit_sandbox/kernel-metadata.json").read_text())
    ab = json.loads((ROOT / "kernels/abv2_v9v10/kernel-metadata.json").read_text())
    assert m["id"] == "weense/gemma4-audit-sandbox" and m["is_private"] is True
    assert m["enable_gpu"] is False and m["enable_internet"] is False
    assert "machine_shape" not in m and "model_sources" not in m
    for k in ("docker_image", "dataset_sources", "competition_sources", "enable_tpu", "kernel_sources", "language", "kernel_type"):
        assert m[k] == ab[k], k
    assert set(ab) - set(m) == {"machine_shape", "model_sources"}


def test_kernel_has_no_vllm_or_agent():
    src = (ROOT / "kernels/audit_sandbox/audit_sandbox.py").read_text()
    code = src.split("EMBED_LIB = ", 1)[0] + src.split("INPUT_ROOT = ", 1)[1]   # 내장 문자열 제외
    for bad in ("VllmServer", "server.start", "nvidia-smi", "evaluate_task"):
        assert bad not in code
    assert 'sandbox="subprocess"' in code and 'DATA_DIR / "wheels"' in code and "verify_task" in code


# ---------- lib ----------
def test_make_row_truncates_and_has_no_output():
    r = L.make_row(instance_id="a_1", resolved=1, test_exit_code=0, duration_s=1.234, harness_error=False, error="x\n" * 600)
    assert set(r) == {"instance_id", "resolved", "test_exit_code", "duration_s", "harness_error", "error"}
    assert r["resolved"] is True and len(r["error"]) == 500 and "\n" not in r["error"]
    assert L.make_row(instance_id="a", resolved=False, test_exit_code=1, duration_s=0, harness_error=False, error="")["error"] is None


def test_pick_concurrency():
    assert L.pick_concurrency(10) == 4 and L.pick_concurrency(2) == 2 and L.pick_concurrency(None) == 1 and L.pick_concurrency(0) == 1


def test_make_jobs_interleaves_conditions():
    assert L.make_jobs(["b", "a"]) == [("a", "empty"), ("a", "gold"), ("b", "empty"), ("b", "gold")]


def _grade(delay=0.0):
    async def g(iid, cond):
        await asyncio.sleep(delay)
        return L.make_row(instance_id=iid, resolved=cond == "gold", test_exit_code=0, duration_s=0, harness_error=False, error=None)
    return g


def test_run_round_writes_all(tmp_path):
    st = asyncio.run(L.run_round("r1", ["a", "b", "c"], _grade(), tmp_path, 2, lambda: 0.0))
    assert st == {"done": 6, "skipped": 0, "timeout": 0, "exception": 0}
    assert len((tmp_path / "r1/empty.jsonl").read_text().splitlines()) == 3 and len((tmp_path / "r1/gold.jsonl").read_text().splitlines()) == 3


def test_run_round_time_guard_skips_and_keeps_partial(tmp_path):
    clock = {"t": 0.0}

    def now():
        return clock["t"]

    async def g(iid, cond):
        clock["t"] += 100.0   # 작업마다 100초 경과
        return L.make_row(instance_id=iid, resolved=True, test_exit_code=0, duration_s=0, harness_error=False, error=None)

    # total 500초, job_cap 100초 -> launch_deadline 400초. 동시성 1 -> 작업 4건 뒤(now=400)부터 건너뜀
    st = asyncio.run(L.run_round("r1", ["a", "b", "c", "d"], g, tmp_path, 1, now, total_limit=500, job_cap=100))
    assert st["done"] == 4 and st["skipped"] == 4
    n = sum(len((tmp_path / f"r1/{c}.jsonl").read_text().splitlines()) for c in L.CONDS)
    assert n == 4   # 부분 결과가 파일에 남는다
    assert L.launch_deadline(500, 100) == 400


def test_run_round_timeout_and_exception_become_harness_error(tmp_path):
    async def g(iid, cond):
        if iid == "slow":
            await asyncio.sleep(5)
        if iid == "boom":
            raise RuntimeError("x")
        return L.make_row(instance_id=iid, resolved=True, test_exit_code=0, duration_s=0, harness_error=False, error=None)

    st = asyncio.run(L.run_round("r1", ["ok", "slow", "boom"], g, tmp_path, 3, lambda: 0.0, total_limit=100000, job_cap=0.2))
    assert st["timeout"] == 2 and st["exception"] == 2 and st["done"] == 6
    rows = {json.loads(x)["instance_id"]: json.loads(x) for x in (tmp_path / "r1/gold.jsonl").read_text().splitlines()}
    assert rows["slow"]["harness_error"] is True and "audit_job_cap" in rows["slow"]["error"]
    assert rows["boom"]["harness_error"] is True and rows["boom"]["error"].startswith("RuntimeError")
    assert rows["ok"]["harness_error"] is False


# ---------- 비교 로직 ----------
def R(i, resolved, code=None, err=None):
    return {"instance_id": i, "resolved": resolved, "test_exit_code": (0 if resolved else 1) if code is None else code, "error": err, "harness_error": False}


def kag(spec):
    """spec: {id: {(round, cond): resolved}} -> load_rounds 형식. 값이 None 이면 그 행은 없음."""
    out = {r: {c: {} for c in C.CONDS} for r in C.ROUNDS}
    for i, d in spec.items():
        for (r, c), v in d.items():
            if v is not None:
                out[r][c][i] = R(i, v)
    return out


def loc(spec):
    """spec: {id: (empty_r1, empty_r2, gold_r1, gold_r2)} -> load_local 형식."""
    return {i: {"r1": {"empty": R(i, e1), "gold": R(i, g1)}, "r2": {"empty": R(i, e2), "gold": R(i, g2)}} for i, (e1, e2, g1, g2) in spec.items()}


def both(e, g):
    return {("r1", "empty"): e, ("r2", "empty"): e, ("r1", "gold"): g, ("r2", "gold"): g}


def test_classify_fp_fn_valid():
    P, F, U, M = C.PASS, C.FAIL, C.UNSTABLE, C.MISSING
    assert C.classify({"empty": P, "gold": P}, {"empty": F, "gold": P})["fp"]          # 가짜 통과
    assert not C.classify({"empty": P, "gold": P}, {"empty": P, "gold": P})["fp"]      # 로컬도 통과 -> FP 아님
    assert C.classify({"empty": F, "gold": F}, {"empty": F, "gold": P})["fn"]          # 가짜 실패
    assert not C.classify({"empty": F, "gold": F}, {"empty": F, "gold": F})["fn"]
    assert C.classify({"empty": F, "gold": P}, {"empty": F, "gold": P})["kaggle_valid"]
    c = C.classify({"empty": U, "gold": F}, {"empty": F, "gold": P})
    assert c["unstable"] and not c["fp"] and c["fn"]                                   # 불안정 조건은 FP 판정에서 빠진다
    c = C.classify({"empty": P, "gold": P}, {"empty": U, "gold": P})
    assert c["local_unstable"] and not c["fp"]                                         # 로컬이 불안정이면 FP 아님
    assert C.classify({"empty": M, "gold": P}, {"empty": F, "gold": P})["missing"]


def test_analyze_counts_and_D_dedup():
    kspec = {
        "fastapi_14851": both(True, True),     # FP (로컬 empty FAIL)
        "rich_1": both(False, False),          # FN (로컬 gold PASS)
        "rich_2": both(True, False),           # FP + FN -> D 에서 1과제
        "rich_3": both(False, True),           # 일치, Kaggle 유효
        "rich_4": {("r1", "empty"): False, ("r2", "empty"): True, ("r1", "gold"): True, ("r2", "gold"): True},   # 불안정
    }
    lspec = {
        "fastapi_14851": (False, False, True, True),
        "rich_1": (False, False, True, True),
        "rich_2": (False, False, True, True),
        "rich_3": (False, False, True, True),
        "rich_4": (False, False, True, True),
    }
    res = C.analyze(kag(kspec), loc(lspec), v3b_ids={"fastapi_14851", "rich_1", "rich_3"}, v2_ids={"rich_2", "rich_3"})
    assert res["FP"] == ["fastapi_14851", "rich_2"] and res["FN"] == ["rich_1", "rich_2"]
    assert res["D_ids"] == ["fastapi_14851", "rich_1", "rich_2"] and res["D"] == 3
    assert res["unstable"] == ["rich_4"] and res["focus"]["fp"] is True
    assert res["by_repo"]["rich"] == {"total": 4, "kaggle_valid": 1, "local_v3b_valid": 2, "overlap": 1}
    assert res["members_wrong"] == {"V2": ["rich_2"], "V3b": ["fastapi_14851", "rich_1"]}
    assert res["rows_done"] == 20 and res["agreement"] == (9, 10)  # rich_4 의 empty 만 두 회차가 다르다 (5과제 x 2조건 = 10칸)
    assert "D = FP + FN 과제 수 = 3" in C.render(res, kag(kspec), loc(lspec))


def test_partial_results_are_missing_not_crash(tmp_path):
    # r2 전체가 없고 r1 의 gold 도 한 과제분만 있는 경우 + 끊겨서 마지막 줄이 깨진 경우
    d = tmp_path / "r1"
    d.mkdir()
    (d / "empty.jsonl").write_text(json.dumps(R("rich_1", True)) + "\n" + '{"instance_id": "rich_2", "resol')
    kr = C.load_rounds(tmp_path)
    assert list(kr["r1"]["empty"]) == ["rich_1"] and kr["r2"]["empty"] == {}
    res = C.analyze(kr, loc({"rich_1": (False, False, True, True)}), set(), set())
    assert res["D"] == 0 and res["missing"] == ["rich_1"] and res["rows_done"] == 1
    assert res["tasks"]["rich_1"]["kaggle"] == {"empty": C.MISSING, "gold": C.MISSING}
    assert res["agreement"] == (0, 0)
    C.render(res, kr, loc({"rich_1": (False, False, True, True)}))   # 예외 없이 그려진다


def test_local_source_selection_and_real_files_give_D0_vs_self(tmp_path):
    """로컬 판정을 가짜 Kaggle 로 넣으면(자기 자신과 비교) D=0, 불안정 0 이어야 한다. on_startup 과제는 v3b_old 에서 읽는다."""
    local = C.load_local()
    assert len(local) == 129
    meta = json.loads((ROOT / "configs/valset_v3b_starlette.json").read_text())
    assert len(meta) == 48
    i = sorted(meta)[0]
    assert local[i]["r1"]["empty"]["log_path"].startswith("results/controls_v3b_old_r1/")
    other = next(x for x in sorted(local) if x not in meta)
    assert local[other]["r1"]["empty"]["log_path"].startswith("results/controls_v3_r1/")
    fake = {r: {c: {k: v[r][c] for k, v in local.items()} for c in C.CONDS} for r in C.ROUNDS}
    v3b = set((ROOT / "data/valset/valset_v3b.txt").read_text().split())
    v2 = set((ROOT / "data/valset/valset_v2.txt").read_text().split())
    res = C.analyze(fake, local, v3b, v2)
    assert res["D"] == 0 and res["rows_done"] == 516


# ---------- DRYRUN ----------
def test_dryrun_two_tasks_end_to_end(tmp_path):
    out = subprocess.run(["bash", str(ROOT / "tests/audit/run_dryrun.sh"), str(tmp_path)], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    log = (tmp_path / "dry.log").read_text()
    assert log.rstrip().endswith("exit 0") and "DONE" in log and "completed" in log
    a = tmp_path / "work/audit"
    for r in ("r1", "r2"):
        for c in ("empty", "gold"):
            rows = [json.loads(x) for x in (a / r / f"{c}.jsonl").read_text().splitlines()]
            assert len(rows) == 2 and all(set(x) == {"instance_id", "resolved", "test_exit_code", "duration_s", "harness_error", "error"} for x in rows)
    meta = json.loads((a / "run_meta.json").read_text())
    assert meta["rows_done_total"] == 8 and meta["final"] == "completed"
    for k in ("versions", "python", "cpu_count", "concurrency", "wheels_key", "wheels_count", "stages", "limits_s"):
        assert k in meta, k
    assert meta["concurrency"] <= 4 and meta["versions"]["swegemma"] and meta["versions"]["adk-submission"]
    assert {"S0_diag", "S1_inputs", "A_env", "C_plan", "E_r1", "E_r2"} <= set(meta["stages"])
