"""analysis/budget_summary.py 단위 시험 (kanban t_1c231bd1). 실행: tests/run_tests.sh tests/budget_summary -q  또는  python3 -m pytest tests/budget_summary -q
                                                              (pytest 가 없으면 python3 tests/budget_summary/test_budget_summary.py)

판정 v25 ①②③ / v26 ①②③④ 각각의 FAIL 경로, PASS 경로, 경계값, 보류(M5 없음/누락), 측정 불가(완주 0), 미완주 과제 처리를
judge_cand() 에 집계 dict 를 직접 넣어 검사한다. 마지막 시험들은 가짜 번들 폴더(records.jsonl·task_results.jsonl·traces)로 compare() 전체를 돌린다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import budget_summary as B  # noqa: E402

V10, V25, V26 = "v10_temp10", "v25_think2048", "v26_tools34"
IDS = [f"rich_{i}" for i in range(8)]


def A(T=300.0, tool_hit=2, harness=(), complete=IDS):
    return {"T": T, "tool_hit": tool_hit, "harness": list(harness), "complete": list(complete)}


def M5(**kv):
    """m5 = {번들: {id: resolved}}; kv 값 = 해결 수(앞에서부터 그 수만큼 True)."""
    return {b: {i: k < n for k, i in enumerate(IDS)} for b, n in kv.items()}


def status(j):
    return {c["id"]: c["status"] for c in j["conditions"]}


# ---------------- v25 ----------------
def test_v25_pass():
    agg = {V10: A(300.0), V25: A(300.0)}   # T25 == T10 (경계: <= 1.00)
    j = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 3}))   # 해결 3 >= 4-1 (경계)
    assert status(j) == {1: "PASS", 2: "PASS", 3: "PASS"}
    assert j["final"] == "PASS → LB 2회 후보(제출은 사용자 지시)"


def test_v25_fail_harness():
    agg = {V10: A(), V25: A(harness=["rich_3"])}
    j = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 4}))
    assert status(j)[1] == "FAIL" and j["final"].startswith("DISCARD:") and "① 하네스 오류 0" in j["final"]
    agg = {V10: A(harness=["rich_1"]), V25: A()}   # v10 쪽 오류도 ① 실패
    assert status(B.judge_cand(V25, agg, M5(**{V10: 4, V25: 4})))[1] == "FAIL"


def test_v25_fail_time():
    agg = {V10: A(300.0), V25: A(300.1)}   # 1.00 초과
    j = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 4}))
    assert status(j) == {1: "PASS", 2: "FAIL", 3: "PASS"}
    assert j["final"].startswith("DISCARD:") and "② T(v25) <= 1.00 x T(v10)" in j["final"]


def test_v25_fail_resolved():
    agg = {V10: A(), V25: A(250.0)}
    j = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 2}))   # 2 < 4-1
    assert status(j) == {1: "PASS", 2: "PASS", 3: "FAIL"} and j["final"].startswith("DISCARD:") and "③" in j["final"]


def test_v25_multiple_fails_listed():
    agg = {V10: A(300.0), V25: A(400.0, harness=["rich_2"])}
    j = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 0}))
    assert j["final"].count(";") == 2 and all(s in j["final"] for s in ("①", "②", "③"))


def test_v25_has_three_conditions_no_tool_condition():
    j = B.judge_cand(V25, {V10: A(tool_hit=0), V25: A(tool_hit=9)}, M5(**{V10: 4, V25: 4}))
    assert [c["id"] for c in j["conditions"]] == [1, 2, 3] and j["final"] == B.FINAL_PASS   # 도구 상한은 v25 판정 항목이 아니다


# ---------------- v26 ----------------
def test_v26_pass():
    agg = {V10: A(300.0, tool_hit=3), V26: A(330.0, tool_hit=2)}   # T 한도 1.10 x 300 = 330 (경계), 도달 2 < 3
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 3}))
    assert status(j) == {1: "PASS", 2: "PASS", 3: "PASS", 4: "PASS"} and j["final"] == B.FINAL_PASS


def test_v26_fail_harness():
    agg = {V10: A(tool_hit=3), V26: A(tool_hit=1, harness=["rich_0"])}
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j)[1] == "FAIL" and "① 하네스 오류 0" in j["final"]


def test_v26_fail_time_gate():
    agg = {V10: A(300.0, tool_hit=3), V26: A(330.2, tool_hit=1)}
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j)[2] == "FAIL" and "② T(v26) <= 1.10 x T(v10)" in j["final"]


def test_v26_fail_tool_cap_not_fewer():
    agg = {V10: A(300.0, tool_hit=3), V26: A(300.0, tool_hit=3)}   # 같으면 실패(엄격히 작아야 함)
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j) == {1: "PASS", 2: "PASS", 3: "FAIL", 4: "PASS"} and "③ 도구 상한 도달 실행 수 < v10" in j["final"]


def test_v26_fail_resolved():
    agg = {V10: A(300.0, tool_hit=3), V26: A(300.0, tool_hit=1)}
    j = B.judge_cand(V26, agg, M5(**{V10: 5, V26: 3}))
    assert status(j)[4] == "FAIL" and "④ 해결 수 v26 >= v10 - 1" in j["final"]


def test_v26_judged_independently_of_v25():
    # 같은 집계에서 v25 는 DISCARD(②), v26 은 PASS — 서로 영향 없음
    agg = {V10: A(300.0, tool_hit=3), V25: A(400.0), V26: A(310.0, tool_hit=1)}
    m5 = M5(**{V10: 4, V25: 4, V26: 4})
    assert B.judge_cand(V25, agg, m5)["final"].startswith("DISCARD:")
    assert B.judge_cand(V26, agg, m5)["final"] == B.FINAL_PASS


# ---------------- 보류 / 측정 불가 / 미완주 ----------------
def test_pending_without_m5():
    agg = {V10: A(), V25: A()}
    j = B.judge_cand(V25, agg, None)
    assert status(j)[3] == "보류" and j["final"] == B.FINAL_PENDING
    assert B.judge_cand(V25, agg, {V10: {i: True for i in IDS}})["final"] == B.FINAL_PENDING   # 후보 입력 없음


def test_pending_when_m5_row_missing():
    agg = {V10: A(), V25: A()}
    m5 = M5(**{V10: 4, V25: 4})
    del m5[V25]["rich_5"]
    j = B.judge_cand(V25, agg, m5)
    assert status(j)[3] == "보류" and "rich_5" in j["conditions"][2]["detail"]


def test_fail_beats_pending():
    agg = {V10: A(300.0), V25: A(500.0)}
    j = B.judge_cand(V25, agg, None)   # ② FAIL, ③ 보류
    assert j["final"].startswith("DISCARD:") and "②" in j["final"]


def test_not_measurable_when_no_complete_task():
    agg = {V10: A(None, 0, complete=[]), V26: A(None, 0, complete=[])}
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j) == {1: "PASS", 2: "측정 불가", 3: "측정 불가", 4: "측정 불가"}
    assert j["final"] == "측정 불가(②,③,④) → LB에 올리지 않음"


# ---------------- 사전 등록 보완 1·2항 (t_75164a91) ----------------

def test_v26_tool_cap_na_when_v10_hit_below_2():
    # 보완 1항: v10 도구 상한 도달 1 (<2) -> ③ 측정 불가, 나머지는 정상 판정
    agg = {V10: A(300.0, tool_hit=1), V26: A(300.0, tool_hit=0)}
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j) == {1: "PASS", 2: "PASS", 3: "측정 불가", 4: "PASS"}
    assert j["final"] == "측정 불가(③) → LB에 올리지 않음"
    # 경계: v10 도달 2 이면 측정 가능(2 > 1 이면 PASS)
    j2 = B.judge_cand(V26, {V10: A(300.0, tool_hit=2), V26: A(300.0, tool_hit=1)}, M5(**{V10: 4, V26: 4}))
    assert status(j2)[3] == "PASS"


def test_v26_na_does_not_hide_fail():
    agg = {V10: A(300.0, tool_hit=0), V26: A(400.0, tool_hit=0)}   # ③ 측정 불가, ② FAIL
    j = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j)[3] == "측정 불가" and status(j)[2] == "FAIL" and j["final"].startswith("DISCARD:")


def test_na_when_fewer_than_6_complete():
    # 보완 2항: 완주 5/8 -> ②~④ 측정 불가 (v25 ②③, v26 ②③④)
    agg = {V10: A(300.0, tool_hit=3, complete=IDS[:5]), V25: A(300.0, complete=IDS[:5]), V26: A(300.0, tool_hit=0, complete=IDS[:5])}
    j25 = B.judge_cand(V25, agg, M5(**{V10: 4, V25: 4}))
    assert status(j25) == {1: "PASS", 2: "측정 불가", 3: "측정 불가"}
    j26 = B.judge_cand(V26, agg, M5(**{V10: 4, V26: 4}))
    assert status(j26) == {1: "PASS", 2: "측정 불가", 3: "측정 불가", 4: "측정 불가"}
    # 경계: 6/8 이면 측정 가능
    ok = {V10: A(300.0, complete=IDS[:6]), V25: A(300.0, complete=IDS[:6])}
    assert status(B.judge_cand(V25, ok, M5(**{V10: 4, V25: 4}))) == {1: "PASS", 2: "PASS", 3: "PASS"}


def test_na_when_fewer_than_4_budget_tasks_complete():
    # 대조는 2개뿐이라 완주 >=6 이면 예산 과제는 항상 >=4 다(경계: 정확히 4 = 측정 가능). 예산 조건은 완주 5(대조 2 + 예산 3)에서 측정 불가로 드러난다.
    ctrl = list(B.CONTROL_TASKS)
    six = ctrl + IDS[:4]      # 완주 6, 예산 4 -> 측정 가능
    five = ctrl + IDS[:3]     # 완주 5, 예산 3 -> 측정 불가
    m = {b: {i: True for i in six} for b in (V10, V25)}
    assert status(B.judge_cand(V25, {V10: A(300.0, complete=six), V25: A(300.0, complete=six)}, m))[2] == "PASS"
    assert status(B.judge_cand(V25, {V10: A(300.0, complete=five), V25: A(300.0, complete=five)}, m))[2] == "측정 불가"


# ---------------- 폴더 입력(가짜 번들 폴더) ----------------
def mk_trace(path, completions, tool_names=("read_file", "submit_patch")):
    steps = [{"step_id": 1, "source": "system", "message": "s"}, {"step_id": 2, "source": "user", "message": "u"}]
    for k, ct in enumerate(completions):
        name = tool_names[min(k, len(tool_names) - 1)]
        steps.append({"step_id": 3 + k, "source": "agent", "message": "m", "tool_calls": [{"tool_call_id": f"c{k}", "function_name": name, "arguments": {"filepath": "a.py"}}],
                      "observation": {"content": json.dumps({"status": "ok"})}, "metrics": {"prompt_tokens": 1000 + k, "completion_tokens": ct}, "extra": {"elapsed_s": 5.0 * (k + 1)}})
    json.dump({"steps": steps}, open(path, "w"))


def mk_bundle(root, bundle, runs):
    """runs = {id: dict(status, agent_s, budget_hit, completions, resolved)}"""
    d = Path(root) / bundle
    (d / "traces").mkdir(parents=True)
    tr, recs = [], []
    for i, r in runs.items():
        mk_trace(d / "traces" / f"trace_{i}.json", r.get("completions", [100, 100]))
        err = {"tool": "Agent exceeded tool call budget (28 calls)", "time": "session timeout", "none": None}[r.get("budget_hit", "none")]
        tr.append({"instance_id": i, "repo": "Textualize/rich", "resolved": r.get("resolved", False), "agent_patch_size": 10, "test_exit_code": 0, "duration_seconds": r["agent_s"] + 5, "error": err, "tool_calls": 28 if r.get("budget_hit") == "tool" else 5})
        recs.append({"instance_id": i, "bundle": bundle, "status": r.get("status", "done"), "agent_wall_s": r["agent_s"], "tool_calls": 28 if r.get("budget_hit") == "tool" else 5,
                     "budget_hit": r.get("budget_hit", "none"), "error": err, "resolved": r.get("resolved", False), "agent_patch_chars": 10, "task_wall_s": r["agent_s"] + 5})
    (d / "task_results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in tr))
    with open(Path(root) / "records.jsonl", "a") as f:
        f.write("".join(json.dumps(x) + "\n" for x in recs))
    return str(d)


def test_compare_folders_incomplete_task_excluded_and_reference():
    with tempfile.TemporaryDirectory() as t:
        mk = lambda b, **kw: mk_bundle(t, b, {
            "rich_0": {**dict(agent_s=100.0, completions=[4000, 200, 3900]), **kw.get("r0", {})},
            "rich_1": {**dict(agent_s=200.0), **kw.get("r1", {})},
            "rich_2": {**dict(agent_s=900.0), **kw.get("r2", {})}})   # rich_2 는 v26 에서 cut_by_time_guard -> 미완주
        f10 = mk(V10, r0=dict(budget_hit="tool"))
        f25 = mk(V25, r0=dict(completions=[2000, 2047, 100]))
        f26 = mk(V26, r0=dict(completions=[100, 100]), r2=dict(status="cut_by_time_guard", agent_s=5.0))
        res = B.compare({V10: f10, V25: f25, V26: f26}, None)
        assert res["complete"] == ["rich_0", "rich_1"] and list(res["incomplete"]) == ["rich_2"]
        assert res["incomplete"]["rich_2"][V26] == "cut_by_time_guard"
        assert res["T"] == {V10: 150.0, V25: 150.0, V26: 150.0}   # rich_2 의 900/5 는 평균에서 빠진다
        assert res["tool_hit"][V10] == 1 and res["tool_hit"][V25] == 0
        assert res["reference"][V10]["think_cap_steps"] == 2          # 4000, 3900 >= 3891.2
        assert res["reference"][V25]["think_cap_steps"] == 2          # 2000, 2047 >= 1945.6
        assert res["reference"][V26]["think_cap_steps"] == 0 and res["reference"][V26]["extrapolated_h_120"] == round(150.0 * 120 / 3600, 2)
        assert res["harness_runs"][V26] == []                         # cut_by_time_guard 는 하네스 오류가 아니다
        # 보완 2항(t_75164a91) 이후: 완주 2 (<6) 이므로 v25 ②③ / v26 ②③④ 는 측정 불가 (이전 기대값: v25 보류, v26 ③ PASS)
        assert res["judgment"][V25]["final"] == "측정 불가(②,③) → LB에 올리지 않음" and res["judgment"][V26]["conditions"][2]["status"] == "측정 불가"
        B.print_report(res)


def test_compare_folders_harness_status_and_subset():
    with tempfile.TemporaryDirectory() as t:
        f10 = mk_bundle(t, V10, {"rich_0": dict(agent_s=100.0), "rich_1": dict(agent_s=100.0)})
        f25 = mk_bundle(t, V25, {"rich_0": dict(agent_s=90.0), "rich_1": dict(agent_s=90.0, status="exception")})
        res = B.compare({V10: f10, V25: f25}, {V10: {"rich_0": True, "rich_1": True}, V25: {"rich_0": True, "rich_1": True}})
        assert V26 not in res["judgment"] and res["harness_runs"][V25] == ["rich_1"] and res["complete"] == ["rich_0"]
        assert res["judgment"][V25]["final"].startswith("DISCARD:") and "①" in res["judgment"][V25]["final"]


def test_load_m5_strict_drops_harness_error_rows():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "g.jsonl")
        open(p, "w").write("\n".join(json.dumps(x) for x in [
            {"instance_id": "a", "resolved": True}, {"instance_id": "b", "resolved": False}, {"instance_id": "c", "resolved": True, "harness_error": True}]) + "\n")
        assert B.load_m5_strict(p) == {"a": True, "b": False}


if __name__ == "__main__":   # pytest 없이도 실행
    fns = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for k, v in fns:
        v()
        print("ok", k)
    print(f"{len(fns)} passed")
