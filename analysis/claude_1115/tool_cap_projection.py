"""What would a higher tool-call cap (34 or 40 instead of 28) cost in time and buy in solved tasks?  Written 2026-11-17.
Uses the graded single-agent runs of the 28-call / 8-minute bundles (same set as lb_candidates_reach.py) and, separately, the
8 runs of v26_tools34 (cap 34, thinking budget 2048).  Counts, seconds and task ids only.  A planning aid, not a score.
Run from the repo root:  python3 analysis/claude_1115/tool_cap_projection.py . > analysis/claude_1115/tool_cap_projection_out.txt

Model for the time cost (stated, not measured): a run that ended at the 28-call cap would go on for the extra calls at the
pace of its own last 6 calls, never past the 8-minute cap; every other run is unchanged.  "all extra calls used" is the upper
variant, "half of them used" the lower one.  A general slowdown of runs that never reach the cap is not modelled.
"""
import collections, glob, json, os, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
CAP_S, START_S, N_HIDDEN, LB_TASKS, LB_MEAN = 480.0, 476.5, 120, 58, 9.6
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
recs = {}
for rf in glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl"):
    exp = rf.split("data/")[1].split("/")[0].replace("_gpu", "")
    for line in open(rf):
        if line.strip():
            x = json.loads(line); recs[(exp, x.get("bundle"), x.get("instance_id"))] = x

def is_test_path(fp):
    import re
    return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))

def read(f):
    """times of budget-counted calls, call index of the last accepted source edit, last step time"""
    steps = json.load(open(f))["steps"]; t0 = steps[1]["extra"]["elapsed_s"]; call_t = []; edits = []; last = 0.0
    for s in steps:
        if s["source"] != "agent": continue
        last = s["extra"]["elapsed_s"] - t0
        o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
        try: d = json.loads(content) if isinstance(content, str) else {}
        except Exception: d = {}
        if not isinstance(d, dict): d = {}
        for c in s.get("tool_calls") or []:
            name = c["function_name"]
            if name == "submit_patch" or d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            call_t.append(last)
            fp = str((c.get("arguments") or {}).get("filepath", ""))
            if name in ("edit_file", "write_file") and d.get("status") == "ok" and "/" in fp and not is_test_path(fp): edits.append(len(call_t))
    return call_t, (edits[-1] if edits else None), last

rows = []; v26 = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if (exp, b, task) not in grades: continue
    x = recs.get((exp, b, task), {}); call_t, last_edit, last = read(f)
    r = dict(exp=exp, bundle=b, task=task, ok=grades[(exp, b, task)], wall=x.get("agent_wall_s") or last, budget=x.get("budget_hit"),
             n=len(call_t), call_t=call_t, last_edit=last_edit)
    if b == "v26_tools34": v26.append(r)
    elif b not in SKIP: rows.append(r)

by_task = collections.defaultdict(list)
for r in rows: by_task[r["task"]].append(r["ok"])
cls = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in by_task.items()}
for r in rows: r["cls"] = cls[r["task"]]
C3 = ("always", "sometimes", "never"); N = len(rows)
def extra(r, cap, share=1.0):
    if r["budget"] != "tool" or len(r["call_t"]) < 8: return 0.0
    t = r["call_t"]; pace = (t[-1] - t[-7]) / 6.0
    return max(0.0, min((cap - 28) * share * pace, CAP_S - r["wall"]))

print(f"graded single-agent runs with the 28-call cap: {N} on {len(by_task)} tasks")
print("\n1) how runs end, by task class")
print("   class       runs  resolved  mean agent s | ended by tool cap (resolved)  by 8-minute cap  by the agent")
for c in C3:
    rs = [r for r in rows if r["cls"] == c]; tc = [r for r in rs if r["budget"] == "tool"]; ti = [r for r in rs if r["budget"] == "time"]
    print(f"   {c:10s} {len(rs):5d} {sum(r['ok'] for r in rs):9d} {st.mean(r['wall'] for r in rs):13.0f} | {len(tc):3d} = {len(tc) / len(rs):4.0%} ({sum(r['ok'] for r in tc)})"
          f"              {len(ti):3d} = {len(ti) / len(rs):3.0%}      {len(rs) - len(tc) - len(ti):3d}")
tc_all = [r for r in rows if r["budget"] == "tool"]
left = [CAP_S - r["wall"] for r in tc_all]
pace = [(r["call_t"][-1] - r["call_t"][-7]) / 6.0 for r in tc_all if len(r["call_t"]) >= 8]
print(f"   runs ended by the tool cap: {len(tc_all)}; seconds left of the 8 minutes: median {st.median(left):.0f}, less than 60 s left in {sum(1 for x in left if x < 60)};"
      f" pace of their last 6 calls: median {st.median(pace):.1f} s per call")

