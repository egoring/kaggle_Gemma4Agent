"""analysis/ctx_summary.py 단위 시험 (kanban t_216ff420). 실행: python3 -m pytest tests/ctx_summary -q  (pytest 가 없으면 python3 tests/ctx_summary/test_ctx_summary.py)

가짜 기록으로 폐기 경로 전부(①, ⑤, ⑥ 각각, ②③④ 중 2개), ③ n/a 경로, PASS 경로, 보류 경로를 검사한다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import ctx_summary as X  # noqa: E402

B, K = X.BASE, X.CAND
CORE, CTRL = X.CORE_TASKS, X.CONTROL_TASKS
ALL = CORE + CTRL
HEAVY = dict(ranged=False, comps=2, rereads=2, chars=5000, nread=3)     # v10 형: 압축 2, 재읽기 2, 통째 읽기 5건 x 5000자
LIGHT = dict(ranged=True, comps=0, rereads=0, chars=1000, nread=3)      # 좋은 v22: 범위 읽기, 압축 없음, 3000자


def gen_steps(i, ranged=True, comps=0, rereads=0, chars=500, nread=3, broken=0):
    """가짜 trace 단계 목록. 프롬프트 열: 3000.. (읽기 nread) -> [15000, 8000] x comps -> 9000 (재읽기)."""
    steps, p = [], 3000

    def step(name, args, obs_chars, prompt):
        steps.append({"step_id": len(steps) + 1, "source": "agent", "metrics": {"prompt_tokens": prompt},
                      "tool_calls": [{"tool_call_id": f"c{len(steps)}", "function_name": name, "arguments": args}],
                      "observation": {"content": "x" * obs_chars}})

    def rd(k, prompt):
        a = {"filepath": f"{i}_f{k}.py"}
        if ranged:
            a.update(start_line=1, end_line=40)
        step("read_file", a, chars, prompt)

    for k in range(nread):
        rd(k, p + 500 * k)
    for _ in range(comps):
        step("run_command", {"command": "ls"}, 10, 15000)
        step("run_command", {"command": "ls"}, 10, 8000)      # 8000 < 0.7 x 15000 -> 압축
    for k in range(rereads):
        rd(k, 9000)                                            # 첫 압축 뒤, 압축 전에 읽은 파일을 다시 읽음
    for _ in range(broken):
        step("edit_file", {"filepath\"": "x.py"}, 10, 9000)    # 키가 깨진 호출(따옴표)
    return steps


def build(tmp, spec, solved, extra=None):
    """spec: {번들: {id: dict(kind=gen 인수, agent_s, hit, status)}}  solved: {번들: set(id)} -> (folders, m5)."""
    folders, m5, recs = {}, {}, []
    for b, rr in spec.items():
        d = Path(tmp) / b
        (d / "traces").mkdir(parents=True)
        folders[b] = str(d)
        tr_rows = []
        for iid, r in rr.items():
            status = r.get("status", "done")
            recs.append({"instance_id": iid, "bundle": b, "status": status, "agent_wall_s": r.get("agent_s", 200.0), "task_wall_s": r.get("agent_s", 200.0) + 5,
                         "tool_calls": 10, "resolved": False, "error": None, "budget_hit": r.get("hit", "none")})
            if status == "done":
                steps = gen_steps(iid, **r["kind"])
                json.dump({"schema_version": "x", "agent": {}, "steps": steps, "final_metrics": {}}, open(d / "traces" / f"trace_{iid}.json", "w"))
                tr_rows.append({"instance_id": iid, "resolved": False, "error": None, "tool_calls": 10, "agent_patch_size": 10, "duration_seconds": 100})
        (d / "task_results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in tr_rows))
        m5[b] = {i: i in solved.get(b, set()) for i in rr}
    (Path(tmp) / "records.jsonl").write_text("".join(json.dumps(x) + "\n" for x in recs))
    return folders, m5


SOLVED = set(CTRL[:2]) | set(CORE[:3])   # v10: 대조 2 + CORE 3 = 5


def runs(kind, agent_s=200.0, **per_task):
    return {i: {**dict(kind=kind, agent_s=agent_s), **per_task.get(i, {})} for i in ALL}


def judged(kind10=HEAVY, kind22=LIGHT, t10=200.0, t22=150.0, over22=None, sol10=SOLVED, sol22=SOLVED, with_m5=True):
    with tempfile.TemporaryDirectory() as tmp:
        f, m5 = build(tmp, {B: runs(kind10, t10), K: runs(kind22, t22, **(over22 or {}))}, {B: sol10, K: sol22})
        return X.ctx_compare(f, m5 if with_m5 else None)


def st(res):
    return {c["id"]: c["status"] for c in res["judgment"]["conditions"]}


def final(res):
    return res["judgment"]["final"]


# ---------- 지표 정의 ----------
def test_metric_definitions():
    steps = gen_steps("t", ranged=False, comps=1, rereads=2, chars=100, nread=3, broken=1)
    assert X.compression_steps(steps) == [4]                      # 읽기 3 + [15000] 뒤 8000 단계(인덱스 4)
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "trace_t.json")
        json.dump({"steps": steps}, open(p, "w"))
        m = X.trace_metrics(p)
    assert (m["reads"], m["ranged"], m["rereads"], m["compressions"], m["read_chars"]) == (5, 0, 2, 1, 500)


def test_ranged_requires_both_int_and_not_bool():
    def tr(args):
        return {"steps": [{"source": "agent", "tool_calls": [{"function_name": "read_file", "arguments": args}], "observation": {"content": "ab"}}]}
    with tempfile.TemporaryDirectory() as tmp:
        cases = [({"filepath": "a", "start_line": 1, "end_line": 5}, 1), ({"filepath": "a", "start_line": 1}, 0), ({"filepath": "a"}, 0),
                 ({"filepath": "a", "start_line": "1", "end_line": 5}, 0), ({"filepath": "a", "start_line": True, "end_line": 5}, 0)]
        for k, (args, want) in enumerate(cases):
            p = os.path.join(tmp, f"trace_{k}.json")
            json.dump(tr(args), open(p, "w"))
            assert X.trace_metrics(p)["ranged"] == want, args


def test_compression_thresholds():
    mk = lambda ps: [{"source": "agent", "metrics": {"prompt_tokens": p}} for p in ps]
    assert X.compression_steps(mk([14000, 9799])) == [1]         # 14,000 이상 and < 0.7 x
    assert X.compression_steps(mk([14000, 9800])) == []          # 0.7 배 정확히는 압축 아님
    assert X.compression_steps(mk([13999, 5000])) == []          # 직전 < 14,000
    assert X.compression_steps(mk([20000, 15000, 9000])) == [2]


# ---------- 판정 경로 ----------
def test_pass_path():
    r = judged()
    assert st(r) == {1: "PASS", 2: "PASS", 3: "PASS", 4: "PASS", 5: "PASS", 6: "PASS"}
    assert final(r) == X.FINAL_PASS
    a, b = r["aggregate"][B], r["aggregate"][K]
    assert (a["compressions"], a["rereads"], b["ranged_ratio"]) == (22, 22, 1.0)


def test_discard_1_unranged():
    r = judged(kind22=dict(LIGHT, ranged=False))
    assert st(r)[1] == "FAIL" and final(r).startswith("DISCARD") and "①" in final(r)


def test_discard_5_alone_asks_thinking():
    r = judged(t22=250.0)                                         # 시간만 초과
    assert st(r)[5] == "FAIL" and all(st(r)[i] != "FAIL" for i in (1, 2, 3, 4, 6))
    assert final(r) == X.FINAL_T_ONLY


def test_5_tool_cap_hit_alone():
    r = judged(over22={CORE[0]: {"hit": "tool"}})                 # v10 은 0, v22 는 1
    assert st(r)[5] == "FAIL" and final(r) == X.FINAL_T_ONLY


def test_5_with_other_fail_is_discard():
    r = judged(t22=250.0, kind22=dict(LIGHT, nread=5, chars=4000))   # ⑤ + ②(20000 > 17500)
    assert st(r)[2] == "FAIL" and st(r)[5] == "FAIL"
    assert final(r).startswith("DISCARD") and "⑤" in final(r)


def test_discard_6_harness_error():
    r = judged(over22={CORE[1]: {"status": "exception"}})
    assert st(r)[6] == "FAIL" and final(r).startswith("DISCARD") and "⑥" in final(r)


def test_discard_6_solved_drop():
    r = judged(sol22=set(CTRL[:2]) | set(CORE[:2]))               # 전체 5 -> 4
    assert st(r)[6] == "FAIL" and final(r).startswith("DISCARD") and "⑥" in final(r)


def test_discard_6_controls_drop_more_than_one():
    r = judged(sol10=set(CTRL[:2]) | set(CORE[:1]), sol22=set(CORE[:5]))   # 대조 2 -> 0 (전체 3 -> 5 는 통과)
    assert st(r)[6] == "FAIL" and "⑥" in final(r)


def test_6_broken_calls_boundary():
    ok = judged(kind22=dict(LIGHT, broken=1), over22={})          # 11과제 x 1 = 11 > 3 -> FAIL
    assert st(ok)[6] == "FAIL"
    one = judged(over22={CORE[0]: {"kind": dict(LIGHT, broken=3)}})   # 3건 = v10 + 3 -> 통과
    assert st(one)[6] == "PASS"
    four = judged(over22={CORE[0]: {"kind": dict(LIGHT, broken=4)}})  # 4건 -> 실패
    assert st(four)[6] == "FAIL" and final(four).startswith("DISCARD")


def test_discard_two_of_234():
    r = judged(kind22=dict(LIGHT, comps=2, rereads=2))            # ③(22 > 11) ④(22 > 16.5) 실패, ② 통과
    assert st(r)[2] == "PASS" and st(r)[3] == "FAIL" and st(r)[4] == "FAIL"
    assert final(r).startswith("DISCARD") and "둘 이상" in final(r)


def test_one_of_234_fail_still_passes():
    r = judged(kind22=dict(LIGHT, comps=2, rereads=0))            # ④ 만 실패
    assert st(r)[4] == "FAIL" and st(r)[3] == "PASS" and st(r)[2] == "PASS"
    assert final(r) == X.FINAL_PASS


def test_3_na_path():
    r = judged(kind10=dict(HEAVY, rereads=0))                     # v10 재읽기 0 < 5 -> 제외
    assert st(r)[3] == "n/a" and final(r) == X.FINAL_PASS
    r2 = judged(kind10=dict(HEAVY, rereads=0), kind22=dict(LIGHT, comps=2, rereads=2))   # ③ n/a + ④ 실패 = 한 개 -> 폐기 아님
    assert st(r2)[3] == "n/a" and st(r2)[4] == "FAIL" and final(r2) == X.FINAL_PASS


def test_pending_without_m5():
    r = judged(with_m5=False)
    assert st(r)[6] == "보류" and final(r).startswith("보류")


def test_discard_even_without_m5_when_1_fails():
    r = judged(with_m5=False, kind22=dict(LIGHT, ranged=False))
    assert final(r).startswith("DISCARD")


def test_incomplete_holds():
    over = {i: {"status": "skipped_time_guard"} for i in ALL[:5]}   # 완주 6 < 7
    r = judged(over22=over)
    assert r["n_complete"] == 6 and final(r).startswith("보류") and "완주" in final(r)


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
