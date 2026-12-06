"""tests/v4sub_v78/test_v4full_v8.py — LoRA v8 GPU kernels on all 108 V4 tasks, v8 arm only (kanban t_3ade79a2; extends t_7fff80d2 / t_e2892d31).
Generator set `v8full` (2 kernels x 54 tasks, ONE arm), refusal of the placeholder sha, the old sets byte-identical, DRYRUN (virtual clock, 54 rows), tamper / missing zip / manipulation negatives,
and the summary mode `--base-from-grade` (base = the already graded v10 record, results/v4full_v78/v4_grade_base.jsonl) with fake v8 grades.
Run: python3 -m pytest tests/v4sub_v78 -q   (DRYRUN subprocesses use .venv_h0211, CPU only; no Docker, no GPU, no network, no Kaggle push).
The v8 zip does not exist yet (training is not done): a STAND-IN zip (the v78 zip re-zipped with other timestamps = same adapter files, different sha) plays its role; its sha is passed as --v8-sha.
"""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_v4sub_v78_kernel as MK  # noqa: E402
import v4sub_v78_summary as S  # noqa: E402
from test_v4sub_v78 import _abort_asserts, _dry, _read, _sha  # noqa: E402

V78_ZIP = ROOT / "submissions/v78_lora_v7.zip"
BASE_GRADE = ROOT / "results/v4full_v78/v4_grade_base.jsonl"
PLACEHOLDER = MK.V8_SHA_PLACEHOLDER
TOTAL_S = 690 * 60
pytestmark = pytest.mark.skipif(not V78_ZIP.exists(), reason="v78 zip (stand-in source) missing")


def _gen(out, *extra, check=True):
    r = subprocess.run([sys.executable, "src/make_v4sub_v78_kernel.py", "--out-root", str(out), *extra], cwd=ROOT, capture_output=True, text=True)
    if check:
        assert r.returncode == 0, r.stderr
    return r


@pytest.fixture(scope="module")
def standin(tmp_path_factory):
    """the v78 zip's files re-zipped with other timestamps: same adapter, different sha256 (the v8 zip does not exist yet)."""
    d = tmp_path_factory.mktemp("standin")
    z = d / "v79_standin.zip"
    with zipfile.ZipFile(V78_ZIP) as src, zipfile.ZipFile(z, "w") as dst:
        for info in src.infolist():
            zi = zipfile.ZipInfo(info.filename, date_time=(2001, 2, 3, 4, 5, 6))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            dst.writestr(zi, src.read(info.filename))
    sha = hashlib.sha256(z.read_bytes()).hexdigest()
    assert sha != MK.V78[1] and MK.valid_sha(sha)
    return z, sha


@pytest.fixture(scope="module")
def kernels(standin, tmp_path_factory):
    z, sha = standin
    out = tmp_path_factory.mktemp("v8gen")
    _gen(out, "--set", "v8full", "--v8-sha", sha)
    return {"k1": out / "v4full_v8_k1" / "v4full_v8_k1.py", "k2": out / "v4full_v8_k2" / "v4full_v8_k2.py", "root": out}


def _vars(path, names=("TASK_IDS = ", "ORDER_OFFSET = ", "ARM_ORDER = ")):
    ns = {}
    exec(compile("\n".join(ln for ln in Path(path).read_text().splitlines() if ln.startswith(names)), "k", "exec"), ns)  # noqa: S102
    return ns


# ---------------------------------------------------------------------------------------------- generator
def test_placeholder_or_bad_sha_refuses_and_writes_nothing(tmp_path):
    for extra in ([], ["--v8-sha", PLACEHOLDER], ["--v8-sha", "abc"], ["--v8-sha", "G" * 64], ["--v8-sha", "A" * 64], ["--v8-sha", MK.V78[1]]):
        out = tmp_path / ("o%d" % len(list(tmp_path.iterdir())))
        r = _gen(out, "--set", "v8full", *extra, check=False)
        assert r.returncode == 2 and "--v8-sha" in r.stderr, (extra, r.stderr)
        assert not out.exists() or not any(out.iterdir()), extra
    # the other sets do not need the argument and do not write v8 kernels
    out = tmp_path / "plain"
    _gen(out)
    assert sorted(p.name for p in out.iterdir()) == ["v4full_v78_k1", "v4full_v78_k2", "v4sub_v78_k1", "v4sub_v78_k2"]


