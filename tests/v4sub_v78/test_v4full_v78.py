"""tests/v4sub_v78/test_v4full_v78.py — v78 vs v10 V4 ALL-108 A/B: 2 kernels x 54 tasks (kanban t_7fff80d2, extends t_e2892d31).
Kernel generator (new set + the 64-task set unchanged), task order = src/v4full_pick.py 0..107, DRYRUN (virtual clock), time guard inside TOTAL_LIMIT 11h30m, tamper / manipulation negatives, end to end with fake grades.
Run: python3 -m pytest tests/v4sub_v78 -q     (DRYRUN subprocesses use .venv_h0211, CPU only; no Docker, no GPU, no network).
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_v4sub_v78_kernel as MK  # noqa: E402
import v4sub_v78_summary as S  # noqa: E402
from test_v4sub_v78 import _abort_asserts, _dry, _read, _sha, _synthetic  # noqa: E402  (helpers only; underscore names are not collected twice)

FK = {"k1": ROOT / "kernels/v4full_v78_k1/v4full_v78_k1.py", "k2": ROOT / "kernels/v4full_v78_k2/v4full_v78_k2.py"}
SK = {"k1": ROOT / "kernels/v4sub_v78_k1/v4sub_v78_k1.py", "k2": ROOT / "kernels/v4sub_v78_k2/v4sub_v78_k2.py"}
V78_ZIP = ROOT / "submissions/v78_lora_v7.zip"
VALSET = sorted((ROOT / "data/valset/valset_v4.txt").read_text().split())
TOTAL_S = 690 * 60


def _gen(out, *extra):
    r = subprocess.run([sys.executable, "src/make_v4sub_v78_kernel.py", "--out-root", str(out), *extra], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def _vars(path, names=("TASK_IDS = ", "ORDER_OFFSET = ", "ARM_ORDER = ")):
    ns = {}
    exec(compile("\n".join(ln for ln in Path(path).read_text().splitlines() if ln.startswith(names)), "k", "exec"), ns)  # noqa: S102
    return ns


# ---------------------------------------------------------------------------------------------- generator
def test_generator_all_kernels_deterministic_and_committed_equal(tmp_path):
    """two runs of the generator: the 2 new kernels (v4full_v78_k1/k2) AND the 2 existing v4sub kernels are byte-identical across runs and equal to the committed files (4/4 kernels, py + metadata)."""
    a, b = _gen(tmp_path / "a"), _gen(tmp_path / "b")
    for k in ("v4full_v78_k1", "v4full_v78_k2", "v4sub_v78_k1", "v4sub_v78_k2"):
        for f in (f"{k}.py", "kernel-metadata.json"):
            assert _sha(a / k / f) == _sha(b / k / f) == _sha(ROOT / "kernels" / k / f), (k, f)


def test_generator_set_selection_writes_only_that_set(tmp_path):
    _gen(tmp_path / "f", "--set", "full")
    assert sorted(p.name for p in (tmp_path / "f").iterdir()) == ["v4full_v78_k1", "v4full_v78_k2"]
    _gen(tmp_path / "s", "--set", "sub")
    assert sorted(p.name for p in (tmp_path / "s").iterdir()) == ["v4sub_v78_k1", "v4sub_v78_k2"]


def test_sub_kernels_keep_their_committed_pre_extension_shas():
    """the 64-task kernels are not pushed and not edited: their sha equals the ones recorded when the 64-task card was approved."""
    assert _sha(SK["k1"]).startswith("43fdbbab") and _sha(SK["k1"].parent / "kernel-metadata.json").startswith("4fac584c")
    assert _sha(SK["k2"]).startswith("cfa8e432") and _sha(SK["k2"].parent / "kernel-metadata.json").startswith("90d55162")


# ---------------------------------------------------------------------------------------------- tasks
def test_full_task_order_is_all_108_of_v4full_pick_and_halves_are_disjoint():
    out = subprocess.run([sys.executable, "src/v4full_pick.py"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "108"
    pick = [ln.split()[1] for ln in out[1:]]
    assert len(pick) == 108
    n1, n2 = _vars(FK["k1"]), _vars(FK["k2"])
    assert n1["TASK_IDS"] == pick[:54] and n2["TASK_IDS"] == pick[54:108]
    assert n1["TASK_IDS"] + n2["TASK_IDS"] == pick                                    # diff 0 lines against the v4full_pick output
    assert len(n1["TASK_IDS"]) == len(n2["TASK_IDS"]) == 54 and not set(n1["TASK_IDS"]) & set(n2["TASK_IDS"])
    assert sorted(n1["TASK_IDS"] + n2["TASK_IDS"]) == VALSET                          # union == data/valset/valset_v4.txt (108)
    assert (n1["ORDER_OFFSET"], n2["ORDER_OFFSET"]) == (0, 54)
    assert n1["ARM_ORDER"] == ["base", "v78"] and n2["ARM_ORDER"] == ["v78", "base"]
    # the 64-task kernels are the first 64 of the same order (unchanged)
    assert _vars(SK["k1"])["TASK_IDS"] + _vars(SK["k2"])["TASK_IDS"] == pick[:64]
    assert MK.task_order(108) == pick and MK.task_order() == pick[:64]


def test_full_order_matches_the_work_log_line():
    txt = (ROOT / "docs/gemma4_작업총정리.md").read_text(encoding="utf-8")
    m = [ln for ln in txt.splitlines() if ln.lstrip().startswith("0:fastapi_5077 1:rich_4006")]
    assert m
    logged = [t for _, t in re.findall(r"(\d+):([a-z]+_\d+)", m[0])]
    assert logged[:108] == MK.task_order(108) if len(logged) >= 108 else logged == MK.task_order(108)[:len(logged)]


# ---------------------------------------------------------------------------------------------- limits / metadata
def test_full_limits_and_metadata():
    for key, name in (("k1", "v4full_v78_k1"), ("k2", "v4full_v78_k2")):
        src = FK[key].read_text()
        assert "LIMITS_MIN = {'setup': 6, 'server_first': 15, 'harness_first': 315, 'server_second': 15, 'harness_second': 315, 'final': 4}" in src
        assert "TOTAL_LIMIT = 690 * 60" in src and "TASK_WALL_CAP = 13 * 60" in src            # 11h30m, 13 min
        assert 315 == 5 * 60 + 15 and 690 == 11 * 60 + 30 and 690 < 12 * 60
        assert f"BASE_SHA = '{MK.V10[1]}'" in src and f"V78_SHA = '{MK.V78[1]}'" in src
        meta = json.loads((ROOT / "kernels" / name / "kernel-metadata.json").read_text())
        assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False and meta["machine_shape"] == "NvidiaL4"
        assert meta["kernel_sources"] == ["weense/gemma4-agent-submit-v78-lora-v7"] and meta["code_file"] == f"{name}.py" and meta["id"] == f"weense/gemma4-v4full-v78-{key}"
        assert meta["competition_sources"] == ["gemma-4-developer-agent"] and meta["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"]
        assert meta["id"] != json.loads((ROOT / "kernels" / name.replace("v4full", "v4sub") / "kernel-metadata.json").read_text())["id"]
    assert sum(MK.SETS["full"]["limits"].values()) == 670 <= MK.SETS["full"]["total"] == 690     # stage caps 670 min, 20 min of the total unallocated (not tightened)
    assert MK.SETS["sub"]["limits"] == MK.LIMITS_MIN and MK.SETS["sub"]["total"] == MK.TOTAL_LIMIT_MIN == 410   # 64-task numbers unchanged


def test_full_no_repo_name_hardcoding():
    data = ("TASK_IDS = ", "BUNDLE_FILES = ", "EMBED_L = ", "EMBED_P = ")
    for p in FK.values():
        code = "\n".join(ln for ln in p.read_text().splitlines() if not ln.startswith(data))
        assert not re.search(r"fastapi|textualize|tiangolo|httpx|\brich\b|\brequests\b|psf/|encode/", code, re.I), p


# ---------------------------------------------------------------------------------------------- DRYRUN
@pytest.mark.parametrize("key", ["k1", "k2"])
def test_dryrun_normal_54_records_per_arm(tmp_path, key):
    """virtual clock, agent x0.8: exit 0, 54 records per arm, all done, arm order as designed, manipulation OK, elapsed <= 11h30m."""
    work, log = _dry(tmp_path / key, key, kernel_path=FK[key], V4SUB_FAKE_TASK_SCALE="0.8")
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-1500:]
    recs, summ, meta = _read(work)
    order = ["base", "v78"] if key == "k1" else ["v78", "base"]
    assert [r["bundle"] for r in recs] == [order[0]] * 54 + [order[1]] * 54
    for arm in ("base", "v78"):
        rr = [r for r in recs if r["bundle"] == arm]
        assert len(rr) == 54 and all(r["status"] == "done" for r in rr) and len({r["instance_id"] for r in rr}) == 54
        assert len(list((work / "harness" / arm / "patches").glob("*.patch"))) == 54
    assert summ["manipulation_ok"] is True and summ["stop_why"] is None and summ["within_total_limit"] is True and summ["total_elapsed_s"] <= TOTAL_S
    assert summ["bundle_sha256"] == {"base": MK.V10[1], "v78": MK.V78[1]}
    assert (work / "KERNEL_STATUS.txt").read_text().strip() == "OK" and meta["final"] == "completed"
    kern = S.read_kernel(str(work))
    assert S.manipulation(kern)["ok"] and len(kern["records"]) == 108


def test_dryrun_guard_records_skipped_and_stays_inside_11h30m(tmp_path):
    """slow fake agent (x1.9): arms run out of time (5h15m per arm); skipped rows appear, only at the tail of an arm, tasks that start get the full 13-min cap, the kernel ends inside TOTAL_LIMIT 11h30m."""
    for key in ("k1", "k2"):
        work, log = _dry(tmp_path / key, key, kernel_path=FK[key], V4SUB_FAKE_TASK_SCALE="1.9")
        assert log.rstrip().endswith("exit 0"), log[-1500:]
        recs, summ, meta = _read(work)
        sk = [r for r in recs if r["status"] == "skipped_time_guard"]
        assert sk and summ["within_total_limit"] and summ["total_elapsed_s"] <= TOTAL_S, (len(sk), summ["total_elapsed_s"])
        assert len(recs) == 108 and all(len([r for r in recs if r["bundle"] == arm]) == 54 for arm in ("base", "v78"))   # a skipped task still has a row
        assert not [r for r in recs if r["status"] == "cut_by_time_guard"]
        for arm in ("base", "v78"):
            seq = [r["status"] == "skipped_time_guard" for r in recs if r["bundle"] == arm]
            if True in seq:
                assert all(seq[seq.index(True):]), arm


def test_dryrun_v78_slower_than_v10_baseline_stays_inside_11h30m(tmp_path):
    """x1.0 agent (v78 arm x1.135 inside the fake): both arms complete or end with a tail of skipped rows; still inside TOTAL_LIMIT; every row accounted (54 per arm)."""
    for key in ("k1", "k2"):
        work, log = _dry(tmp_path / key, key, kernel_path=FK[key], V4SUB_FAKE_TASK_SCALE="1.0")
        assert log.rstrip().endswith("exit 0"), log[-1500:]
        recs, summ, meta = _read(work)
        assert summ["within_total_limit"] and summ["total_elapsed_s"] <= TOTAL_S
        assert all(len([r for r in recs if r["bundle"] == arm]) == 54 for arm in ("base", "v78"))
        assert {r["status"] for r in recs} <= {"done", "skipped_time_guard"}


def test_dryrun_13_minute_cap_cuts_a_task(tmp_path):
    work, log = _dry(tmp_path / "cap", "k1", kernel_path=FK["k1"], V4SUB_FAKE_TASK_SCALE="3.2", V4SUB_FAKE_START_S="1")
    recs, summ, meta = _read(work)
    cuts = [r for r in recs if r["status"] == "cut_by_task_wall_cap"]
    assert cuts and all("780" in (r["error"] or "") for r in cuts)
    assert summ["within_total_limit"]


# ---------------------------------------------------------------------------------------------- tamper (1 byte) and missing zip
def test_tamper_v10_bundle_string_one_byte_aborts_before_any_server(tmp_path):
    src = FK["k1"].read_text()
    needle = "model: gemma-4-31b-it-qat-w4a16-ct"
    assert src.count(needle) >= 1
    bad = src.replace(needle, "model: gemma-4-31b-it-qat-w4a16-cu", 1)
    assert len(bad) == len(src) and sum(a != b for a, b in zip(bad, src)) == 1
    kp = tmp_path / "tampered_k1.py"
    kp.write_text(bad)
    work, log = _dry(tmp_path / "run", kernel_path=kp)
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: v10 bundle sha", ["B_integrity"])


def test_tamper_v78_zip_one_byte_aborts_before_any_server(tmp_path):
    z = tmp_path / "tampered.zip"
    b = bytearray(V78_ZIP.read_bytes())
    b[len(b) // 2] ^= 0x01
    z.write_bytes(bytes(b))
    assert _sha(z) != MK.V78[1]
    work, log = _dry(tmp_path / "run", kernel_path=FK["k2"], zip_path=z)
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: submission.zip sha256", ["B_integrity", "B_v78_zip"])
    z.unlink()


def test_missing_v78_zip_aborts_before_any_server_full(tmp_path):
    work, log = _dry(tmp_path / "run", kernel_path=FK["k1"], no_zip=True)
    _abort_asserts(work, "ABORT B: no submission.zip", ["B_integrity", "B_v78_zip"])


# ---------------------------------------------------------------------------------------------- manipulation check negative (n = 108)
@pytest.mark.parametrize("env", [{"V4SUB_FAKE_NO_ADAPTER": 1}, {"V4SUB_FAKE_SAME_OUTPUT": 1}])
@pytest.mark.parametrize("key", ["k1", "k2"])
def test_manipulation_check_failure_is_unverified_n108(tmp_path, key, env):
    work, log = _dry(tmp_path / "run", key, kernel_path=FK[key], V4SUB_FAKE_TASK_SCALE="0.8", **env)
    assert log.rstrip().endswith("exit 0")
    recs, summ, meta = _read(work) if (work / "harness_records.jsonl").exists() else ([], json.loads((work / "v4sub_kernel_summary.json").read_text()), json.loads((work / "run_meta.json").read_text()))
    assert summ["manipulation_ok"] is False and summ["stop_why"].startswith("manipulation check failed")
    if key == "k1":                                                                    # base arm done (54), v78 arm never ran
        assert {r["bundle"] for r in recs} == {"base"} and len(recs) == 54
    else:
        assert recs == [] and "S2_server_base" not in meta["stages"]
    m = S.manipulation(S.read_kernel(str(work)))
    assert not m["ok"]
    ids, r_, gr = _synthetic(108)
    for k in range(10):
        gr["base"][ids[k]]["resolved"], gr["v78"][ids[k]]["resolved"] = False, True      # a PASS-looking table (W10 L0)
    an = S.analyze(ids, r_, gr, kernel_manip=[m, {"ok": True, "reasons": []}])
    assert an["pairs"]["w"] == 10 and an["judge"]["verdict"] == "미검증"


# ---------------------------------------------------------------------------------------------- end to end n=108: dryrun outputs -> analysis (fake grades)
def test_end_to_end_108_with_fake_grades(tmp_path, capsys):
    w1, _ = _dry(tmp_path / "k1", "k1", kernel_path=FK["k1"], V4SUB_FAKE_TASK_SCALE="0.8")
    w2, _ = _dry(tmp_path / "k2", "k2", kernel_path=FK["k2"], V4SUB_FAKE_TASK_SCALE="0.8")
    order = MK.task_order(108)
    gb, gv = tmp_path / "grade_base.jsonl", tmp_path / "grade_v78.jsonl"
    solved_base = {t for k, t in enumerate(order) if k % 3 == 0}
    solved_v78 = solved_base | {order[1], order[2], order[4], order[5], order[7], order[8]}          # 6 tasks only v78 solves (W6 L0 -> PASS)
    for path, solved in ((gb, solved_base), (gv, solved_v78)):
        path.write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": False, "test_exit_code": 0 if t in solved else 1}) + "\n" for t in order))
    rc = S.main(["--k1", str(w1), "--k2", str(w2), "--n-tasks", "108", "--grade-base", str(gb), "--grade-v78", str(gv)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "V4 108과제 전부" in out and "V4 n=108" in out and "완료된 짝: 108" in out
    assert "W(v78만 해결) 6 / L(v10만 해결) 0" in out and "판정: **PASS**" in out
    assert "커널 1: OK" in out and "커널 2: OK" in out and "n=108 짝" in out and "재현됨" in out and "조작 확인 (커널별)" in out
    # same through --kernels (any number of kernel dirs) and a wrong kernel count is refused
    rc = S.main(["--kernels", str(w1), str(w2), "--n-tasks", "108", "--grade-base", str(gb), "--grade-v78", str(gv)])
    assert rc == 0 and "판정: **PASS**" in capsys.readouterr().out
    with pytest.raises(SystemExit) as ei:
        S.main(["--k1", str(w1), "--n-tasks", "108", "--grade-base", str(gb), "--grade-v78", str(gv)])
    assert ei.value.code == 2
    with pytest.raises(SystemExit) as ei:                                              # one kernel (54 task_ids) vs --n-tasks 108: task lists differ -> refused (card t_035b2bec)
        S.main(["--k1", str(w1), "--n-kernels", "1", "--n-tasks", "108", "--grade-base", str(gb), "--grade-v78", str(gv)])
    assert ei.value.code == 2


def test_power_only_both_n(capsys):
    assert S.main(["--power-only"]) == 0 and "n=64 짝" in capsys.readouterr().out
    assert S.main(["--power-only", "--n-tasks", "108"]) == 0 and "n=108 짝" in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------- task-list guard (card t_035b2bec)
@pytest.fixture(scope="module")
def guard_outputs(tmp_path_factory):
    """DRYRUN outputs once per module: 108-task kernels (k1, k2) and 64-task kernels (sub k1, k2) + fake grades for both sizes."""
    base = tmp_path_factory.mktemp("guard")
    out = {}
    for tag, paths in (("full", FK), ("sub", SK)):
        for key in ("k1", "k2"):
            out[tag, key], _ = _dry(base / f"{tag}_{key}", key, kernel_path=paths[key], V4SUB_FAKE_TASK_SCALE="0.8")
    for tag, n in (("full", 108), ("sub", 64)):
        order = MK.task_order(n)
        solved_base = {t for k, t in enumerate(order) if k % 3 == 0}
        solved_v78 = solved_base | {order[1], order[2], order[4], order[5], order[7], order[8]}          # W6 L0
        for arm, solved in (("base", solved_base), ("v78", solved_v78)):
            (base / f"{tag}_grade_{arm}.jsonl").write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": False, "test_exit_code": 0 if t in solved else 1}) + "\n" for t in order))
    return base, out


def _g(base, tag):
    return ["--grade-base", str(base / f"{tag}_grade_base.jsonl"), "--grade-v78", str(base / f"{tag}_grade_v78.jsonl")]


def test_guard_108_outputs_with_default_n_tasks_is_refused(guard_outputs, capsys):
    base, o = guard_outputs
    with pytest.raises(SystemExit) as ei:                                              # default --n-tasks 64 on 108-task kernels: used to give rc 0 + a silent "front 64" verdict
        S.main(["--k1", str(o["full", "k1"]), "--k2", str(o["full", "k2"]), *_g(base, "full")])
    assert ei.value.code == 2
    err = capsys.readouterr().err
    assert "--n-tasks 를 확인하라" in err and "기대 과제 수 64" in err and "받은 과제 수 108" in err


def test_guard_108_outputs_with_n_tasks_108_passes(guard_outputs, capsys):
    base, o = guard_outputs
    rc = S.main(["--k1", str(o["full", "k1"]), "--k2", str(o["full", "k2"]), "--n-tasks", "108", *_g(base, "full")])
    out = capsys.readouterr().out
    assert rc == 0 and "완료된 짝: 108" in out and "W(v78만 해결) 6 / L(v10만 해결) 0" in out and "판정: **PASS**" in out


def test_guard_64_kernel_outputs_with_n_tasks_108_is_refused(guard_outputs, capsys):
    base, o = guard_outputs
    with pytest.raises(SystemExit) as ei:
        S.main(["--k1", str(o["sub", "k1"]), "--k2", str(o["sub", "k2"]), "--n-tasks", "108", *_g(base, "full")])
    assert ei.value.code == 2
    err = capsys.readouterr().err
    assert "기대 과제 수 108" in err and "받은 과제 수 64" in err and "--n-tasks 를 확인하라" in err
    rc = S.main(["--k1", str(o["sub", "k1"]), "--k2", str(o["sub", "k2"]), *_g(base, "sub")])      # same outputs with the matching default 64 still works (judgement rule unchanged)
    assert rc == 0 and "판정: **PASS**" in capsys.readouterr().out


def test_guard_overlapping_kernels_are_refused(guard_outputs):
    base, o = guard_outputs
    with pytest.raises(SystemExit) as ei:
        S.main(["--k1", str(o["full", "k1"]), "--k2", str(o["full", "k1"]), "--n-tasks", "108", *_g(base, "full")])
    assert ei.value.code == 2


def test_guard_kernel_without_summary_still_leads_to_unverified(guard_outputs, tmp_path, capsys):
    base, o = guard_outputs
    k2 = tmp_path / "k2_nosummary"
    shutil.copytree(o["full", "k2"], k2)
    (k2 / "v4sub_kernel_summary.json").unlink()                                        # mid-run ABORT: no summary -> excluded from the guard, manipulation check fails -> 미검증
    rc = S.main(["--k1", str(o["full", "k1"]), "--k2", str(k2), "--n-tasks", "108", *_g(base, "full")])
    assert rc == 0 and "판정: **미검증**" in capsys.readouterr().out


def test_guard_task_outside_expected_list_is_refused_even_if_a_summary_is_missing(guard_outputs, tmp_path):
    base, o = guard_outputs
    k1, k2 = tmp_path / "k1_foreign", tmp_path / "k2_nosummary"
    shutil.copytree(o["full", "k1"], k1)
    shutil.copytree(o["full", "k2"], k2)
    (k2 / "v4sub_kernel_summary.json").unlink()
    sp = k1 / "v4sub_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["task_ids"] = s["task_ids"][:-1] + ["foreign__task-1"]                           # one task that is not in order()[:108]
    sp.write_text(json.dumps(s))
    with pytest.raises(SystemExit) as ei:
        S.main(["--k1", str(k1), "--k2", str(k2), "--n-tasks", "108", *_g(base, "full")])
    assert ei.value.code == 2
