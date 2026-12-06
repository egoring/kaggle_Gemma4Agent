"""When does the agent submit, relative to the harness budget warning ("Only N tool call(s) remaining")?
Run from the repo root:  python3 analysis/claude_1115/submit_timing.py . > analysis/claude_1115/submit_timing_out.txt
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit")
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP: continue
    cap = 34 if b == "v26_tools34" else 28
    st = json.load(open(f))["steps"]; t0 = st[1]["extra"]["elapsed_s"]
    used = 0; first_warn = None; first_submit = None; t_submit = None; last_edit = None; verif_after_edit = None
    for s in st:
        if s["source"] != "agent": continue
        for c in s.get("tool_calls") or []:
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            name = c["function_name"]
            if name == "submit_patch":
                if first_submit is None: first_submit = used; t_submit = s["extra"]["elapsed_s"] - t0
                continue
            if d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            used += 1
            if d.get("budget_warning") and first_warn is None: first_warn = used
            if first_submit is None:
                if name in ("edit_file", "write_file") and d.get("status") == "ok":
                    fp = str((c.get("arguments") or {}).get("filepath", ""))
                    if "/" in fp and not re.search(r"(^|/)tests?/", fp):      # a file inside a package folder, not a top-level scratch file
                        last_edit = used; verif_after_edit = None
                elif name == "run_command" and last_edit is not None:
                    cmd = str((c.get("arguments") or {}).get("command", ""))
                    if re.search(r"pytest|unittest|python3? ", cmd):
                        verif_after_edit = (d.get("status") == "ok")
    rows.append(dict(exp=exp, b=b, task=task, cap=cap, used=used, warn=first_warn, sub=first_submit, t_sub=t_submit, res=grades.get((exp, b, task)), last_edit=last_edit, verif=verif_after_edit))
for cap in (28, 34):
    R = [r for r in rows if r["cap"] == cap and r["sub"] is not None]
    if not R: continue
    h = collections.Counter(r["sub"] for r in R)
    print(f"\ncap {cap}: runs that called submit_patch {len(R)} of {sum(r['cap'] == cap for r in rows)}; budget warning first shown after call {cap - 10}")
    print("  calls used at the first submit_patch -> runs:  " + "  ".join(f"{k}:{h[k]}" for k in sorted(h)))
    s = sorted(r["sub"] for r in R)
    print(f"  median {s[len(s) // 2]}, mean {sum(s) / len(s):.1f}; before the warning (<{cap - 10}) {sum(x < cap - 10 for x in s)}, within 4 calls after it ({cap - 10}-{cap - 7}) {sum(cap - 10 <= x <= cap - 7 for x in s)}, later {sum(x > cap - 7 for x in s)}")
    ts = sorted(r["t_sub"] for r in R)
    print(f"  time of the first submit: median {ts[len(ts) // 2]:.0f}s, mean {sum(ts) / len(ts):.0f}s")
R = [r for r in rows if r["cap"] == 28 and r["res"] is not None]
print("\ncap 28, graded runs: state at the first submit (or at the end when never submitted)")
def cls(r):
    if r["last_edit"] is None: return "no source edit"
    if r["verif"] is None: return "edit, nothing run after the last edit"
    return "edit, last run after it passed" if r["verif"] else "edit, last run after it FAILED"
tab = collections.defaultdict(lambda: [0, 0])
for r in R:
    tab[cls(r)][0] += 1; tab[cls(r)][1] += r["res"]
for k, (n, s) in sorted(tab.items(), key=lambda x: -x[1][0]):
    print(f"  {k:40s} runs {n:3d}  resolved {s:3d} ({s / n:.0%})")
un = [r for r in R if not r["res"]]
room = [r for r in un if cls(r) != "edit, last run after it passed" and (28 - (r["sub"] if r["sub"] is not None else r["used"])) >= 6 and (r["t_sub"] if r["t_sub"] is not None else 480) <= 360]
print(f"\nunresolved runs: {len(un)}; without a passing run after the last edit: {sum(cls(r) != 'edit, last run after it passed' for r in un)}; of those, stopped with 6+ calls and 2+ minutes unused: {len(room)}")
early = [r for r in R if r["sub"] is not None and r["sub"] <= 14]
late = [r for r in R if r["sub"] is not None and r["sub"] >= 22]
print(f"\nsubmit at <=14 calls: runs {len(early)}, resolved {sum(r['res'] for r in early)}; submit at >=22 calls: runs {len(late)}, resolved {sum(r['res'] for r in late)}")