def test_generate_twice_same_sha_and_old_sets_byte_identical(standin, tmp_path):
    z, sha = standin
    a, b = tmp_path / "a", tmp_path / "b"
    _gen(a, "--set", "v8full", "--v8-sha", sha)
    _gen(b, "--set", "v8full", "--v8-sha", sha)
    assert sorted(p.name for p in a.iterdir()) == ["v4full_v8_k1", "v4full_v8_k2"]
    for k in ("v4full_v8_k1", "v4full_v8_k2"):
        for f in (f"{k}.py", "kernel-metadata.json"):
            assert _sha(a / k / f) == _sha(b / k / f)
    c, d = tmp_path / "c", tmp_path / "d"
    _gen(c)
    _gen(d, "--set", "all", "--v8-sha", sha)                                             # --v8-sha is ignored by the old sets
    for k in ("v4full_v78_k1", "v4full_v78_k2", "v4sub_v78_k1", "v4sub_v78_k2"):          # 4/4 old kernels: regenerated == committed (py + metadata)
        for f in (f"{k}.py", "kernel-metadata.json"):
            assert _sha(c / k / f) == _sha(d / k / f) == _sha(ROOT / "kernels" / k / f), (k, f)


def test_v8full_kernel_contents(kernels, standin):
    z, sha = standin
    pick = MK.task_order(108)
    n1, n2 = _vars(kernels["k1"]), _vars(kernels["k2"])
    assert n1["TASK_IDS"] == pick[:54] and n2["TASK_IDS"] == pick[54:] and (n1["ORDER_OFFSET"], n2["ORDER_OFFSET"]) == (0, 54)
    assert sorted(n1["TASK_IDS"] + n2["TASK_IDS"]) == sorted((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert n1["ARM_ORDER"] == n2["ARM_ORDER"] == ["v78"]                                   # ONE arm: the v10 base arm is not run
    for key, name in (("k1", "v4full_v8_k1"), ("k2", "v4full_v8_k2")):
        src = kernels[key].read_text()
        assert "LIMITS_MIN = {'setup': 6, 'server_first': 15, 'harness_first': 315, 'server_second': 15, 'harness_second': 315, 'final': 4}" in src
        assert "TOTAL_LIMIT = 690 * 60" in src and "TASK_WALL_CAP = 13 * 60" in src
        assert f"V78_SHA = '{sha}'" in src and f"V78_SLUG = 'gemma4-agent-submit-v79-lora-v8'" in src and f"BASE_SHA = '{MK.V10[1]}'" in src
        assert 'assert ARM_ORDER == ["v78"]' in src and 'assert sorted(ARM_ORDER)' not in src
        meta = json.loads((kernels["root"] / name / "kernel-metadata.json").read_text())
        assert meta["id"] == f"weense/gemma4-v4full-v8-{key}" and meta["code_file"] == f"{name}.py"
        assert meta["kernel_sources"] == ["weense/gemma4-agent-submit-v79-lora-v8"]
        assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False and meta["machine_shape"] == "NvidiaL4"
        assert meta["competition_sources"] == ["gemma-4-developer-agent"] and meta["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"]
    assert MK.SETS["v8full"]["limits"] == MK.SETS["full"]["limits"] and MK.SETS["v8full"]["total"] == 690


# ---------------------------------------------------------------------------------------------- DRYRUN
@pytest.mark.parametrize("key", ["k1", "k2"])
def test_dryrun_normal_54_rows_one_arm(tmp_path, kernels, standin, key):
    z, sha = standin
    work, log = _dry(tmp_path / key, key, kernel_path=kernels[key], zip_path=z, V4SUB_FAKE_TASK_SCALE="0.8")
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-1500:]
    recs, summ, meta = _read(work)
    assert len(recs) == 54 and {r["bundle"] for r in recs} == {"v78"} and all(r["status"] == "done" for r in recs) and len({r["instance_id"] for r in recs}) == 54
    assert len(list((work / "harness" / "v78" / "patches").glob("*.patch"))) == 54 and not (work / "harness" / "base").exists()
    assert summ["manipulation_ok"] is True and summ["stop_why"] is None and summ["within_total_limit"] is True and summ["total_elapsed_s"] <= TOTAL_S
    assert summ["bundle_sha256"] == {"base": MK.V10[1], "v78": sha} and summ["arm_order"] == ["v78"]
    assert summ["arms"]["base"]["n_records"] == 0 and summ["arms"]["v78"]["n_records"] == 54
    assert [s for s in meta["stages"] if "server" in s] == ["S1_server_v78"]               # no base server, no second server
    assert (work / "KERNEL_STATUS.txt").read_text().strip() == "OK" and meta["final"] == "completed"


def test_dryrun_slow_agent_stays_inside_the_limits(tmp_path, kernels, standin):
    z, _ = standin
    for key in ("k1", "k2"):
        work, log = _dry(tmp_path / key, key, kernel_path=kernels[key], zip_path=z, V4SUB_FAKE_TASK_SCALE="3.0")
        assert log.rstrip().endswith("exit 0"), log[-1500:]
        recs, summ, meta = _read(work)
        assert len(recs) == 54 and summ["within_total_limit"] and summ["total_elapsed_s"] <= TOTAL_S and not [r for r in recs if r["status"] == "cut_by_time_guard"]


# ---------------------------------------------------------------------------------------------- tamper / missing zip / manipulation
def test_tamper_v8_zip_one_byte_aborts_before_any_server(tmp_path, kernels, standin):
    z, sha = standin
    bad = tmp_path / "tampered.zip"
    b = bytearray(z.read_bytes())
    b[len(b) // 2] ^= 0x01
    bad.write_bytes(bytes(b))
    assert hashlib.sha256(bad.read_bytes()).hexdigest() != sha
    work, log = _dry(tmp_path / "run", kernel_path=kernels["k2"], zip_path=bad)
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: submission.zip sha256", ["B_integrity", "B_v78_zip"])


def test_v78_zip_in_place_of_the_v8_zip_aborts(tmp_path, kernels):
    """a valid but WRONG zip (the real v78 zip) must not be accepted as the v8 arm."""
    work, log = _dry(tmp_path / "run", kernel_path=kernels["k1"], zip_path=V78_ZIP)
    _abort_asserts(work, "ABORT B: submission.zip sha256", ["B_integrity", "B_v78_zip"])


def test_tamper_v10_bundle_string_one_byte_aborts_before_any_server(tmp_path, kernels, standin):
    src = kernels["k1"].read_text()
    needle = "model: gemma-4-31b-it-qat-w4a16-ct"
    bad = src.replace(needle, "model: gemma-4-31b-it-qat-w4a16-cu", 1)
    assert len(bad) == len(src) and sum(a != b for a, b in zip(bad, src)) == 1
    kp = tmp_path / "tampered_k1.py"
    kp.write_text(bad)
    work, log = _dry(tmp_path / "run", kernel_path=kp, zip_path=standin[0])
    assert log.rstrip().endswith("exit 0")
    _abort_asserts(work, "ABORT B: v10 bundle sha", ["B_integrity"])


def test_missing_zip_aborts_before_any_server(tmp_path, kernels):
    work, log = _dry(tmp_path / "run", kernel_path=kernels["k1"], no_zip=True)
    _abort_asserts(work, "ABORT B: no submission.zip", ["B_integrity", "B_v78_zip"])


@pytest.mark.parametrize("env", [{"V4SUB_FAKE_NO_ADAPTER": 1}, {"V4SUB_FAKE_SAME_OUTPUT": 1}])
def test_manipulation_check_failure_stops_the_kernel(tmp_path, kernels, standin, env):
    work, log = _dry(tmp_path / "run", "k1", kernel_path=kernels["k1"], zip_path=standin[0], V4SUB_FAKE_TASK_SCALE="0.8", **env)
    assert log.rstrip().endswith("exit 0")
    summ = json.loads((work / "v4sub_kernel_summary.json").read_text())
    assert summ["manipulation_ok"] is False and summ["stop_why"].startswith("manipulation check failed")
    assert not S.manipulation(S.read_kernel(str(work)), standin[1])["ok"]


# ---------------------------------------------------------------------------------------------- summary: --base-from-grade
def _base_grades(tmp_path):
    """the real graded v10 record when present (44/108), else a synthetic file with the same shape."""
    order = MK.task_order(108)
    p = tmp_path / "grade_base.jsonl"
    if BASE_GRADE.exists():
        p.write_text(BASE_GRADE.read_text())
        solved = {json.loads(ln)["instance_id"] for ln in BASE_GRADE.read_text().splitlines() if json.loads(ln).get("resolved")}
        graded = {json.loads(ln)["instance_id"] for ln in BASE_GRADE.read_text().splitlines()}
    else:
        solved = {t for k, t in enumerate(order) if k % 3 == 0}
        graded = set(order[:96])
        p.write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": False, "test_exit_code": 0}) + "\n" for t in order if t in graded))
    return p, solved, graded


def _unsolved(order, solved, n):
    return [t for t in order if t not in solved][:n]


def _v8_grades(tmp_path, solved, order, tag="grade_v8"):
    p = tmp_path / f"{tag}.jsonl"
    p.write_text("".join(json.dumps({"instance_id": t, "resolved": t in solved, "harness_error": False, "test_exit_code": 0 if t in solved else 1}) + "\n" for t in order))
    return p


@pytest.fixture(scope="module")
def dry_outputs(tmp_path_factory, kernels, standin):
    base = tmp_path_factory.mktemp("v8dry")
    z, _ = standin
    return {k: _dry(base / k, k, kernel_path=kernels[k], zip_path=z, V4SUB_FAKE_TASK_SCALE="0.8")[0] for k in ("k1", "k2")}


def _run(argv, capsys):
    rc = S.main(argv)
    return rc, capsys.readouterr().out


def test_summary_base_from_grade_pass(dry_outputs, standin, tmp_path, capsys):
    z, sha = standin
    order = MK.task_order(108)
    gb, solved, graded = _base_grades(tmp_path)
    extra = _unsolved(order, solved, 6)
    gv = _v8_grades(tmp_path, solved | set(extra), order)
    rc, out = _run(["--k1", str(dry_outputs["k1"]), "--k2", str(dry_outputs["k2"]), "--n-tasks", "108", "--base-from-grade", "--v8-sha", sha, "--grade-base", str(gb), "--grade-v78", str(gv)], capsys)
    assert rc == 0
    assert "base 팔 = 새로 돌리지 않은 이전 실행" in out and "완료된 짝: 108" in out and "V4 n=108" in out
    assert f"base: {len(solved)}/108" in out and f"v78: {len(solved) + 6}/108" in out
    assert "W(v78만 해결) 6 / L(v10만 해결) 0" in out and "판정: **PASS**" in out
    assert "커널 1: OK" in out and "커널 2: OK" in out


def test_summary_base_from_grade_harm_and_no_difference(dry_outputs, standin, tmp_path, capsys):
    z, sha = standin
    order = MK.task_order(108)
    gb, solved, graded = _base_grades(tmp_path)
    lose = sorted(solved)[:4]
    gv = _v8_grades(tmp_path, solved - set(lose), order, "harm")
    rc, out = _run(["--k1", str(dry_outputs["k1"]), "--k2", str(dry_outputs["k2"]), "--n-tasks", "108", "--base-from-grade", "--v8-sha", sha, "--grade-base", str(gb), "--grade-v78", str(gv)], capsys)
    assert rc == 0 and "W(v78만 해결) 0 / L(v10만 해결) 4" in out and "판정: **HARM**" in out                  # L-W = 4 >= 3, p = 1/16 < 0.10
    gv2 = _v8_grades(tmp_path, (solved - set(lose[:2])) | set(_unsolved(order, solved, 1)), order, "nodiff")
    rc, out = _run(["--k1", str(dry_outputs["k1"]), "--k2", str(dry_outputs["k2"]), "--n-tasks", "108", "--base-from-grade", "--v8-sha", sha, "--grade-base", str(gb), "--grade-v78", str(gv2)], capsys)
    assert rc == 0 and "판정: **차이 없음**" in out


def test_summary_base_from_grade_manipulation_and_pair_guards(dry_outputs, standin, tmp_path, capsys):
    z, sha = standin
    order = MK.task_order(108)
    gb, solved, graded = _base_grades(tmp_path)
    gv = _v8_grades(tmp_path, solved | set(_unsolved(order, solved, 8)), order)      # W8: would be PASS
    common = ["--k1", str(dry_outputs["k1"]), "--k2", str(dry_outputs["k2"]), "--n-tasks", "108", "--base-from-grade", "--grade-base", str(gb), "--grade-v78", str(gv)]
    rc, out = _run(common + ["--v8-sha", MK.V78[1]], capsys)                              # wrong expected sha -> manipulation check fails -> 미검증, never PASS
    assert rc == 0 and "판정: **미검증**" in out and "커널 1: FAIL" in out
    with pytest.raises(SystemExit) as ei:                                                  # --v8-sha is required with --base-from-grade
        S.main(common)
    assert ei.value.code == 2
    capsys.readouterr()
    with pytest.raises(SystemExit) as ei:
        S.main(common + ["--v8-sha", "xyz"])
    assert ei.value.code == 2
    capsys.readouterr()
    short = tmp_path / "short"                                                              # < 81 completed pairs -> 미검증
    import shutil
    shutil.copytree(dry_outputs["k2"], short)
    (short / "v4sub_kernel_summary.json").unlink()
    rc, out = _run(["--k1", str(dry_outputs["k1"]), "--k2", str(short), "--n-tasks", "108", "--base-from-grade", "--v8-sha", sha, "--grade-base", str(gb), "--grade-v78", str(gv)], capsys)
    assert rc == 0 and "판정: **미검증**" in out


def test_summary_default_mode_is_unchanged_without_the_flag(dry_outputs, standin, tmp_path, capsys):
    """without --base-from-grade the old behaviour stays: base records are read from the kernels (here none), the v78 sha is the v78 one."""
    z, sha = standin
    order = MK.task_order(108)
    gb, solved, graded = _base_grades(tmp_path)
    gv = _v8_grades(tmp_path, solved, order)
    rc, out = _run(["--k1", str(dry_outputs["k1"]), "--k2", str(dry_outputs["k2"]), "--n-tasks", "108", "--grade-base", str(gb), "--grade-v78", str(gv)], capsys)
    assert rc == 0 and "판정: **미검증**" in out and "base 팔 = 새로 돌리지 않은" not in out and "완료된 짝: 0" in out
