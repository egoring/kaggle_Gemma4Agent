"""Reference values from our Kaggle GPU runs for checking a local stand-in model (e.g. a 3-bit 31B on a 16 GB card):
what the scoring setup did on the 7 always-solved tasks (calibration) and on the 9 compare_v67 tasks (screening).
Same run set as late_calls.py (graded single-agent runs of the 28-call / 8-minute bundles).  Counts and ids only.
Run from the repo root:  python3 analysis/claude_1115/local_proxy_reference.py . > analysis/claude_1115/local_proxy_reference_out.txt
Check a local run against these values (prints one extra section; solve counts still come from local Docker grading):
  python3 analysis/claude_1115/local_proxy_reference.py . --check <local run dir> [--bundle v36_nograph]
"""
import collections, glob, json, os, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
recs = {}
for rf in glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl"):
    exp = rf.split("data/")[1].split("/")[0].replace("_gpu", "")
    for line in open(rf):
        if line.strip():
            x = json.loads(line); recs[(exp, x.get("bundle"), x.get("instance_id"))] = x
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    steps = json.load(open(f))["steps"]; agent = [s for s in steps if s["source"] == "agent"]
    pt = [(s.get("metrics") or {}).get("prompt_tokens") for s in agent]; pt = [p for p in pt if p is not None]
    cts = [(s.get("metrics") or {}).get("completion_tokens") for s in agent]; cts = [c for c in cts if c is not None]
    ct = sum(cts)
    calls = [s for s in agent if s.get("tool_calls")]
    x = recs.get((exp, b, task), {})
    rows.append(dict(task=task, res=grades[(exp, b, task)], wall=x.get("agent_wall_s"), budget=x.get("budget_hit"), parse=x.get("parse_error_hits") or 0,
                     ncalls=x.get("tool_calls"), ct=ct, max_prompt=max(pt) if pt else 0,
                     compacted=any(b2 < 0.7 * a and a >= 14000 for a, b2 in zip(pt, pt[1:])),
                     thoughtless=sum(1 for s in calls if not (s.get("message") or "").strip()), n_call_steps=len(calls), has_rec=bool(x),
                     turns=len(cts), long_turns=sum(c >= 2500 for c in cts)))
print(f"graded single-agent runs: {len(rows)} (with a records.jsonl row: {sum(r['has_rec'] for r in rows)})")
W = [r["wall"] for r in rows if r["wall"]]
print(f"all runs: agent time median {st.median(W):.0f}s; completion tokens per second of agent time: pooled {sum(r['ct'] for r in rows if r['wall']) / sum(W):.1f}, per-run median {st.median(r['ct'] / r['wall'] for r in rows if r['wall']):.1f}")
print(f"all runs: time-cap {sum(r['budget'] == 'time' for r in rows)}, tool-cap {sum(r['budget'] == 'tool' for r in rows)}, parse errors {sum(r['parse'] for r in rows)} in {sum(r['parse'] > 0 for r in rows)} runs, "
      f"tool-call turns without thinking text {sum(r['thoughtless'] for r in rows)} of {sum(r['n_call_steps'] for r in rows)}, runs with compaction {sum(r['compacted'] for r in rows)}")
def block(title, tasks):
    print("\n" + title)
    print("  task            runs resolved  time-cap tool-cap parse  agent time s (mean/min/max)  tool calls (mean)  largest prompt (max)  runs with compaction  tok/s (median)")
    tot = collections.Counter()
    for t in tasks:
        g = [r for r in rows if r["task"] == t]
        if not g: print(f"  {t:14s}  no graded run"); continue
        w = [r["wall"] for r in g if r["wall"]]
        print(f"  {t:14s}  {len(g):3d}  {sum(r['res'] for r in g):3d}      {sum(r['budget'] == 'time' for r in g):3d}      {sum(r['budget'] == 'tool' for r in g):3d}    {sum(r['parse'] for r in g):3d}    "
              f"{st.mean(w):5.0f} /{min(w):4.0f} /{max(w):4.0f}          {st.mean(r['ncalls'] for r in g if r['ncalls'] is not None):5.1f}            {max(r['max_prompt'] for r in g):6d}              {sum(r['compacted'] for r in g):3d}            {st.median(r['ct'] / r['wall'] for r in g if r['wall']):5.1f}")
        tot["runs"] += len(g); tot["res"] += sum(r["res"] for r in g); tot["time"] += sum(r["budget"] == "time" for r in g); tot["parse"] += sum(r["parse"] for r in g); tot["comp"] += sum(r["compacted"] for r in g)
    print(f"  total: runs {tot['runs']}, resolved {tot['res']}, time-cap runs {tot['time']}, parse errors {tot['parse']}, runs with compaction {tot['comp']}")
