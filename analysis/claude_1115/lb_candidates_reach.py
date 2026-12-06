"""Reach of the remaining prompt candidates (v61..v66) in our graded Kaggle runs: in how many runs could each added line
change anything at all?  Written 2026-11-17 after compare_v67 (the co-change line was skipped in 4 of 9 runs).
Same run set as late_calls.py / local_proxy_reference.py (graded single-agent runs of the 28-call / 8-minute bundles),
now including compare_v67.  Counts and task ids only.  A planning aid, not a score (AGENTS 1-2).
Run from the repo root:  python3 analysis/claude_1115/lb_candidates_reach.py . > analysis/claude_1115/lb_candidates_reach_out.txt

Definitions (same as screen_compliance.py):
  source edit   = accepted edit_file / write_file on a path with "/" that is not a test path
  failing check = run_command containing pytest or python that ended with status error / CommandError, after the first source edit
  passing check = the same kind of command ending with status ok and exit code 0
"""
import ast, collections, glob, json, os, re, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import screen_compliance as sc
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
CAP_CALLS, CAP_S, LB_TASKS, LB_MEAN = 28, 480.0, 58, 9.6
BASE = ("v36_nograph", "v67_nog_cochange", "v10_temp10")

grades = {}; gerr = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved")); gerr[(exp, b, d["instance_id"])] = d.get("error")
recs = {}
for rf in glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl"):
    exp = rf.split("data/")[1].split("/")[0].replace("_gpu", "")
    for line in open(rf):
        if line.strip():
            x = json.loads(line); recs[(exp, x.get("bundle"), x.get("instance_id"))] = x

def detail(steps):
    calls = []                                  # one dict per tool call, in order
    for s in steps:
        if s.get("source") != "agent": continue
        d = sc.obs_dict(s); det = {}
        if d.get("status") != "ok":            # a failed command carries stdout/stderr/exit_code under "details": a dict in Kaggle traces, a repr string in local ones
            det = d.get("details")
            if isinstance(det, str):
                try: det = ast.literal_eval(det)
                except Exception: det = {}
            if not isinstance(det, dict): det = {}
        t = (s.get("extra") or {}).get("elapsed_s")
        for c in s.get("tool_calls") or []:
            a = c.get("arguments") or {}
            calls.append(dict(name=c.get("function_name"), cmd=str(a.get("command", "")), fp=str(a.get("filepath", "")),
                              status=d.get("status"), etype=d.get("error_type"), exit=d.get("exit_code", det.get("exit_code")), t=t,
                              out=str(d.get("stdout", det.get("stdout", ""))) + "\n" + str(d.get("stderr", det.get("stderr", "")))))
    is_src = lambda p: p["name"] in ("edit_file", "write_file") and p["status"] == "ok" and "/" in p["fp"] and not sc.is_test_path(p["fp"])
    is_chk = lambda p: p["name"] == "run_command" and re.search(r"\b(pytest|python\d?)\b", p["cmd"])
    src = [i for i, p in enumerate(calls) if is_src(p)]
    sub = [i for i, p in enumerate(calls) if p["name"] == "submit_patch"]
    r = dict(n_calls=len(calls), src=src, sub=sub)
    fails = [i for i, p in enumerate(calls) if src and i > src[0] and is_chk(p) and p["status"] == "error" and p["etype"] == "CommandError"]
    passes = [i for i, p in enumerate(calls) if src and i > src[0] and is_chk(p) and p["status"] == "ok" and p["exit"] == 0]
    def strict(p):                              # a test ran and reported a wrong result (not a typo, a bad path or an exception in a one-liner)
        o = p["out"]
        if "pytest" in p["cmd"]:
            return bool(re.search(r"\b\d+ failed\b|FAILED ", o)) or (p["exit"] == 1 and not re.search(r"error(s)? during collection|ERROR collecting", o))
        return "AssertionError" in o
    r["fails"] = fails; r["passes"] = passes; r["fails_strict"] = [i for i in fails if strict(calls[i])]
    if fails:
        f0 = fails[0]
        r["calls_left_at_first_fail"] = CAP_CALLS - (f0 + 1)
        r["s_left_at_first_fail"] = CAP_S - calls[f0]["t"] if calls[f0]["t"] is not None else None
        r["edited_after_fail"] = sum(1 for f in fails if any(i > f for i in src))
        r["pass_after_last_fail"] = any(i > fails[-1] for i in passes)
    if r["fails_strict"]:
        f0 = r["fails_strict"][0]
        r["room_strict"] = CAP_CALLS - (f0 + 1) >= 4 and calls[f0]["t"] is not None and CAP_S - calls[f0]["t"] > 60
    last_src = src[-1] if src else None
    after = [i for i in fails + passes if last_src is not None and i > last_src]
    r["end_state"] = ("no source edit" if last_src is None else "nothing run after the last edit" if not after
                      else "last check failed" if max(after) in fails else "last check passed")
    if sub:
        r["calls_after_submit"] = len(calls) - 1 - sub[0]
        r["src_after_submit"] = sum(1 for i in src if i > sub[0])
        ts = [p["t"] for p in calls if p["t"] is not None]
        r["s_after_submit"] = (ts[-1] - calls[sub[0]]["t"]) if ts and calls[sub[0]]["t"] is not None else None
    r["test_edit"] = any(p["name"] in ("edit_file", "write_file") and p["status"] == "ok" and sc.is_test_path(p["fp"]) for p in calls)
    return r

rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    r = detail(json.load(open(f))["steps"]); x = recs.get((exp, b, task), {})
    r.update(exp=exp, bundle=b, task=task, ok=grades[(exp, b, task)], budget=x.get("budget_hit"), wall=x.get("agent_wall_s"),
             apply_fail="Failed to apply agent patch" in str(gerr.get((exp, b, task)) or ""))
    rows.append(r)

by_task = collections.defaultdict(list)
for r in rows: by_task[r["task"]].append(r["ok"])
cls = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in by_task.items()}
for r in rows: r["cls"] = cls[r["task"]]
N = len(rows); U = [r for r in rows if not r["ok"]]
pct = lambda a, b: f"{a}/{b} ({a / b:.0%})" if b else f"{a}/{b}"
def by_cls(rs): return "  ".join(f"{c} {sum(1 for r in rs if r['cls'] == c and r['ok'])}/{sum(1 for r in rs if r['cls'] == c)}" for c in ("always", "sometimes", "never"))
print(f"graded single-agent runs: {N} on {len(by_task)} tasks; resolved {N - len(U)}, unresolved {len(U)}")
print("  bundles:", dict(collections.Counter(r["bundle"] for r in rows)))
print("  task classes over these runs:", {c: sum(1 for t in cls if cls[t] == c) for c in ("always", "sometimes", "never")}, "| resolved/runs:", by_cls(rows))
lb_unres = LB_TASKS - LB_MEAN
print(f"  scale used below: one leaderboard draw has {LB_TASKS} tasks and solves {LB_MEAN} on average, so about {lb_unres:.1f} unresolved runs per draw")

print("\n== v65 (after a targeted test still fails: name a different cause, change the edit) ==")
E = [r for r in rows if r["fails"]]
print(f"runs with at least one failing check after a source edit: {pct(len(E), N)}; events {sum(len(r['fails']) for r in E)}")
for b in ("v36_nograph", "v10_temp10", "v67_nog_cochange"):
    rs = [r for r in rows if r["bundle"] == b]; print(f"  {b:17s} {pct(sum(1 for r in rs if r['fails']), len(rs))}")
print("  resolved/runs by task class, runs with such a failure:", by_cls(E))
print("  resolved/runs by task class, runs without one:        ", by_cls([r for r in rows if not r["fails"]]))
EU = [r for r in E if not r["ok"]]
print(f"  unresolved runs with such a failure: {pct(len(EU), len(U))} of unresolved runs; tasks {dict(collections.Counter(r['task'] for r in EU))}")
print(f"    what the agent already did without the line: edited source again after the failure in {sum(r['edited_after_fail'] for r in E)} of {sum(len(r['fails']) for r in E)} events;"
      f" in the unresolved runs {sum(r['edited_after_fail'] for r in EU)} of {sum(len(r['fails']) for r in EU)}")
