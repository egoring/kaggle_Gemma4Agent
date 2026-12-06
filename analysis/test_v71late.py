"""analysis/test_v71late.py : v71late 판정 스크립트(L 계산)와 실행별 산출물 보존(_runs_clean/_runs_keep) 시험. 실행: python3 analysis/test_v71late.py"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "src"))
import v71late_verdict as V  # noqa: E402


def step(i, t, name, args, ok=True):
    return {"step_id": i, "source": "agent", "tool_calls": [{"tool_call_id": f"c{i}", "function_name": name, "arguments": args, "extra": {"elapsed_s": t}}],
            "observation": {"content": json.dumps({"status": "ok" if ok else "error", "stdout": ""})}}


def trace(*steps):
    return {"steps": [{"step_id": 1, "source": "system", "message": "x"}, *steps]}


# 가짜 trace 3개
T_EARLY = trace(step(3, 10.0, "run_command", {"command": "ls"}), step(4, 100.0, "edit_file", {"filepath": "rich/repr.py", "old": "a", "new": "b"}),
                step(5, 200.0, "run_command", {"command": "pytest tests/test_repr.py"}))                                  # 480초 전 해결: 이기는 편집 90.0
T_LATE = trace(step(3, 10.0, "run_command", {"command": "ls"}), step(4, 100.0, "edit_file", {"filepath": "rich/repr.py"}),
               step(5, 520.0, "edit_file", {"filepath": "rich/pretty.py"}), step(6, 600.0, "run_command", {"command": "pytest"}))  # 480초 뒤 해결: 510.0
T_SCRATCH = trace(step(3, 10.0, "run_command", {"command": "ls"}), step(4, 100.0, "edit_file", {"filepath": "rich/repr.py"}),
                  step(5, 600.0, "write_file", {"filepath": "repro_issue.py", "content": "x"}),
                  step(6, 610.0, "write_file", {"filepath": "tests/test_new.py", "content": "x"}),
                  step(7, 620.0, "run_command", {"command": "cat > check_fix.py <<'EOF'\nprint(1)\nEOF"}),
                  step(8, 630.0, "run_command", {"command": "python verify.py > /tmp/out.txt 2>&1"}),
                  step(9, 640.0, "edit_file", {"filepath": "rich/pretty.py"}, ok=False))                                 # 스크래치만 늦게, 실패 편집 제외: 이기는 편집 90.0


def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name, got, "" if ok else f"(기대 {want})")
    return ok


def main():
    oks = [check("early 480초 전", V.winning_edit_s(T_EARLY), 90.0), check("late 480초 뒤", V.winning_edit_s(T_LATE), 510.0),
           check("scratch-only 늦은 편집 제외", V.winning_edit_s(T_SCRATCH), 90.0)]
    # 셸 쓰기 3종 + 제외
    sh = [("sed -i 's/a/b/' rich/repr.py", True), ("cat > rich/x.py <<'EOF'\nx\nEOF", True), ("echo hi >> rich/y.py", True), ("python -m pytest > /dev/null 2>&1", False),
          ("sed -i 's/a/b/' tests/test_a.py", False), ("ls | head", False)]
    for cmd, want in sh:
        tg = V.shell_write_targets(cmd)
        got = tg is not None and (not tg or any(not V.is_excluded(t) for t in tg))
        oks.append(check(f"shell {cmd[:30]!r}", got, want))
    # verdict 전체 통합(가짜 21실행이 아닌 소형): L/M/INVALID 분기
    tmp = Path(tempfile.mkdtemp(prefix="v71late_t_", dir=os.environ.get("TMPDIR")))
    b = tmp / "v71_nog_time12"
    recs, grades = [], []
    plan = [(0, "rich_3718", T_EARLY, True, 200.0, "none"), (1, "rich_3063", T_LATE, True, 650.0, "time"), (2, "rich_3480", T_SCRATCH, True, 700.0, "none"),
            (3, "rich_3063", T_LATE, True, 660.0, "tool"), (4, "rich_3521", T_EARLY, False, 300.0, "none")]
    for i, iid, tr, res, wall, hit in plan:
        d = b / "runs" / f"{i:02d}_{iid}" / "traces"
        d.mkdir(parents=True)
        (d / f"trace_{iid}.json").write_text(json.dumps(tr))
        recs.append({"instance_id": iid, "bundle": "v71_nog_time12", "status": "done", "run_index": i, "agent_wall_s": wall, "budget_hit": hit, "error": None})
        grades.append({"instance_id": iid, "run_index": i, "resolved": res, "harness_error": False})
    (tmp / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    (tmp / "grades.jsonl").write_text("\n".join(json.dumps(g) for g in grades))
    v = V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [])
    oks += [check("verdict L", v["L"], 2), check("verdict M", v["M"], 3), check("verdict M<4 -> 미검증", v["final"], "미검증")]
    recs.append({"instance_id": "rich_3777", "bundle": "v71_nog_time12", "status": "done", "run_index": 5, "agent_wall_s": 700.0, "budget_hit": "time", "error": "Session timeout"})
    grades.append({"instance_id": "rich_3777", "run_index": 5, "resolved": False, "harness_error": False})
    (tmp / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    (tmp / "grades.jsonl").write_text("\n".join(json.dumps(g) for g in grades))
    v = V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [])
    oks += [check("verdict M=4 L=2 -> MECH PASS", (v["M"], v["L"], v["final"]), (4, 2, "MECH PASS"))]
    grades[0]["resolved"] = False
    (tmp / "grades.jsonl").write_text("\n".join(json.dumps(g) for g in grades))
    oks += [check("대조 미해결 -> INVALID", V.verdict(str(b), str(tmp / "records.jsonl"), str(tmp / "grades.jsonl"), [])["final"], "INVALID")]
    shutil.rmtree(tmp, ignore_errors=True)

    # 실행별 보존: 같은 iid 를 2회 -> 서로 다른 디렉터리 2개, 내용 덮어쓰기 없음
    import make_compare2_kernel as G
    ns = {"shutil": shutil, "Path": Path}
    exec(G._V71LATE_HELPERS, ns)
    R = Path(tempfile.mkdtemp(prefix="v71late_k_", dir=os.environ.get("TMPDIR")))
    iid = "rich_3063"

    def produce(tag):   # 하네스가 쓰는 iid 키 산출물을 흉내
        for sub, fn in (("patches", f"{iid}.patch"), ("test_outputs", f"{iid}.log"), ("logs", f"{iid}.log"), ("traces", f"trace_{iid}.json")):
            (R / sub).mkdir(exist_ok=True)
            (R / sub / fn).write_text(f"{tag}:{sub}")
    kept = []
    for idx, tag in ((1, "RUN_A"), (6, "RUN_B")):
        ns["_runs_clean"](R, iid)
        oks.append(check(f"실행 직전 정리 idx{idx}", ns["_run_files"](R, iid), []))
        produce(tag)
        kept.append(ns["_runs_keep"](R, iid, idx))
    d1, d2 = Path(kept[0]["dir"]), Path(kept[1]["dir"])
    oks += [check("디렉터리 2개 서로 다름", d1 != d2 and d1.is_dir() and d2.is_dir(), True),
            check("run A patch 내용 보존", (d1 / "patches" / f"{iid}.patch").read_text(), "RUN_A:patches"),
            check("run B patch 내용", (d2 / "patches" / f"{iid}.patch").read_text(), "RUN_B:patches"),
            check("run A trace 내용 보존", (d1 / "traces" / f"trace_{iid}.json").read_text(), "RUN_A:traces"),
            check("run A log 내용 보존", (d1 / "logs" / f"{iid}.log").read_text(), "RUN_A:logs"),
            check("records 용 경로", (kept[0]["trace"].endswith("runs/01_rich_3063/traces/trace_rich_3063.json"), kept[1]["log"].endswith("runs/06_rich_3063/logs/rich_3063.log")), (True, True))]
    # 다른 과제 산출물(iid 접두 일치 아님)은 건드리지 않는다
    (R / "patches" / "rich_30630.patch").write_text("other")
    ns["_runs_clean"](R, iid)
    oks.append(check("다른 과제 파일 유지", (R / "patches" / "rich_30630.patch").exists(), True))
    shutil.rmtree(R, ignore_errors=True)
    print("ALL PASS" if all(oks) else "SOME FAIL", sum(oks), "/", len(oks))
    return 0 if all(oks) else 1


if __name__ == "__main__":
    sys.exit(main())
