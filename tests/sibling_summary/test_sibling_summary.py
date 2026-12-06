"""analysis/sibling_summary.py 단위 시험 (kanban t_c74ccba7). 실행: python3 -m pytest tests/sibling_summary -q  (pytest 가 없으면 python3 tests/sibling_summary/test_sibling_summary.py)

판정 ①~④ 각각의 실패 경로, PASS 경로, OOS 하락 표시 경로, 보류 경로, 이행 정의(4호출 창, git diff -U0, 범위 read_file)와 hunk 커버 정의를 가짜 입력으로 검사한다.
judge() 는 집계 dict 를 직접 받으므로 폴더 없이 시험한다. 마지막 시험은 가짜 trace/patch 폴더로 sibling_compare 전체를 돌린다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import sibling_summary as S  # noqa: E402

F = "rich/text.py"


def call(name, **a):
    return (name, a, True)


def edit(path=F, ok=True):
    return ("edit_file", {"filepath": path}, ok)


def rd(s=1, e=40, path=F):
    return ("read_file", {"filepath": path, "start_line": s, "end_line": e}, True)


GD = ("run_command", {"command": "git diff -U0 -- rich/text.py"}, True)
RUN = ("run_command", {"command": "ls"}, True)


# ---- 이행 정의 ----
def test_comply_pass_and_window_edges():
    assert S.compliance([edit(), GD, rd(1, 40), rd(300, 399)])["complied"]                    # 창 안 3번째·4번째 호출까지
    assert S.compliance([RUN, edit(), RUN, GD, rd(10, 200), rd(300, 450)])["complied"]        # 편집 앞의 호출은 창과 무관
    assert not S.compliance([edit(), RUN, GD, rd(1, 40), RUN, rd(300, 399)])["complied"]      # 두 번째 읽기가 5번째 호출 -> 읽기 1회뿐


def test_comply_fail_read_outside_window():
    c = S.compliance([edit(), GD, rd(1, 40), RUN, RUN, rd(300, 399)])                         # 두 번째 읽기가 5번째 호출(창 밖)
    assert c["git_diff"] and c["reads"] == 1 and not c["complied"]


def test_comply_fail_no_git_diff():
    c = S.compliance([edit(), rd(1, 40), rd(300, 399), rd(500, 700)])
    assert c["reads"] == 3 and not c["git_diff"] and not c["complied"]
    assert not S.compliance([edit(), call("run_command", command="git diff -- rich/text.py"), rd(1, 40), rd(300, 399)])["complied"]   # -U0 없음
    assert not S.compliance([edit(), call("run_command", command="git status -U0"), rd(1, 40), rd(300, 399)])["complied"]               # git diff 없음


def test_comply_range_rules():
    assert not S.compliance([edit(), GD, rd(10, 50), rd(60, 100)])["complied"]                # 41행, start 1 아님 -> 범위 읽기 아님
    assert S.compliance([edit(), GD, rd(1, 10), rd(2, 101)])["complied"]                       # start_line 1 / 100행 이상
    assert not S.compliance([edit(), GD, ("read_file", {"filepath": F}, True), rd(1, 40, path="rich/other.py")])["complied"]   # 범위 없음 / 다른 파일
    assert not S.compliance([edit(), GD, ("read_file", {"filepath": F, "start_line": "1", "end_line": 99}, True), rd(1, 5)])["complied"]   # 문자열 start_line
    assert not S.compliance([edit(), GD, ("read_file", {"filepath": F, "start_line": True, "end_line": 300}, True), rd(1, 5)])["complied"]   # bool


def test_source_edit_definition():
    assert not S.compliance([edit(ok=False), GD, rd(1, 40), rd(2, 200)])["edited"]            # 실패한 편집
    assert not S.compliance([edit("tests/test_a.py"), GD, rd(1, 40), rd(2, 200)])["edited"]  # 테스트
    assert not S.compliance([edit("docs/x.py"), GD, rd(1, 40), rd(2, 200)])["edited"]        # docs
    assert not S.compliance([edit("rich/x.md")])["edited"]
    c = S.compliance([edit("tests/test_a.py"), edit(), GD, rd(1, 40), rd(2, 200)])           # 첫 소스 편집은 두 번째 호출
    assert c["edited"] and c["file"] == F and c["complied"]
    assert S.compliance([("write_file", {"filepath": "/workspace/./" + F}, True), GD, rd(1, 40), rd(2, 200)])["complied"]   # 경로 정규화


# ---- hunk 커버 ----
def patch(f, *starts, n=3):
    return f"--- a/{f}\n+++ b/{f}\n" + "".join(f"@@ -{s},{n} +{s},{n} @@\n x\n" for s in starts)


def test_hunks_and_coverage():
    assert S.hunks(patch("rich/a.py", 10, 400) + patch("tests/test_a.py", 5)) == [("rich/a.py", 10, 12), ("rich/a.py", 400, 402)]
    gold = patch("rich/a.py", 10, 400, 900)
    assert S.same_file_coverage(gold, patch("rich/a.py", 70)) == (1, 3)      # 70 <= 12+60 -> 첫 hunk 만 (60행 이내)
    assert S.same_file_coverage(gold, patch("rich/a.py", 73)) == (0, 3)      # 경계 밖
    assert S.same_file_coverage(gold, patch("rich/b.py", 10)) == (0, 0)      # 정답 파일을 건드리지 않음 -> 분모 제외
    assert S.same_file_coverage(gold, patch("rich/a.py", 10, 400, 900)) == (3, 3)


# ---- judge ----
def agg(complied=9, edited=10, cov=(8, 10), oos=(2, 4), cov_in=(4, 8), T=100.0, hits=2, ctrl=3, solved=6):
    return {"complied_runs": complied, "edited_runs": edited, "cov_core": list(cov), "cov_oos": list(oos), "cov_in": list(cov_in),
            "T": T, "tool_hits": hits, "solved_controls": ctrl, "solved": solved}


V10 = agg(complied=0, cov=(5, 10), oos=(2, 4), cov_in=(2, 8), hits=2, ctrl=3)


def run(b=None, a=None, ha=(), hb=(), n=11, miss=""):
    return S.judge(a or V10, b or agg(), list(ha), list(hb), n, miss)


def st(j):
    return {c["id"]: c["status"] for c in j["conditions"]}


def test_pass():
    j = run()
    assert j["final"] == S.FINAL_PASS and set(st(j).values()) == {"PASS"} and j["flags"] == []
    assert S.FINAL_PASS == "PASS → LB 2회 후보(제출은 사용자 지시)"


def test_boundaries_pass():
    j = run(b=agg(complied=8, edited=10, cov=(7, 10), T=110.0, hits=3, ctrl=2))   # ① 0.80, ② +0.20, ③ 1.10x / v10+1, ④ v10-1
    assert j["final"] == S.FINAL_PASS, j["conditions"]


def test_fail_1_ignored_instructions():
    j = run(b=agg(complied=7, edited=10))
    assert st(j)[1] == "FAIL" and j["final"] == "DISCARD: 지시 무시(①)"
    j = run(b=agg(complied=0, edited=0))                                           # 소스 편집 있는 실행이 없음
    assert st(j)[1] == "FAIL" and j["final"] == S.FINAL_IGNORED
    j = run(b=agg(complied=1, edited=10, cov=(5, 10)))                             # ①② 동시 실패여도 ① 문구
    assert j["final"] == S.FINAL_IGNORED


def test_fail_2_coverage():
    j = run(b=agg(cov=(6, 10)))                                                    # +0.10 < +0.20
    assert st(j)[2] == "FAIL" and j["final"] == "DISCARD: ②"
    j = run(b=agg(cov=(0, 0)))                                                     # 측정 불가도 실패
    assert st(j)[2] == "FAIL"


def test_fail_3_time():
    j = run(b=agg(T=110.5))
    assert st(j)[3] == "FAIL" and j["final"] == "DISCARD: ③"


def test_fail_3_tool_hits():
    j = run(b=agg(hits=4))                                                         # v10 2 + 1 = 3 초과
    assert st(j)[3] == "FAIL" and j["final"] == "DISCARD: ③"


def test_fail_4_harness_and_controls():
    j = run(hb=["rich_3052"])
    assert st(j)[4] == "FAIL" and j["final"] == "DISCARD: ④"
    j = run(ha=["rich_3052"])
    assert st(j)[4] == "FAIL"
    j = run(b=agg(ctrl=1))                                                         # 3 - 1 = 2 미만
    assert st(j)[4] == "FAIL" and j["final"] == "DISCARD: ④"


def test_multiple_failures_listed():
    j = run(b=agg(cov=(5, 10), T=500.0))
    assert j["final"] == "DISCARD: ②, ③"


def test_oos_drop_flag():
    j = run(b=agg(oos=(1, 4)))                                                     # OOS v23 0.25 < v10 0.50 -> 표시만, 판정은 PASS 유지
    assert j["flags"] == [S.OOS_DROP] and j["final"] == S.FINAL_PASS
    assert run(b=agg(oos=(2, 4)))["flags"] == []                                   # 같으면 표시 없음
    assert run(b=agg(oos=(3, 4)))["flags"] == []


def test_in_sample_note():
    j = run(b=agg(cov_in=(6, 8)))
    assert "참고(in-sample" in j["in_sample_note"] and "0.250" in j["in_sample_note"] and "0.750" in j["in_sample_note"]
    assert j["final"] == S.FINAL_PASS                                              # 판정에는 영향 없음


def test_pending_without_m5():
    j = run(b=agg(ctrl=None, solved=None), a=agg(complied=0, cov=(5, 10), ctrl=None, solved=None))
    assert st(j)[4] == "보류" and j["final"].startswith("보류")
    j = run(b=agg(ctrl=None, solved=None, cov=(5, 10)), a=agg(complied=0, cov=(5, 10), ctrl=None, solved=None))
    assert j["final"] == "DISCARD: ②"                                              # 다른 실패는 m5 없어도 폐기


def test_incomplete_holds():
    assert run(n=6)["final"].startswith("보류 -> 완주 부족")


# ---- 개정 2: 소스 편집 = 최종 패치에 기존 파일 수정으로 나오는 경로 ----
def gpatch(f, new=False):
    """git 형식 패치 한 블록(new=True 면 새 파일)."""
    head = f"diff --git a/{f} b/{f}\n" + ("new file mode 100644\nindex 0000000..1111111\n--- /dev/null\n" if new else "index 1..2 100644\n--- a/" + f + "\n") + f"+++ b/{f}\n"
    return head + ("@@ -0,0 +1,3 @@\n+x\n" if new else "@@ -10,3 +10,3 @@\n x\n")


def test_repro_script_not_first_source_edit():
    # (a) repro.py write_file(새 파일) -> rich/x.py edit -> git diff -U0 -> 범위 읽기 2회 : 이행
    gd = ("run_command", {"command": "git diff -U0 -- rich/x.py"}, True)
    calls = [("write_file", {"filepath": "repro.py"}, True), edit("rich/x.py"), gd, rd(1, 40, "rich/x.py"), rd(2, 200, "rich/x.py")]
    final = gpatch("repro.py", new=True) + gpatch("rich/x.py")
    c = S.compliance(calls, final)
    assert c["edited"] and c["file"] == "rich/x.py" and c["complied"]
    # 개정 전 정의(패치 조건 없음)라면 repro.py 가 첫 편집이라 미이행이었다
    assert not S.compliance(calls)["complied"] or S.compliance(calls)["file"] == "repro.py"
    assert S.compliance(calls)["file"] == "repro.py"


def test_repro_only_run_excluded_from_denominator():
    # (b) repro.py 만 편집하고 최종 패치에 없는(또는 새 파일로만 있는) 실행은 소스 편집 아님 -> 분모 제외
    calls = [("write_file", {"filepath": "repro.py"}, True), RUN]
    assert not S.compliance(calls, "")["edited"]                                  # 패치에 없음(빈 패치)
    assert not S.compliance(calls, gpatch("repro.py", new=True))["edited"]        # 새 파일로만 있음
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "b"
        (d / "traces").mkdir(parents=True)
        (d / "patches").mkdir()
        steps = [{"step_id": 1, "source": "agent", "tool_calls": [{"tool_call_id": "c", "function_name": "write_file", "arguments": {"filepath": "repro.py"}}],
                  "observation": {"content": json.dumps({"status": "ok"})}}]
        json.dump({"steps": steps}, open(d / "traces" / "trace_x.json", "w"))
        (d / "patches" / "x.patch").write_text(gpatch("repro.py", new=True))
        r = S.task_row(str(d), "x", "")
        assert not r["edited"] and not r["complied"]                               # task_row 도 패치를 넘긴다
        rows = {"x": r, "y": dict(r, edited=True, complied=True)}
        pb = {"tasks": {"x": {"agent_s": 1.0, "budget_hit": "none"}, "y": {"agent_s": 1.0, "budget_hit": "none"}}}
        a = S.aggregate(rows, pb, ["x", "y"], None)
        assert a["edited_runs"] == 1 and a["complied_runs"] == 1                   # 분모에서 x 제외


def test_new_file_py_not_anchor_but_later_existing_edit_is():
    # (c) 새 파일로 패치에 들어간 .py 는 기준점이 아니고, 그 뒤 기존 파일 편집이 기준점
    calls = [("write_file", {"filepath": "helper.py"}, True), RUN, edit("rich/x.py"), GD2, rd(1, 40, "rich/x.py"), rd(2, 200, "rich/x.py")]
    final = gpatch("helper.py", new=True) + gpatch("rich/x.py")
    c = S.compliance(calls, final)
    assert c["file"] == "rich/x.py" and c["complied"]
    # 창은 helper.py 가 아니라 rich/x.py 편집 기준: 편집 바로 뒤가 아니면 미이행
    late = [edit("rich/x.py"), RUN, RUN, RUN, RUN, GD2, rd(1, 40, "rich/x.py"), rd(2, 200, "rich/x.py")]
    assert not S.compliance(late, gpatch("rich/x.py"))["complied"]
    # 헤더 없는 diff(--- / +++ 만) 도 같은 판정
    assert S.compliance([edit("rich/x.py")], "--- a/rich/x.py\n+++ b/rich/x.py\n@@ -1,1 +1,1 @@\n-a\n+b\n")["edited"]
    assert not S.compliance([edit("rich/x.py")], "--- /dev/null\n+++ b/rich/x.py\n@@ -0,0 +1,1 @@\n+b\n")["edited"]


GD2 = ("run_command", {"command": "git diff -U0 -- rich/x.py"}, True)


# ---- 전체 흐름(가짜 폴더) ----
def write_bundle(root, name, rows):
    """rows = {id: dict(calls=[(name,args,ok)], patch=str, agent_s=, hit=)}"""
    d = Path(root) / name
    (d / "traces").mkdir(parents=True)
    (d / "patches").mkdir()
    recs, tr = [], []
    for iid, r in rows.items():
        steps = []
        for n_, a, ok in r["calls"]:
            steps.append({"step_id": len(steps) + 1, "source": "agent", "metrics": {"prompt_tokens": 3000},
                          "tool_calls": [{"tool_call_id": f"c{len(steps)}", "function_name": n_, "arguments": a}],
                          "observation": {"content": json.dumps({"status": "ok" if ok else "error"})}})
        json.dump({"steps": steps}, open(d / "traces" / f"trace_{iid}.json", "w"))
        (d / "patches" / f"{iid}.patch").write_text(r["patch"])
        recs.append({"instance_id": iid, "bundle": name, "status": "done", "agent_wall_s": r.get("agent_s", 100.0), "task_wall_s": 110.0, "tool_calls": len(steps),
                     "resolved": False, "error": None, "budget_hit": r.get("hit", "none")})
        tr.append({"instance_id": iid, "resolved": False, "agent_patch_size": len(r["patch"]), "tool_calls": len(steps), "total_llm_calls": len(steps), "duration_seconds": 110.0})
    with open(Path(root) / "records.jsonl", "a") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    with open(d / "task_results.jsonl", "w") as fh:
        for r in tr:
            fh.write(json.dumps(r) + "\n")
    return str(d)


def test_end_to_end():
    ids = S.CORE_TASKS + S.CONTROL_TASKS
    tasks = {i: {"instance_id": i, "patch": patch(f"{i}/m.py", 100, 500)} for i in ids}
    with tempfile.TemporaryDirectory() as tmp:
        def rows(comply, cover):
            out = {}
            for i in ids:
                p = f"{i}/m.py"
                calls = [("edit_file", {"filepath": p}, True)] + ([GD] if comply else []) + [("read_file", {"filepath": p, "start_line": 1, "end_line": 100}, True),
                                                                                         ("read_file", {"filepath": p, "start_line": 300, "end_line": 450}, True)]
                out[i] = {"calls": calls, "patch": patch(p, 100, 500) if cover else patch(p, 100), "agent_s": 100.0}
            return out
        fa = write_bundle(tmp, S.BASE, rows(False, False))
        fb = write_bundle(tmp, S.CAND, rows(True, True))
        m5 = {S.BASE: {i: i in S.CONTROL_TASKS for i in ids}, S.CAND: {i: i in S.CONTROL_TASKS for i in ids}}
        res = S.sibling_compare({S.BASE: fa, S.CAND: fb}, tasks, m5)
    assert res["n_complete"] == 11, res["incomplete"]
    ag = res["aggregate"]
    assert ag[S.BASE]["complied_runs"] == 0 and ag[S.CAND]["complied_runs"] == 11 and ag[S.CAND]["edited_runs"] == 11
    assert ag[S.BASE]["cov_core"] == [8, 16] and ag[S.CAND]["cov_core"] == [16, 16]
    assert ag[S.CAND]["solved_controls"] == 3
    assert res["judgment"]["final"] == S.FINAL_PASS, res["judgment"]


def test_set_cand_label():
    """--cand: 기본은 v23_sibling/v23, set_cand 로 v24_2bfit/v24 가 되고 판정 dict 키·표 머리가 따라간다. 시험 뒤 기본값으로 복원."""
    assert (S.CAND, S.LABEL) == ("v23_sibling", "v23")
    try:
        S.set_cand("v24_2bfit")
        assert (S.CAND, S.LABEL) == ("v24_2bfit", "v24")
        j = run(b=agg())
        assert all("v24" in c and "v23" not in c for c in j["conditions"]), j["conditions"]
        assert "v24" in j["oos"] and "v23" not in j["oos"]
    finally:
        S.set_cand("v23_sibling")
    assert (S.CAND, S.LABEL) == ("v23_sibling", "v23")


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
