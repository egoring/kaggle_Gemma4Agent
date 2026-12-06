"""How much agent time goes into single very long model turns?  A turn's duration is taken as the gap between the timestamps
of consecutive steps (model generation of this turn plus the previous tool's run time); completion_tokens is the model's
own count for the turn.
Run from the repo root:  python3 analysis/claude_1115/long_steps.py . > analysis/claude_1115/long_steps_out.txt
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34", "v25_think2048")
runs = []; steps = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    st = json.load(open(f))["steps"]
    prev = None; mine = []; t0 = None
    for s in st:
        e = (s.get("extra") or {}).get("elapsed_s")
        if e is None: continue
        if t0 is None: t0 = e
        if s["source"] == "agent":
            ct = (s.get("metrics") or {}).get("completion_tokens")
            gap = e - prev if prev is not None else None
            if gap is not None and ct is not None:
                timed_out = False
                o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
                if isinstance(content, str) and "TimeoutExceeded" in content: timed_out = True
                mine.append(dict(gap=gap, ct=ct, has_call=bool(s.get("tool_calls")), timed_out=timed_out, et=(s.get("extra") or {}).get("event_type")))
        prev = e
    total = prev - t0 if prev is not None and t0 is not None else 0
    runs.append(dict(task=task, res=grades[(exp, b, task)], total=total, steps=mine))
    steps.extend(mine)
n = len(runs)
print(f"graded single-agent runs (28 calls / 8 min, thinking 4096): {n}; model turns with a token count: {len(steps)}")
ct = sorted(s["ct"] for s in steps)
print("completion tokens per turn: median %d, p90 %d, p99 %d, max %d" % (ct[len(ct) // 2], ct[int(len(ct) * .9)], ct[int(len(ct) * .99)], ct[-1]))
tot_gap = sum(s["gap"] for s in steps); tot_ct = sum(s["ct"] for s in steps)
print(f"mean seconds per 1000 completion tokens (all turns pooled): {1000 * tot_gap / tot_ct:.1f}")
for thr in (1500, 2500, 4000, 6000):
    g = [s for s in steps if s["ct"] >= thr]
    print(f"  turns with >= {thr} completion tokens: {len(g):4d} ({len(g) / len(steps):.1%} of turns), {sum(s['gap'] for s in g) / tot_gap:.1%} of all agent time, mean {sum(s['gap'] for s in g) / max(1, len(g)):.0f}s each; ended with a tool call {sum(s['has_call'] for s in g)}")
bt = collections.defaultdict(list)
for r in runs: bt[r["task"]].append(r["res"])
kind = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in bt.items()}
print("\nruns with at least one turn of >= 2500 completion tokens (about 70 s or more)")
for k in ("always", "sometimes", "never"):
    g = [r for r in runs if kind[r["task"]] == k]
    w = [r for r in g if any(s["ct"] >= 2500 for s in r["steps"])]; wo = [r for r in g if r not in w]
    lost = sum(sum(s["gap"] for s in r["steps"] if s["ct"] >= 2500) for r in w)
    print(f"  {k:9s} tasks: runs {len(g):3d} | with such a turn {len(w):3d} (resolved {sum(r['res'] for r in w)}) | without {len(wo):3d} (resolved {sum(r['res'] for r in wo)}) | time in those turns {lost / max(1, len(w)):.0f}s per affected run")
print("\nper task: runs with a >=2500-token turn / runs, resolved with / resolved without")
for t in sorted(bt):
    g = [r for r in runs if r["task"] == t]; w = [r for r in g if any(s["ct"] >= 2500 for s in r["steps"])]
    if w: print(f"  {t:14s} {kind[t]:9s} {len(w)}/{len(g)}  resolved with {sum(r['res'] for r in w)}/{len(w)}  without {sum(r['res'] for r in g if r not in w)}/{len(g) - len(w)}")
to = sum(s["timed_out"] for s in steps)
print(f"\ncommands that hit the command timeout: {to} turns in {sum(any(s['timed_out'] for s in r['steps']) for r in runs)} runs")
