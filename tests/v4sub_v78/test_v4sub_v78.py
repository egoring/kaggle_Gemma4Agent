"""tests/v4sub_v78 — v78 vs v10 V4 first-64 A/B: kernel generator, DRYRUN, tamper / manipulation negative tests, sign test, verdict boundaries, pair definition, noise control, power table
(kanban t_e2892d31). Run: python3 -m pytest tests/v4sub_v78 -q     (the DRYRUN subprocesses use .venv_h0211, CPU only; no Docker, no GPU, no network).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
import make_v4sub_v78_kernel as MK  # noqa: E402
import v4sub_v78_summary as S  # noqa: E402
import v4full_summary as V  # noqa: E402

PY = str(ROOT / ".venv_h0211/bin/python")
K = {"k1": ROOT / "kernels/v4sub_v78_k1/v4sub_v78_k1.py", "k2": ROOT / "kernels/v4sub_v78_k2/v4sub_v78_k2.py"}
V78_ZIP = ROOT / "submissions/v78_lora_v7.zip"
TASKS = (ROOT / "data/valset/valset_v4.txt").read_text().split()


# ---------------------------------------------------------------------------------------------- sign test, verdict
@pytest.mark.parametrize("w,l,p", [(4, 0, 0.0625), (5, 1, 0.109375), (3, 0, 0.125), (0, 0, 1.0), (6, 1, 0.0625), (0, 3, 1.0), (2, 2, 0.6875)])
def test_sign_test_exact(w, l, p):
    assert S.sign_test_p(w, l) == pytest.approx(p, abs=1e-12)


def test_verdict_boundaries_from_the_card():
    j = S.judge(64, 4, 0)
    assert (j["verdict"], j["delta"]) == ("PASS", 4) and j["p"] == 0.0625
    j = S.judge(64, 3, 0)
    assert (j["verdict"], j["delta"], j["p"]) == ("차이 없음", 3, 0.125)
    j = S.judge(64, 5, 1)
    assert (j["verdict"], j["delta"]) == ("차이 없음", 4) and j["p"] == pytest.approx(0.109375)
    assert S.judge(64, 0, 4)["verdict"] == "HARM"                    # symmetric HARM: L-W >= 3 and one-sided p(L,W) < 0.10 -> W0 L4 (p 0.0625)
    assert S.judge(64, 0, 3)["verdict"] == "차이 없음"                # W0 L3: p 0.125 — Δ -3 alone is no longer HARM (t_7fff80d2)
    assert S.judge(47, 4, 0)["verdict"] == "미검증"                   # fewer than 48 completed pairs
    assert S.judge(48, 4, 0)["verdict"] == "PASS"                    # 48 is enough
    assert S.judge(64, 6, 1)["verdict"] == "PASS" and S.judge(64, 6, 1)["delta"] == 5
    assert S.judge(64, 4, 0, manip_ok=False)["verdict"] == "미검증"    # manipulation check failed
    assert S.judge(64, 0, 4, manip_ok=False)["verdict"] == "미검증"
    assert S.judge(47, 0, 5)["verdict"] == "미검증"                   # not enough pairs even for a HARM-sized delta
    assert S.judge(64, 0, 0)["verdict"] == "차이 없음" and S.judge(64, 2, 5)["verdict"] == "차이 없음" and S.judge(64, 1, 3)["verdict"] == "차이 없음"
    # symmetric to PASS: L-W = 3 never gives p < 0.10, so HARM needs L-W >= 4; (L,W) = (5,1) p 0.109 no, (6,1) p 0.0625 yes, (7,2) p 0.0898 yes, (6,2) p 0.1445 no
    assert S.judge(64, 1, 5)["verdict"] == "차이 없음" and S.judge(64, 1, 6)["verdict"] == "HARM" and S.judge(64, 2, 7)["verdict"] == "HARM" and S.judge(64, 2, 6)["verdict"] == "차이 없음"


def test_no_delta_plus3_combination_with_p_below_010():
    """card remark: Δ = +3 never gives p < 0.10, so a PASS needs Δ >= +4."""
    for l in range(0, 40):
        assert S.sign_test_p(l + 3, l) >= 0.125
    passes = [(w, l) for w in range(0, 20) for l in range(0, 20) if S.judge(64, w, l)["verdict"] == "PASS"]
    assert passes and min(w - l for w, l in passes) == 4


# ---------------------------------------------------------------------------------------------- pair definition
def _rec(iid, arm, status="done", wall=100.0, chars=50, hit="none"):
    return {"instance_id": iid, "bundle": arm, "status": status, "agent_wall_s": wall, "task_wall_s": wall + 10, "agent_patch_chars": chars, "budget_hit": hit, "error": None, "resolved": True}


def _grade(iid, resolved, harness_error=False):
    return {"instance_id": iid, "resolved": resolved, "harness_error": harness_error, "test_exit_code": 0 if resolved else 1}


def _synthetic(n=64):
    ids = TASKS[:n]
    recs = {"base": [_rec(i, "base") for i in ids], "v78": [_rec(i, "v78", wall=110.0) for i in ids]}
    gr = {"base": {i: _grade(i, k % 4 == 0) for k, i in enumerate(ids)}, "v78": {i: _grade(i, k % 4 == 0) for k, i in enumerate(ids)}}
    return ids, recs, gr


def test_pair_excludes_skipped_cut_missing_and_ungradable():
    ids, recs, gr = _synthetic(64)
    recs["v78"][1]["status"] = "skipped_time_guard"                     # 1: skipped in v78 -> out
    recs["base"][2]["status"] = "cut_by_time_guard"                     # 2: cut by the stage guard in v10 -> out
    del recs["v78"][3]                                                  # 3: no record at all -> out (placed first so index shifts do not matter below)
    gr["base"][ids[4]]["harness_error"] = True                          # 4: grading error -> out
    recs["base"][5]["status"] = "cut_by_task_wall_cap"                  # 5: cut by the 13-min cap is a real outcome -> stays a pair
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}] * 2)
    assert an["pairs"]["n"] == 64 - 4 and set(an["pairs"]["dropped"]) == {ids[1], ids[2], ids[3], ids[4]}
    assert an["pairs"]["dropped_by_reason"] == {"skipped_time_guard": 1, "cut_by_time_guard": 1, "기록 없음": 1, "채점 불가": 1}
    assert ids[5] in an["pairs"]["per_task"]


def test_w_l_counts_and_delta():
    ids, recs, gr = _synthetic(64)
    for k in (10, 11, 12, 13, 14):                                      # five tasks only v78 solves
        gr["base"][ids[k]]["resolved"], gr["v78"][ids[k]]["resolved"] = False, True
    gr["base"][ids[20]]["resolved"], gr["v78"][ids[20]]["resolved"] = True, False   # one only v10 solves
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}] * 2)
    p = an["pairs"]
    assert (p["n"], p["w"], p["l"]) == (64, 5, 1) and an["judge"]["delta"] == 4 and an["judge"]["verdict"] == "차이 없음"   # W5 L1 -> p 0.109
    gr["base"][ids[21]]["resolved"], gr["v78"][ids[21]]["resolved"] = False, True
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}] * 2)
    assert (an["pairs"]["w"], an["pairs"]["l"], an["judge"]["verdict"]) == (6, 1, "PASS")
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}, {"ok": False, "reasons": ["x"]}])
    assert an["judge"]["verdict"] == "미검증"
    an = S.analyze(ids, recs, gr, kernel_manip=[])
    assert an["judge"]["verdict"] == "미검증"                           # no manipulation record at all


def test_time_ratio_is_per_pair():
    ids, recs, gr = _synthetic(64)
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}] * 2)
    assert an["time"]["n"] == 64 and an["time"]["mean_of_ratios"] == pytest.approx(1.1) and an["time"]["median_of_ratios"] == pytest.approx(1.1) and not an["time"]["warn_over_1.15"]
    for r in recs["v78"]:
        r["agent_wall_s"] = 130.0
    an = S.analyze(ids, recs, gr, kernel_manip=[{"ok": True, "reasons": []}] * 2)
    assert an["time"]["mean_of_ratios"] == pytest.approx(1.3) and an["time"]["warn_over_1.15"]


# ---------------------------------------------------------------------------------------------- noise control, power
def test_noise_control_reproduces_206_pairs_10_disagreements():
    n = S.noise_control(S.history_runs())
    assert (n["n_runs"], n["n_pairs"], n["n_disagree"]) == (9, 206, 10)
    assert round(n["disagree_rate"], 3) == 0.049


def test_power_table_reproduces_the_card():
    """n=64: PASS card values (t_e2892d31, tol 0.03 now) and the symmetric-HARM card values (t_7fff80d2: effect -3pp 0.15, effect 0 0.016)."""
    n = S.noise_control(S.history_runs())
    rows, ok = S.power_table(n["disagree_rate"], 64)
    assert ok
    by = {r["effect"]: r for r in rows}
    for e in (0.0, 0.0145, 0.047):
        assert abs(by[e]["exact"]["PASS"] - S.CARD_POWER[64]["pass"][e]) <= 0.03, (e, by[e])
        assert abs(by[e]["mc"]["PASS"] - S.CARD_POWER[64]["pass"][e]) <= 0.03, (e, by[e])        # the 4,000-draw simulation too
    for e, v in ((-0.03, 0.15), (0.0, 0.016)):
        assert abs(by[e]["exact"]["HARM"] - v) <= 0.03 and abs(by[e]["mc"]["HARM"] - v) <= 0.03, (e, by[e])


def test_power_table_n108_reproduces_the_card():
    """t_7fff80d2: n=108 PASS 0 / +1.45 / +4.7pp -> 0.035 / 0.138 / 0.51 ; symmetric HARM -3pp 0.294, effect 0 0.035 ; tolerance 0.03 (exact and 4,000-draw simulation)."""
    n = S.noise_control(S.history_runs())
    rows, ok = S.power_table(n["disagree_rate"], 108)
    assert ok
    by = {r["effect"]: r for r in rows}
    for e, v in ((0.0, 0.035), (0.0145, 0.138), (0.047, 0.51)):
        assert abs(by[e]["exact"]["PASS"] - v) <= 0.03 and abs(by[e]["mc"]["PASS"] - v) <= 0.03, (e, by[e])
    for e, v in ((-0.03, 0.294), (0.0, 0.035)):
        assert abs(by[e]["exact"]["HARM"] - v) <= 0.03 and abs(by[e]["mc"]["HARM"] - v) <= 0.03, (e, by[e])


def test_old_harm_rule_would_have_flagged_13pct_at_n108_and_the_symmetric_rule_does_not():
    """card remark: with HARM = (Δ <= -3) alone, effect 0 at n=108 gives 13.4% false HARM; the symmetric rule gives 3.5%."""
    q = 10 / 206
    pw = pl = q / 2
    pt = 1 - q
    from math import comb
    n = 108
    old = sum(comb(n, w) * comb(n - w, l) * pw ** w * pl ** l * pt ** (n - w - l) for w in range(n + 1) for l in range(n - w + 1) if l - w >= 3 and not (w - l >= 3 and S.sign_test_p(w, l) < 0.10))
    assert old == pytest.approx(0.134, abs=0.01)
    assert S.power_exact(0.0, q, 108)["HARM"] == pytest.approx(0.035, abs=0.01)


def test_min_pairs_is_75_percent_of_the_task_count():
    assert S.min_pairs_for(64) == 48 and S.min_pairs_for(108) == 81 and S.min_pairs_for(None) == 48


def test_n108_card_cases_w0l4_harm_w1l4_no_difference_80_pairs_unverified():
    """t_7fff80d2 required tests."""
    j = S.judge(108, 0, 4, n_total=108)
    assert j["verdict"] == "HARM" and j["delta"] == -4 and j["p_harm"] == pytest.approx(0.0625)          # W0 L4 -> HARM
    j = S.judge(108, 1, 4, n_total=108)
    assert j["verdict"] == "차이 없음" and j["p_harm"] == pytest.approx(0.1875)                           # W1 L4 -> no difference (L-W = 3, p 0.1875)
    j = S.judge(80, 0, 4, n_total=108)
    assert j["verdict"] == "미검증" and "80 < 81" in j["reason"]                                          # 80 pairs < 81 -> unverified (even with a HARM-looking W/L)
    assert S.judge(81, 0, 4, n_total=108)["verdict"] == "HARM"                                           # 81 is enough
    assert S.judge(80, 5, 0, n_total=108)["verdict"] == "미검증" and S.judge(81, 5, 0, n_total=108)["verdict"] == "PASS"
    assert S.judge(108, 0, 4, manip_ok=False, n_total=108)["verdict"] == "미검증"
    # a 64-pair table is unverified for n=108 (needs 81) but fine for n=64 (needs 48)
    assert S.judge(64, 5, 0, n_total=108)["verdict"] == "미검증" and S.judge(64, 5, 0, n_total=64)["verdict"] == "PASS"


def test_analyze_108_uses_75_percent_and_symmetric_harm():
    ids, recs, gr = _synthetic(108)
    for k in range(4):                                                   # v10 alone solves 4 -> W0 L4
        gr["base"][ids[k * 4 + 1]]["resolved"], gr["v78"][ids[k * 4 + 1]]["resolved"] = True, False
    ok2 = [{"ok": True, "reasons": []}] * 2
    an = S.analyze(ids, recs, gr, kernel_manip=ok2)
    assert an["n_tasks"] == 108 and an["pairs"]["n"] == 108 and (an["pairs"]["w"], an["pairs"]["l"]) == (0, 4) and an["judge"]["verdict"] == "HARM"
    for i in range(28):                                                  # drop 28 pairs -> 80 completed < 81
        recs["v78"][i]["status"] = "skipped_time_guard"
    an = S.analyze(ids, recs, gr, kernel_manip=ok2)
    assert an["pairs"]["n"] == 80 and an["judge"]["verdict"] == "미검증"
    txt = S.render(an)
    assert "V4 n=80" in txt and "완료된 짝: 80" in txt


def test_power_exact_is_a_probability_distribution():
    for e in (-0.03, 0.0, 0.047):
        assert sum(S.power_exact(e, 10 / 206).values()) == pytest.approx(1.0, abs=1e-9)


# ---------------------------------------------------------------------------------------------- generator
def _gen(out):
    r = subprocess.run([sys.executable, "src/make_v4sub_v78_kernel.py", "--out-root", str(out)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_generator_deterministic_and_committed_equal(tmp_path):
    a, b = _gen(tmp_path / "a"), _gen(tmp_path / "b")
    for k in ("v4sub_v78_k1", "v4sub_v78_k2"):
        for f in (f"{k}.py", "kernel-metadata.json"):
            assert _sha(a / k / f) == _sha(b / k / f) == _sha(ROOT / "kernels" / k / f), (k, f)


def test_existing_kernels_regenerate_byte_identical(tmp_path):
    """lora_v7_verify and v4full_v10 are untouched: regenerating gives the committed bytes (2/2)."""
    r = subprocess.run([sys.executable, "src/make_lora_v7_verify_kernel.py", "--out-dir", str(tmp_path / "v7")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([sys.executable, "src/make_compare2_kernel.py", "v4full", str(tmp_path / "full")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for fresh, kdir, nb in ((tmp_path / "v7", "lora_v7_verify", "lora_v7_verify"), (tmp_path / "full", "v4full_v10", "v4full_v10")):
        for f in (f"{nb}.py", "kernel-metadata.json"):
            assert (fresh / f).read_bytes() == (ROOT / "kernels" / kdir / f).read_bytes(), (kdir, f)


def test_task_order_is_the_first_64_of_v4full_pick_and_halves_are_disjoint():
    out = subprocess.run([sys.executable, "src/v4full_pick.py"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "108"
    pick = [ln.split()[1] for ln in out[1:]]
    assert len(pick) == 108
    ns = {}
    for key in ("k1", "k2"):
        ns[key] = {}
        exec(compile("\n".join(ln for ln in K[key].read_text().splitlines() if ln.startswith(("TASK_IDS = ", "ORDER_OFFSET = ", "ARM_ORDER = "))), "k", "exec"), ns[key])  # noqa: S102
    assert ns["k1"]["TASK_IDS"] == pick[:32] and ns["k2"]["TASK_IDS"] == pick[32:64]
    assert ns["k1"]["TASK_IDS"] + ns["k2"]["TASK_IDS"] == pick[:64]                       # diff 0 lines against v4full_pick output (first 64)
    assert len(ns["k1"]["TASK_IDS"]) == len(ns["k2"]["TASK_IDS"]) == 32 and not set(ns["k1"]["TASK_IDS"]) & set(ns["k2"]["TASK_IDS"])
    assert (ns["k1"]["ORDER_OFFSET"], ns["k2"]["ORDER_OFFSET"]) == (0, 32)
    assert ns["k1"]["ARM_ORDER"] == ["base", "v78"] and ns["k2"]["ARM_ORDER"] == ["v78", "base"]
    assert pick[0] == "fastapi_5077" and pick[1] == "rich_4006"


def test_task_order_matches_the_work_log_line():
    """docs/gemma4_작업총정리.md (line ~1654) lists `0:fastapi_5077 1:rich_4006 ...`: the first 64 must be the same."""
    txt = (ROOT / "docs/gemma4_작업총정리.md").read_text(encoding="utf-8")
    m = [ln for ln in txt.splitlines() if ln.lstrip().startswith("0:fastapi_5077 1:rich_4006")]
    assert m
    logged = [t for _, t in re.findall(r"(\d+):([a-z]+_\d+)", m[0])]
    assert logged[:64] == MK.task_order()


def test_limits_and_metadata():
    for key, name in (("k1", "v4sub_v78_k1"), ("k2", "v4sub_v78_k2")):
        src = K[key].read_text()
        assert "LIMITS_MIN = {'setup': 6, 'server_first': 15, 'harness_first': 185, 'server_second': 15, 'harness_second': 185, 'final': 4}" in src
        assert "TOTAL_LIMIT = 410 * 60" in src and "TASK_WALL_CAP = 13 * 60" in src                       # 6h50m, 13 min
        assert 185 == 3 * 60 + 5
        assert f"BASE_SHA = '{MK.V10[1]}'" in src and f"V78_SHA = '{MK.V78[1]}'" in src
        meta = json.loads((ROOT / "kernels" / name / "kernel-metadata.json").read_text())
        assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False and meta["machine_shape"] == "NvidiaL4"
        assert meta["kernel_sources"] == ["weense/gemma4-agent-submit-v78-lora-v7"] and meta["code_file"] == f"{name}.py" and meta["id"] == f"weense/gemma4-v4sub-v78-{key}"
        assert meta["competition_sources"] == ["gemma-4-developer-agent"] and meta["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"]


def test_no_repo_name_hardcoding_and_private():
    """no competition repository name in the kernel's code/comments (task ids, the embedded bundle text and the embedded helper libraries are data and are cut out first)."""
    data = ("TASK_IDS = ", "BUNDLE_FILES = ", "EMBED_L = ", "EMBED_P = ")
    for p in (ROOT / "src/v4sub_v78/kernel_template.py", K["k1"], K["k2"]):
        code = "\n".join(ln for ln in p.read_text().splitlines() if not ln.startswith(data))
        assert not re.search(r"fastapi|textualize|tiangolo|httpx|\brich\b|\brequests\b|psf/|encode/", code, re.I), (p, re.findall(r"fastapi|textualize|tiangolo|httpx|\brich\b|\brequests\b", code, re.I))


