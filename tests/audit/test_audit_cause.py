"""audit_cause 준비 테스트 (kanban t_9ad31838). CPU 전용. 실행: tests/run_tests.sh tests/audit -q"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "audit"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
import audit_cause_compare as AC  # noqa: E402
import cause_lib as CL  # noqa: E402
import make_audit_kernel as MK  # noqa: E402
import select_s as SS  # noqa: E402


# ---------- 생성기 ----------
def test_cause_generator_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    MK.main(a, "cause")
    MK.main(b, "cause")
    for f in ("audit_cause.py", "kernel-metadata.json"):
        assert hashlib.sha256((a / f).read_bytes()).hexdigest() == hashlib.sha256((b / f).read_bytes()).hexdigest()
    assert (a / "audit_cause.py").read_bytes() == (ROOT / "kernels/audit_cause/audit_cause.py").read_bytes()
    assert (a / "kernel-metadata.json").read_bytes() == (ROOT / "kernels/audit_cause/kernel-metadata.json").read_bytes()


def test_sandbox_mode_unchanged_by_new_mode(tmp_path):
    MK.main(tmp_path, "sandbox")
    assert hashlib.sha256((tmp_path / "audit_sandbox.py").read_bytes()).hexdigest().startswith("b0e2edaeba54")


def test_cause_metadata_same_as_sandbox_except_id():
    c = json.loads((ROOT / "kernels/audit_cause/kernel-metadata.json").read_text())
    s = json.loads((ROOT / "kernels/audit_sandbox/kernel-metadata.json").read_text())
    assert c["id"] == "weense/gemma4-audit-cause" and c["is_private"] is True and c["enable_gpu"] is False and c["enable_internet"] is False
    assert {k: v for k, v in c.items() if k not in ("id", "title", "code_file")} == {k: v for k, v in s.items() if k not in ("id", "title", "code_file")}
    assert c["code_file"] == "audit_cause.py"


def test_cause_kernel_does_not_edit_harness_and_injects_manager():
    src = (ROOT / "kernels/audit_cause/audit_cause.py").read_text()
    code = src.split("EMBED_LIB = ", 1)[0] + src.split("INPUT_ROOT = ", 1)[1]
    assert "SubprocessManager(timeout_seconds=CMD_TIMEOUT, system_site_packages=False)" in code
    for bad in ("VllmServer", "nvidia-smi", "evaluate_task", "shutil.copy", "site-packages/swegemma"):
        assert bad not in code
    assert "S_IDS = [" in src and "10.5" in (ROOT / "src/audit/audit_lib.py").read_text()


# ---------- S 선택 ----------
def P(e, g):
    return (e, g)


def test_select_s_deterministic_and_rule():
    valid, inval = P(False, True), P(False, False)
    ids = [f"fastapi_{n}" for n in range(1, 8)] + [f"rich_{n}" for n in range(1, 9)] + ["requests_1", "requests_2"]
    k, v1, v3 = {i: valid for i in ids}, {i: valid for i in ids}, {i: valid for i in ids}
    v1["fastapi_1"] = inval                  # v1 과 갈림
    v3["fastapi_2"] = P(True, True)          # v3 과 갈림 (empty 만 다름: valid 여부도 바뀜)
    k["requests_1"], v1["requests_1"], v3["requests_1"] = inval, P(False, True), P(False, True)   # gold 만 다름
    k["requests_2"], v1["requests_2"], v3["requests_2"] = inval, inval, inval   # 일치지만 유효 아님 -> 대조 후보 아님
    s1, s2 = SS.select(k, v1, v3), SS.select(dict(k), dict(v1), dict(v3))
    assert s1 == s2
    assert s1["diff"] == ["fastapi_1", "fastapi_2", "requests_1"] and s1["diff_v1"] == ["fastapi_1", "requests_1"]
    ctrl = s1["controls"]
    assert len([c for c in ctrl if c.startswith("fastapi")]) == 3 and len([c for c in ctrl if c.startswith("rich")]) == 3
    assert not set(ctrl) & set(s1["diff"]) and "requests_2" not in s1["S"]
    assert s1["S"] == sorted(set(s1["diff"]) | set(ctrl))
    assert s1["kaggle_only_fastapi"] == ["fastapi_1"]
    # 후보가 모자라면 있는 만큼
    k2 = {"fastapi_1": valid, "rich_1": valid}
    s3 = SS.select(k2, dict(k2), dict(k2))
    assert s3["controls"] == ["fastapi_1", "rich_1"]


def test_real_S_file_matches_rule_and_is_fixed():
    s = SS.main()
    fixed = json.loads((ROOT / "configs/audit_cause_S.json").read_text())
    assert s == fixed
    assert (ROOT / "configs/audit_cause_S.txt").read_text().split() == fixed["S"]
    for i in AC.UNEXPLAINED_FOCUS:
        assert i in fixed["S"]


# ---------- cause_lib ----------
def test_tail_lines_and_missing_module():
    text = "\n".join(f"line{n}" for n in range(100))
    t = CL.tail_lines(text)
    assert t.splitlines()[0] == "line60" and len(t.splitlines()) == 40 and CL.tail_lines("") == ""
    assert len(CL.tail_lines("x" * 1000).splitlines()[0]) == CL.TAIL_WIDTH
    assert CL.parse_missing_module("E   ModuleNotFoundError: No module named 'typing_inspection'\nfoo") == "typing_inspection"
    assert CL.parse_missing_module("No module named 'a.b.c'") == "a"
    assert CL.parse_missing_module("nothing") is None


def test_origin_and_probe_parse():
    pr = {"prefix": "/sb/venv", "mods": {"attr": {"file": "/sb/venv/lib/attr/__init__.py"}, "typing_inspection": {"file": "/usr/lib/py/dist-packages/typing_inspection/__init__.py"},
                                         "pygments": {"error": "ModuleNotFoundError: x"}, "pydantic": {"file": None}}}
    assert CL.probe_origins(pr) == {"attr": "sandbox", "typing_inspection": "host", "pygments": "missing", "pydantic": "builtin"}
    assert CL.probe_origins({"error": "x"}) == {}
    assert CL.parse_probe("noise\n" + CL.PROBE_MARK + json.dumps({"a": 1}) + "\n") == {"a": 1}
    assert "error" in CL.parse_probe("no probe here")


def test_probe_src_runs_and_reports_modules():
    out = subprocess.run([sys.executable, "-c", CL.PROBE_SRC], capture_output=True, text=True, timeout=60)
    pr = CL.parse_probe(out.stdout)
    assert set(pr["mods"]) == set(CL.MODULES) and pr["prefix"] and isinstance(pr["path"], list)


def test_classify_ab():
    assert CL.classify_ab((False, True), (False, False)) == "site_effect"
    assert CL.classify_ab((False, True), (False, True)) == "no_site_effect"
    assert CL.classify_ab(None, (False, True)) == "incomplete"
    assert CL.cond_pair({"resolved": False}, {"resolved": True}) == (False, True) and CL.cond_pair(None, {"resolved": True}) is None


# ---------- 비교 ----------
def _rows(tag_pairs):
    out = {t: {"empty": {}, "gold": {}} for t in ("A", "B")}
    for (t, i), (e, g, tail) in tag_pairs.items():
        out[t]["empty"][i] = {"resolved": e, "test_tail": ""}
        out[t]["gold"][i] = {"resolved": g, "test_tail": tail}
    return out


def test_analyze_h1_controls_and_explanations():
    S = {"S": ["fastapi_1", "fastapi_2", "requests_1", "rich_1", "rich_2"], "controls": ["rich_1", "rich_2"], "kaggle_only_fastapi": ["fastapi_1", "fastapi_2"]}
    V, F = (False, True), (False, False)
    pairs = {
        "audit": {"fastapi_1": V, "fastapi_2": V, "requests_1": F, "rich_1": V, "rich_2": V},
        "A": {"fastapi_1": V, "fastapi_2": V, "requests_1": F, "rich_1": V, "rich_2": F},   # rich_2: A 가 감사와 다름 -> 대조 1/2
        "B": {"fastapi_1": F, "fastapi_2": V, "requests_1": F, "rich_1": V, "rich_2": F},   # fastapi_2 는 B 에서도 PASS -> H1 아님
        "local": {"fastapi_1": F, "fastapi_2": F, "requests_1": V, "rich_1": V, "rich_2": V},
        "v1": {"fastapi_1": F, "fastapi_2": F, "requests_1": F, "rich_1": V, "rich_2": V},
        "v3": {},
    }
    rows = _rows({("A", "fastapi_1"): (False, True, ""), ("B", "fastapi_1"): (False, False, "E   ModuleNotFoundError: No module named 'typing_inspection'"),
                  ("A", "fastapi_2"): (False, True, ""), ("B", "fastapi_2"): (False, True, "")})
    o_host = {"typing_inspection": "host", "attr": "host"}
    probes = {("A", "fastapi_1"): {"origins": o_host}, ("B", "fastapi_1"): {"origins": {"typing_inspection": "missing", "attr": "sandbox"}},
              ("A", "fastapi_2"): {"origins": {"typing_inspection": "host"}}, ("B", "fastapi_2"): {"origins": {"typing_inspection": "sandbox"}}}
    hn = {"typing-inspection", "attrs"}
    lm = {("fastapi_1", "gold"): "typing_inspection", ("fastapi_1", "empty"): "typing_inspection", ("fastapi_2", "gold"): "typing_inspection"}
    res = AC.analyze(S, pairs, rows, probes, lm, hn)
    T, s = res["tasks"], res["summary"]
    assert T["fastapi_1"]["h1"] and T["fastapi_1"]["h1b"] and T["fastapi_1"]["class"] == "host_env" and T["fastapi_1"]["cause"] == ["typing_inspection"]
    assert T["fastapi_1"]["cells"] == {"gold": "host:typing_inspection"}   # empty 칸은 A==로컬(둘 다 FAIL) 이라 차이 없음
    assert not T["fastapi_2"]["h1"] and T["fastapi_2"]["site"] == "no_site_effect" and T["fastapi_2"]["class"] == "host_env"   # 로컬 gold FAIL(모듈 부재)·A PASS
    assert s["h1_denominator"] == 2 and s["h1_ok"] == 1 and s["h1_ratio"] == 0.5 and not s["h1_pass"] and s["h1b_ok"] == 2
    assert s["controls_match"] == 1 and s["controls_n"] == 2 and not s["controls_valid"]
    # requests_1: A gold FAIL, 로컬 gold PASS -> 모듈 부재로 설명 불가 -> 미설명
    assert T["requests_1"]["class"] == "unexplained" and "requests_1" in s["unexplained"]
    assert T["rich_1"]["class"] == "same_as_docker"
    assert s["version_diff_pairs"] == 1 and s["version_diff_cells"] == 1
    assert "H1(규칙대로): 1/2 = 0.500" in AC.render(res)


def test_empty_cell_difference_is_never_explained_by_missing_module():
    S = {"S": ["fastapi_1"], "controls": [], "kaggle_only_fastapi": []}
    P = (True, True)   # Kaggle 은 empty 도 PASS (FP)
    pairs = {"audit": {"fastapi_1": P}, "A": {"fastapi_1": P}, "B": {"fastapi_1": (False, False)}, "local": {"fastapi_1": (False, False)}, "v1": {"fastapi_1": (False, False)}, "v3": {}}
    lm = {("fastapi_1", "empty"): "typing_inspection", ("fastapi_1", "gold"): "typing_inspection"}
    res = AC.analyze(S, pairs, _rows({}), {}, lm, {"typing-inspection"})
    assert res["tasks"]["fastapi_1"]["cells"] == {"empty": "unexplained", "gold": "host:typing_inspection"} and res["tasks"]["fastapi_1"]["class"] == "unexplained"


def test_host_names_and_local_missing_modules(tmp_path):
    assert AC.host_names({"host": {"pip_list": [{"name": "typing_inspection"}, {"name": "attrs"}]}}) == {"typing-inspection", "attrs"}
    assert AC.host_names(None) == set() and AC.host_has("attr", {"attrs"}) and not AC.host_has("wrapt", {"attrs"})
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs/x.log").write_text("E   ModuleNotFoundError: No module named 'typing_inspection'\n")
    (tmp_path / "gold.jsonl").write_text(json.dumps({"instance_id": "a_1", "resolved": False, "log_path": "logs/x.log"}) + "\n")
    assert AC.local_missing_modules(tmp_path, root=tmp_path) == {("a_1", "gold"): "typing_inspection"}


def test_partial_results_do_not_crash():
    S = {"S": ["fastapi_1"], "controls": ["fastapi_1"], "kaggle_only_fastapi": ["fastapi_1"]}
    pairs = {"audit": {"fastapi_1": (False, True)}, "A": {}, "B": {}, "local": {}, "v1": {"fastapi_1": (False, False)}, "v3": {}}
    res = AC.analyze(S, pairs, _rows({}), {}, {})
    assert res["tasks"]["fastapi_1"]["site"] == "incomplete" and res["summary"]["h1_ok"] == 0
    AC.render(res)


# ---------- DRYRUN ----------
def test_cause_dryrun_end_to_end(tmp_path):
    out = subprocess.run(["bash", str(ROOT / "tests/audit/run_dryrun_cause.sh"), str(tmp_path)], capture_output=True, text=True, timeout=400)
    assert out.returncode == 0, out.stderr
    log = (tmp_path / "dry.log").read_text()
    assert log.rstrip().endswith("exit 0") and "DONE" in log and "completed" in log
    a = tmp_path / "work/audit"
    keys = {"instance_id", "resolved", "test_exit_code", "duration_s", "harness_error", "error", "cond", "test_tail"}
    for t in ("A", "B"):
        for c in ("empty", "gold"):
            rows = [json.loads(x) for x in (a / t / f"{c}.jsonl").read_text().splitlines()]
            assert len(rows) == 2 and all(set(x) == keys and x["cond"] == t for x in rows)
    meta = json.loads((a / "run_meta.json").read_text())
    assert meta["rows_done_total"] == 8 and meta["final"] == "completed" and meta["versions"]["swegemma"]
    assert meta["applied_settings"]["A_system_site_packages"] is True and meta["applied_settings"]["B_system_site_packages"] is False
    assert meta["applied_settings"]["A_timeout"] == meta["applied_settings"]["B_timeout"] == meta["applied_settings"]["cmd_timeout_used"]
    dump = json.loads((a / "dump_env.json").read_text())
    assert "include-system-site-packages = true" in dump["A"]["pyvenv_cfg"] and "include-system-site-packages = false" in dump["B"]["pyvenv_cfg"]
    assert dump["A"]["host_env_pth"] and dump["B"]["host_env_pth"] is None and isinstance(dump["host"]["pip_list"], list)
    assert dump["A"]["origins"]["typing_inspection"] != "sandbox" and set(dump["A"]["probe"]["mods"]) == set(CL.MODULES)
    probes = [json.loads(x) for x in (a / "probes.jsonl").read_text().splitlines()]
    assert {p["tag"] for p in probes} == {"A", "B"} and all("origins" in p for p in probes)   # 훅이 실제 샌드박스에서 한 줄씩 남김
    assert next(p for p in probes if p["tag"] == "B")["origins"]["typing_inspection"] == "missing"
