"""analysis/v75sib_verdict.py 자체 시험 (kanban t_d520dce4). 합성 입력만 쓴다(GPU·네트워크·실제 결과 없음). 마지막 한 절만 실제 기존 실행(BASE)이 읽히는지 본다.
사용: python3 -B analysis/test_v75sib.py   (모두 통과하면 exit 0, 결과는 analysis/v75sib_test_out.txt 로 저장해 커밋)"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v75sib_verdict as V  # noqa: E402

N = {"pass": 0, "fail": 0}


def check(name, cond, extra=""):
    N["pass" if cond else "fail"] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))


GOLD = """diff --git a/pkg/mod.py b/pkg/mod.py
--- a/pkg/mod.py
+++ b/pkg/mod.py
@@ -10,3 +10,3 @@
 a
-old_one = 1
+new_one = 1
 b
@@ -50,3 +50,3 @@
 c
-old_two = 2
+new_two = 2
 d
"""
P_HALF = """diff --git a/pkg/mod.py b/pkg/mod.py
--- a/pkg/mod.py
+++ b/pkg/mod.py
@@ -10,3 +10,3 @@
 a
-old_one = 1
+new_one = 1
 b
"""
P_FULL = GOLD
P_OTHER = """diff --git a/pkg/other.py b/pkg/other.py
--- a/pkg/other.py
+++ b/pkg/other.py
@@ -1,3 +1,3 @@
 x
-old_x = 1
+new_x = 1
 y