print("\n2) what the last calls bought under the 28-call cap (index of the last accepted source edit)")
for lo, hi in ((1, 16), (17, 22), (23, 28)):
    rs = [r for r in rows if r["last_edit"] and lo <= r["last_edit"] <= hi]
    print(f"   last source edit in calls {lo:2d}-{hi:2d}: runs {len(rs):3d}, resolved {sum(r['ok'] for r in rs):3d}  by class: "
          + "  ".join(f"{c} {sum(1 for r in rs if r['cls'] == c and r['ok'])}/{sum(1 for r in rs if r['cls'] == c)}" for c in C3))
late = [r for r in rows if r["ok"] and r["last_edit"] and r["last_edit"] >= 23]
print(f"   resolved runs that needed calls 23-28 (their last source edit is there): {len(late)} of {sum(r['ok'] for r in rows)} resolved runs; tasks {[r['task'] for r in late]}")
act = [r for r in rows if r["n"] >= 22]
print(f"   runs that reached call 22: {len(act)}; of these resolved through a source edit in calls 23-28: {len(late)} = {len(late) / len(act):.1%}")
for c in C3:
    a = [r for r in act if r["cls"] == c]; l = [r for r in late if r["cls"] == c]
    print(f"      {c:10s} reached call 22: {len(a):3d}, resolved through an edit in calls 23-28: {len(l)}")

print("\n3) time: projected total for 120 hidden tasks (hours) = 120 x mean agent seconds + start 476.5 s")
mixes = {"V4 mix as measured": {c: sum(1 for r in rows if r["cls"] == c) / N for c in C3}}
a = (LB_MEAN / LB_TASKS - (5 / 19) * (6 / 28)) / (1 - (5 / 19) * (6 / 28))
mixes["leaderboard-like mix A (always %.0f%%, the rest split sometimes:never 5:14)" % (100 * a)] = {"always": a, "sometimes": (1 - a) * 5 / 19, "never": (1 - a) * 14 / 19}
mixes["leaderboard-like mix B (always 17%, never 83%)"] = {"always": LB_MEAN / LB_TASKS, "sometimes": 0.0, "never": 1 - LB_MEAN / LB_TASKS}
# mix C: the number of sometimes-solved tasks on the public leaderboard, from the spread of our 16 no-effect draws
fam = [9] * 6 + [10] * 8 + [11] + [8]; mu = sum(fam) / len(fam); var = sum((x - mu) ** 2 for x in fam) / (len(fam) - 1)
p_s = 6 / 28; S = var / (p_s * (1 - p_s))            # each sometimes-task adds p(1-p) to the variance of a draw
mixes["leaderboard-like mix C (from the spread of 16 draws: %.1f sometimes-tasks of 58)" % S] = {"always": (mu - S * p_s) / LB_TASKS, "sometimes": S / LB_TASKS, "never": 1 - (mu - S * p_s) / LB_TASKS - S / LB_TASKS}
def mean_cls(c, cap=28, share=1.0):
    rs = [r for r in rows if r["cls"] == c]; return st.mean(r["wall"] + extra(r, cap, share) for r in rs)
print("   mix                                                                       cap 28   cap 34 (half / all extra calls used)   cap 40 (half / all)")
for name, w in mixes.items():
    def tot(cap, share): return (N_HIDDEN * sum(w[c] * mean_cls(c, cap, share) for c in C3) + START_S) / 3600
    b = tot(28, 1)
    print(f"   {name:72s} {b:6.2f}   {tot(34, .5):5.2f} / {tot(34, 1):5.2f}  (x{tot(34, .5) / b:.3f} / x{tot(34, 1) / b:.3f})      {tot(40, .5):5.2f} / {tot(40, 1):5.2f}  (x{tot(40, .5) / b:.3f} / x{tot(40, 1) / b:.3f})")
print("   for comparison, v15_time10 (8 -> 10 minutes, completed on the leaderboard on 10/29): if every run that ended at the 8-minute cap used the 2 extra minutes")
for name, w in mixes.items():
    b = (N_HIDDEN * sum(w[c] * mean_cls(c) for c in C3) + START_S) / 3600
    add = N_HIDDEN * sum(w[c] * 120.0 * sum(1 for r in rows if r["cls"] == c and r["budget"] == "time") / sum(1 for r in rows if r["cls"] == c) for c in C3) / 3600
    print(f"   {name:72s} {b:6.2f} -> {b + add:5.2f}  (+{add:.2f} h)")
