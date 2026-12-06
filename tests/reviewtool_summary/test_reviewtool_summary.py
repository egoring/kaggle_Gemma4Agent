"""analysis/reviewtool_summary.py 단위 시험 (kanban t_e4478a4c). 실행: python3 -m pytest tests/reviewtool_summary -q  (pytest 가 없으면 python3 tests/reviewtool_summary/test_reviewtool_summary.py)

판정 ①~④ 각각의 실패 경로와 경계값, PASS 경로, 보류 경로, reviewer 미호출 실행 처리, reviewer 호출·내부 호출을 trace(ATIF)에서 세는 규칙,
정답 hunk 커버리지 정의(분모 = 모든 정답 소스 hunk), 가짜 폴더 전체 흐름을 가짜 입력으로 검사한다. judge() 는 집계 dict 를 직접 받는다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import reviewtool_summary as R  # noqa: E402


# ---------------------------------------------------------------- trace 규칙
def tc(name, author="swe_agent", **a):
    return {"tool_call_id": "c", "function_name": name, "arguments": a, "extra": {"author": author}}


def step(calls, author=None, obs=None, obs_tool=None):
    s = {"step_id": 1, "source": "agent", "tool_calls": calls, "extra": {"author": author or (calls[0]["extra"]["author"] if calls else "swe_agent")}}
    if obs is not None:
        s["observation"] = {"content": obs, "extra": {"tool_name": obs_tool or (calls[0]["function_name"] if calls else "")}}
    return s


def write_trace(path, steps):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"steps": steps}, open(path, "w"))


def test_reviewer_trace_counts_parent_call_and_internal_calls():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.json")
        write_trace(p, [
            step([tc("read_file", path="a.py")], obs="{}"),
            step([tc("write_file", filepath="a.py")], obs="{}"),
            # 부모의 reviewer 호출과 reviewer 의 첫 내부 호출이 한 step 에 합쳐진 실제 모양(호출별 author 로 구분)
            step([tc("reviewer", request="r"), tc("run_command", author="reviewer", command="git diff")], author="swe_agent", obs="{}"),
            step([tc("edit_file", author="reviewer", filepath="b.py")], obs="{}"),
            step([tc("write_file", author="reviewer", filepath="c.py")], obs="{}"),
            step([tc("submit_patch", author="reviewer")], obs="{}"),
            step([], author="reviewer"),
            {"step_id": 9, "source": "system", "observation": {"content": "{\"raw\": \"REVIEW: x\"}", "extra": {"tool_name": "reviewer", "author": "swe_agent"}}},
        ])
        r = R.reviewer_trace(p)
    assert r["called"] == 1
    assert r["internal"] == {"run_command": 1, "edit_file": 1, "write_file": 1, "submit_patch": 1}
    assert r["internal_edits"] == 2 and r["internal_submit"] == 1 and r["ctx_exceeded"] == 0


def test_reviewer_trace_not_called_and_missing_file():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.json")
        write_trace(p, [step([tc("write_file", filepath="a.py")], obs="{}"), step([tc("read_file", path="a.py")], obs="{}")])
        r = R.reviewer_trace(p)
    assert r["called"] == 0 and r["internal"] == {} and r["internal_edits"] == 0
    assert R.reviewer_trace(os.path.join("/nonexistent", "t.json"))["called"] == 0 and R.reviewer_trace(None)["called"] == 0


def test_reviewer_trace_context_exceeded_and_two_calls():
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.json")
        err = json.dumps({"status": "error", "error_type": "ContextWindowExceededError", "error": "x"})
        write_trace(p, [
            step([tc("reviewer", request="r")], obs=None),
            {"step_id": 2, "source": "system", "observation": {"content": err, "extra": {"tool_name": "reviewer", "author": "swe_agent"}}},
            step([tc("reviewer", request="r2")], obs=None),
        ])
        r = R.reviewer_trace(p)
    assert r["called"] == 2 and r["ctx_exceeded"] == 1       # 호출 수는 부모 tool_call 기준, 오류로 끝난 호출도 호출이다


# ---------------------------------------------------------------- 패치 규칙
def patch(f, *starts, n=3):
    return f"--- a/{f}\n+++ b/{f}\n" + "".join(f"@@ -{s},{n} +{s},{n} @@\n x\n" for s in starts)


def gpatch(f, new=False):
    head = f"diff --git a/{f} b/{f}\n" + ("new file mode 100644\nindex 0000000..1111111\n--- /dev/null\n" if new else "index 1..2 100644\n--- a/" + f + "\n") + f"+++ b/{f}\n"
    return head + ("@@ -0,0 +1,3 @@\n+x\n" if new else "@@ -10,3 +10,3 @@\n x\n")


def test_has_source_edit():
    assert R.has_source_edit(gpatch("rich/x.py"))
    assert not R.has_source_edit("")
    assert not R.has_source_edit(gpatch("repro.py", new=True))                     # 새 파일만
    assert not R.has_source_edit(gpatch("tests/test_a.py"))                         # 테스트
    assert not R.has_source_edit(gpatch("rich/x.md"))
    assert R.has_source_edit(gpatch("repro.py", new=True) + gpatch("rich/x.py"))


def test_coverage_denominator_is_all_gold_source_hunks():
    gold = patch("rich/a.py", 10, 400) + patch("rich/b.py", 50) + patch("tests/test_a.py", 5)    # 정답 소스 hunk 3개(테스트 제외)
    assert R.coverage_all(gold, patch("rich/a.py", 10)) == (1, 3)                    # b.py 를 안 건드려도 분모에 든다 (기존 same_file 지표는 (1, 2))
    assert R.coverage_all(gold, patch("rich/a.py", 10, 400, 900) + patch("rich/b.py", 50)) == (3, 3)
    assert R.coverage_all(gold, "") == (0, 3)                                         # 빈 패치
    assert R.coverage_all("", patch("rich/a.py", 10)) == (0, 0)


def test_coverage_60_line_edge_and_same_file_only():
    gold = patch("rich/a.py", 100)                                                    # 정답 100..102
    assert R.coverage_all(gold, patch("rich/a.py", 162)) == (1, 1)                    # as-60 = 102 <= e(102) -> 커버 (경계 포함)
    assert R.coverage_all(gold, patch("rich/a.py", 163)) == (0, 1)                    # 61행 밖
    assert R.coverage_all(gold, patch("rich/b.py", 100)) == (0, 1)                    # 다른 파일은 일치로 세지 않는다


# ---------------------------------------------------------------- judge
def agg(called=9, edited=10, cov=(8, 10), oos=(2, 4), T=100.0, hits=2, ctrl=3, solved=6):
    return {"called_runs": called, "edited_runs": edited, "cov_core": list(cov), "cov_oos": list(oos),
            "T": T, "tool_hits": hits, "solved_controls": ctrl, "solved": solved}


V10 = agg(called=0, cov=(5, 10), oos=(2, 4), hits=2, ctrl=3)


def run(b=None, a=None, ha=(), hb=(), n=11, miss=""):
    return R.judge(a or V10, b or agg(), list(ha), list(hb), n, miss)


def st(j):
    return {c["id"]: c["status"] for c in j["conditions"]}


def test_pass_and_final_text():
    j = run()
    assert j["final"] == "MECH PASS (①②④) — T=1.000×, 상한 2→2; LB 후보 조건(③) 충족" and j["note"] == ""
    assert {c["id"]: c["status"] for c in j["conditions"]} == {1: "PASS", 2: "PASS", 3: "기록: LB 후보 조건 충족", 4: "PASS"}


def test_boundaries_pass():
    j = run(b=agg(called=8, edited=10, cov=(6, 10), T=110.0, hits=3, ctrl=2))      # ① 0.80, ② +0.10, ③ 1.10x / v10+1, ④ v10-1
    assert j["final"] == "MECH PASS (①②④) — T=1.100×, 상한 2→3; LB 후보 조건(③) 충족", j["conditions"]


def test_fail_1_reviewer_not_called_enough():
    j = run(b=agg(called=7, edited=10))                                               # 0.70
    assert st(j)[1] == "FAIL" and j["final"] == "DISCARD: ①" and j["note"] == R.NOTE_NOT_ENFORCED
    assert "구조로도 강제되지 않음" in j["note"]
    assert st(run(b=agg(called=15, edited=19)))[1] == "FAIL"                         # 0.789 < 0.80 (분모 >= 5)
    assert st(run(b=agg(called=4, edited=5)))[1] == "PASS"                           # 0.80, 분모 5 (경계)
    assert st(run(b=agg(called=0, edited=0)))[1] == "측정불가"                        # 소스 편집 있는 실행이 없음 -> 분모 < 5


def test_fail_1_with_other_failures_lists_all_and_keeps_note():
    j = run(b=agg(called=1, edited=10, cov=(5, 10)))
    assert j["final"] == "DISCARD: ①, ②" and j["note"] == R.NOTE_NOT_ENFORCED


def test_fail_2_coverage():
    j = run(b=agg(cov=(5, 10)))                                                       # 차 0.00
    assert st(j)[2] == "FAIL" and j["final"] == "DISCARD: ②"
    assert st(run(b=agg(cov=(59, 100)), a=agg(called=0, cov=(50, 100))))[2] == "FAIL"   # +0.09
    assert st(run(b=agg(cov=(60, 100)), a=agg(called=0, cov=(50, 100))))[2] == "PASS"   # +0.10 (부동소수 경계)
    assert st(run(b=agg(cov=(0, 0))))[2] == "FAIL"                                    # 정답 hunk 없음 -> 판정 불가 = FAIL


def test_oos_reported_but_not_judged():
    j = run(b=agg(oos=(1, 4)))                                                        # OOS 하락해도 판정 PASS 유지, 값만 보고
    assert j["final"].startswith("MECH PASS") and "0.250" in j["oos_note"] and "0.500" in j["oos_note"]


def test_fail_3_time_and_tool_hits():
    # 설계 보완 1: ③ 은 기록만 한다. 미달이어도 판정은 MECH PASS, 문구 끝만 '미달'
    j = run(b=agg(T=111.0))
    assert st(j)[3] == "기록: LB 후보 조건 미달" and j["final"] == "MECH PASS (①②④) — T=1.110×, 상한 2→2; LB 후보 조건(③) 미달"
    assert st(run(b=agg(hits=4)))[3] == "기록: LB 후보 조건 미달"                      # v10(2)+2
    assert run(b=agg(hits=4))["final"].endswith("상한 2→4; LB 후보 조건(③) 미달")
    assert st(run(b=agg(hits=3)))[3] == "기록: LB 후보 조건 충족"
    j = run(b=agg(T=None))
    assert j["lb_ok"] is None and j["final"].startswith("MECH PASS") and j["final"].endswith("미달")
    j = run(b=agg(cov=(5, 10), T=500.0))
    assert j["final"] == "DISCARD: ②"                                                 # ③ 은 폐기 사유 목록에 들지 않는다


def test_fail_4_harness_errors_and_controls():
    j = run(hb=["rich_3052"])
    assert st(j)[4] == "FAIL" and j["final"] == "DISCARD: ④"
    assert st(run(ha=["rich_3052"]))[4] == "FAIL"                                     # v10 쪽 오류도 실패
    assert st(run(b=agg(ctrl=1)))[4] == "FAIL"                                        # 대조 v10-2
    assert st(run(b=agg(ctrl=2)))[4] == "PASS"                                        # v10-1


def test_pending_without_m5():
    j = run(b=agg(ctrl=None, solved=None), a=agg(called=0, cov=(5, 10), ctrl=None, solved=None))
    assert st(j)[4] == "보류" and j["final"] == "UNMEASURABLE: ④ 대조 해결(--m5 로컬 V4 채점 입력 필요)"
    j = run(b=agg(ctrl=None, solved=None, cov=(5, 10)), a=agg(called=0, cov=(5, 10), ctrl=None, solved=None))
    assert j["final"] == "DISCARD: ②"                                                 # 다른 실패는 m5 없어도 폐기
    j = run(miss="v28_reviewtool=['rich_3052']")                                      # m5 에 빠진 과제 -> 보류
    assert st(j)[4] == "보류"


def test_incomplete_holds():
    j = run(n=6)
    assert j["final"] == "UNMEASURABLE: 완주 과제 6 < 7" and j["note"] == ""


# ---------------------------------------------------------------- reviewer 미호출 실행 처리 + 전체 흐름(가짜 폴더)
def write_bundle(root, name, rows):
    """rows = {id: dict(steps=[...], patch=str, agent_s=)}"""
    d = Path(root) / name
    (d / "traces").mkdir(parents=True)
    (d / "patches").mkdir()
    recs, tr = [], []
    for iid, r in rows.items():
        write_trace(d / "traces" / f"trace_{iid}.json", r["steps"])
        (d / "patches" / f"{iid}.patch").write_text(r["patch"])
        n = sum(len(s.get("tool_calls") or []) for s in r["steps"])
        recs.append({"instance_id": iid, "bundle": name, "status": "done", "agent_wall_s": r.get("agent_s", 100.0), "task_wall_s": 110.0, "tool_calls": n,
                     "resolved": False, "error": r.get("error"), "budget_hit": r.get("hit", "none")})
        tr.append({"instance_id": iid, "resolved": False, "agent_patch_size": len(r["patch"]), "tool_calls": n, "total_llm_calls": n, "duration_seconds": 110.0})
    with open(Path(root) / "records.jsonl", "a") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    with open(d / "task_results.jsonl", "w") as fh:
        for r in tr:
            fh.write(json.dumps(r) + "\n")
    return str(d)


def v28_steps(use_reviewer, p):
    s = [step([tc("edit_file", filepath=p)], obs=json.dumps({"status": "ok"}))]
    if use_reviewer:
        s += [step([tc("reviewer", request="r")], obs=None), step([tc("run_command", author="reviewer", command="git diff")], obs="{}"),
              step([tc("submit_patch", author="reviewer")], obs=json.dumps({"status": "ok"})),
              {"step_id": 9, "source": "system", "observation": {"content": "{\"raw\": \"ok\"}", "extra": {"tool_name": "reviewer", "author": "swe_agent"}}}]
    else:
        s += [step([tc("submit_patch")], obs=json.dumps({"status": "ok"}))]
    return s


def e2e(call_ids, tmp):
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    tasks = {i: {"instance_id": i, "patch": patch(f"{i}/m.py", 100, 500)} for i in ids}
    base = {i: {"steps": v28_steps(False, f"{i}/m.py"), "patch": patch(f"{i}/m.py", 100), "agent_s": 100.0} for i in ids}
    cand = {i: {"steps": v28_steps(i in call_ids, f"{i}/m.py"), "patch": patch(f"{i}/m.py", 100, 500), "agent_s": 100.0} for i in ids}
    fa, fb = write_bundle(tmp, R.BASE, base), write_bundle(tmp, R.CAND, cand)
    m5 = {R.BASE: {i: i in R.CONTROL_TASKS for i in ids}, R.CAND: {i: i in R.CONTROL_TASKS for i in ids}}
    return R.reviewtool_compare({R.BASE: fa, R.CAND: fb}, tasks, m5)


def test_end_to_end_pass():
    with tempfile.TemporaryDirectory() as tmp:
        res = e2e(set(R.CORE_TASKS + R.CONTROL_TASKS), tmp)
    assert res["n_complete"] == 11, res["incomplete"]
    ag = res["aggregate"]
    assert ag[R.BASE]["called_runs"] == 0 and ag[R.CAND]["called_runs"] == 11 and ag[R.CAND]["edited_runs"] == 11
    assert ag[R.BASE]["cov_core"] == [8, 16] and ag[R.CAND]["cov_core"] == [16, 16]
    assert ag[R.CAND]["solved_controls"] == 3 and ag[R.CAND]["reviewer_tool_dist"] == {"run_command": 11, "submit_patch": 11}
    assert res["judgment"]["final"] == "MECH PASS (①②④) — T=1.000×, 상한 0→0; LB 후보 조건(③) 충족", res["judgment"]
    assert res["reference"]["reviewer_edit_runs"] == 0 and res["reference"]["reviewer_called_runs_all"] == 11


def test_end_to_end_reviewer_never_called_runs_count_against_rate():
    # 11개 중 일부만 reviewer 호출: 소스 편집은 전부 있으므로 분모 11, 호출 8 -> 0.727 < 0.80 -> ① 실패
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    with tempfile.TemporaryDirectory() as tmp:
        res = e2e(set(ids[:8]), tmp)
    ag = res["aggregate"][R.CAND]
    assert ag["called_runs"] == 8 and ag["edited_runs"] == 11
    j = res["judgment"]
    assert j["final"] == "DISCARD: ①" and j["note"] == R.NOTE_NOT_ENFORCED
    # 미호출 실행은 reviewer 내부 호출 0, 편집 0 으로 처리되고 판정이 깨지지 않는다
    miss = res["per_task"][R.CAND][ids[10]]
    assert miss["reviewer_calls"] == 0 and miss["internal"] == {} and miss["internal_edits"] == 0 and not miss["reviewer_called"]


def test_end_to_end_no_reviewer_at_all_fails_1():
    with tempfile.TemporaryDirectory() as tmp:
        res = e2e(set(), tmp)
    assert res["aggregate"][R.CAND]["called_runs"] == 0
    assert res["judgment"]["final"] == "DISCARD: ①"


def test_run_without_source_edit_excluded_from_denominator():
    rows = {"x": {"edited": False, "reviewer_called": False, "internal": {}, "internal_edits": 0, "ctx_exceeded": 0, "cov_hit": 0, "cov_tot": 1},
            "y": {"edited": True, "reviewer_called": True, "internal": {"submit_patch": 1}, "internal_edits": 0, "ctx_exceeded": 0, "cov_hit": 1, "cov_tot": 1}}
    pb = {"tasks": {"x": {"agent_s": 1.0, "budget_hit": "none"}, "y": {"agent_s": 1.0, "budget_hit": "none"}}}
    a = R.aggregate(rows, pb, ["x", "y"], None)
    assert a["edited_runs"] == 1 and a["called_runs"] == 1


def test_regress_reference_counts_only_reviewer_edited_runs():
    ids = ["a", "b", "c"]
    rc = {"a": {"internal_edits": 1}, "b": {"internal_edits": 0}, "c": {"internal_edits": 2}}
    ag = {"solved": 1, "reviewer_edit_runs": 2, "ctx_exceeded": 0, "reviewer_tool_dist": {}, "called_runs_all": 3}
    ag_c = dict(ag, called_runs_all=3)
    m5 = {R.BASE: {"a": True, "b": True, "c": False}, R.CAND: {"a": False, "b": False, "c": False}}
    ref = R.reference({}, rc, ag, ag_c, m5, ids)
    assert ref["solved_by_v10_not_v28_with_reviewer_edit"] == 1                       # a 만 (b 는 reviewer 편집 없음, c 는 v10 도 못 풂)


# ---------------------------------------------------------------- 설계 보완 1 (t_bddacadc): ③ 기록 전용, ① 분모 보정, 문구 3종, 참고 지표 R1~R3
def test_amend1_step3_unmet_still_mech_pass():
    # ③ 이 크게 미달(T 2배, 상한 도달 +7)이어도 ①②④ 가 통과하면 MECH PASS. 폐기 목록·note 에 ③ 이 없다
    j = run(b=agg(T=200.0, hits=9))
    assert j["final"] == "MECH PASS (①②④) — T=2.000×, 상한 2→9; LB 후보 조건(③) 미달"
    assert j["note"] == "" and j["lb_ok"] is False and abs(j["t_ratio"] - 2.0) < 1e-9
    assert "③" not in run(b=agg(cov=(5, 10), T=200.0, hits=9))["final"]                # DISCARD: ② 에도 ③ 은 나오지 않는다
    assert j["conditions"][2]["status"].startswith("기록")


def test_amend1_final_phrases_are_exactly_three_forms():
    import re
    forms = [run()["final"], run(b=agg(cov=(5, 10), called=1))["final"], run(n=3)["final"], run(b=agg(called=3, edited=3))["final"]]
    pats = [r"^MECH PASS \(①②④\) — T=\d\.\d{3}×, 상한 \d+→\d+; LB 후보 조건\(③\) (충족|미달)$", r"^DISCARD: .+$", r"^UNMEASURABLE: .+$"]
    for f in forms:
        assert sum(bool(re.match(p, f)) for p in pats) == 1, f
    assert forms[1] == "DISCARD: ①, ②" and forms[3] == "UNMEASURABLE: ① 분모 3 < 5"


def test_amend1_denominator_below_5_unmeasurable_boundary():
    assert st(run(b=agg(called=4, edited=4)))[1] == "측정불가"                           # 분모 4 -> 측정 불가 (호출 100% 여도)
    j = run(b=agg(called=0, edited=4))
    assert st(j)[1] == "측정불가" and j["final"] == "UNMEASURABLE: ① 분모 4 < 5"          # 0/4 도 FAIL 이 아니라 측정 불가
    assert st(run(b=agg(called=5, edited=5)))[1] == "PASS" and st(run(b=agg(called=0, edited=5)))[1] == "FAIL"
    assert run(b=agg(called=4, edited=4, cov=(5, 10)))["final"] == "DISCARD: ②"          # 다른 실패가 있으면 DISCARD 가 우선


def test_amend1_denominator_reports_raw_value_alongside():
    b = agg(called=8, edited=8)
    b.update(edited_runs_raw=11, excluded_runs=["a", "b", "c"])
    c = run(b=b)["conditions"][0][R.LABEL]
    assert "1.000 (8/8)" in c and "원래 정의 0.727 (8/11)" in c and "분모 제외 3 ['a', 'b', 'c']" in c
    assert run(b=b)["denominator"] == {"adjusted": 8, "raw": 11, "excluded": ["a", "b", "c"]}


def cut_bundle(tmp, spec):
    """spec = {id: (reviewer 호출?, agent_error)} 로 v28 번들을, v10 은 기준으로 만든다. 소스 편집은 전부 있다."""
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    tasks = {i: {"instance_id": i, "patch": patch(f"{i}/m.py", 100, 500)} for i in ids}
    base = {i: {"steps": v28_steps(False, f"{i}/m.py"), "patch": patch(f"{i}/m.py", 100)} for i in ids}
    cand = {i: {"steps": v28_steps(spec[i][0], f"{i}/m.py"), "patch": patch(f"{i}/m.py", 100, 500), "error": spec[i][1],
                "hit": spec[i][2] if len(spec[i]) > 2 else ("tool" if "tool call budget" in (spec[i][1] or "").lower() else ("time" if "timeout" in (spec[i][1] or "").lower() else "none"))} for i in ids}
    fa, fb = write_bundle(tmp, R.BASE, base), write_bundle(tmp, R.CAND, cand)
    m5 = {R.BASE: {i: i in R.CONTROL_TASKS for i in ids}, R.CAND: {i: i in R.CONTROL_TASKS for i in ids}}
    return R.reviewtool_compare({R.BASE: fa, R.CAND: fb}, tasks, m5)


TIMEOUT, BUDGET = "Agent exceeded session timeout (480s)", "Tool call budget exhausted (28 calls)"


def test_amend1_denominator_excludes_cut_runs_without_reviewer_call():
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    # 11개 중 8개 호출, 3개 미호출: 2개는 시간 상한, 1개는 도구 예산 소진 -> 분모에서 제외 -> 8/8
    spec = {i: (True, None) for i in ids}
    spec[ids[8]], spec[ids[9]], spec[ids[10]] = (False, TIMEOUT), (False, TIMEOUT), (False, BUDGET)
    with tempfile.TemporaryDirectory() as tmp:
        res = cut_bundle(tmp, spec)
    ag = res["aggregate"][R.CAND]
    assert ag["edited_runs"] == 8 and ag["edited_runs_raw"] == 11 and ag["called_runs"] == 8 and ag["excluded_runs"] == ids[8:]
    assert st(res["judgment"])[1] == "PASS", res["judgment"]["conditions"][0]
    assert "원래 정의 0.727 (8/11)" in res["judgment"]["conditions"][0][R.LABEL]
    assert res["judgment"]["final"].startswith("MECH PASS")


def test_amend1_cut_run_stays_in_denominator_if_reviewer_called_or_no_cut_error():
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    spec = {i: (True, None) for i in ids}
    spec[ids[0]] = (True, TIMEOUT)             # reviewer 를 불렀으면 시간 상한이어도 분모에 남는다
    spec[ids[1]] = (False, None)               # 오류 없이 미호출: 분모에 남고 호출률을 깎는다
    spec[ids[2]] = (False, "something else")   # 다른 오류 문구(budget_hit none): 제외 아님
    with tempfile.TemporaryDirectory() as tmp:
        res = cut_bundle(tmp, spec)
    ag = res["aggregate"][R.CAND]
    assert ag["excluded_runs"] == [] and ag["edited_runs"] == 11 and ag["called_runs"] == 9   # 9/11 = 0.818 >= 0.80
    assert not R.is_cut_error(None) and R.is_cut_error("Agent exceeded session timeout") and R.is_cut_error("Tool call budget exhausted")


def test_amend1_exclusion_leaving_less_than_5_is_unmeasurable():
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    spec = {i: (False, TIMEOUT) for i in ids}          # 11개 모두 시간 상한 + 미호출 -> 분모 0
    for i in ids[:4]:
        spec[i] = (True, None)                         # 4개만 호출 -> 분모 4 < 5
    with tempfile.TemporaryDirectory() as tmp:
        res = cut_bundle(tmp, spec)
    assert res["aggregate"][R.CAND]["edited_runs"] == 4 and st(res["judgment"])[1] == "측정불가"
    assert res["judgment"]["final"] == "UNMEASURABLE: ① 분모 4 < 5", res["judgment"]["final"]


def pstep(calls, author="swe_agent", obs=None):
    return step(calls, author=author, obs=json.dumps(obs) if isinstance(obs, dict) else obs)


NOT_FOUND = {"status": "error", "error_type": "ValueError", "error": "Tool 'submit_patch' not found.\nAvailable tools: reviewer"}
BUDGET_ERR = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (28 calls)"}


def ref_of(steps):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "t.json")
        write_trace(p, steps)
        return R.ref_trace(p)


def test_r1_root_submit_attempt_then_reviewer_called():
    r = ref_of([pstep([tc("write_file")], obs={"status": "ok"}),
                pstep([tc("submit_patch")], obs=NOT_FOUND),                       # 루트 시도 1
                pstep([tc("read_file")], obs={"status": "ok"}),
                pstep([tc("reviewer", request="r"), tc("run_command", author="reviewer")], obs={"status": "ok"})])
    assert r["attempts"] == 1 and r["turns_to_reviewer"] == 2                     # 시도 turn1 -> reviewer turn3
    r = ref_of([pstep([tc("submit_patch"), tc("reviewer", request="r")], obs=NOT_FOUND)])
    assert r["attempts"] == 1 and r["turns_to_reviewer"] == 0                     # 같은 step
    r = ref_of([pstep([tc("submit_patch")], obs=NOT_FOUND), pstep([tc("reviewer")], obs=None)])
    assert r["turns_to_reviewer"] == 1


def test_r1_root_submit_attempt_never_calls_reviewer():
    r = ref_of([pstep([tc("write_file")], obs={"status": "ok"}), pstep([tc("submit_patch")], obs=NOT_FOUND), pstep([tc("submit_patch")], obs=NOT_FOUND)])
    assert r["attempts"] == 2 and r["turns_to_reviewer"] == "미호출" and r["r2"] == []
    assert ref_of([pstep([tc("write_file")], obs={"status": "ok"})])["turns_to_reviewer"] is None       # 시도 없음
    assert ref_of([pstep([tc("reviewer")], obs=None), pstep([tc("submit_patch")], obs=NOT_FOUND)])["turns_to_reviewer"] == "선호출"
    # reviewer 안의 submit_patch 는 루트 시도가 아니다
    r = ref_of([pstep([tc("reviewer"), tc("submit_patch", author="reviewer")], obs={"status": "ok"})])
    assert r["attempts"] == 0 and r["submitted"] is True


MANDATORY = {"error": "Invoking `edit_file()` failed as the following mandatory input parameters are not present:\nnew_string\nYou could retry calling this tool, but it is IMPORTANT for you to provide all the mandatory parameters."}
NO_TOOL = {"error": "Tool 'submit_patch' not found.\nAvailable tools: reviewer"}
TIME_REJ = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Session time budget exhausted"}
EDIT_ERR = {"status": "error", "error_type": "FileEditError", "error": "old_string not found in a.py"}                    # 실행된 오류: 센다
READ_ERR = {"status": "error", "error_type": "FileReadError", "error": "File b.py not found in sandbox"}                  # 실행된 오류: 센다


def test_r2_remaining_budget_excludes_uncounted_calls():
    r = ref_of([pstep([tc("read_file")], obs={"status": "ok"}),                    # 1 집계
                pstep([tc("submit_patch")], obs=NOT_FOUND),                        # 제외 (submit_patch)
                pstep([tc("get_status")], obs={"status": "ok"}),                   # 제외 (get_status)
                pstep([tc("edit_file")], obs=MANDATORY),                           # 제외 (ADK 필수 인자 누락: 함수가 실행되지 않음)
                pstep([tc("run_command")], obs=BUDGET_ERR),                        # 제외 (BudgetExceeded)
                pstep([tc("run_command")], obs=TIME_REJ),                          # 제외 (시간 거절)
                pstep([tc("foo")], obs=NO_TOOL),                                   # 제외 (미등록 도구)
                pstep([tc("edit_file")], obs=EDIT_ERR),                            # 집계 (old_string not found: 실행된 오류) 2
                pstep([tc("read_file")], obs=READ_ERR),                            # 집계 (FileReadError) 3
                pstep([tc("reviewer", request="r1")], obs=None),                   # 남은 = 28 - 3
                pstep([tc("run_command", author="reviewer")], obs={"status": "ok"}),            # 내부 집계 4
                pstep([tc("edit_file", author="reviewer")], obs=MANDATORY),                     # 내부 제외
                pstep([tc("read_file")], obs={"status": "ok"}),                    # 집계 5
                pstep([tc("reviewer", request="r2")], obs=None)])                  # 남은 = 28 - 5 (앞선 reviewer 내부 호출도 센다: 예산 공유)
    assert r["r2"] == [25, 23], r["r2"]
    assert r["counted_total"] == 5
    # 같은 step 안 앞선 호출도 센다
    assert ref_of([pstep([tc("read_file"), tc("reviewer")], obs={"status": "ok"})])["r2"] == [27]


def test_rejected_obs_exact_set():
    f = lambda d: R._rejected_obs({"observation": {"content": json.dumps(d)}})
    assert f(MANDATORY) and f(NO_TOOL) and f(BUDGET_ERR) and f(TIME_REJ)
    assert not f(EDIT_ERR) and not f(READ_ERR)                                   # "not found" 부분 문자열로 뺀 이전 규칙이 틀렸던 두 경우
    assert not f({"status": "error", "error_type": "ValidationError", "error": "bad args"})   # 임의 'Validation' 유형은 제외하지 않는다
    assert not f({"status": "error", "error_type": "TimeoutError", "error": "Command timed out"})   # run_command 시간 초과는 센다
    assert not f({"status": "ok"})


def test_counted_total_matches_harness_counter_on_synthetic_trace():
    steps = [pstep([tc("read_file")], obs={"status": "ok"}), pstep([tc("edit_file")], obs=EDIT_ERR), pstep([tc("edit_file")], obs=MANDATORY),
             pstep([tc("submit_patch")], obs=NOT_FOUND), pstep([tc("reviewer")], obs=None), pstep([tc("read_file", author="reviewer")], obs=READ_ERR),
             pstep([tc("run_command", author="reviewer")], obs=BUDGET_ERR)]
    assert ref_of(steps)["counted_total"] == 3        # read_file, edit_file(old_string not found), 내부 read_file(FileReadError)


def test_amend1a_tool_budget_hit_without_error_string_is_excluded():
    ids = R.CORE_TASKS + R.CONTROL_TASKS
    spec = {i: (True, None) for i in ids}
    spec[ids[8]], spec[ids[9]] = (False, None, "tool"), (False, None, "time")        # agent_error 비어 있고 records 의 budget_hit 만 tool/time (실제 GPU 기록 18/19 형태)
    spec[ids[10]] = (False, None, "none")                                            # 미호출이지만 상한 도달 아님: 분모에 남는다
    with tempfile.TemporaryDirectory() as tmp:
        res = cut_bundle(tmp, spec)
    ag = res["aggregate"][R.CAND]
    assert ag["excluded_runs"] == ids[8:10] and ag["edited_runs"] == 9 and ag["edited_runs_raw"] == 11 and ag["called_runs"] == 8
    assert R.is_cut_run({"budget_hit": "tool"}) and R.is_cut_run({"budget_hit": "time"}) and not R.is_cut_run({"budget_hit": "none", "error": None})


def test_r3_internal_calls_counted_per_call_author_when_merged_with_parent_step():
    r = ref_of([pstep([tc("write_file")], obs={"status": "ok"}),
                # 부모 reviewer 호출과 reviewer 첫 내부 호출이 같은 step 에 합쳐짐: 호출별 author 로 구분
                pstep([tc("reviewer", request="r"), tc("run_command", author="reviewer")], author="swe_agent", obs={"status": "ok"}),
                pstep([tc("edit_file", author="reviewer")], author="reviewer", obs={"status": "ok"}),
                pstep([tc("write_file", author="reviewer")], author="reviewer", obs={"status": "ok"}),
                pstep([tc("run_command", author="reviewer")], author="reviewer", obs=BUDGET_ERR),
                pstep([tc("submit_patch", author="reviewer")], author="reviewer", obs={"status": "ok"})])
    assert r["internal_all"] == 5 and r["internal_counted"] == 3 and r["internal_edits"] == 2 and r["submitted"] is True
    assert r["r2"] == [27] and r["attempts"] == 0


def test_r_summary_totals_and_report_table(capsys=None):
    rows = {"a": {"ref": {"attempts": 1, "turns_to_reviewer": 2, "r2": [20], "internal_all": 6, "internal_counted": 5, "internal_edits": 2, "submitted": True}},
            "b": {"ref": {"attempts": 2, "turns_to_reviewer": "미호출", "r2": [], "internal_all": 0, "internal_counted": 0, "internal_edits": 0, "submitted": False}},
            "c": {"ref": {"attempts": 0, "turns_to_reviewer": None, "r2": [10, 14], "internal_all": 9, "internal_counted": 8, "internal_edits": 1, "submitted": True}}}
    s = R.ref_summary(rows, ["a", "b", "c"])
    assert s["R1"] == {"attempts_total": 3, "runs_with_attempt": 2, "never_called_after_attempt": 1, "turns_to_reviewer": [2]}
    assert s["R2"]["median"] == 14 and s["R2"]["dist"] == {10: 1, 14: 1, 20: 1}
    assert s["R3"]["internal_counted"] == [5, 0, 8] and s["R3"]["internal_edits_total"] == 3 and s["R3"]["submitted_runs"] == 2
    R.print_ref(s)       # 표 출력이 예외 없이 된다


def test_e2e_report_contains_reference_metrics():
    with tempfile.TemporaryDirectory() as tmp:
        res = e2e(set(R.CORE_TASKS + R.CONTROL_TASKS), tmp)
    rm = res["ref_metrics"]
    assert len(rm["per_run"]) == 11 and rm["R3"]["submitted_runs"] == 11 and rm["R1"]["attempts_total"] == 0
    assert all(r["r2"] == [27] for r in rm["per_run"].values())            # 루트 edit_file 1회 뒤 reviewer 호출


if __name__ == "__main__":
    fails = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for n, f in tests:
        try:
            f()
            print("PASS", n)
        except Exception as e:  # noqa: BLE001
            fails += 1
            print("FAIL", n, repr(e))
    print(f"{len(tests) - fails}/{len(tests)} passed")
    sys.exit(1 if fails else 0)
