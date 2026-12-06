"""Which budget ends a run (tool calls, time, or the agent itself), and what the run looked like at that moment.
Run from the repo root:  python3 analysis/claude_1115/budget_bound.py . > analysis/claude_1115/budget_bound_out.txt
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
MULTI = ("v28_reviewtool", "v58_coldedit")
BASE28 = ("v10_temp10", "v14_editfallback", "v20_complete6", "v22_ctx", "v23_sibling", "v24_2bfit", "v31_act", "v32_batch", "v36_nograph", "v25_think2048")
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b not in BASE28: continue
    st = json.load(open(f))["steps"]
    agent = [s for s in st if s["source"] == "agent"]
    t0 = st[1]["extra"]["elapsed_s"]; t_end = agent[-1]["extra"]["elapsed_s"] - t0
    used = 0; t_cap = None; submitted = False; t_submit = None; edits_ok = 0; last_test_fail = None; calls_after_cap = 0
    for s in agent:
        for c in s.get("tool_calls") or []:
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            name = c["function_name"]
            if isinstance(d, dict) and d.get("error_type") == "BudgetExceeded":
                if t_cap is None: t_cap = s["extra"]["elapsed_s"] - t0
                calls_after_cap += 1; continue
            if name == "submit_patch":
                submitted = True
                if t_submit is None: t_submit = s["extra"]["elapsed_s"] - t0
                continue
            if isinstance(d, dict) and "status" in d:
                used += 1
                if name in ("edit_file", "write_file") and d.get("status") == "ok": edits_ok += 1
                if name == "run_command":
                    cmd = str((c.get("arguments") or {}).get("command"))
                    if re.search(r"pytest|unittest|python3? ", cmd):
                        last_test_fail = (d.get("status") != "ok")
            bw = d.get("budget_warning") if isinstance(d, dict) else None
            if bw and "Only 0 tool call" in bw and t_cap is None:
                t_cap = s["extra"]["elapsed_s"] - t0
    hit_tool = t_cap is not None
    hit_time = (not hit_tool) and t_end >= 470
    rows.append(dict(exp=exp, b=b, task=task, res=grades.get((exp, b, task)), used=used, t_end=t_end, hit_tool=hit_tool, t_cap=t_cap, hit_time=hit_time,
                     submitted=submitted, t_submit=t_submit, edits_ok=edits_ok, last_test_fail=last_test_fail))
R = [r for r in rows if r["res"] is not None]
def show(name, g):
    n = len(g); k = sum(r["res"] for r in g)
    print(f"{name:44s} runs {n:3d} ({n / len(R):4.0%})  resolved {k:3d} ({k / max(1, n):4.0%})  mean time {sum(r['t_end'] for r in g) / max(1, n):5.0f}s  mean calls {sum(r['used'] for r in g) / max(1, n):4.1f}")
print(f"single-agent runs with a 28-call / 8-minute budget, graded: {len(R)}")
show("ended by the tool-call cap", [r for r in R if r["hit_tool"]])
show("ended by the 8-minute cap", [r for r in R if r["hit_time"]])
show("ended by the agent (neither cap)", [r for r in R if not r["hit_tool"] and not r["hit_time"]])
T = [r for r in R if r["hit_tool"]]
print("\nruns ended by the tool-call cap:")
tc = sorted(r["t_cap"] for r in T)
print(f"  time when the last call was spent: median {tc[len(tc) // 2]:.0f}s, p25 {tc[len(tc) // 4]:.0f}s, p75 {tc[3 * len(tc) // 4]:.0f}s; share with more than 120s of the 8 minutes left: {sum(t < 360 for t in tc) / len(tc):.0%}")
print(f"  had at least one accepted edit: {sum(r['edits_ok'] > 0 for r in T)}/{len(T)}; last test/command before the cap failed: {sum(bool(r['last_test_fail']) for r in T)}/{len(T)}; submitted anyway: {sum(r['submitted'] for r in T)}/{len(T)}")
print(f"  resolved: {sum(r['res'] for r in T)}/{len(T)}")
by = collections.defaultdict(list)
for r in R: by[r["task"]].append(r)
print("\nper task: resolved/runs, and how the unresolved runs ended (tool cap / time cap / agent stopped)")
for t, g in sorted(by.items()):
    un = [r for r in g if not r["res"]]
    print(f"  {t:15s} {sum(r['res'] for r in g)}/{len(g)}   unresolved: tool {sum(r['hit_tool'] for r in un)}, time {sum(r['hit_time'] for r in un)}, agent {sum((not r['hit_tool']) and (not r['hit_time']) for r in un)}   mean calls in resolved runs: {(sum(r['used'] for r in g if r['res']) / max(1, sum(r['res'] for r in g))):.0f}")
S = [r for r in R if r["res"]]
u = sorted(r["used"] for r in S); tt = sorted(r["t_end"] for r in S)
print(f"\nresolved runs: calls used median {u[len(u) // 2]}, p90 {u[int(0.9 * (len(u) - 1))]}, max {u[-1]}; time median {tt[len(tt) // 2]:.0f}s, p90 {tt[int(0.9 * (len(tt) - 1))]:.0f}s; resolved runs that had spent >= 26 calls: {sum(x >= 26 for x in u)}/{len(u)}")