print(f"    unresolved runs where a later check passed anyway (the agent thought it was fixed): {sum(1 for r in EU if r['pass_after_last_fail'])} of {len(EU)}")
cl = [r["calls_left_at_first_fail"] for r in EU]; sl = [r["s_left_at_first_fail"] for r in EU if r["s_left_at_first_fail"] is not None]
if cl: print(f"    room left at the first failure, unresolved runs: calls left median {st.median(cl):.0f} (<=3 left in {sum(1 for c in cl if c <= 3)}), seconds left median {st.median(sl):.0f} (<=60 s left in {sum(1 for s in sl if s <= 60)})")
room = [r for r in EU if r["calls_left_at_first_fail"] >= 4 and (r["s_left_at_first_fail"] or 0) > 60]
q65 = len(room) / len(U)
print(f"    unresolved runs with a failure AND at least 4 calls and 60 s left: {pct(len(room), len(U))} -> about {lb_unres * q65:.1f} runs per leaderboard draw where the line can act")
ES = [r for r in rows if r["fails_strict"]]; ESU = [r for r in ES if not r["ok"]]; room_s = [r for r in ESU if r.get("room_strict")]
print(f"  narrower reading of the trigger: a pytest run with a failed test, or a script whose own assert failed (not a typo, a bad path, or another exception)")
print(f"    events {sum(len(r['fails_strict']) for r in ES)} of {sum(len(r['fails']) for r in E)}; runs {pct(len(ES), N)}; resolved/runs by class: {by_cls(ES)}")
print(f"    unresolved runs with it: {pct(len(ESU), len(U))}; with at least 4 calls and 60 s left: {pct(len(room_s), len(U))} -> about {lb_unres * len(room_s) / len(U):.1f} runs per leaderboard draw")
print(f"    v36_nograph + v67_nog_cochange + v10_temp10 (same base prompt): any failure {pct(sum(1 for r in rows if r['bundle'] in BASE and r['fails']), sum(1 for r in rows if r['bundle'] in BASE))}, narrower reading {pct(sum(1 for r in rows if r['bundle'] in BASE and r['fails_strict']), sum(1 for r in rows if r['bundle'] in BASE))}")
print("  end state of all runs (resolved/runs):")
for k in ("last check passed", "last check failed", "nothing run after the last edit", "no source edit"):
    rs = [r for r in rows if r["end_state"] == k]; print(f"    {k:32s} {pct(sum(1 for r in rs if r['ok']), len(rs))}   by class: {by_cls(rs)}")

print("\n== v62 (reply Done. and stop after submit_patch) ==")
S = [r for r in rows if r["sub"]]; A = [r for r in S if r["calls_after_submit"] > 0]; SE = [r for r in S if r["src_after_submit"] > 0]
print(f"runs with submit_patch: {pct(len(S), N)}; with tool calls after the first submit: {pct(len(A), len(S))}; with a source edit after the first submit: {pct(len(SE), len(S))}")
print("  resolved/runs by class, calls after submit:   ", by_cls(A)); print("  resolved/runs by class, no calls after submit:", by_cls([r for r in S if r['calls_after_submit'] == 0]))
print("  resolved/runs by class, source edit after submit:", by_cls(SE), "| tasks", dict(collections.Counter(r["task"] for r in SE)))
sa = [r["s_after_submit"] for r in A if r["s_after_submit"] is not None]
if sa: print(f"  time spent after the first submit, runs with calls after it: median {st.median(sa):.0f} s, mean {st.mean(sa):.0f} s; over all runs mean {sum(sa) / N:.0f} s per run")

print("\n== v63 (git status && git diff once before submit: no scratch files, no test files) ==")
T = [r for r in rows if r["test_edit"]]
print(f"runs that edited a test file with edit_file/write_file: {pct(len(T), N)}")
print("  resolved/runs by class, edited a test file:", by_cls(T)); print("  resolved/runs by class, did not:           ", by_cls([r for r in rows if not r["test_edit"]]))
AF = [r for r in rows if r["apply_fail"]]
print(f"  runs whose patch the grader could not apply: {pct(len(AF), N)}; tasks {dict(collections.Counter(r['task'] for r in AF))}; resolved/runs of those tasks: "
      + ", ".join(f"{t} {sum(by_task[t])}/{len(by_task[t])}" for t in sorted({r['task'] for r in AF})))
print("  (fail_errors.py, 173-run set: the patched source is broken in 4 runs, tasks rich_3772 and fastapi_14986)")

print("\n== reach summary: unresolved runs in which the line has something to act on ==")
print(f"  v65  {pct(len(room_s), len(U))} to {pct(len(room), len(U))} of unresolved runs (narrower to wider reading of the trigger, room left)")
print("  v64  see target_test_run.py: 10 of 98 unresolved runs fail on a test that existed before; every added test passes in 0 of the 4 function-level cases")
print(f"  v63  {len(AF)} of {len(U)} unresolved runs have a patch that does not apply; fail_errors.py: 4 of 98 unresolved runs have broken patched source")
print("  v62  no route to a different patch unless source is edited after the first submit:", pct(len(SE), len(S)))
print("  v61  see fail_errors.py: 2 of 98 unresolved runs miss an API name, and the name is not in the problem statement in either")
print("  v66  removes lines for every run; nothing to count in traces")
