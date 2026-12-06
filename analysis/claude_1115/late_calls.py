"""Are the late tool calls worth anything?  For every graded single-agent run of the 28-call bundles: the call index and time of
the last accepted source edit, and whether the run was resolved.
Run from the repo root:  python3 analysis/claude_1115/late_calls.py . > analysis/claude_1115/late_calls_out.txt
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    st = json.load(open(f))["steps"]; t0 = st[1]["extra"]["elapsed_s"]
    used = 0; edits = []          # (call index, seconds) of accepted source edits
    call_t = []                   # seconds at which each accepted (budget-counted) call was issued
    for s in st:
        if s["source"] != "agent": continue
        for c in s.get("tool_calls") or []:
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            name = c["function_name"]
            if name == "submit_patch" or d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            used += 1; call_t.append(s["extra"]["elapsed_s"] - t0)
            if name in ("edit_file", "write_file") and d.get("status") == "ok":
                fp = str((c.get("arguments") or {}).get("filepath", ""))
                if "/" in fp and not re.search(r"(^|/)tests?/", fp): edits.append((used, s["extra"]["elapsed_s"] - t0))
    t_end = [s for s in st if s["source"] == "agent"][-1]["extra"]["elapsed_s"] - t0
    rows.append(dict(task=task, res=grades[(exp, b, task)], used=used, edits=edits, t_end=t_end, call_t=call_t))
n = len(rows); nres = sum(r["res"] for r in rows)
print(f"graded single-agent runs (28 calls / 8 minutes): {n}, resolved {nres}")
bt = collections.defaultdict(list)
for r in rows: bt[r["task"]].append(r["res"])
kind = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in bt.items()}
print("tasks:", dict(collections.Counter(kind.values())), "| runs:", dict(collections.Counter(kind[r["task"]] for r in rows)))
print("\n1) Call index of the LAST accepted source edit -> runs, resolved")
B = [(1, 8), (9, 12), (13, 16), (17, 20), (21, 24), (25, 28)]
for lo, hi in B:
    g = [r for r in rows if r["edits"] and lo <= r["edits"][-1][0] <= hi]
    k = collections.Counter(kind[r["task"]] for r in g if r["res"])
    print(f"  calls {lo:2d}-{hi:2d}: runs {len(g):3d}  resolved {sum(r['res'] for r in g):3d} ({(sum(r['res'] for r in g) / len(g) if g else 0):.0%})   resolved on always-solved tasks {k['always']}, on sometimes-solved {k['sometimes']}")
g = [r for r in rows if not r["edits"]]
print(f"  no accepted source edit: runs {len(g)}  resolved {sum(r['res'] for r in g)}")
print("\n2) Time of the last accepted source edit -> runs, resolved")
for lo, hi in [(0, 120), (120, 240), (240, 360), (360, 481)]:
    g = [r for r in rows if r["edits"] and lo <= r["edits"][-1][1] < hi]
    print(f"  {lo:3d}-{hi:3d}s: runs {len(g):3d}  resolved {sum(r['res'] for r in g):3d} ({(sum(r['res'] for r in g) / len(g) if g else 0):.0%})")
late = [r for r in rows if r["used"] >= 21]
print(f"\n3) Runs that used 21 or more calls: {len(late)} ({len(late) / n:.0%}); resolved {sum(r['res'] for r in late)}")
le = [r for r in late if r["edits"] and r["edits"][-1][0] >= 21]
print(f"   of these, runs that still changed source code in calls 21-28: {len(le)}; resolved {sum(r['res'] for r in le)}")
ne = [r for r in late if not (r["edits"] and r["edits"][-1][0] >= 21)]
print(f"   runs that used calls 21-28 without changing source code again: {len(ne)}; resolved {sum(r['res'] for r in ne)} (their fix was already in place)")
tot_calls = sum(r["used"] for r in rows); late_calls = sum(max(0, r["used"] - 20) for r in rows)
late_t = sum(max(0.0, r["t_end"] - r["call_t"][20]) for r in rows if r["used"] > 20); tot_t = sum(r["t_end"] for r in rows)
print(f"   calls 21-28 are {late_calls} of {tot_calls} calls ({late_calls / tot_calls:.0%}) and {late_t / tot_t:.0%} of all agent time (mean run {tot_t / n:.0f}s)")
print("\n4) What a lower cap would have cost on these runs (a resolved run counts as kept when its last source edit fits inside the cap)")
print("   cap (calls, seconds) -> resolved runs kept | mean agent time per run relative to now (a run is cut when it would issue call cap+1, or at the time cap)")
def time_under(r, c, T):
    t = r["t_end"]
    if r["used"] > c: t = min(t, r["call_t"][c])      # call_t[c] is when call number c+1 was issued
    return min(t, T)
now = sum(r["t_end"] for r in rows) / n
for c, T in [(28, 480), (24, 480), (22, 480), (20, 480), (22, 420), (20, 420), (18, 420), (20, 360), (16, 360)]:
    kept = sum(1 for r in rows if r["res"] and (not r["edits"] or (r["edits"][-1][0] <= c and r["edits"][-1][1] <= T)))
    tm = sum(time_under(r, c, T) for r in rows) / n
    print(f"   ({c:2d}, {T:3d}s): kept {kept:3d} of {nres} ({kept / nres:.0%}) | time {tm:5.0f}s = {tm / now:.2f}x")