"""


def tc(name, **args):
    return {"tool_call_id": "c", "function_name": name, "arguments": args}


def step(calls=None, ok=True, message=None, elapsed=None):
    s = {}
    if calls:
        s["tool_calls"] = calls
        s["observation"] = {"content": json.dumps({"status": "ok" if ok else "error"})}
    if message is not None:
        s["message"] = message
    if elapsed is not None:
        s["extra"] = {"elapsed_s": elapsed}
    return s


# ---------------------------------------------------------------- grep_patterns
gp = V.grep_patterns
check("grep_patterns: git grep -n PAT -- glob", gp("git grep -n \"new_one\" -- '*.py'") == ["new_one"])
check("grep_patterns: grep -rn PAT path (경로는 패턴 아님)", gp("grep -rn old_two pkg/mod.py") == ["old_two"])
check("grep_patterns: -e 두 개", gp("grep -n -e alpha_fn -e beta_fn pkg/") == ["alpha_fn", "beta_fn"])
check("grep_patterns: 파이프 뒤 grep -v 도 센다", gp("git grep -n foo_bar | grep -v tests") == ["foo_bar", "tests"])
check("grep_patterns: -m 5 인자 건너뜀", gp("grep -m 5 -n target_name pkg") == ["target_name"])
check("grep_patterns: grep 없는 명령", gp("python3 -m pytest tests/test_x.py") == [])
check("grep_patterns: 따옴표 불균형도 죽지 않는다", isinstance(gp("git grep -n \"unclosed"), list))

# ---------------------------------------------------------------- first_src_edit_index
st = [step([tc("read_file", filepath="pkg/mod.py")]),
      step([tc("edit_file", filepath="tests/test_mod.py", old_string="a", new_string="b")]),
      step([tc("edit_file", filepath="pkg/mod.py", old_string="a", new_string="b")], ok=False),
      step([tc("edit_file", filepath="docs/x.md", old_string="a", new_string="b")]),
      step([tc("write_file", filepath="./pkg/mod.py", content="x")])]
check("first_src_edit_index: tests·오류·문서 편집은 건너뛰고 write_file(./경로) 4번째 index", V.first_src_edit_index(st) == 4, str(V.first_src_edit_index(st)))
check("first_src_edit_index: 편집 없음 → None", V.first_src_edit_index([step([tc("run_command", command="ls")])]) is None)
check("first_src_edit_index: 인자 형식 깨짐(filepath 없음)은 센 걸로 치지 않는다", V.first_src_edit_index([step([tc("edit_file", new_string="x")])]) is None)

# ---------------------------------------------------------------- grep_after_edit (C 조작 확인)
def trace(cmds_before, cmds_after):
    steps = [step([tc("run_command", command=c)]) for c in cmds_before]
    steps.append(step([tc("edit_file", filepath="pkg/mod.py", old_string="old_one", new_string="new_one")]))
    steps += [step([tc("run_command", command=c)]) for c in cmds_after]
    return {"steps": steps}


r = V.grep_after_edit(trace([], ["git grep -n new_one -- '*.py'"]), P_HALF)
check("C: 편집 뒤 git grep 에 에이전트가 바꾼 식별자(new_one) → hit", r["edited"] and r["grep_after"] and r["hit"], str(r))
r = V.grep_after_edit(trace(["git grep -n new_one"], ["pytest tests/test_mod.py"]), P_HALF)
check("C: grep 이 편집 앞에만 있으면 불충족", r["edited"] and not r["grep_after"] and not r["hit"], str(r))
r = V.grep_after_edit(trace([], ["grep -rn unrelated_thing pkg/mod.py"]), P_HALF)
check("C: grep 은 했지만 검색어에 바꾼 식별자 없음(경로 mod 는 세지 않음) → hit 아님", r["grep_after"] and not r["hit"], str(r))
r = V.grep_after_edit(trace([], ["grep -rn something pkg/new_one.py"]), P_HALF)
check("C: 식별자가 경로에만 있으면 hit 아님", r["grep_after"] and not r["hit"], str(r))
r = V.grep_after_edit({"steps": [step([tc("run_command", command="git grep -n new_one")])]}, P_HALF)
check("C: 소스 편집이 없는 실행은 불충족", (not r["edited"]) and not r["hit"], str(r))
r = V.grep_after_edit(trace([], ["git grep -n new_one"]), "")
check("C: 최종 패치가 비면 식별자가 없어 불충족", not r["hit"], str(r))

# ---------------------------------------------------------------- cov_of
check("cov: 절반만 고침 0.5", V.cov_of(GOLD, P_HALF) == 0.5)
check("cov: 전부 고침 1.0", V.cov_of(GOLD, P_FULL) == 1.0)
check("cov: 정답 소스 파일을 안 건드리면 landed 아님 → None", V.cov_of(GOLD, P_OTHER) is None)
check("cov: 빈 패치 → None", V.cov_of(GOLD, "") is None)

# ---------------------------------------------------------------- decide (사전 등록 판정 표)
def stub(ctrl=True, herr=(), n_new=15, n_base=15, c=1.0, delta=0.3):
    new = {"control_resolved": ctrl, "harness_errors": list(herr)}
    m = {"n_landed_new": n_new, "n_landed_base": n_base, "C": c, "delta": delta}
    return new, m


check("판정: 대조 미해결 → INVALID", V.decide(*stub(ctrl=False)) == "INVALID")
check("판정: 하네스 오류 1 → INVALID", V.decide(*stub(herr=[(1, "x", ["status=e"])])) == "INVALID")
check("판정: INVALID 가 DISCARD 보다 앞", V.decide(*stub(ctrl=False, c=0.0)) == "INVALID")
check("판정: v75 landed 4 → 미검증", V.decide(*stub(n_new=4)) == "미검증")
check("판정: BASE landed 4 → 미검증", V.decide(*stub(n_base=4)) == "미검증")
check("판정: Δ 없음(None) → 미검증", V.decide(*stub(delta=None)) == "미검증")
check("판정: C 0.4 → 지시 무시 → DISCARD", V.decide(*stub(c=0.4)) == "지시 무시 → DISCARD")
check("판정: DISCARD 가 PASS 보다 앞", V.decide(*stub(c=0.4, delta=0.9)) == "지시 무시 → DISCARD")
check("판정: C 0.5 경계는 통과(<50% 만 폐기)", V.decide(*stub(c=0.5, delta=0.3)) == "MECH PASS")
check("판정: Δ +0.20 경계 → MECH PASS", V.decide(*stub(delta=0.20)) == "MECH PASS")
check("판정: Δ 0.75-0.55(부동소수 0.1999..) → MECH PASS", V.decide(*stub(delta=0.75 - 0.55)) == "MECH PASS")
check("판정: Δ 0.19 → 보류", V.decide(*stub(delta=0.19)) == "보류")
check("판정: Δ 0.01 → 보류", V.decide(*stub(delta=0.01)) == "보류")
check("판정: Δ 0 → MECH FAIL", V.decide(*stub(delta=0.0)) == "MECH FAIL")
check("판정: Δ -0.3 → MECH FAIL", V.decide(*stub(delta=-0.3)) == "MECH FAIL")

# ---------------------------------------------------------------- 합성 종단 시험
def build_raw(root, new_patch, grep_cmd, wall=100.0, ctrl_resolved=True, extra_err=False):
    """16실행(대조 1 + 핵심 5과제 x 3). 핵심 실행은 첫 편집 뒤 grep_cmd(없으면 grep 안 함), 최종 패치 new_patch."""
    bundle = "v75_nog_sibling"
    recs, grades = [], []
    order = [V.CONTROL] + V.CORE_TASKS * 3
    for i, iid in enumerate(order):
        rd = os.path.join(root, bundle, "runs", f"{i:02d}_{iid}")
        os.makedirs(os.path.join(rd, "patches"))
        os.makedirs(os.path.join(rd, "traces"))
        os.makedirs(os.path.join(rd, "logs"))
        open(os.path.join(rd, "patches", f"{iid}.patch"), "w").write(new_patch)
        after = [grep_cmd] if (grep_cmd and iid != V.CONTROL) else ["pytest tests/test_mod.py"]
        t = trace([], after)
        t["steps"].append(step(message="Done", elapsed=wall))
        json.dump(t, open(os.path.join(rd, "traces", f"trace_{iid}.json"), "w"))
        recs.append({"instance_id": iid, "bundle": bundle, "run_index": i, "status": "done", "error": None, "budget_hit": "none", "agent_wall_s": wall, "agent_patch_chars": len(new_patch)})
        grades.append({"run_index": i, "instance_id": iid, "resolved": (ctrl_resolved if iid == V.CONTROL else False)})
    if extra_err:
        recs[3]["status"] = "exception"
    with open(os.path.join(root, "records.jsonl"), "w") as f:
        f.write("".join(json.dumps(x) + "\n" for x in recs))
    gp_ = os.path.join(root, "grades.jsonl")
    with open(gp_, "w") as f:
        f.write("".join(json.dumps(x) + "\n" for x in grades))
    return gp_


def build_base(root, patch, wall):
    runs = []
    for k, iid in enumerate(V.CORE_TASKS):
        for b in ("v10_temp10", "v36_nograph", "v9_budgetfit"):
            d = os.path.join(root, f"{iid}_{b}")
            os.makedirs(d)
            pp, tp = os.path.join(d, "p.patch"), os.path.join(d, "t.json")
            open(pp, "w").write(patch)
            json.dump({"steps": [step(message="Done", elapsed=wall)]}, open(tp, "w"))
            runs.append({"source": f"x/{b}", "bundle": b, "iid": iid, "resolved": (b == "v10_temp10" and k == 0), "patch": pp, "trace": tp})
    return runs


with tempfile.TemporaryDirectory() as tmp:
    tasks_p = os.path.join(tmp, "tasks.jsonl")
    with open(tasks_p, "w") as f:
        for iid in V.CORE_TASKS + [V.CONTROL]:
            f.write(json.dumps({"instance_id": iid, "patch": GOLD}) + "\n")
    base_runs = build_base(os.path.join(tmp, "base"), P_HALF, 100.0)
    os.makedirs(os.path.join(tmp, "n1"))
    g1 = build_raw(os.path.join(tmp, "n1"), P_FULL, "git grep -n new_one -- '*.py'", wall=120.0)
    new, base, m, final = V.run(os.path.join(tmp, "n1"), g1, tasks_p, base_runs)
    check("종단1: BASE 는 v9 를 빼고 5과제 x 2번들 = 10실행", len(base) == 10 and {b["bundle"] for b in base} == set(V.BASE_BUNDLES), str(len(base)))
    check("종단1: CORE 15실행, 대조는 지표에서 제외", m["n_core"] == 15 and new["control_n"] == 1)
    check("종단1: C = 15/15", m["C"] == 1.0, str(m["C"]))
    check("종단1: cov 중앙값 v75 1.0, BASE 0.5, Δ 0.5", m["cov_new_med"] == 1.0 and m["cov_base_med"] == 0.5 and abs(m["delta"] - 0.5) < 1e-9, str(m))
    check("종단1: 판정 MECH PASS", final == "MECH PASS", final)
    check("종단1: 시간 비 120/100 = 1.2, 경고 문구", abs(m["time_ratio"] - 1.2) < 1e-9 and "⚠ 경고" in V.report(new, m, final), str(m["time_ratio"]))
    check("종단1: BASE 해결 수 1/10(과제 0번만 v10 해결), v75 해결 0/15(대조만 해결)", m["resolved_base"] == 1 and m["resolved_new"] == 0, f"{m['resolved_base']} {m['resolved_new']}")
    os.makedirs(os.path.join(tmp, "n2"))
    g2 = build_raw(os.path.join(tmp, "n2"), P_FULL, None, wall=100.0)
    new2, _, m2, final2 = V.run(os.path.join(tmp, "n2"), g2, tasks_p, base_runs)
    check("종단2: 에이전트가 grep 을 안 하면 C=0 → 지시 무시 → DISCARD", m2["C"] == 0.0 and final2 == "지시 무시 → DISCARD", f"{m2['C']} {final2}")
    check("종단2: 시간 비 1.0 이면 경고 문구 없음", "⚠ 경고" not in V.report(new2, m2, final2))
    os.makedirs(os.path.join(tmp, "n3"))
    g3 = build_raw(os.path.join(tmp, "n3"), P_HALF, "git grep -n new_one", ctrl_resolved=False)
    _, _, _, final3 = V.run(os.path.join(tmp, "n3"), g3, tasks_p, base_runs)
    check("종단3: 대조 미해결 → INVALID", final3 == "INVALID", final3)
    os.makedirs(os.path.join(tmp, "n4"))
    g4 = build_raw(os.path.join(tmp, "n4"), P_HALF, "git grep -n new_one", extra_err=True)
    _, _, m4, final4 = V.run(os.path.join(tmp, "n4"), g4, tasks_p, base_runs)
    check("종단4: status=exception 하네스 오류 → INVALID", final4 == "INVALID", final4)
    os.makedirs(os.path.join(tmp, "n5"))
    g5 = build_raw(os.path.join(tmp, "n5"), P_HALF, "git grep -n new_one")
    _, _, m5, final5 = V.run(os.path.join(tmp, "n5"), g5, tasks_p, base_runs)
    check("종단5: v75 cov 0.5 = BASE 0.5, Δ 0 → MECH FAIL", abs(m5["delta"]) < 1e-9 and final5 == "MECH FAIL", f"{m5['delta']} {final5}")
    os.makedirs(os.path.join(tmp, "n6"))
    g6 = build_raw(os.path.join(tmp, "n6"), P_OTHER, "git grep -n new_x")
    _, _, m6, final6 = V.run(os.path.join(tmp, "n6"), g6, tasks_p, base_runs)
    check("종단6: 정답 파일을 안 고친 실행뿐이면 landed 0 → 미검증", m6["n_landed_new"] == 0 and final6 == "미검증", f"{m6['n_landed_new']} {final6}")
    os.makedirs(os.path.join(tmp, "n7"))
    build_raw(os.path.join(tmp, "n7"), P_FULL, "git grep -n new_one")
    new7, _, m7, final7 = V.run(os.path.join(tmp, "n7"), os.path.join(tmp, "nonexistent.jsonl"), tasks_p, base_runs)
    check("종단7: 채점 행이 없으면 대조도 미해결 → INVALID", final7 == "INVALID", final7)

# ---------------------------------------------------------------- 실제 BASE 읽기(합성 아님)
gold = V.load_gold()
base_real = V.load_base(gold)
by = {}
for b in base_real:
    by.setdefault(b["iid"], 0)
    by[b["iid"]] += 1
check("실제 BASE: 5과제 모두 실행이 있고 번들은 v10_temp10·v36_nograph 뿐", set(by) == set(V.CORE_TASKS) and {b["bundle"] for b in base_real} <= set(V.BASE_BUNDLES), str(by))
landed = [b["cov"] for b in base_real if b["cov"] is not None]
print(f"  (정보) 실제 BASE 실행 {len(base_real)}개, 과제별 {by}, landed {len(landed)}개, cov 중앙값 {V._med(landed)}, 해결 {sum(b['resolved'] for b in base_real)}")
check("실제 BASE: landed >= 5(미검증 문턱 이상이어야 판정이 가능)", len(landed) >= V.MIN_LANDED, str(len(landed)))

print(f"\n합계: PASS {N['pass']} / FAIL {N['fail']}")
sys.exit(1 if N["fail"] else 0)
