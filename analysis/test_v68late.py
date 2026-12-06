"""analysis/test_v68late.py : v68late 판정 스크립트(L'·M', 과금 호출 번호) 시험. 실행: python3 analysis/test_v68late.py"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import v68late_verdict as V  # noqa: E402


def step(i, name, args, k=None, rejected=False, ok=True, t=None):
    """가짜 스텝. k 가 있으면 observation 에 budget_warning '(k/34 used)' 를 넣는다. rejected 면 BudgetExceeded."""
    if rejected:
        c = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (34 calls)"}
    else:
        c = {"status": "ok" if ok else "error", "stdout": "", "details": {"exit_code": 0}}
        if k is not None:
            c["budget_warning"] = f"Only {34 - k} tool call(s) remaining ({k}/34 used). Finalize your edits and call submit_patch soon."
    return {"step_id": i, "source": "agent", "tool_calls": [{"tool_call_id": f"c{i}", "function_name": name, "arguments": args, "extra": {"elapsed_s": 10.0 + (t if t is not None else i)}}],
            "observation": {"content": json.dumps(c)}}


def trace(*steps):
    return {"steps": [{"step_id": 1, "source": "system", "message": "x"}, *steps]}


def cmd(i, **kw):
    return step(i, "run_command", {"command": "ls"}, **kw)


def edit(i, p="rich/repr.py", **kw):
    return step(i, "edit_file", {"filepath": p}, **kw)


# 1) 28번째 안에서 해결: 호출 1~27 은 경고 없음, 편집이 20번째, 이후 24~27 은 경고 없음(28 미만이라 경고 없음), 28번째에 경고 없는 run_command, submit
T1 = trace(*[cmd(i) for i in range(2, 20)], edit(20), *[cmd(i) for i in range(21, 29)], step(29, "submit_patch", {}))   # 호출 n: step_id-1, 편집 = step 20 -> n=19
# 2) 30번째에서 해결: 경고가 24~ 에 붙고 편집이 30번째 호출
T2 = trace(*[cmd(i) for i in range(2, 25)], cmd(25, k=24), cmd(26, k=25), cmd(27, k=26), cmd(28, k=27), cmd(29, k=28), cmd(30, k=29), edit(31, k=30), cmd(32, k=31), step(33, "submit_patch", {}))
# 3) budget_warning 없는 호출이 섞임: 경고 k=28 다음 호출은 경고 없음(29), 그 다음 편집도 경고 없음(30), 이어서 경고 k=31
T3 = trace(*[cmd(i) for i in range(2, 28)], cmd(28, k=27), cmd(29, k=28), cmd(30), edit(31), cmd(32, k=31), step(33, "submit_patch", {}))
# 4) 거부된 호출이 섞임: 34번째까지 정상, 35~37 거부(번호 없음), 편집 없음. 앞에 28번째 이후 편집은 step33(경고 k=32 -> n=32)
T4 = trace(*[cmd(i) for i in range(2, 32)], cmd(32, k=31), edit(33, k=32), cmd(34, k=33), cmd(35, k=34),
           cmd(36, rejected=True), cmd(37, rejected=True), edit(38, rejected=True), step(39, "submit_patch", {}))
# 5) 거부된 호출이 이기는 편집이 될 수 없음: 마지막 편집이 거부(오류)이고 성공 편집은 10번째
T5 = trace(*[cmd(i) for i in range(2, 11)], edit(11), *[cmd(i) for i in range(12, 36)], edit(36, rejected=True))


def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name, got, "" if ok else f"(기대 {want})")
    return ok


def main():
    oks = []
    c1, c2, c3, c4, c5 = (V.billed_calls(t) for t in (T1, T2, T3, T4, T5))
    oks += [check("1 28번째 안 해결: 이기는 편집 번호", V.winning_call_n(c1), 19), check("1 최대 과금 번호", V.max_billed(c1), 27),
            check("2 30번째 해결: 이기는 편집 번호", V.winning_call_n(c2), 30), check("2 최대 과금 번호", V.max_billed(c2), 31),
            check("3 경고 없는 호출 혼재: 이기는 편집 번호(앞 k=28 -> 29, 편집 30)", V.winning_call_n(c3), 30), check("3 최대 과금 번호(k=31 재앵커)", V.max_billed(c3), 31),
            check("4 거부 혼재: 이기는 편집 번호", V.winning_call_n(c4), 32), check("4 최대 과금 번호(거부 제외)", V.max_billed(c4), 34), check("4 거부 수", sum(c["rejected"] for c in c4), 3),
            check("5 거부된 편집은 이기는 편집이 아님", V.winning_call_n(c5), 10)]
    # verdict 통합: 실행 6개
    tmp = Path(tempfile.mkdtemp(prefix="v68late_t_", dir=os.environ.get("TMPDIR")))
    b = tmp / "v68_nog_tools34"
    plan = [(0, "rich_3718", T1, True, 200.0, "none"),    # 대조 해결, 28 안
            (1, "rich_3063", T2, True, 400.0, "tool"),    # 늦은 이김(30), M'
            (2, "rich_3480", T3, True, 420.0, "none"),    # 늦은 이김(30), M'
            (3, "rich_3521", T4, False, 480.0, "time"),   # 미해결, M'(34)
            (4, "rich_3772", T1, True, 100.0, "none"),    # 28 안 해결
            (5, "rich_3777", T2, False, 480.0, "tool")]   # 미해결, M'
    recs, grades = [], []
    for i, iid, tr, res, wall, hit in plan:
        d = b / "runs" / f"{i:02d}_{iid}" / "traces"
        d.mkdir(parents=True)
        (d / f"trace_{iid}.json").write_text(json.dumps(tr))
        recs.append({"instance_id": iid, "bundle": "v68_nog_tools34", "status": "done", "run_index": i, "agent_wall_s": wall, "budget_hit": hit, "error": None})
        grades.append({"instance_id": iid, "run_index": i, "resolved": res, "harness_error": False})
    wr = lambda: ((tmp / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs)), (tmp / "grades.jsonl").write_text("\n".join(json.dumps(g) for g in grades)))
    wr()
    v = V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])
    oks += [check("verdict L'", v["Lp"], 2), check("verdict M'", v["Mp"], 4), check("verdict M' 끝난 방식", v["Mp_by_end"], {"tool": 2, "time": 1, "none": 1, "turns": 0}),
            check("verdict 8분 상한 실행 수", v["n_time_cap_runs"], 1), check("verdict -> MECH PASS", v["final"], "MECH PASS")]
    grades[1]["resolved"] = False   # L'=1 -> 보류
    wr()
    oks.append(check("L'=1 -> 보류", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])["final"], "보류"))
    grades[2]["resolved"] = False   # L'=0 -> MECH FAIL
    wr()
    oks.append(check("L'=0 -> MECH FAIL", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])["final"], "MECH FAIL"))
    recs[4]["budget_hit"] = "none"
    plan_small = [r for r in recs]
    # M'<4: 실행 4(T1)만 남기고 나머지를 28 안 트레이스로 교체
    for i in (1, 2, 3, 5):
        iid = recs[i]["instance_id"]
        (b / "runs" / f"{i:02d}_{iid}" / "traces" / f"trace_{iid}.json").write_text(json.dumps(T1))
    oks.append(check("M'<4 -> 미검증", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])["final"], "미검증"))
    grades[0]["resolved"] = False   # 대조 미해결
    wr()
    oks.append(check("대조 미해결 -> INVALID", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])["final"], "INVALID"))
    grades[0]["resolved"] = True
    recs[3]["error"], recs[3]["budget_hit"] = "boom", "none"   # 하네스 오류
    wr()
    oks.append(check("하네스 오류 -> INVALID", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [], [])["final"], "INVALID"))
    shutil.rmtree(tmp, ignore_errors=True)
    print("ALL PASS" if all(oks) else "SOME FAIL", sum(oks), "/", len(oks))
    return 0 if all(oks) else 1


if __name__ == "__main__":
    sys.exit(main())
