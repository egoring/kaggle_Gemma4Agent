"""tests/v4one — single-arm candidate kernels (v69one / v46one / v12one, 108 tasks, 2 x 54) + candidate-mode aggregation (kanban t_83f4519f).
Generator (6 new kernels deterministic, existing 4 byte-identical), task order, pinned bundle shas, limits/metadata, DRYRUN (virtual clock, 6/6), guard, tamper (6/6),
served-ids negative check, candidate-mode analysis end to end with fake grades (PASS / HARM / 80 pairs / harness errors / sha / adapter / foreign candidate).
Run: bash tests/run_tests.sh tests/v4one -q     (DRYRUN subprocesses use .venv_h0211, CPU only; no Docker, no GPU, no network).
"""
import hashlib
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
sys.path.insert(0, str(ROOT / "analysis" / "v4one"))
import make_v4sub_v78_kernel as MK  # noqa: E402
import quota_estimate as Q  # noqa: E402
import v4sub_v78_summary as S  # noqa: E402

CANDS = {"v69": ("v69_nog_time10", "238f83bc", 15, 360, 400, 10), "v46": ("v46_argguard", "bc0237f3", 13, 315, 350, 8), "v12": ("v12_noscratch", "f027ff6e", 13, 315, 350, 8)}
SET_OF = {"v69": "v69one", "v46": "v46one", "v12": "v12one"}
KS = {(c, k): ROOT / f"kernels/v4one_{c}_{k}/v4one_{c}_{k}.py" for c in CANDS for k in ("k1", "k2")}
ALL_KERNELS = [(c, k) for c in CANDS for k in ("k1", "k2")]
OLD_KERNELS = ("v4sub_v78_k1", "v4sub_v78_k2", "v4full_v78_k1", "v4full_v78_k2")
VALSET = sorted((ROOT / "data/valset/valset_v4.txt").read_text().split())


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _gen(out, *extra):
    r = subprocess.run([sys.executable, "src/make_v4sub_v78_kernel.py", "--out-root", str(out), *extra], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def _dry(tmp, kernel_path, **env):
    e = dict(os.environ, KERNEL=str(kernel_path), NO_ZIP="1", **{k: str(v) for k, v in env.items()})
    tmp.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["bash", str(ROOT / "tests/v4sub_v78/run_dryrun.sh"), str(tmp)], cwd=ROOT, capture_output=True, text=True, env=e)
    assert r.returncode == 0, r.stderr
    return tmp / "work", (tmp / "dry.log").read_text()


def _read(work):
    recs = [json.loads(ln) for ln in (work / "harness_records.jsonl").read_text().splitlines()]
    return recs, json.loads((work / "v4one_kernel_summary.json").read_text()), json.loads((work / "run_meta.json").read_text())


def _vars(path, names=("TASK_IDS = ", "ORDER_OFFSET = ")):
    ns = {}
    exec(compile("\n".join(ln for ln in Path(path).read_text().splitlines() if ln.startswith(names)), "k", "exec"), ns)  # noqa: S102
    return ns


# ---------------------------------------------------------------------------------------------- generator
def test_generator_new_kernels_deterministic_and_equal_to_committed(tmp_path):
    """two generator runs of --set one: 6 kernels x (py + metadata) identical across runs and equal to the committed kernels/."""
    a, b = _gen(tmp_path / "a", "--set", "one"), _gen(tmp_path / "b", "--set", "one")
    assert sorted(p.name for p in a.iterdir()) == sorted(f"v4one_{c}_{k}" for c, k in ALL_KERNELS) and len(list(a.iterdir())) == 6
    for c, k in ALL_KERNELS:
        n = f"v4one_{c}_{k}"
        for f in (f"{n}.py", "kernel-metadata.json"):
            assert _sha(a / n / f) == _sha(b / n / f) == _sha(ROOT / "kernels" / n / f), (n, f)


def test_generator_existing_kernels_byte_identical_and_all_is_unchanged(tmp_path):
    """default --set all still writes ONLY the 4 old kernels and they equal the committed ones byte for byte (py + metadata = 8 files)."""
    a = _gen(tmp_path / "all")
    assert sorted(p.name for p in a.iterdir()) == sorted(OLD_KERNELS)
    for n in OLD_KERNELS:
        for f in (f"{n}.py", "kernel-metadata.json"):
            assert _sha(a / n / f) == _sha(ROOT / "kernels" / n / f), (n, f)