block("Calibration set: the 7 tasks every graded Kaggle run solved", ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"])
block("Screening set: the 9 compare_v67 tasks (5 targets, then 4 controls)", ["rich_3535", "rich_3777", "rich_3935", "fastapi_14986", "rich_3675", "fastapi_14463", "rich_3006", "rich_3718", "rich_3905"])

CAL = ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"]
SCR = ["rich_3535", "rich_3777", "rich_3935", "fastapi_14986", "rich_3675", "fastapi_14463", "rich_3006", "rich_3718", "rich_3905"]

print("\nTurns of 2,500 or more completion tokens (to compare when a thinking cap cannot be set on the local server)")
for name, sel in (("all 26 tasks", None), ("calibration 7 tasks", CAL), ("screening 9 tasks", SCR)):
    g = [r for r in rows if sel is None or r["task"] in sel]
    t = sum(r["turns"] for r in g); lt = sum(r["long_turns"] for r in g)
    print(f"  {name:20s}: {lt} of {t} turns ({lt / t:.2%}); runs with at least one: {sum(r['long_turns'] > 0 for r in g)} of {len(g)}")

g = [r for r in rows if r["task"] in CAL]; lam = 7 * sum(r["long_turns"] for r in g) / len(g)
from math import exp
print(f"  at the calibration rate, 7 runs give {lam:.2f} such turns on average; chance of 2 or more: {1 - exp(-lam) * (1 + lam):.1%}")

print("\nHow noisy is a speed check that uses ONE local run per calibration task?  Kaggle against itself:")
print("draw one Kaggle run per task, take per-task ratio to that task's Kaggle reference, then the median over the 7 tasks (200,000 draws, fixed seed)")
import random
rng = random.Random(20261117)
bytask = {t: [r for r in rows if r["task"] == t and r["wall"]] for t in CAL}
ref_time = {t: st.mean(r["wall"] for r in bytask[t]) for t in CAL}
ref_tps = {t: st.median(r["ct"] / r["wall"] for r in bytask[t]) for t in CAL}
mt = []; ms = []
for _ in range(200000):
    pick = [rng.choice(bytask[t]) for t in CAL]
    mt.append(st.median(r["wall"] / ref_time[r["task"]] for r in pick))
    ms.append(st.median(ref_tps[r["task"]] / (r["ct"] / r["wall"]) for r in pick))
for name, v in (("time ratio  (run time / task mean time)", mt), ("speed ratio (task median tokens-per-second / run tokens-per-second)", ms)):
    v.sort(); n = len(v)
    print(f"  {name}: median {v[n // 2]:.2f}, 5%..95% {v[int(.05 * n)]:.2f}..{v[int(.95 * n)]:.2f}; share above 1.25: {sum(x > 1.25 for x in v) / n:.1%}; share below 0.80: {sum(x < 0.8 for x in v) / n:.1%}")
print("  (a server exactly as fast as Kaggle fails a 'median ratio <= 1.25' check with the share shown as 'above 1.25')")

print("\nSolve-count rule on the 7 calibration tasks, if the stand-in solves each task with probability p")
print("  p      >= 6 of 7      with the re-run (5 of 7 -> run all 7 again, pass at >= 12 of 14)")
from math import comb
for p in (0.95, 0.90, 0.85, 0.70, 0.50):
    a = p ** 7 + 7 * p ** 6 * (1 - p); b = a + comb(7, 5) * p ** 5 * (1 - p) ** 2 * p ** 7
    print(f"  {p:.2f}   {a:6.1%}        {b:6.1%}")

print("\nScreening tasks: Kaggle runs that would hit the 8-minute cap on a server r times slower (agent time x r > 480 s)")
g = [r for r in rows if r["task"] in SCR and r["wall"]]
for r_ in (1.0, 1.25, 1.5, 2.0):
    print(f"  r = {r_:.2f}: {sum(r['wall'] * r_ >= 480 for r in g)} of {len(g)} runs" + ("  (Kaggle itself)" if r_ == 1.0 else ""))

if "--check" in sys.argv:
    d = sys.argv[sys.argv.index("--check") + 1]
    want = sys.argv[sys.argv.index("--bundle") + 1] if "--bundle" in sys.argv else None
    lrec = {}
    for rf in glob.glob(f"{d}/**/compare/records.jsonl", recursive=True):
        for line in open(rf):
            if line.strip():
                x = json.loads(line); lrec[(os.path.dirname(rf), x.get("bundle"), x.get("instance_id"))] = x
    allref_time = {t: st.mean(r["wall"] for r in rows if r["task"] == t and r["wall"]) for t in {r["task"] for r in rows}}
    allref_tps = {t: st.median(r["ct"] / r["wall"] for r in rows if r["task"] == t and r["wall"]) for t in {r["task"] for r in rows}}
    loc = []
    for f in sorted(glob.glob(f"{d}/**/compare/*/traces/trace_*.json", recursive=True)):
        b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]; base = f.split("/" + b + "/traces/")[0]
        if want and b != want: continue
        steps = json.load(open(f))["steps"]; agent = [s2 for s2 in steps if s2["source"] == "agent"]
        pt = [(s2.get("metrics") or {}).get("prompt_tokens") for s2 in agent]; pt = [q for q in pt if q is not None]
        cts = [(s2.get("metrics") or {}).get("completion_tokens") for s2 in agent]; cts = [c for c in cts if c is not None]
        calls = [s2 for s2 in agent if s2.get("tool_calls")]; x = lrec.get((base, b, task), {})
        loc.append(dict(bundle=b, task=task, wall=x.get("agent_wall_s"), budget=x.get("budget_hit"), parse=x.get("parse_error_hits") or 0, status=x.get("status"),
                        ct=sum(cts), long_turns=sum(c >= 2500 for c in cts), turns=len(cts), thoughtless=sum(1 for s2 in calls if not (s2.get("message") or "").strip()),
                        n_call_steps=len(calls), compacted=any(b2 < 0.7 * a and a >= 14000 for a, b2 in zip(pt, pt[1:])), max_prompt=max(pt) if pt else 0))
    print(f"\nCHECK of local runs in {d}" + (f" (bundle {want})" if want else "") + f": {len(loc)} runs")
    print("  bundle             task            status  budget  parse  agent s  Kaggle mean s  time ratio  tok/s  Kaggle tok/s  speed ratio  calls  no-thinking  long turns  compaction  largest prompt")
    tr = []; sr = []
    for r in loc:
        t = r["task"]; w = r["wall"]; tps = r["ct"] / w if w else None
        a = w / allref_time[t] if w and t in allref_time else None; b = allref_tps[t] / tps if tps and t in allref_tps else None
        if a: tr.append(a)
        if b: sr.append(b)
        f1 = lambda v, k: (f"{v:{k}}" if v is not None else "n/a".rjust(int(str(k).split(".")[0])))
        print(f"  {r['bundle']:18s} {t:14s}  {str(r['status']):6s}  {str(r['budget']):6s}  {r['parse']:5d}  {f1(w, '7.0f')}  {f1(allref_time.get(t), '13.0f')}  {f1(a, '10.2f')}  {f1(tps, '5.1f')}  {f1(allref_tps.get(t), '12.1f')}  {f1(b, '11.2f')}  {r['n_call_steps']:5d}  {r['thoughtless']:11d}  {r['long_turns']:10d}  {str(r['compacted']):10s}  {r['max_prompt']:14d}")
    ncs = sum(r["n_call_steps"] for r in loc); nt = sum(r["turns"] for r in loc)
    print(f"  summary: runs with a Kaggle reference {len(tr)}; median time ratio {st.median(tr):.2f}; median speed ratio {st.median(sr):.2f}" if tr else "  summary: no task here has a Kaggle reference")
    print(f"           tool-call turns without thinking text {sum(r['thoughtless'] for r in loc)} of {ncs}" + (f" ({sum(r['thoughtless'] for r in loc) / ncs:.1%})" if ncs else "")
          + f"; runs with compaction {sum(r['compacted'] for r in loc)}; turns of 2,500+ tokens {sum(r['long_turns'] for r in loc)} of {nt}"
          + f"; time-cap runs {sum(r['budget'] == 'time' for r in loc)}; parse errors {sum(r['parse'] for r in loc)}; status done {sum(r['status'] == 'done' for r in loc)} of {len(loc)}")

