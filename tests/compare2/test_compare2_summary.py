"""analysis/compare2_summary.py 단위 시험 (t_8f588c0f). 실행: /opt/anaconda3/bin/python -m pytest tests/compare2 -q"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import compare2_summary as C2  # noqa: E402

CORE, CTRL = C2.CORE_TASKS, C2.CONTROL_TASKS
ALL = CORE + CTRL
B, K = C2.BASE, C2.CAND


def make_trace(path, calls):
    steps = [{"step_id": n + 1, "source": "agent", "tool_calls": [{"tool_call_id": f"c{n}", "function_name": nm, "arguments": a, "extra": {"elapsed_s": float(n)}}],
              "observation": {"content": "{\"status\": \"ok\"}"}} for n, (nm, a) in enumerate(calls)]
    json.dump({"schema_version": "x", "agent": {}, "steps": steps, "final_metrics": {}}, open(path, "w"))


def build(tmp, runs, solved):
    """runs: {번들: {id: dict(status, agent_s, calls, patch)}} solved: {번들: set(id)} -> (folders, m5)."""
    folders, m5, recs = {}, {}, []
    for b, rr in runs.items():
        d = tmp / b
        (d / "traces").mkdir(parents=True)
        folders[b] = str(d)
        tr_rows = []
        for iid, r in rr.items():
            recs.append({"instance_id": iid, "bundle": b, "status": r.get("status", "done"), "agent_wall_s": r.get("agent_s", 100.0), "task_wall_s": r.get("agent_s", 100.0) + 5,
                         "tool_calls": len(r.get("calls", [])), "resolved": False, "error": None, "budget_hit": "none"})
            if r.get("status", "done") == "done":
                make_trace(d / "traces" / f"trace_{iid}.json", r.get("calls", [("run_command", {"command": "ls"})]))
                tr_rows.append({"instance_id": iid, "resolved": False, "error": None, "tool_calls": len(r.get("calls", [])), "agent_patch_size": r.get("patch", 10), "duration_seconds": 100})
        (d / "task_results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in tr_rows))
        (tmp / f"grade_{b}.jsonl").write_text("".join(json.dumps({"instance_id": i, "resolved": i in solved.get(b, set())}) + "\n" for i in rr))
        m5[b] = {i: i in solved.get(b, set()) for i in rr}
    (tmp / "records.jsonl").write_text("".join(json.dumps(x) + "\n" for x in recs))
    return folders, m5


def full(**over):
    return {i: dict(over.get(i, {})) for i in ALL}


def judged(tmp, runs_b, runs_k, sol_b, sol_k):
    f, m5 = build(tmp, {B: runs_b, K: runs_k}, {B: sol_b, K: sol_k})
    return C2.compare2(f, m5)


def st(res):
    return {c["id"]: c["status"] for c in res["judgment"]["conditions"]}


def test_all_pass(tmp_path):
    res = judged(tmp_path, full(), full(), set(CTRL[:2]) | set(CORE[:1]), set(CTRL[:2]) | set(CORE[:4]))   # CORE 1 -> 4 (+3), 대조 2 -> 2
    assert st(res) == {1: "PASS", 2: "PASS", 3: "PASS", 4: "PASS"}
    assert res["judgment"]["final"].startswith("①~④ 모두 통과")
    assert res["headline"] == "CORE 8과제는 프롬프트 설계에 쓴 과제라 ②는 낙관적이다"


def test_condition2_boundary(tmp_path):
    ok = judged(tmp_path / "a", full(), full(), set(CORE[:2]), set(CORE[:4]))    # +2 통과
    (tmp_path / "b").mkdir()
    bad = judged(tmp_path / "b", full(), full(), set(CORE[:2]), set(CORE[:3]))   # +1 실패
    assert st(ok)[2] == "PASS" and st(bad)[2] == "FAIL"
    assert bad["judgment"]["final"] == "② 또는 ③ 실패 -> v20 폐기, v10 반복"


def test_condition3_boundary(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    ok = judged(tmp_path / "a", full(), full(), set(CTRL[:2]), set(CTRL[:1]))   # 2 -> 1 (-1) 통과
    bad = judged(tmp_path / "b", full(), full(), set(CTRL[:2]), set())          # 2 -> 0 (-2) 실패
    assert st(ok)[3] == "PASS" and st(bad)[3] == "FAIL"


def test_condition4_boundary(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "c").mkdir()
    base = {i: {"agent_s": 100.0} for i in ALL}
    ok = judged(tmp_path / "a", base, {i: {"agent_s": 115.0} for i in ALL}, set(), set())
    bad = judged(tmp_path / "b", base, {i: {"agent_s": 115.1} for i in ALL}, set(), set(CORE[:2]))
    assert st(ok)[4] == "PASS" and st(bad)[4] == "FAIL"
    assert st(bad)[1] == "PASS" and st(bad)[2] == "PASS"
    assert bad["judgment"]["final"].startswith("④만 실패")
    # ④ 는 완주 과제만 쓴다: 한쪽이 cut 된 과제의 시간은 평균에서 빠진다
    runs_k = {i: {"agent_s": 100.0} for i in ALL}
    runs_k["rich_3052"] = {"status": "cut_by_time_guard", "agent_s": 9999.0}
    r = judged(tmp_path / "c", base, runs_k, set(), set())
    assert r["T"][K] == 100.0 and "rich_3052" not in r["complete_core"]


@pytest.mark.parametrize("status", ["exception", "cut_by_task_wall_cap"])
def test_condition1_fail_each_bundle(tmp_path, status):
    for who in (B, K):
        d = tmp_path / who
        d.mkdir()
        bad = full(rich_3052={"status": status})
        res = judged(d, bad if who == B else full(), bad if who == K else full(), set(), set())
        assert st(res)[1] == "FAIL" and res["judgment"]["harness_runs" if False else "conditions"][0]["status"] == "FAIL"
        assert res["harness_runs"][who] == ["rich_3052"]


def test_time_guard_is_not_harness_error(tmp_path):
    runs = full()
    runs["fastapi_15661"] = {"status": "cut_by_time_guard"}
    res = judged(tmp_path, full(), runs, set(), set())
    assert st(res)[1] == "PASS" and res["incomplete"]["fastapi_15661"][K] == "cut_by_time_guard"


def test_completion_rule_core_6_unmeasurable(tmp_path):
    runs = full()
    runs["fastapi_14986"] = {"status": "skipped_time_guard"}
    runs["fastapi_15661"] = {"status": "skipped_time_guard"}   # 완주 CORE 6
    res = judged(tmp_path, full(), runs, set(), set(CORE))
    assert len(res["complete_core"]) == 6
    assert st(res)[2] == "측정 불가" and res["judgment"]["final"].startswith("LB에 올리지 않음")


def test_completion_rule_core_7_is_measured(tmp_path):
    runs = full()
    runs["fastapi_15661"] = {"status": "skipped_time_guard"}
    res = judged(tmp_path, full(), runs, set(), set(CORE[:3]))
    assert len(res["complete_core"]) == 7 and st(res)[2] == "PASS"


def test_completion_rule_control_1_unmeasurable(tmp_path):
    runs = full()
    runs["rich_3006"] = {"status": "skipped_time_guard"}
    runs["rich_3718"] = {"status": "skipped_time_guard"}   # 완주 대조 1
    res = judged(tmp_path, full(), runs, set(), set())
    assert len(res["complete_controls"]) == 1
    assert st(res)[3] == "측정 불가" and res["judgment"]["final"].startswith("LB에 올리지 않음")


def test_no_m5_is_pending(tmp_path):
    f, _ = build(tmp_path, {B: full(), K: full()}, {})
    res = C2.compare2(f, None)
    assert st(res)[2] == "보류" and st(res)[3] == "보류" and "보류" in res["judgment"]["final"]


def test_reference_metrics(tmp_path):
    calls_v20 = [("read_file", {"filepath": "rich/a.py"}), ("edit_file", {"filepath": "tests/test_a.py"}), ("edit_file", {"filepath": "docs_src/x.py"}),
                 ("run_command", {"command": "git grep -n foo -- '*test*.py' | head"}), ("write_file", {"filepath": "rich/a.py", "content": "x"}),
                 ("run_command", {"command": "git diff --stat && git diff | head -150"}), ("submit_patch", {})]
    runs_k = full()
    runs_k["rich_3052"] = {"calls": calls_v20, "patch": 0}
    res = judged(tmp_path, full(), runs_k, set(), set())
    r = res["reference"][K]
    assert r["first_src_edit_by_task"]["rich_3052"] == 5 and r["git_diff_tasks"] == 1 and r["git_grep_test_tasks"] == 1 and r["empty_diff"] == 1
    assert res["reference"][B]["first_src_edit_none"] == len(ALL)


def test_is_source_py():
    assert C2.is_source_py("rich/console.py") and C2.is_source_py("/workspace/fastapi/routing.py")
    for p in ("tests/test_x.py", "docs_src/a/b.py", "rich/readme.md", "pkg/test_foo.py", "pkg/foo_test.py", "conftest.py", ""):
        assert not C2.is_source_py(p), p


def test_t_fail_with_pending_is_not_t_only(tmp_path):
    """m5 없음(커널 실행) + ④ 초과 -> '④만 실패' 문구 금지, 보류로 낸다."""
    f, _ = build(tmp_path, {B: full(), K: {i: {"agent_s": 300.0} for i in ALL}}, {})
    res = C2.compare2(f, None)
    s = st(res)
    assert s[4] == "FAIL" and s[2] == "보류" and s[3] == "보류"
    fin = res["judgment"]["final"]
    assert fin.startswith("보류") and "④ 미달" in fin and "④만 실패" not in fin


def test_missing_m5_rows_make_pending_not_fail(tmp_path):
    f, m5 = build(tmp_path, {B: full(), K: full()}, {B: set(), K: set(CORE)})
    for i in CORE[:3]:
        del m5[K][i]
    res = C2.compare2(f, m5)
    assert st(res)[2] == "보류" and st(res)[3] == "PASS"
    d = [c["detail"] for c in res["judgment"]["conditions"] if c["id"] == 2][0]
    assert all(i in d for i in CORE[:3]) and K in d
    assert res["judgment"]["final"].startswith("보류")


def test_load_m5_strict_harness_error(tmp_path):
    p = tmp_path / "g.jsonl"
    rows = [{"instance_id": "a", "resolved": True}, {"instance_id": "b", "resolved": False, "harness_error": True},
            {"instance_id": "c", "resolved": False, "harness_error": None}]
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert C2.load_m5_strict(str(p)) == {"a": True, "c": False}