@pytest.mark.parametrize("cand", list(CANDS))
def test_generator_single_set_writes_only_that_candidate(tmp_path, cand):
    _gen(tmp_path / "x", "--set", SET_OF[cand])
    assert sorted(p.name for p in (tmp_path / "x").iterdir()) == [f"v4one_{cand}_k1", f"v4one_{cand}_k2"]


# ---------------------------------------------------------------------------------------------- tasks
def test_task_order_is_all_108_of_v4full_pick_halves_disjoint_for_all_six():
    out = subprocess.run([sys.executable, "src/v4full_pick.py"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "108"
    pick = [ln.split()[1] for ln in out[1:]]
    assert len(pick) == 108
    for c in CANDS:
        n1, n2 = _vars(KS[c, "k1"]), _vars(KS[c, "k2"])
        assert n1["TASK_IDS"] == pick[:54] and n2["TASK_IDS"] == pick[54:108] and n1["TASK_IDS"] + n2["TASK_IDS"] == pick     # diff 0 lines against the v4full_pick output
        assert len(n1["TASK_IDS"]) == len(n2["TASK_IDS"]) == 54 and not set(n1["TASK_IDS"]) & set(n2["TASK_IDS"])
        assert sorted(n1["TASK_IDS"] + n2["TASK_IDS"]) == VALSET
        assert (n1["ORDER_OFFSET"], n2["ORDER_OFFSET"]) == (0, 54)


# ---------------------------------------------------------------------------------------------- bundle shas
@pytest.mark.parametrize("cand", list(CANDS))
def test_pinned_bundle_sha_equals_the_zip_and_the_kernel_embeds_it(cand):
    name, short, *_ = CANDS[cand]
    s = MK.ONE_SETS[SET_OF[cand]]
    assert s["cand"] == name and s["sha"].startswith(short)
    assert _sha(ROOT / "submissions" / f"{name}.zip") == s["sha"]                          # pinned value == measured zip
    for k in ("k1", "k2"):
        src = KS[cand, k].read_text()
        assert f"CAND_SHA = '{s['sha']}'" in src and f"CAND_NAME = '{name}'" in src and f"ARM = '{cand}'" in src
        assert "adapters/" not in "".join(re.findall(r"^BUNDLE_FILES = .*$", src, re.M)).replace("'adapters/'", "")    # no adapter files embedded


# ---------------------------------------------------------------------------------------------- limits / metadata
@pytest.mark.parametrize("cand", list(CANDS))
def test_limits_metadata_unchanged_numbers(cand):
    name, short, cap, harness, total, max_time = CANDS[cand]
    for k in ("k1", "k2"):
        src = KS[cand, k].read_text()
        lim = {"setup": 6, "server_first": 15, "harness_first": harness, "final": 4}
        assert f"LIMITS_MIN = {lim!r}" in src and f"TOTAL_LIMIT = {total} * 60" in src and f"TASK_WALL_CAP = {cap} * 60" in src and f"CAND_MAX_TIME_MIN = {max_time}" in src
        assert sum(lim.values()) <= total
        meta = json.loads((ROOT / "kernels" / f"v4one_{cand}_{k}" / "kernel-metadata.json").read_text())
        assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False and meta["machine_shape"] == "NvidiaL4"
        assert meta["kernel_sources"] == [] and meta["code_file"] == f"v4one_{cand}_{k}.py" and meta["id"] == f"weense/gemma4-v4one-{cand}-{k}"
        full = json.loads((ROOT / "kernels/v4full_v78_k1/kernel-metadata.json").read_text())
        for f in ("dataset_sources", "competition_sources", "model_sources", "machine_shape", "docker_image", "language", "kernel_type"):
            assert meta[f] == full[f], f                                                    # same wheelhouse / model / image as the v4full_v78 kernels
        assert meta["id"] != full["id"]


def test_v69_has_the_10_minute_bundle_limits_and_the_others_the_8_minute_ones():
    assert (MK.ONE_SETS["v69one"]["task_cap"], MK.ONE_SETS["v69one"]["harness"], MK.ONE_SETS["v69one"]["total"]) == (15, 360, 400)
    for n in ("v46one", "v12one"):
        assert (MK.ONE_SETS[n]["task_cap"], MK.ONE_SETS[n]["harness"], MK.ONE_SETS[n]["total"]) == (13, 315, 350)
    for c in CANDS:
        files = MK.one_bundle_files(SET_OF[c])
        assert re.search(rf"max_time_minutes:\s*{CANDS[c][5]}\s*$", files["eval_config.yaml"], re.M)


def test_no_repo_name_hardcoding():
    data = ("TASK_IDS = ", "BUNDLE_FILES = ", "EMBED_L = ", "EMBED_P = ")
    for p in KS.values():
        code = "\n".join(ln for ln in p.read_text().splitlines() if not ln.startswith(data))
        assert not re.search(r"fastapi|textualize|tiangolo|httpx|\brich\b|\brequests\b|psf/|encode/", code, re.I), p


# ---------------------------------------------------------------------------------------------- DRYRUN
@pytest.fixture(scope="module")
def dry_normal(tmp_path_factory):
    base = tmp_path_factory.mktemp("dry_normal")
    out = {}
    for c, k in ALL_KERNELS:
        out[c, k], log = _dry(base / f"{c}_{k}", KS[c, k], V4SUB_FAKE_TASK_SCALE="0.8")
        assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-1500:]
    return out


@pytest.mark.parametrize("cand,k", ALL_KERNELS)
def test_dryrun_normal_54_records(dry_normal, cand, k):
    """virtual clock, agent x0.8: exit 0, 54 rows, all done, one arm named after the candidate, served ids adapter-free, inside TOTAL, no v10 / v78 rows."""
    work = dry_normal[cand, k]
    recs, summ, meta = _read(work)
    total = CANDS[cand][4] * 60
    assert len(recs) == 54 and all(r["status"] == "done" and r["bundle"] == cand for r in recs) and len({r["instance_id"] for r in recs}) == 54
    assert [r["instance_id"] for r in recs] == _vars(KS[cand, k])["TASK_IDS"]
    assert len(list((work / "harness" / cand / "patches").glob("*.patch"))) == 54 and not (work / "harness" / "base").exists()
    assert summ["stop_why"] is None and summ["within_total_limit"] is True and summ["total_elapsed_s"] <= total
    assert summ["adapter_free"] is True and summ["served_ids_check"]["adapter_free"] is True and summ["served_ids_check"]["served_model_ids"] == ["fake-base"]
    assert summ["bundle_sha256"] == {cand: MK.ONE_SETS[SET_OF[cand]]["sha"]} and summ["candidate"] == CANDS[cand][0] and summ["arm"] == cand
    assert (work / "KERNEL_STATUS.txt").read_text().strip() == "OK" and meta["final"] == "completed"
    assert list(meta["stages"])[:2] == ["B_integrity", "S0_diag"] and meta["stages"]["B_integrity"]["ok"] and "S1_server" in meta["stages"] and "S_served_ids" in meta["stages"]
    assert not any("adapter" in str(v).lower() and "lora" in str(v).lower() for v in (meta["stages"]["C_plan"]["vllm_cmd"],))      # no LoRA flags / modules in the server command
    m = S.manipulation_candidate(S.read_kernel(str(work)), cand)
    assert m["ok"], m


@pytest.mark.parametrize("cand", list(CANDS))
def test_dryrun_guard_records_skipped_and_stays_inside_total(tmp_path, cand):
    """slow fake agent (x1.9): the arm runs out of harness time; skipped rows appear only at the tail, nothing is cut by the guard, the kernel ends inside TOTAL_LIMIT."""
    for k in ("k1", "k2"):
        work, log = _dry(tmp_path / k, KS[cand, k], V4SUB_FAKE_TASK_SCALE="1.9")
        assert log.rstrip().endswith("exit 0"), log[-1500:]
        recs, summ, meta = _read(work)
        sk = [r for r in recs if r["status"] == "skipped_time_guard"]
        assert sk and summ["within_total_limit"] and summ["total_elapsed_s"] <= CANDS[cand][4] * 60, (len(sk), summ["total_elapsed_s"])
        assert len(recs) == 54                                           # a skipped task still has a row
        assert not [r for r in recs if r["status"] == "cut_by_time_guard"]
        seq = [r["status"] == "skipped_time_guard" for r in recs]
        assert all(seq[seq.index(True):])                                # never a started task after a skipped one
        assert summ["arms"][cand]["skipped_time_guard"] == [r["instance_id"] for r in sk]


@pytest.mark.parametrize("cand,scale,cap_s", [("v46", "3.2", 780), ("v12", "3.2", 780), ("v69", "4.0", 900)])
def test_dryrun_task_cap_cuts_a_task(tmp_path, cand, scale, cap_s):
    work, log = _dry(tmp_path / "cap", KS[cand, "k1"], V4SUB_FAKE_TASK_SCALE=scale, V4SUB_FAKE_START_S="1")
    recs, summ, meta = _read(work)
    cuts = [r for r in recs if r["status"] == "cut_by_task_wall_cap"]
    assert cuts and all(str(cap_s) in (r["error"] or "") for r in cuts), [r["error"] for r in cuts][:2]
    assert summ["within_total_limit"]


# ---------------------------------------------------------------------------------------------- tamper (1 byte) / served ids negative
@pytest.mark.parametrize("cand,k", ALL_KERNELS)
def test_tamper_bundle_string_one_byte_aborts_before_any_server(tmp_path, cand, k):
    src = KS[cand, k].read_text()
    needle = "model: gemma-4-31b-it-qat-w4a16-ct"
    assert src.count(needle) >= 1
    bad = src.replace(needle, "model: gemma-4-31b-it-qat-w4a16-cu", 1)
    assert len(bad) == len(src) and sum(a != b for a, b in zip(bad, src)) == 1
    kp = tmp_path / "tampered.py"
    kp.write_text(bad)
    work, log = _dry(tmp_path / "run", kp)
    assert log.rstrip().endswith("exit 0")
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B") and "bundle sha" in meta["final"], meta["final"]
    assert set(meta["stages"]) == {"B_integrity"} and not any("server" in s for s in meta["stages"])                      # no server started
    assert sorted(p.name for p in work.iterdir()) == ["KERNEL_STATUS.txt", "run_meta.json"]                                 # no harness folder, no records, no server log
    assert (work / "KERNEL_STATUS.txt").read_text().startswith("ABORT B")


@pytest.mark.parametrize("cand,k", ALL_KERNELS)
def test_served_ids_with_an_adapter_stops_before_the_harness(tmp_path, cand, k):
    work, log = _dry(tmp_path / "run", KS[cand, k], V4SUB_FAKE_TASK_SCALE="0.8", V4SUB_FAKE_WITH_ADAPTER="1")
    assert log.rstrip().endswith("exit 0")
    summ = json.loads((work / "v4one_kernel_summary.json").read_text())
    assert summ["adapter_free"] is False and summ["stop_why"].startswith("served ids check failed") and summ["served_ids_check"]["served_model_ids"] == ["fake-base", "main_lora"]
    assert not (work / "harness_records.jsonl").exists() and (work / "KERNEL_STATUS.txt").read_text().startswith("STOPPED")
    m = S.manipulation_candidate(S.read_kernel(str(work)), cand)
    assert not m["ok"] and any("served ids" in x for x in m["reasons"])


# ---------------------------------------------------------------------------------------------- candidate-mode analysis, end to end with fake grades
ORDER = MK.task_order(108)


def _grade_file(path, solved, herr=()):
    path.write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": t in herr, "test_exit_code": 0 if t in solved else 1}) + "\n" for t in ORDER))


def _base_dirs(tmp):
    """synthetic stand-ins for data/v4full_v78_gpu/k1,k2: the v10 (base) rows of the existing record (only `bundle == base` rows are used)."""
    dirs = []
    for i, ids in enumerate((ORDER[:54], ORDER[54:])):
        d = tmp / f"base_k{i + 1}"
        d.mkdir(parents=True)
        rows = [{"instance_id": t, "bundle": "base", "status": "done", "agent_wall_s": 100.0, "task_wall_s": 110.0, "agent_patch_chars": 40, "budget_hit": "none", "error": None, "resolved": True}
                for t in ids]
        rows += [dict(r, bundle="v78", agent_wall_s=999.0) for r in rows[:3]]                                    # the old v78 rows in those files must be ignored
        (d / "harness_records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        (d / "v4sub_kernel_summary.json").write_text(json.dumps({"task_ids": ids, "bundle_sha256": {"base": S.BASE_SHA, "v78": S.V78_SHA}, "total_elapsed_s": 1000}))
        dirs.append(str(d))
    return dirs


@pytest.fixture(scope="module")
def cand_outputs(dry_normal):
    return dry_normal


def _copy(src, dst):
    shutil.copytree(src, dst)
    return dst


def _run(cand, w1, w2, base, gb, gc, *extra):
    return S.main(["--candidate", cand, "--k1", str(w1), "--k2", str(w2), "--base-kernels", *base, "--n-tasks", "108", "--grade-base", str(gb), "--grade-cand", str(gc), *extra])


def _setup(tmp, cand, w_n, l_n):
    """base solves every 3rd task; the candidate solves the same set + w_n tasks only it solves - l_n tasks only v10 solves."""
    base_solved = {t for k, t in enumerate(ORDER) if k % 3 == 0}
    others = [t for k, t in enumerate(ORDER) if k % 3 != 0]
    cand_solved = (base_solved - set(sorted(base_solved, key=ORDER.index)[:l_n])) | set(others[:w_n])
    gb, gc = tmp / "gb.jsonl", tmp / "gc.jsonl"
    _grade_file(gb, base_solved)
    _grade_file(gc, cand_solved)
    return gb, gc, base_solved, cand_solved


def test_candidate_mode_pass_w4_l0(cand_outputs, tmp_path, capsys):
    """candidate-only solved 4, v10-only solved 0 -> PASS (all three candidates; label = candidate name; harness errors 0)."""
    for cand in CANDS:
        t = tmp_path / cand
        t.mkdir()
        gb, gc, bs, cs = _setup(t, cand, 4, 0)
        rc = _run(cand, cand_outputs[cand, "k1"], cand_outputs[cand, "k2"], _base_dirs(t), gb, gc)
        out = capsys.readouterr().out
        assert rc == 0 and "판정: **PASS**" in out, out[:3000]
        assert f"W({cand}만 해결) 4 / L(v10만 해결) 0" in out and "완료된 짝: 108" in out and f"Δ({cand}−v10) = +4" in out and f"# {cand} 대 v10" in out and "후보 단독 팔" in out
        assert "커널 1: OK" in out and "커널 2: OK" in out and "커널 3: OK" in out and "커널 4: OK" in out          # 2 candidate kernels + 2 v10 record kernels
        assert "하네스 오류(두 팔 합계" in out and "합계 0" in out and "쿼터 추정 = 2 × 커널 경과시간 합" in out and "v12 자리" in out and "final_pick_check.py" in out
        assert "v78" not in out.split("## 부록 A")[0].replace("v4full_v78", "").replace("v78 기록", ""), "no v78 label may leak into the candidate-mode report"


def test_candidate_mode_harm_w0_l4(cand_outputs, tmp_path, capsys):
    t = tmp_path / "h"
    t.mkdir()
    gb, gc, *_ = _setup(t, "v46", 0, 4)
    assert _run("v46", cand_outputs["v46", "k1"], cand_outputs["v46", "k2"], _base_dirs(t), gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **HARM**" in out and "W(v46만 해결) 0 / L(v10만 해결) 4" in out and "Δ(v46−v10) = -4" in out


def test_candidate_mode_80_pairs_is_unverified(cand_outputs, tmp_path, capsys):
    """28 of 108 candidate rows are skipped_time_guard -> 80 completed pairs < 81 -> 미검증, even when the rest looks like a PASS (W4 L0)."""
    t = tmp_path / "p80"
    t.mkdir()
    w1, w2 = _copy(cand_outputs["v12", "k1"], t / "c1"), _copy(cand_outputs["v12", "k2"], t / "c2")
    skip = set(ORDER[80:108])                                       # 28 tasks, none of them a W task (W tasks are the first 'other' ones)
    for w in (w1, w2):
        rows = [json.loads(ln) for ln in (w / "harness_records.jsonl").read_text().splitlines()]
        rows = [dict(r, status="skipped_time_guard", agent_wall_s=0.0, tool_calls=0, agent_patch_chars=0) if r["instance_id"] in skip else r for r in rows]
        (w / "harness_records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    gb, gc, *_ = _setup(t, "v12", 4, 0)
    assert _run("v12", w1, w2, _base_dirs(t), gb, gc) == 0
    out = capsys.readouterr().out
    assert "완료된 짝: 80" in out and "판정: **미검증**" in out and "완료된 짝 80 < 81" in out and "W(v12만 해결) 4 / L(v10만 해결) 0" in out


@pytest.mark.parametrize("n_err,verdict", [(9, "PASS"), (10, "미검증")])
def test_candidate_mode_harness_errors_ge_10_is_unverified(cand_outputs, tmp_path, capsys, n_err, verdict):
    """10 grading errors (harness_error rows, spread over tasks that are neither W nor L) -> 미검증 although 98 pairs remain and W4 L0; 9 errors -> still PASS."""
    t = tmp_path / "he"
    t.mkdir()
    gb, gc, bs, cs = _setup(t, "v46", 4, 0)
    errs = [x for x in ORDER[40:] if x not in cs and x not in bs][:n_err]
    assert len(errs) == n_err
    _grade_file(gc, cs, herr=set(errs))
    assert _run("v46", cand_outputs["v46", "k1"], cand_outputs["v46", "k2"], _base_dirs(t), gb, gc) == 0
    out = capsys.readouterr().out
    assert f"판정: **{verdict}**" in out and f"합계 {n_err}" in out
    if verdict == "미검증":
        assert "하네스 오류 10 ≥ 10" in out


def test_candidate_mode_sha_or_adapter_or_foreign_output_is_refused_or_unverified(cand_outputs, tmp_path, capsys):
    gb, gc, *_ = _setup(tmp_path, "v46", 4, 0)
    # (a) wrong bundle sha in the kernel summary -> 미검증
    a1, a2 = _copy(cand_outputs["v46", "k1"], tmp_path / "a1"), _copy(cand_outputs["v46", "k2"], tmp_path / "a2")
    sp = a1 / "v4one_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["bundle_sha256"]["v46"] = "0" * 64
    sp.write_text(json.dumps(s))
    assert _run("v46", a1, a2, _base_dirs(tmp_path / "ba"), gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **미검증**" in out and "커널 1: FAIL" in out and "번들 sha" in out
    # (b) adapter on the served ids -> 미검증
    b1, b2 = _copy(cand_outputs["v46", "k1"], tmp_path / "b1"), _copy(cand_outputs["v46", "k2"], tmp_path / "b2")
    sp = b2 / "v4one_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["served_ids_check"].update(adapter_free=False, ok=False, served_model_ids=["x", "main_lora"])
    sp.write_text(json.dumps(s))
    assert _run("v46", b1, b2, _base_dirs(tmp_path / "bb"), gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **미검증**" in out and "커널 2: FAIL" in out and "served ids" in out
    # (c) another candidate's output under --candidate v46 -> exit 2
    with pytest.raises(SystemExit) as ei:
        _run("v46", cand_outputs["v69", "k1"], cand_outputs["v69", "k2"], _base_dirs(tmp_path / "bc"), gb, gc)
    assert ei.value.code == 2
    # (d) --candidate with 64 tasks -> exit 2 ; one kernel only -> exit 2
    with pytest.raises(SystemExit) as ei:
        S.main(["--candidate", "v46", "--k1", str(cand_outputs["v46", "k1"]), "--k2", str(cand_outputs["v46", "k2"]), "--n-tasks", "64"])
    assert ei.value.code == 2
    with pytest.raises(SystemExit) as ei:
        S.main(["--candidate", "v46", "--k1", str(cand_outputs["v46", "k1"]), "--n-tasks", "108", "--grade-base", str(gb), "--grade-cand", str(gc)])
    assert ei.value.code == 2


def test_candidate_mode_run_grade_grades_only_the_candidate_patches(cand_outputs, tmp_path, monkeypatch, capsys):
    """--run-grade: one grader call, only the candidate's patches (copied into patches_<cand>), output = the candidate grade file; the v10 grade file is not touched."""
    calls = []
    gb, gc0, *_ = _setup(tmp_path, "v69", 4, 0)
    gc = tmp_path / "res" / "v4one_v69" / "v4_grade_v69.jsonl"

    def fake_run(cmd, cwd=None, **kw):
        calls.append(cmd)
        gc.write_text(gc0.read_text())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(S.subprocess, "run", fake_run)
    gb_before = gb.read_bytes()
    rc = _run("v69", cand_outputs["v69", "k1"], cand_outputs["v69", "k2"], _base_dirs(tmp_path), gb, gc, "--run-grade")
    assert rc == 0 and len(calls) == 1 and gb.read_bytes() == gb_before
    cmd = calls[0]
    assert cmd[cmd.index("--out") + 1] == str(gc) and cmd[cmd.index("--patches-dir") + 1] == str(gc.parent / "patches_v69") and "--v4-envs" in cmd
    assert len(list((gc.parent / "patches_v69").glob("*.patch"))) == 108
    assert "판정: **PASS**" in capsys.readouterr().out


def test_default_mode_output_is_unchanged_by_the_candidate_code(capsys):
    """candidate globals default to the v78 label, so the 64-task / 108-task A/B report text keeps `v78` (the other test modules assert it too)."""
    assert S.main(["--power-only"]) == 0 and S.CAND == {"mode": False, "label": "v78", "key": None}      # after the candidate-mode calls above, a default call resets the module state
    assert S.judge(108, 4, 0, n_total=108)["verdict"] == "PASS" and S.judge(108, 0, 4)["verdict"] == "HARM" and S.judge(80, 4, 0, n_total=108)["verdict"] == "미검증" and S.judge(108, 4, 0, harness_errors=50)["verdict"] == "PASS"
    assert S.judge(108, 4, 0, harness_errors=10, max_harness_errors=10)["verdict"] == "미검증" and S.judge(108, 4, 0, harness_errors=9, max_harness_errors=10)["verdict"] == "PASS"


# ---------------------------------------------------------------------------------------------- quota estimate
@pytest.mark.skipif(not ((ROOT / "results/v4full_v78/summary_stdout.txt").exists() and (ROOT / "data/v4full_v78_gpu/k1/harness_records.jsonl").exists()), reason="gitignored results/data not present")
def test_default_mode_report_on_the_real_108_run_is_byte_identical_to_the_committed_report(capsys):
    """the t_4dd14372 report (v78 vs v10, real kernel outputs + real grades) is reproduced by the changed summary script: diff 0 lines."""
    assert S.main(["--k1", str(ROOT / "data/v4full_v78_gpu/k1"), "--k2", str(ROOT / "data/v4full_v78_gpu/k2"), "--n-tasks", "108"]) == 0
    now = capsys.readouterr().out
    old = (ROOT / "results/v4full_v78/summary_stdout.txt").read_text(encoding="utf-8")
    old = old[old.index("# v78 대 v10"):].rstrip("\n")
    if old.endswith("\nrc=0"):                                   # the stored file had the shell's `rc=0` echo appended after the report
        old = old[:-len("\nrc=0")]
    assert now.rstrip("\n") == old.rstrip("\n"), "default-mode report changed"


# ---------------------------------------------------------------------------------------------- quota estimate
@pytest.mark.skipif(not (ROOT / "data/v4full_v78_gpu/k1/harness_records.jsonl").exists(), reason="v10 record kernel outputs (gitignored data/) not present")
def test_quota_estimate_inside_limits_and_doubled():
    ref, rows = Q.estimate()
    assert len(rows) == 6 and all(r["typical_min"] <= r["cap_min"] <= r["total_limit_min"] for r in rows)
    assert {r["kernel"] for r in rows} == {f"v4one_{c}_{k}" for c, k in ALL_KERNELS}