# ---------------------------------------------------------------------------------------------- DRYRUN
def _dry(tmp, kernel="k1", zip_path=None, kernel_path=None, no_zip=False, **env):
    e = dict(os.environ, KERNEL=str(kernel_path or K[kernel]), **{k: str(v) for k, v in env.items()})
    if zip_path:
        e["ZIP"] = str(zip_path)
    if no_zip:
        e["NO_ZIP"] = "1"
    tmp.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["bash", str(ROOT / "tests/v4sub_v78/run_dryrun.sh"), str(tmp)], cwd=ROOT, capture_output=True, text=True, env=e)
    assert r.returncode == 0, r.stderr
    work = tmp / "work"
    log = (tmp / "dry.log").read_text()
    return work, log


def _read(work):
    recs = [json.loads(ln) for ln in (work / "harness_records.jsonl").read_text().splitlines()]
    return recs, json.loads((work / "v4sub_kernel_summary.json").read_text()), json.loads((work / "run_meta.json").read_text())


@pytest.mark.parametrize("key", ["k1", "k2"])
def test_dryrun_normal(tmp_path, key):
    """exit 0, 32 records per arm (all tasks, each arm), arm order as designed, manipulation OK, within TOTAL_LIMIT, outputs readable by the analysis."""
    work, log = _dry(tmp_path / key, key, V4SUB_FAKE_TASK_SCALE="0.8")
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-1500:]
    recs, summ, meta = _read(work)
    order = ["base", "v78"] if key == "k1" else ["v78", "base"]
    assert [r["bundle"] for r in recs] == [order[0]] * 32 + [order[1]] * 32
    for arm in ("base", "v78"):
        rr = [r for r in recs if r["bundle"] == arm]
        assert len(rr) == 32 and all(r["status"] == "done" for r in rr) and len({r["instance_id"] for r in rr}) == 32
        assert len(list((work / "harness" / arm / "patches").glob("*.patch"))) == 32
    assert summ["manipulation_ok"] is True and summ["stop_why"] is None and summ["within_total_limit"] is True and summ["total_elapsed_s"] <= 410 * 60
    assert summ["bundle_sha256"] == {"base": MK.V10[1], "v78": MK.V78[1]}
    assert (work / "KERNEL_STATUS.txt").read_text().strip() == "OK" and meta["final"] == "completed"
    assert list(meta["stages"])[:2] == ["B_integrity", "B_v78_zip"] and meta["stages"]["B_v78_zip"]["ok"] and meta["stages"]["B_integrity"]["ok"]
    srv = [s for s in meta["stages"] if "_server_" in s]
    assert srv == [f"S1_server_{order[0]}", f"S2_server_{order[1]}"]
    # the analysis reads it back
    kern = S.read_kernel(str(work))
    assert S.manipulation(kern)["ok"] and len(kern["records"]) == 64