sd_run = st.pstdev([r["wall"] for r in rows]); print(f"   run-to-run noise of the total: per-run SD of agent seconds {sd_run:.0f} -> SD of a 120-task total about {sd_run * N_HIDDEN ** 0.5 / 3600:.2f} h")

print("\n4) v26_tools34 (cap 34 with thinking budget 2048, 8 runs, 2026-11-03): calls used and outcome")
for r in sorted(v26, key=lambda r: r["task"]):
    print(f"   {r['task']:14s} calls {r['n']:2d}  agent {r['wall']:5.0f}s  budget {str(r['budget']):5s}  resolved {'yes' if r['ok'] else 'no'}  last source edit at call {r['last_edit']}")
print(f"   runs that used more than 28 calls: {sum(1 for r in v26 if r['n'] > 28)} of {len(v26)}; calls beyond 28 in total: {sum(max(0, r['n'] - 28) for r in v26)}")

print("\n5) gain per leaderboard draw if the last-calls yield carries over (58 tasks, about 48.4 unresolved)")
u = [r for r in rows if not r["ok"]]; tcu = [r for r in u if r["budget"] == "tool"]
print(f"   unresolved runs ended by the tool cap: {len(tcu)} of {len(u)} unresolved = {len(tcu) / len(u):.0%} -> about {(LB_TASKS - LB_MEAN) * len(tcu) / len(u):.1f} runs per draw would get the extra calls")
room = [r for r in tcu if CAP_S - r["wall"] >= 60]
print(f"   of these with at least 60 s left: {len(room)} -> about {(LB_TASKS - LB_MEAN) * len(room) / len(u):.1f} runs per draw")
y = len(late) / len(act)
print(f"   yield of calls 23-28 among runs that reached call 22: {y:.1%}; applied to those runs: about {(LB_TASKS - LB_MEAN) * len(room) / len(u) * y:.2f} tasks per draw")
print("   tool-capped unresolved runs by task:", dict(collections.Counter(r["task"] for r in tcu).most_common()))
print("   the same by task class (the yield above comes from sometimes- and always-solved tasks only):")
ys = sum(1 for r in late if r["cls"] == "sometimes") / max(1, sum(1 for r in act if r["cls"] == "sometimes"))
ps = sum(1 for r in room if r["cls"] == "sometimes") / sum(1 for r in rows if r["cls"] == "sometimes")
for name, w in mixes.items():
    if "V4" in name: continue
    print(f"      {name:72s} sometimes-tasks per draw {LB_TASKS * w['sometimes']:4.1f} x capped-with-room share {ps:.2f} x yield {ys:.2f} = {LB_TASKS * w['sometimes'] * ps * ys:.2f} tasks per draw")
nv = sum(1 for r in act if r["cls"] == "never")
print(f"      never-solved tasks: 0 of {nv} runs that reached call 22 were resolved through a late edit (a 95% upper bound of about {3 / nv:.1%} per run)")

# ---- added 2026-11-17 10h: a narrower estimate of the gain, checked against the spread of our own leaderboard draws
print("\n6) narrower estimate: how many sometimes-solved tasks the leaderboard can hold, and how many extra calls really fit")
up = (len(fam) - 1) * var / 6.262                   # 95% two-sided upper bound on the variance, chi-square with 15 df (2.5% point 6.262)
print(f"   variance of the {len(fam)} no-effect draws {var:.2f} -> {S:.1f} sometimes-tasks at p = {p_s:.3f}; upper bound on the variance {up:.2f} -> at most {up / (p_s * (1 - p_s)):.1f} such tasks")
print(f"   (mix A above assumes {LB_TASKS * mixes[[k for k in mixes if 'mix A' in k][0]]['sometimes']:.1f} of them, which this spread does not allow)")
def fits(r, cap):
    if r["budget"] != "tool" or len(r["call_t"]) < 8: return 0
    t = r["call_t"]; pace = (t[-1] - t[-7]) / 6.0
    return int(max(0, min(cap - 28, (CAP_S - r["wall"]) // max(pace, 1e-6))))
some = [r for r in rows if r["cls"] == "sometimes"]
for cap in (34, 40):
    ks = [fits(r, cap) for r in some if r["budget"] == "tool" and not r["ok"]]
    conv = sum(1 - (1 - ys) ** (k / 6) for k in ks) / len(some)      # expected conversions per run of a sometimes-task, yield ys per 6 calls
    print(f"   cap {cap}: extra calls that fit inside the 8 minutes in the {len(ks)} tool-capped unresolved runs of sometimes-tasks: {ks};"
          f" expected conversions per run {conv:.3f} -> gain per draw {S * conv:.2f} with {S:.1f} such tasks, {up / (p_s * (1 - p_s)) * conv:.2f} with {up / (p_s * (1 - p_s)):.1f}")
