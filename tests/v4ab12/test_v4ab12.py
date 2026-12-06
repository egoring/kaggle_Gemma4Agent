"""tests/v4ab12 — same-kernel A/B v12_noscratch vs v10_temp10 (108 tasks, 2 x 54, set `ab12`) + `--ab-arm` aggregation (kanban t_149d4ef8).
Generator (2 new kernels deterministic; the 10 existing kernels byte-identical), task order / arm crossing vs the `full` set, pinned bundle shas, limits / metadata equal to v4full_v78,
DRYRUN (virtual clock, 2/2), guard, task cap, tamper (v10 text and v12 text, 4/4), LoRA flag injection, served-ids negative check (either arm), aggregation end to end with fake grades
(PASS / HARM / 80 pairs / harness errors / sha / adapter / foreign output / bad arguments), reference speed lines, quota estimate.
Run: bash tests/run_tests.sh tests/v4ab12 -q     (DRYRUN subprocesses use .venv_h0211, CPU only; no Docker, no GPU, no network).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
import make_v4sub_v78_kernel as MK  # noqa: E402
import v4sub_v78_summary as S  # noqa: E402

_qs = importlib.util.spec_from_file_location("quota_estimate_ab12", ROOT / "analysis" / "v4ab12" / "quota_estimate_ab12.py")
Q = importlib.util.module_from_spec(_qs)
_qs.loader.exec_module(Q)

NEW = ("v4ab12_k1", "v4ab12_k2")
KS = {k: ROOT / f"kernels/v4ab12_{k}/v4ab12_{k}.py" for k in ("k1", "k2")}
OLD_ALL = ("v4sub_v78_k1", "v4sub_v78_k2", "v4full_v78_k1", "v4full_v78_k2")
OLD_ONE = tuple(f"v4one_{c}_{k}" for c in ("v69", "v46", "v12") for k in ("k1", "k2"))
VALSET = sorted((ROOT / "data/valset/valset_v4.txt").read_text().split())
V10_SHA = "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08"
V12_SHA = "f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597"
NEEDLE = "model: gemma-4-31b-it-qat-w4a16-ct"
ORDER = MK.task_order(108)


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
    return recs, json.loads((work / "v4ab12_kernel_summary.json").read_text()), json.loads((work / "run_meta.json").read_text())


def _vars(path, names=("TASK_IDS = ", "ORDER_OFFSET = ", "ARM_ORDER = ")):
    ns = {}
    exec(compile("\n".join(ln.split("  #")[0] for ln in Path(path).read_text().splitlines() if ln.startswith(names)), "k", "exec"), ns)  # noqa: S102
    return ns


# ---------------------------------------------------------------------------------------------- generator
def test_generator_new_kernels_deterministic_and_equal_to_committed(tmp_path):
    """two generator runs of --set ab12: 2 kernels x (py + metadata) identical across runs and equal to the committed kernels/ ; nothing else is written."""
    a, b = _gen(tmp_path / "a", "--set", "ab12"), _gen(tmp_path / "b", "--set", "ab12")
    assert sorted(p.name for p in a.iterdir()) == sorted(NEW) == sorted(p.name for p in b.iterdir())
    for n in NEW:
        for f in (f"{n}.py", "kernel-metadata.json"):
            assert _sha(a / n / f) == _sha(b / n / f) == _sha(ROOT / "kernels" / n / f), (n, f)


def test_generator_existing_ten_kernels_byte_identical(tmp_path):
    """--set all (4 kernels) and --set one (6 kernels) regenerate the committed kernels byte for byte (py + metadata = 20 files); --set all does not write ab12."""
    a, o = _gen(tmp_path / "all"), _gen(tmp_path / "one", "--set", "one")
    assert sorted(p.name for p in a.iterdir()) == sorted(OLD_ALL) and sorted(p.name for p in o.iterdir()) == sorted(OLD_ONE)
    n_files = 0
    for root_, names in ((a, OLD_ALL), (o, OLD_ONE)):
        for n in names:
            for f in (f"{n}.py", "kernel-metadata.json"):
                assert _sha(root_ / n / f) == _sha(ROOT / "kernels" / n / f), (n, f)
                n_files += 1
    assert n_files == 20


# ---------------------------------------------------------------------------------------------- tasks, arm crossing
def test_tasks_are_all_108_of_v4full_pick_halves_disjoint():
    out = subprocess.run([sys.executable, "src/v4full_pick.py"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    assert out[0] == "108"
    pick = [ln.split()[1] for ln in out[1:]]
    v1, v2 = _vars(KS["k1"]), _vars(KS["k2"])
    assert v1["TASK_IDS"] == pick[:54] and v2["TASK_IDS"] == pick[54:] and v1["TASK_IDS"] + v2["TASK_IDS"] == pick       # diff 0 against the v4full_pick output
    assert len(v1["TASK_IDS"]) == len(v2["TASK_IDS"]) == 54 and not set(v1["TASK_IDS"]) & set(v2["TASK_IDS"]) and sorted(pick) == VALSET
    assert (v1["ORDER_OFFSET"], v2["ORDER_OFFSET"]) == (0, 54)


def test_arm_order_crossing_equals_full_per_task():
    """per task: the arm that runs first / second in ab12 is the same slot as in the v4full_v78 kernels (v78 slot -> v12)."""
    def slots(paths):
        out = {}
        for p in paths:
            v = _vars(p)
            for t in v["TASK_IDS"]:
                out[t] = [("cand" if a in ("v78", "v12") else a) for a in v["ARM_ORDER"]]
        return out
    full = slots([ROOT / f"kernels/v4full_v78_{k}/v4full_v78_{k}.py" for k in ("k1", "k2")])
    ab = slots(KS.values())
    assert len(ab) == 108 and ab == full
    assert _vars(KS["k1"])["ARM_ORDER"] == ["base", "v12"] and _vars(KS["k2"])["ARM_ORDER"] == ["v12", "base"]


# ---------------------------------------------------------------------------------------------- pinned shas
def test_pinned_bundle_shas_equal_the_zips_and_the_kernel_embeds_them():
    assert _sha(ROOT / "submissions/v10_temp10.zip") == V10_SHA == MK.V10[1]
    assert _sha(ROOT / "submissions/v12_noscratch.zip") == V12_SHA == MK.AB12["sha"]
    for k, p in KS.items():
        src = p.read_text()
        assert f"BASE_SHA = '{V10_SHA}'" in src and f"CAND_SHA = '{V12_SHA}'" in src and "CAND_KEY = 'v12'" in src and "CAND_NAME = 'v12_noscratch'" in src
        assert V12_SHA[:8] == "f027ff6e" and V10_SHA[:8] == "b217467b"


# ---------------------------------------------------------------------------------------------- limits / metadata
def _limits(src):
    return {n: re.search(rf"^{n} = (.*?)\s*(#.*)?$", src, re.M).group(1) for n in ("LIMITS_MIN", "TOTAL_LIMIT", "TASK_WALL_CAP", "NEXT_TASK_MIN_S", "SAVE_RESERVE")}


@pytest.mark.parametrize("k", ["k1", "k2"])
def test_limits_and_metadata_equal_the_full_set(k):
    ab, full = KS[k].read_text(), (ROOT / f"kernels/v4full_v78_{k}/v4full_v78_{k}.py").read_text()
    assert _limits(ab) == _limits(full)
    assert f"LIMITS_MIN = {MK.SETS['full']['limits']!r}" in ab and "TOTAL_LIMIT = 690 * 60" in ab and "TASK_WALL_CAP = 13 * 60" in ab and "MAX_TIME_MIN = 8" in ab
    assert sum(MK.SETS["full"]["limits"].values()) == 670 <= 690 and MK.SETS["full"]["limits"]["harness_first"] == MK.SETS["full"]["limits"]["harness_second"] == 315
    meta = json.loads((ROOT / f"kernels/v4ab12_{k}/kernel-metadata.json").read_text())
    ref = json.loads((ROOT / f"kernels/v4full_v78_{k}/kernel-metadata.json").read_text())
    assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False and meta["machine_shape"] == "NvidiaL4"
    assert meta["id"] == f"weense/gemma4-v4ab12-{k}" and meta["code_file"] == f"v4ab12_{k}.py" and meta["kernel_sources"] == []          # no v78 notebook needed
    for f in ("dataset_sources", "competition_sources", "model_sources", "machine_shape", "docker_image", "language", "kernel_type", "is_private", "enable_internet", "enable_gpu"):
        assert meta[f] == ref[f], f                                                                                                    # same wheelhouse / model / image as the v4full_v78 kernels
    assert {x for x in ref if meta.get(x) != ref.get(x)} == {"id", "title", "code_file", "kernel_sources"}


def test_bundles_carry_max_time_minutes_8_and_no_adapters():
    base, cand = MK.ab12_files()
    for files in (base, cand):
        assert re.search(r"max_time_minutes:\s*8\s*$", files["eval_config.yaml"], re.M) and not any(n.startswith("adapters/") for n in files)


def test_no_repo_name_hardcoding_and_no_lora_code_path():
    data = ("TASK_IDS = ", "BUNDLE_FILES = ", "EMBED_L = ", "EMBED_P = ")
    for p in KS.values():
        code = "\n".join(ln for ln in p.read_text().splitlines() if not ln.startswith(data) and not ln.startswith("                CAND_KEY: "))
        assert not re.search(r"fastapi|textualize|tiangolo|httpx|\brich\b|\brequests\b|psf/|encode/", code, re.I), p
        assert "attach_check" not in code and "V78_SHA" not in code and "kernel_sources" not in code and "submission.zip" not in code      # the v78 attach / zip path is gone


# ---------------------------------------------------------------------------------------------- DRYRUN
@pytest.fixture(scope="module")
def dry_normal(tmp_path_factory):
    base = tmp_path_factory.mktemp("dry_normal")
    out = {}
    for k in ("k1", "k2"):
        out[k], log = _dry(base / k, KS[k], V4SUB_FAKE_TASK_SCALE="0.8")
        assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-1500:]
    return out


@pytest.mark.parametrize("k", ["k1", "k2"])
def test_dryrun_normal_108_records_54_per_arm(dry_normal, k):
    """virtual clock, agent x0.8: exit 0, 108 rows (54 per arm), all done, arms in the crossed order, served ids adapter-free on both servers, inside TOTAL, LoRA-free commands."""
    work = dry_normal[k]
    recs, summ, meta = _read(work)
    ids, order = _vars(KS[k])["TASK_IDS"], _vars(KS[k])["ARM_ORDER"]
    assert len(recs) == 108 and all(r["status"] == "done" for r in recs)
    for arm in ("base", "v12"):
        rs = [r for r in recs if r["bundle"] == arm]
        assert len(rs) == 54 and [r["instance_id"] for r in rs] == ids and len(list((work / "harness" / arm / "patches").glob("*.patch"))) == 54
    assert [recs[0]["bundle"], recs[54]["bundle"]] == order and {r["bundle"] for r in recs[:54]} == {order[0]} and not (work / "harness" / "v78").exists()
    assert summ["stop_why"] is None and summ["within_total_limit"] is True and summ["total_elapsed_s"] <= 690 * 60
    assert summ["adapter_free"] is True and set(summ["served_ids_check"]) == {"base", "v12"} and all(c["adapter_free"] and c["served_model_ids"] == ["fake-base"] for c in summ["served_ids_check"].values())
    assert summ["bundle_sha256"] == {"base": V10_SHA, "v12": V12_SHA} and summ["candidate"] == "v12_noscratch" and summ["cand_key"] == "v12" and summ["arm_order"] == order
    assert (work / "KERNEL_STATUS.txt").read_text().strip() == "OK" and meta["final"] == "completed"
    st = list(meta["stages"])
    assert st[:2] == ["B_integrity", "S0_diag"] and meta["stages"]["B_integrity"]["ok"] and "B_v78_zip" not in st and "S_attach_v78" not in st
    assert [s for s in st if s.startswith("S") and "_server_" in s] == [f"S1_server_{order[0]}", f"S2_server_{order[1]}"] and all(f"S_served_ids_{a}" in st for a in order)
    plan = meta["stages"]["C_plan"]
    assert not plan["problems"] and all(not any(f in c for f in ("--enable-lora", "--lora-modules", "--max-loras", "--max-lora-rank")) for c in (plan["vllm_cmd_base"], plan["vllm_cmd_cand"]))
    assert all(v == 0 for fl in plan["lora_flags"].values() for v in fl.values())
    m = S.manipulation_ab(S.read_kernel(str(work)), "v12")
    assert m["ok"], m


@pytest.mark.parametrize("k", ["k1", "k2"])
def test_dryrun_guard_records_skipped_and_stays_inside_total(tmp_path, k):
    """slow fake agent (x1.9): an arm runs out of harness time; skipped rows appear only at the tail of that arm, nothing is cut by the guard, the kernel ends inside TOTAL_LIMIT."""
    work, log = _dry(tmp_path / k, KS[k], V4SUB_FAKE_TASK_SCALE="1.9")
    assert log.rstrip().endswith("exit 0"), log[-1500:]
    recs, summ, meta = _read(work)
    assert len(recs) == 108 and summ["within_total_limit"] and summ["total_elapsed_s"] <= 690 * 60
    assert not [r for r in recs if r["status"] == "cut_by_time_guard"]
    for arm in ("base", "v12"):
        rs = [r for r in recs if r["bundle"] == arm]
        seq = [r["status"] == "skipped_time_guard" for r in rs]
        assert len(rs) == 54 and (not any(seq) or all(seq[seq.index(True):]))      # never a started task after a skipped one
        assert summ["arms"][arm]["skipped_time_guard"] == [r["instance_id"] for r in rs if r["status"] == "skipped_time_guard"]
    assert any(r["status"] == "skipped_time_guard" for r in recs)


def test_dryrun_task_cap_cuts_a_task(tmp_path):
    work, log = _dry(tmp_path / "cap", KS["k1"], V4SUB_FAKE_TASK_SCALE="3.2", V4SUB_FAKE_START_S="1")
    recs, summ, meta = _read(work)
    cuts = [r for r in recs if r["status"] == "cut_by_task_wall_cap"]
    assert cuts and all("780" in (r["error"] or "") for r in cuts), [r["error"] for r in cuts][:2]
    assert summ["within_total_limit"]


# ---------------------------------------------------------------------------------------------- tamper / LoRA flag / served ids negative
def _tamper(src, which):
    """flip one byte inside the embedded text of bundle `which` (0 = v10 files, 1 = v12 files): the 1st / 2nd occurrence of the model line."""
    assert src.count(NEEDLE) == 2
    i = src.index(NEEDLE)
    if which == 1:
        i = src.index(NEEDLE, i + 1)
    bad = src[:i] + NEEDLE[:-1] + "u" + src[i + len(NEEDLE):]
    assert len(bad) == len(src) and sum(a != b for a, b in zip(bad, src)) == 1
    return bad


@pytest.mark.parametrize("k", ["k1", "k2"])
@pytest.mark.parametrize("which,name", [(0, "v10_temp10"), (1, "v12_noscratch")])
def test_tamper_one_byte_aborts_before_any_server(tmp_path, k, which, name):
    kp = tmp_path / "tampered.py"
    kp.write_text(_tamper(KS[k].read_text(), which))
    work, log = _dry(tmp_path / "run", kp)
    assert log.rstrip().endswith("exit 0")
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B") and f"{name} bundle sha" in meta["final"], meta["final"]
    assert set(meta["stages"]) == {"B_integrity"} and not any("server" in s for s in meta["stages"])                      # no server started
    assert sorted(p.name for p in work.iterdir()) == ["KERNEL_STATUS.txt", "run_meta.json"]                                 # no harness folder, no records, no server log
    assert (work / "KERNEL_STATUS.txt").read_text().startswith("ABORT B")


@pytest.mark.parametrize("k", ["k1", "k2"])
def test_a_lora_flag_in_the_server_command_aborts_before_any_server(tmp_path, k):
    src = KS[k].read_text()
    assert src.count("extra_args=[])") == 1
    kp = tmp_path / "lora.py"
    kp.write_text(src.replace("extra_args=[])", 'extra_args=["--enable-lora"])'))
    work, log = _dry(tmp_path / "run", kp)
    assert log.rstrip().endswith("exit 0")
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT C") and "server command has LoRA flags" in meta["final"], meta["final"]
    assert not any("server" in s for s in meta["stages"]) and (work / "KERNEL_STATUS.txt").read_text().startswith("ABORT C")
    assert not (work / "harness").exists() and not (work / "harness_records.jsonl").exists()


@pytest.mark.parametrize("k", ["k1", "k2"])
@pytest.mark.parametrize("fake", ["1", "base", "v12"])
def test_served_ids_with_an_adapter_stops_before_that_harness(tmp_path, k, fake):
    """the adapter id appears on both servers ("1"), only the v10 server ("base") or only the v12 server ("v12"): the run stops at the first affected server before its harness."""
    work, log = _dry(tmp_path / "run", KS[k], V4SUB_FAKE_TASK_SCALE="0.8", V4SUB_FAKE_WITH_ADAPTER=fake)
    assert log.rstrip().endswith("exit 0")
    summ = json.loads((work / "v4ab12_kernel_summary.json").read_text())
    order = _vars(KS[k])["ARM_ORDER"]
    bad = order[0] if fake in ("1", order[0]) else order[1]               # the first arm (in run order) whose server lists the adapter
    assert summ["adapter_free"] is False and summ["stop_why"].startswith("served ids check failed") and summ["stop_why"].endswith(f"({bad})")
    assert summ["served_ids_check"][bad]["served_model_ids"] == ["fake-base", "main_lora"] and (work / "KERNEL_STATUS.txt").read_text().startswith("STOPPED")
    recs = [json.loads(ln) for ln in (work / "harness_records.jsonl").read_text().splitlines()] if (work / "harness_records.jsonl").exists() else []
    assert not [r for r in recs if r["bundle"] == bad] and len(recs) == (0 if bad == order[0] else 54)                    # nothing of the affected arm ran
    m = S.manipulation_ab(S.read_kernel(str(work)), "v12")
    assert not m["ok"] and any("served ids" in x for x in m["reasons"]) and any("멈춤" in x for x in m["reasons"])


# ---------------------------------------------------------------------------------------------- --ab-arm aggregation, end to end with fake grades
def _grade_file(path, solved, herr=()):
    path.write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": t in herr, "test_exit_code": 0 if t in solved else 1}) + "\n" for t in ORDER))


def _copy(src, dst):
    shutil.copytree(src, dst)
    return dst


def _setup(tmp, w_n, l_n):
    """v10 solves every 3rd task; v12 solves the same set + w_n tasks only it solves - l_n tasks only v10 solves."""
    base_solved = {t for k, t in enumerate(ORDER) if k % 3 == 0}
    others = [t for k, t in enumerate(ORDER) if k % 3 != 0]
    cand_solved = (base_solved - set(sorted(base_solved, key=ORDER.index)[:l_n])) | set(others[:w_n])
    gb, gc = tmp / "gb.jsonl", tmp / "gc.jsonl"
    _grade_file(gb, base_solved)
    _grade_file(gc, cand_solved)
    return gb, gc, base_solved, cand_solved


def _run(w1, w2, gb, gc, *extra, arm="v12", n="108"):
    return S.main(["--ab-arm", arm, "--k1", str(w1), "--k2", str(w2), "--n-tasks", n, "--grade-base", str(gb), "--grade-cand", str(gc), *extra])


def test_ab_mode_pass_w4_l0(dry_normal, tmp_path, capsys):
    """v12 solved 4 tasks v10 did not, v10 solved 0 that v12 did not -> PASS; 2 kernels OK; labels v10 / v12 (no v78); reference lines present."""
    gb, gc, bs, cs = _setup(tmp_path, 4, 0)
    assert _run(dry_normal["k1"], dry_normal["k2"], gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **PASS**" in out and "W(v12만 해결) 4 / L(v10만 해결) 0" in out and "완료된 짝: 108" in out and "Δ(v12−v10) = +4" in out and "# v12 대 v10" in out and "같은 커널 A/B" in out
    assert "커널 1: OK" in out and "커널 2: OK" in out and "커널 3" not in out and "하네스 오류(두 팔 합계" in out and "합계 0" in out and "쿼터 추정 = 2 × 커널 경과시간 합" in out
    assert "v12 57138844" in out and "v10 + v12 유지" in out and "[참고·판정 무관] 팔별 생성 속도" in out and "[참고·판정 무관] 과제당 평균 에이전트 시간" in out
    assert "v78" not in out.split("## 부록 A")[0], "no v78 label may leak into the ab report"
    assert S.AB["mode"] is True and S.CAND["label"] == "v12"


def test_ab_mode_harm_w0_l4(dry_normal, tmp_path, capsys):
    gb, gc, *_ = _setup(tmp_path, 0, 4)
    assert _run(dry_normal["k1"], dry_normal["k2"], gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **HARM**" in out and "W(v12만 해결) 0 / L(v10만 해결) 4" in out and "Δ(v12−v10) = -4" in out


def test_ab_mode_80_pairs_is_unverified_and_81_is_not(dry_normal, tmp_path, capsys):
    """28 of the 108 v12 rows are skipped_time_guard -> 80 completed pairs < 81 -> 미검증 although W4 L0; 27 skipped -> 81 pairs -> PASS."""
    for n_skip, verdict, pairs in ((28, "미검증", 80), (27, "PASS", 81)):
        t = tmp_path / f"p{n_skip}"
        t.mkdir()
        w1, w2 = _copy(dry_normal["k1"], t / "c1"), _copy(dry_normal["k2"], t / "c2")
        skip = set(ORDER[108 - n_skip:])                                  # none of them a W task (W tasks are the first 'other' ones)
        for w in (w1, w2):
            rows = [json.loads(ln) for ln in (w / "harness_records.jsonl").read_text().splitlines()]
            rows = [dict(r, status="skipped_time_guard", agent_wall_s=0.0, tool_calls=0, agent_patch_chars=0) if (r["bundle"] == "v12" and r["instance_id"] in skip) else r for r in rows]
            (w / "harness_records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        gb, gc, *_ = _setup(t, 4, 0)
        assert _run(w1, w2, gb, gc) == 0
        out = capsys.readouterr().out
        assert f"완료된 짝: {pairs}" in out and f"판정: **{verdict}**" in out and "W(v12만 해결) 4 / L(v10만 해결) 0" in out
        if verdict == "미검증":
            assert "완료된 짝 80 < 81" in out


@pytest.mark.parametrize("n_err,verdict", [(9, "PASS"), (10, "미검증")])
def test_ab_mode_harness_errors_ge_10_is_unverified(dry_normal, tmp_path, capsys, n_err, verdict):
    """10 grading errors (harness_error rows on tasks that are neither W nor L) -> 미검증 although 98 pairs remain and W4 L0; 9 errors -> still PASS."""
    gb, gc, bs, cs = _setup(tmp_path, 4, 0)
    errs = [x for x in ORDER[40:] if x not in cs and x not in bs][:n_err]
    assert len(errs) == n_err
    _grade_file(gc, cs, herr=set(errs))
    assert _run(dry_normal["k1"], dry_normal["k2"], gb, gc) == 0
    out = capsys.readouterr().out
    assert f"판정: **{verdict}**" in out and f"합계 {n_err}" in out
    if verdict == "미검증":
        assert "하네스 오류 10 ≥ 10" in out


def test_ab_mode_sha_adapter_or_foreign_output_is_refused_or_unverified(dry_normal, tmp_path, capsys):
    gb, gc, *_ = _setup(tmp_path, 4, 0)
    # (a) wrong v12 bundle sha in the kernel summary -> 미검증
    a1, a2 = _copy(dry_normal["k1"], tmp_path / "a1"), _copy(dry_normal["k2"], tmp_path / "a2")
    sp = a1 / "v4ab12_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["bundle_sha256"]["v12"] = "0" * 64
    sp.write_text(json.dumps(s))
    assert _run(a1, a2, gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **미검증**" in out and "커널 1: FAIL" in out and "v12_noscratch 번들 sha" in out and "커널 2: OK" in out
    # (b) adapter on the served ids of the v10 arm of kernel 2 -> 미검증
    b1, b2 = _copy(dry_normal["k1"], tmp_path / "b1"), _copy(dry_normal["k2"], tmp_path / "b2")
    sp = b2 / "v4ab12_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["served_ids_check"]["base"].update(adapter_free=False, ok=False, served_model_ids=["x", "main_lora"])
    sp.write_text(json.dumps(s))
    assert _run(b1, b2, gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **미검증**" in out and "커널 2: FAIL" in out and "base 팔 served ids" in out
    # (c) wrong v10 sha -> 미검증 ; a missing summary -> 미검증
    c1, c2 = _copy(dry_normal["k1"], tmp_path / "c1"), _copy(dry_normal["k2"], tmp_path / "c2")
    sp = c1 / "v4ab12_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["bundle_sha256"]["base"] = "1" * 64
    sp.write_text(json.dumps(s))
    (c2 / "v4ab12_kernel_summary.json").unlink()
    assert _run(c1, c2, gb, gc) == 0
    out = capsys.readouterr().out
    assert "판정: **미검증**" in out and "커널 1: FAIL" in out and "v10 번들 sha" in out and "커널 2: FAIL" in out and "v4ab12_kernel_summary.json 없음" in out
    # (d) another candidate's kernel summary -> exit 2
    d1, d2 = _copy(dry_normal["k1"], tmp_path / "d1"), _copy(dry_normal["k2"], tmp_path / "d2")
    sp = d1 / "v4ab12_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["candidate"] = "v46_argguard"
    sp.write_text(json.dumps(s))
    with pytest.raises(SystemExit) as ei:
        _run(d1, d2, gb, gc)
    assert ei.value.code == 2


def test_ab_mode_bad_arguments_exit_2(dry_normal, tmp_path):
    gb, gc, *_ = _setup(tmp_path, 4, 0)
    k1, k2 = str(dry_normal["k1"]), str(dry_normal["k2"])
    for argv in (["--ab-arm", "v12", "--k1", k1, "--k2", k2, "--n-tasks", "64"],                                              # 64 tasks
                 ["--ab-arm", "v12", "--k1", k1, "--n-tasks", "108", "--grade-base", str(gb), "--grade-cand", str(gc)],         # one kernel only
                 ["--ab-arm", "v12", "--candidate", "v12", "--k1", k1, "--k2", k2, "--n-tasks", "108"],                        # both modes
                 ["--ab-arm", "v78", "--k1", k1, "--k2", k2, "--n-tasks", "108"]):                                             # unknown arm name
        with pytest.raises(SystemExit) as ei:
            S.main(argv)
        assert ei.value.code == 2, argv
    # kernel output of a different task set (first-64 order) -> exit 2
    x1 = _copy(dry_normal["k1"], tmp_path / "x1")
    sp = x1 / "v4ab12_kernel_summary.json"
    s = json.loads(sp.read_text())
    s["task_ids"] = s["task_ids"][:-1] + ["zzz_1"]
    sp.write_text(json.dumps(s))
    with pytest.raises(SystemExit) as ei:
        _run(x1, dry_normal["k2"], gb, gc)
    assert ei.value.code == 2


def test_ab_mode_run_grade_grades_both_arms_into_results_v4ab12_layout(dry_normal, tmp_path, monkeypatch, capsys):
    """--run-grade: two grader calls (v10 patches, then v12 patches), each over the 108 merged patches of its arm, written to the given grade files."""
    calls = []
    gb0, gc0, *_ = _setup(tmp_path, 4, 0)
    res = tmp_path / "res" / "v4ab12"
    gb, gc = res / "v4_grade_base.jsonl", res / "v4_grade_v12.jsonl"

    def fake_run(cmd, cwd=None, **kw):
        calls.append(cmd)
        out = Path(cmd[cmd.index("--out") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text((gc0 if "patches_v12" in cmd[cmd.index("--patches-dir") + 1] else gb0).read_text())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(S.subprocess, "run", fake_run)
    assert _run(dry_normal["k1"], dry_normal["k2"], gb, gc, "--run-grade") == 0
    assert len(calls) == 2 and [Path(c[c.index("--out") + 1]) for c in calls] == [gb, gc]
    assert [Path(c[c.index("--patches-dir") + 1]) for c in calls] == [res / "patches_base", res / "patches_v12"] and all("--v4-envs" in c for c in calls)
    assert len(list((res / "patches_base").glob("*.patch"))) == 108 and len(list((res / "patches_v12").glob("*.patch"))) == 108
    assert "판정: **PASS**" in capsys.readouterr().out


def test_ab_mode_default_paths_are_results_v4ab12(dry_normal, monkeypatch, capsys):
    """without --grade-*: the grade files are results/v4ab12/v4_grade_base.jsonl and v4_grade_v12.jsonl (the v4full_v78 grades are never used)."""
    seen, orig = {}, S.V.load_grades
    monkeypatch.setattr(S.V, "load_grades", lambda p: seen.setdefault(len(seen), p) and ({} if "v4ab12" in str(p) else orig(p)))
    assert S.main(["--ab-arm", "v12", "--k1", str(dry_normal["k1"]), "--k2", str(dry_normal["k2"]), "--n-tasks", "108"]) == 0
    capsys.readouterr()
    assert [Path(p) for p in seen.values() if "v4ab12" in str(p) or "v4full_v78" in str(p)] == [ROOT / "results/v4ab12/v4_grade_base.jsonl", ROOT / "results/v4ab12/v4_grade_v12.jsonl"]


def test_reference_speed_and_agent_time_lines(dry_normal, tmp_path, capsys):
    """fake traces (v10 1000 completion tokens / task, v12 1100): the printed medians and ratios equal an independent recomputation; they do not touch the verdict."""
    w1, w2 = _copy(dry_normal["k1"], tmp_path / "t1"), _copy(dry_normal["k2"], tmp_path / "t2")
    exp = {"base": [], "v12": []}
    for w in (w1, w2):
        for r in (json.loads(ln) for ln in (w / "harness_records.jsonl").read_text().splitlines()):
            d = w / "harness" / r["bundle"] / "traces"
            d.mkdir(parents=True, exist_ok=True)
            ct = 1000 if r["bundle"] == "base" else 1100
            (d / f"trace_{r['instance_id']}.json").write_text(json.dumps({"steps": [{"source": "user"}, {"source": "agent", "metrics": {"completion_tokens": ct - 100}}, {"source": "agent", "metrics": {"completion_tokens": 100}}]}))
            exp[r["bundle"]].append((ct / r["agent_wall_s"], r["agent_wall_s"]))
    gb, gc, *_ = _setup(tmp_path, 4, 0)
    assert _run(w1, w2, gb, gc) == 0
    out = capsys.readouterr().out
    med = {a: statistics.median(x[0] for x in exp[a]) for a in exp}
    mean_s = {a: statistics.mean(x[1] for x in exp[a]) for a in exp}
    assert f"v10 {med['base']:.2f} (과제 108, trace 없음 0), v12 {med['v12']:.2f} (과제 108, trace 없음 0), 비(v12/v10) {med['v12'] / med['base']:.3f}" in out
    assert f"v10 {mean_s['base']:.1f} s (n=108), v12 {mean_s['v12']:.1f} s (n=108), 비(v12/v10) {mean_s['v12'] / mean_s['base']:.3f}" in out
    assert "판정: **PASS**" in out
    # a kernel output without traces prints '-' / counts them, still gives the verdict
    (tmp_path / "no").mkdir()
    gb2, gc2, *_ = _setup(tmp_path / "no", 4, 0)
    assert _run(dry_normal["k1"], dry_normal["k2"], gb2, gc2) == 0
    out2 = capsys.readouterr().out
    assert "(과제 0, trace 없음 108)" in out2 and "판정: **PASS**" in out2


def test_default_and_candidate_modes_are_unchanged_by_the_ab_code(capsys):
    """after an ab call the next default call resets the module state; judge() is untouched."""
    assert S.main(["--power-only"]) == 0 and S.CAND == {"mode": False, "label": "v78", "key": None} and S.AB == {"mode": False}
    assert S.judge(108, 4, 0, n_total=108)["verdict"] == "PASS" and S.judge(108, 0, 4)["verdict"] == "HARM" and S.judge(80, 4, 0, n_total=108)["verdict"] == "미검증"
    assert S.judge(108, 4, 0, harness_errors=10, max_harness_errors=10)["verdict"] == "미검증" and S.judge(108, 4, 0, harness_errors=9, max_harness_errors=10)["verdict"] == "PASS"
    assert S.grade_dirs.__defaults__ == (None,)                                  # default labels = identity (old call sites unchanged)


@pytest.mark.skipif(not ((ROOT / "results/v4full_v78/summary_stdout.txt").exists() and (ROOT / "data/v4full_v78_gpu/k1/harness_records.jsonl").exists()), reason="gitignored results/data not present")
def test_default_mode_report_on_the_real_108_run_is_byte_identical_to_the_committed_report(capsys):
    """the t_4dd14372 report (v78 vs v10, real kernel outputs + real grades) is reproduced by the changed summary script: diff 0 lines."""
    assert S.main(["--k1", str(ROOT / "data/v4full_v78_gpu/k1"), "--k2", str(ROOT / "data/v4full_v78_gpu/k2"), "--n-tasks", "108"]) == 0
    now = capsys.readouterr().out
    old = (ROOT / "results/v4full_v78/summary_stdout.txt").read_text(encoding="utf-8")
    old = old[old.index("# v78 대 v10"):].rstrip("\n")
    if old.endswith("\nrc=0"):
        old = old[:-len("\nrc=0")]
    assert now.rstrip("\n") == old.rstrip("\n"), "default-mode report changed"


# ---------------------------------------------------------------------------------------------- quota estimate
@pytest.mark.skipif(not (ROOT / "data/v4full_v78_gpu/k1/harness_records.jsonl").exists(), reason="v10 record kernel outputs (gitignored data/) not present")
def test_quota_estimate_two_kernels_inside_limits_and_doubled(capsys):
    ref, rows = Q.estimate()
    assert len(rows) == 2 and {r["kernel"] for r in rows} == set(NEW)
    assert all(r["typical_min_x1.0"] <= r["typical_min_x1.1"] <= r["cap_min"] <= r["total_limit_min"] == 690 and r["cap_min"] == 670 for r in rows)
    assert Q.main() == 0
    out = capsys.readouterr().out
    assert "추정이다" in out and "쿼터(×2, 추정)" in out and "30 h" in out