def test_dryrun_guard_records_skipped_and_stays_inside_the_total_limit(tmp_path):
    """slow fake agent (x1.9): arms run out of time; skipped rows appear (status skipped_time_guard), tasks that start have the full 13-min cap, the kernel ends inside 6h50m."""
    for key in ("k1", "k2"):
        work, log = _dry(tmp_path / key, key, V4SUB_FAKE_TASK_SCALE="1.9")
        assert log.rstrip().endswith("exit 0"), log[-1500:]
        recs, summ, meta = _read(work)
        sk = [r for r in recs if r["status"] == "skipped_time_guard"]
        assert sk and summ["within_total_limit"] and summ["total_elapsed_s"] <= 410 * 60, (len(sk), summ["total_elapsed_s"])
        assert len(recs) == 64                                          # a skipped task still has a row, in both arms
        for arm in ("base", "v78"):
            assert len([r for r in recs if r["bundle"] == arm]) == 32
        assert not [r for r in recs if r["status"] == "cut_by_time_guard"]
        started_after_skip = False
        for arm in ("base", "v78"):                                     # a skipped task is never followed by a started one inside the same arm
            seq = [r["status"] == "skipped_time_guard" for r in recs if r["bundle"] == arm]
            if True in seq:
                assert all(seq[seq.index(True):]), arm
                started_after_skip = True
        assert started_after_skip


