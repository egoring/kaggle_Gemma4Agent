"""analysis/test_v72never.py : v72never 판정 스크립트(L'·M', 정답 파일 첫 닿음 번호) 가짜 trace 시험. 실행: python3 analysis/test_v72never.py"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import v72never_verdict as V  # noqa: E402

GOLD = "pkg/core/target.py"


def step(i, name, args, k=None, rejected=False, out=""):
    if rejected:
        c = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (40 calls)"}
    else:
        c = {"status": "ok", "stdout": out, "details": {"exit_code": 0}}
        if k is not None:
            c["budget_warning"] = f"Only {40 - k} tool call(s) remaining ({k}/40 used). Finalize your edits and call submit_patch soon."
    return {"step_id": i, "source": "agent", "tool_calls": [{"tool_call_id": f"c{i}", "function_name": name, "arguments": args, "extra": {"elapsed_s": 10.0 + i}}],
            "observation": {"content": json.dumps(c)}}


def trace(*steps):
    return {"steps": [{"step_id": 1, "source": "system", "message": "x"}, *steps]}


def cmd(i, out="", **kw):
    return step(i, "run_command", {"command": "ls"}, out=out, **kw)


def edit(i, p=GOLD, **kw):
    return step(i, "edit_file", {"filepath": p}, **kw)


def read(i, p=GOLD, **kw):
    return step(i, "read_file", {"filepath": p}, **kw)


fill = lambda a, b: [cmd(i) for i in range(a, b)]
# A) 5번째 호출에서 read_file 로 닿음, 편집은 28 안
TA = trace(*fill(2, 6), read(6), *fill(7, 20), edit(21), step(22, "submit_patch", {}))
# B) 호출 1~32 는 정답 파일과 무관, 33번째 호출의 run_command 출력에 경로가 나옴(k=33), 34번째에 편집(k=34, 늦은 이김)
TB = trace(*fill(2, 25), *[cmd(i, k=i - 1) for i in range(25, 34)], cmd(34, out=f"grep: {GOLD}:12: def f", k=33), edit(35, k=34), step(36, "submit_patch", {}))
# C) 닿지 않음: 다른 파일만 읽음
TC = trace(*fill(2, 25), *[cmd(i, k=i - 1) for i in range(25, 34)], read(34, p="pkg/other.py", k=33), step(35, "submit_patch", {}))
# D) 거부 호출 혼재: 40번 과금 후 거부 2건(정답 파일 read/edit 가 거부됨 -> 닿음 아님)
TD = trace(*fill(2, 35), *[cmd(i, k=i - 1) for i in range(35, 42)], read(42, rejected=True), edit(43, rejected=True), step(44, "submit_patch", {}))
# E) ./ 접두 경로로 27번째에 닿음
TE = trace(*fill(2, 28), read(28, p="./" + GOLD), step(29, "submit_patch", {}))


def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name, got, "" if ok else f"(기대 {want})")
    return ok


def main():
    oks = []
    g = [GOLD]
    oks += [check("A 5번째에 닿음", V.first_reach(TA, g), 5), check("A 구간", V.bucket(V.first_reach(TA, g)), "le28"),
            check("B 33번째에 닿음(run_command 출력)", V.first_reach(TB, g), 33), check("B 구간", V.bucket(V.first_reach(TB, g)), "29-40"),
            check("B 이기는 편집 번호", V.winning_call_n(V.billed_calls(TB)), 34), check("B 최대 과금 번호", V.max_billed(V.billed_calls(TB)), 34),
            check("C 닿지 않음", V.first_reach(TC, g), None), check("C 구간", V.bucket(None), "none"),
            check("D 거부 호출은 닿음이 아님", V.first_reach(TD, g), None), check("D 거부 수", sum(c["rejected"] for c in V.billed_calls(TD)), 2),
            check("D 최대 과금 번호", V.max_billed(V.billed_calls(TD)), 40),
            check("E ./ 접두 경로로 27번째에 닿음", V.first_reach(TE, g), 27), check("E 구간", V.bucket(27), "le28"),
            check("gold_src_paths: 테스트 제외, 본문 미반환", V.gold_src_paths("--- a/pkg/core/target.py\n+++ b/pkg/core/target.py\n+x\n--- a/tests/test_t.py\n+++ b/tests/test_t.py\n"), [GOLD])]
    tmp = Path(tempfile.mkdtemp(prefix="v72never_t_", dir=os.environ.get("TMPDIR")))
    # F) get_status 섞임: 호출 10건 사이에 get_status 5건(번호 없음). 마지막 과금 호출 번호 = 10 (get_status 를 세면 15)
    TF = trace(*fill(2, 7), step(7, "get_status", {}), step(8, "get_status", {}), *fill(9, 12), step(12, "get_status", {}), step(13, "get_status", {}), step(14, "get_status", {}), edit(15), step(16, "submit_patch", {}))
    cf = V.billed_calls(TF)
    oks += [check("F get_status 는 번호 없음, 최대 과금 번호", V.max_billed(cf), 9), check("F 이기는 편집 번호", V.winning_call_n(cf), 9),
            check("F get_status 5건 n=None", sum(1 for c in cf if c["name"] == "get_status" and c["n"] is None), 5), check("F 불일치 없음", V.num_mismatch(cf, 9), [])]
    # G) ADK 사전 거부 edit_file 5건이 경고 전에 있음: 진짜 편집은 27번째 과금 호출(거부 5건 + get_status 1건을 세면 33)
    adk = lambda i: step(i, "edit_file", {}, out="Invoking `edit_file()` failed as the following mandatory input parameters are not present: [old_string]")
    TG = trace(*fill(2, 28), *[adk(i) for i in range(28, 33)], step(33, "get_status", {}), edit(34), step(35, "submit_patch", {}))
    cg = V.billed_calls(TG)
    oks += [check("G 진짜 편집은 27번째(28 이하)", V.winning_call_n(cg), 27), check("G 거부 5건", sum(c["rejected"] for c in cg), 5),
            check("G 최대 과금 번호", V.max_billed(cg), 27), check("G 닿음 번호", V.first_reach(TG, g), 27), check("G 구간 le28", V.bucket(V.winning_call_n(cg)), "le28")]
    # H) 명시적 k 가 번호를 맞춘 뒤 마지막 편집(11)과 max(24)가 다름: k=24 인 마지막 호출 = 누적 24
    TH = trace(*fill(2, 12), edit(12), *fill(13, 25), cmd(25, k=24), step(26, "submit_patch", {}))
    ch = V.billed_calls(TH)
    oks += [check("H 이기는 편집(마지막) 번호", V.winning_call_n(ch), 11), check("H max", V.max_billed(ch), 24), check("H k=24 와 일치", V.num_mismatch(ch, 24), []),
            check("H records tool_calls 불일치 검출", V.num_mismatch(ch, 23), ["max=24 records_tool_calls=23"]),
            check("H k 불일치 검출", V.num_mismatch(V.billed_calls(trace(*fill(2, 6), cmd(6, k=9))), 5), ["k=9 n=5"])]
    tmp = Path(tempfile.mkdtemp(prefix="v72never_t_", dir=os.environ.get("TMPDIR")))
    b = tmp / "v72_nog_tools40"
    (tmp / "tasks.jsonl").write_text("\n".join(json.dumps({"instance_id": t, "patch": f"--- a/{GOLD}\n+++ b/{GOLD}\n+x\n"}) for t in ("rich_3718", "rich_3105", "rich_3935")))
    plan = [(0, "rich_3718", TA, True, 200.0, "none"),
            (1, "rich_3105", TB, True, 400.0, "tool"),    # 늦은 이김
            (2, "rich_3105", TB, True, 410.0, "none"),    # 늦은 이김
            (3, "rich_3935", TC, False, 480.0, "time"),   # M'
            (4, "rich_3935", TD, False, 300.0, "tool"),   # M'
            (5, "rich_3935", TB, False, 420.0, "tool"),   # M'
            (6, "rich_3105", TB, False, 430.0, "tool"),   # M'
            (7, "rich_3105", TA, True, 100.0, "none")]    # 28 안 해결
    recs, grades = [], []
    for i, iid, tr, res, wall, hit in plan:
        d = b / "runs" / f"{i:02d}_{iid}" / "traces"
        d.mkdir(parents=True)
        (d / f"trace_{iid}.json").write_text(json.dumps(tr))
        recs.append({"instance_id": iid, "bundle": "v72_nog_tools40", "status": "done", "run_index": i, "agent_wall_s": wall, "budget_hit": hit, "error": None})
        grades.append({"instance_id": iid, "run_index": i, "resolved": res, "harness_error": False})
    wr = lambda: ((tmp / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs)), (tmp / "grades.jsonl").write_text("\n".join(json.dumps(x) for x in grades)))
    run = lambda: V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), str(tmp / "tasks.jsonl"))
    wr()
    v = run()
    oks += [check("verdict L'", v["Lp"], 2), check("verdict M'", v["Mp"], 6), check("verdict M' 끝난 방식", v["Mp_by_end"], {"tool": 4, "time": 1, "none": 1, "turns": 0}),
            check("verdict 첫 닿음 분포(대조 제외)", v["reach_counts"], {"le28": 1, "29-40": 4, "none": 2}),
            check("verdict 8분 상한 수", v["n_time_cap_runs"], 1), check("verdict -> MECH PASS", v["final"], "MECH PASS")]
    print("\n".join(V.report(v).split("\n")[:5]))
    grades[1]["resolved"] = False
    wr(); oks.append(check("L'=1 -> 보류", run()["final"], "보류"))
    grades[2]["resolved"] = False
    wr(); oks.append(check("L'=0 -> MECH FAIL", run()["final"], "MECH FAIL"))
    for i in (3, 4, 5, 6):   # M' < 6 -> 미검증
        iid = recs[i]["instance_id"]
        (b / "runs" / f"{i:02d}_{iid}" / "traces" / f"trace_{iid}.json").write_text(json.dumps(TA))
    oks.append(check("M'<6 -> 미검증", run()["final"], "미검증"))
    grades[0]["resolved"] = False
    wr(); oks.append(check("대조 미해결 -> INVALID", run()["final"], "INVALID"))
    grades[0]["resolved"] = True
    recs[7]["error"] = "boom"   # budget_hit=none 인 실행의 error 는 하네스 오류
    wr(); oks.append(check("하네스 오류 -> INVALID", run()["final"], "INVALID"))
    shutil.rmtree(tmp, ignore_errors=True)
    print("ALL PASS" if all(oks) else "SOME FAIL", sum(oks), "/", len(oks))
    return 0 if all(oks) else 1


if __name__ == "__main__":
    sys.exit(main())
