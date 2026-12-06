"""Where do the 28 tool calls go?  Counts per run of (a) scratch-script write followed by running it (2 calls that one inline
`python3 - <<'PY'` call could do), (b) repeated reads of lines already read, (c) calls made after the first submit_patch.
Run from the repo root:  python3 analysis/claude_1115/call_waste.py . > analysis/claude_1115/call_waste_out.txt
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
    if b in SKIP: continue
    st = json.load(open(f))["steps"]
    calls = []
    for s in st:
        if s["source"] != "agent": continue
        for c in s.get("tool_calls") or []:
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            calls.append((c["function_name"], c.get("arguments") or {}, d))
    used = 0; scratch_writes = 0; pair = 0; reads = 0; reread_lines = 0; read_lines = 0; seen = collections.defaultdict(set)
    submitted = False; after_submit = 0; scratch = set(); kinds = collections.Counter(); exhausted = False
    for i, (name, a, d) in enumerate(calls):
        if name == "submit_patch": submitted = True; continue
        if d.get("error_type") == "BudgetExceeded": exhausted = True; continue
        if "status" not in d: continue          # rejected by ADK (free)
        used += 1
        if submitted: after_submit += 1
        kinds[name] += 1
        if name == "write_file":
            fp = str(a.get("filepath", ""))
            if "/" not in fp and fp.endswith(".py"):
                scratch_writes += 1; scratch.add(fp)
                nxt = next(((n2, a2) for n2, a2, d2 in calls[i + 1:i + 2]), None)
                if nxt and nxt[0] == "run_command" and fp in str(nxt[1].get("command", "")): pair += 1
        if name == "read_file" and d.get("status") == "ok":
            reads += 1; fp = str(a.get("filepath", ""))
            s0 = a.get("start_line") if isinstance(a.get("start_line"), int) else 1
            e0 = a.get("end_line") if isinstance(a.get("end_line"), int) else s0 + 149
            e0 = min(e0, s0 + 149); rng = set(range(s0, e0 + 1))
            reread_lines += len(rng & seen[fp]); read_lines += len(rng); seen[fp] |= rng
    if used >= 28: exhausted = True
    rows.append(dict(res=grades.get((exp, b, task)), used=used, pair=pair, scratch=scratch_writes, reads=reads, reread=reread_lines, rl=read_lines, after=after_submit, kinds=kinds, exhausted=exhausted))
R = [r for r in rows if r["res"] is not None]
def summ(name, g):
    n = len(g)
    if not n: return
    k = collections.Counter()
    for r in g: k.update(r["kinds"])
    tot = sum(r["used"] for r in g)
    print(f"{name:34s} runs {n:3d} | calls/run {tot / n:4.1f} | read_file {k['read_file'] / n:4.1f}  run_command {k['run_command'] / n:4.1f}  edit_file {k['edit_file'] / n:3.1f}  write_file {k['write_file'] / n:3.1f}"
          f" | scratch writes {sum(r['scratch'] for r in g) / n:3.1f}, write+run pairs {sum(r['pair'] for r in g) / n:3.1f} | lines re-read {sum(r['reread'] for r in g) / max(1, sum(r['rl'] for r in g)):.0%} of lines read | calls after first submit {sum(r['after'] for r in g) / n:3.1f}")
summ("all graded runs", R)
summ("resolved", [r for r in R if r["res"]])
summ("unresolved, budget exhausted", [r for r in R if not r["res"] and r["exhausted"]])
summ("unresolved, stopped earlier", [r for r in R if not r["res"] and not r["exhausted"]])
ex = [r for r in R if not r["res"] and r["exhausted"]]
p = sorted(r["pair"] for r in ex); rr = sorted(round(r["reread"] / 150) for r in ex)
print(f"\nunresolved budget-exhausted runs ({len(ex)}): write+run pairs per run median {p[len(p) // 2]}, mean {sum(p) / len(p):.1f}, share with >=3 pairs {sum(x >= 3 for x in p) / len(p):.0%}")
print(f"  re-read volume expressed in 150-line calls: median {rr[len(rr) // 2]}, mean {sum(rr) / len(rr):.1f}")
print(f"  calls that one inline run or no re-read would have freed (pairs + re-read calls): mean {sum(r['pair'] + round(r['reread'] / 150) for r in ex) / len(ex):.1f} of 28")