def test_dryrun_13_minute_cap_cuts_a_task(tmp_path):
    work, log = _dry(tmp_path / "cap", "k1", V4SUB_FAKE_TASK_SCALE="3.2", V4SUB_FAKE_START_S="1")
    recs, summ, meta = _read(work)
    cuts = [r for r in recs if r["status"] == "cut_by_task_wall_cap"]
    assert cuts and all("780" in (r["error"] or "") for r in cuts), [r["error"] for r in cuts][:2]
    assert summ["within_total_limit"]


# ---------------------------------------------------------------------------------------------- tamper (1 byte) and missing zip
def _abort_asserts(work, final_prefix, allowed_stages):
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith(final_prefix), meta["final"]
    assert set(meta["stages"]) <= set(allowed_stages) and not any("server" in s for s in meta["stages"]), list(meta["stages"])    # no server started
    assert not (work / "harness").exists() and not (work / "harness_records.jsonl").exists() and not (work / "vllm_server.log").exists()   # no output folder
    assert sorted(p.name for p in work.iterdir()) == ["KERNEL_STATUS.txt", "run_meta.json"]
    assert (work / "KERNEL_STATUS.txt").read_text().startswith("ABORT B")


def test_tamper_v10_bundle_string_one_byte_aborts_before_any_server(tmp_path):
    src = K["k1"].read_text()
    needle = "model: gemma-4-31b-it-qat-w4a16-ct"
    assert src.count(needle) >= 1
    bad = src.replace(needle, "model: gemma-4-31b-it-qat-w4a16-cu", 1)                 # 1 byte: t -> u
    assert len(bad) == len(src) and sum(a != b for a, b in zip(bad, src)) == 1
    kp = tmp_path / "tampered_k1.py"
    kp.write_text(bad)
    work, log = _dry(tmp_path / "run", kernel_path=kp)
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: v10 bundle sha", ["B_integrity"])
    # the v78 stage was never reached either
    assert "B_v78_zip" not in json.loads((work / "run_meta.json").read_text())["stages"]


def test_tamper_v78_zip_one_byte_aborts_before_any_server(tmp_path):
    z = tmp_path / "tampered.zip"
    b = bytearray(V78_ZIP.read_bytes())
    b[len(b) // 2] ^= 0x01                                                              # 1 byte in the middle of the 86 MB zip
    z.write_bytes(bytes(b))
    assert _sha(z) != MK.V78[1]
    work, log = _dry(tmp_path / "run", zip_path=z)
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: submission.zip sha256", ["B_integrity", "B_v78_zip"])
    z.unlink()


def test_missing_v78_zip_aborts_before_any_server(tmp_path):
    work, log = _dry(tmp_path / "run", no_zip=True)
    _abort_asserts(work, "ABORT B: no submission.zip", ["B_integrity", "B_v78_zip"])


# ---------------------------------------------------------------------------------------------- manipulation check negative
@pytest.mark.parametrize("env", [{"V4SUB_FAKE_NO_ADAPTER": 1}, {"V4SUB_FAKE_SAME_OUTPUT": 1}])
@pytest.mark.parametrize("key", ["k1", "k2"])
def test_manipulation_check_failure_makes_the_kernel_unverified(tmp_path, key, env):
    """the fake server does not list the adapter (or answers identically): the kernel stops after the v78 server's check, and the analysis says 미검증 (also with a clean-looking result)."""
    work, log = _dry(tmp_path / "run", key, V4SUB_FAKE_TASK_SCALE="0.8", **env)
    assert log.rstrip().endswith("exit 0")
    recs, summ, meta = _read(work) if (work / "harness_records.jsonl").exists() else ([], json.loads((work / "v4sub_kernel_summary.json").read_text()), json.loads((work / "run_meta.json").read_text()))
    assert summ["manipulation_ok"] is False and summ["stop_why"].startswith("manipulation check failed")
    assert (work / "KERNEL_STATUS.txt").read_text().startswith("STOPPED")
    if key == "k1":                                                                    # base arm done, v78 arm never ran
        assert {r["bundle"] for r in recs} == {"base"} and len(recs) == 32
    else:                                                                              # v78 server first: the plain server (base arm) is never started
        assert recs == [] and "S2_server_base" not in meta["stages"]
    kern = S.read_kernel(str(work))
    m = S.manipulation(kern)
    assert not m["ok"]
    # a verdict from such a kernel is 미검증 even if the grades would say PASS
    ids, r_, gr = _synthetic(64)
    for k in range(10):
        gr["base"][ids[k]]["resolved"], gr["v78"][ids[k]]["resolved"] = False, True
    an = S.analyze(ids, r_, gr, kernel_manip=[m, {"ok": True, "reasons": []}])
    assert an["pairs"]["w"] == 10 and an["judge"]["verdict"] == "미검증"


# ---------------------------------------------------------------------------------------------- end to end: dryrun outputs -> analysis (fake grades)
def test_end_to_end_with_fake_grades(tmp_path, capsys):
    w1, _ = _dry(tmp_path / "k1", "k1", V4SUB_FAKE_TASK_SCALE="0.8")
    w2, _ = _dry(tmp_path / "k2", "k2", V4SUB_FAKE_TASK_SCALE="0.8")
    order = MK.task_order()
    gb, gv = tmp_path / "grade_base.jsonl", tmp_path / "grade_v78.jsonl"
    solved_base = {t for k, t in enumerate(order) if k % 3 == 0}
    solved_v78 = (solved_base - set(order[:3:3])) | {order[1], order[2], order[4], order[5], order[7]}      # >= 5 tasks only v78 solves
    w_ids = solved_v78 - solved_base
    l_ids = solved_base - solved_v78
    for path, solved in ((gb, solved_base), (gv, solved_v78)):
        path.write_text("".join(json.dumps(_grade(t, t in solved)) + "\n" for t in order))
    rc = S.main(["--k1", str(w1), "--k2", str(w2), "--grade-base", str(gb), "--grade-v78", str(gv)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "완료된 짝: 64" in out and f"W(v78만 해결) {len(w_ids)} / L(v10만 해결) {len(l_ids)}" in out
    d = len(w_ids) - len(l_ids)
    expect = S.judge(64, len(w_ids), len(l_ids))["verdict"]
    assert f"판정: **{expect}**" in out and f"Δ(v78−v10) = {d:+d}" in out
    assert "조작 확인 (커널별)" in out and "커널 1: OK" in out and "커널 2: OK" in out
    assert "쿼터 추정 = 2 × 커널 경과시간 합" in out and "추정" in out
    assert "실패 분류 (AGENTS §4)" in out and "부록 A" in out and "206쌍 중 갈림 10쌍" in out and "재현됨" in out
    assert "시간 비율" in out and "평균" in out


def test_grade_time_estimate_text():
    t = S.grade_time_estimate()
    assert t and "128패치" in t
