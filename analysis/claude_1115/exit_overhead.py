"""How much run time is spent after the patch is submitted, and after the tool-call budget is used up?
Written 2026-11-19.  Counts and seconds only.  The same 191 graded 8-minute / 28-call runs as budget_relief_model.py
(its first part is executed as is, for the run list, task classes and task mixes).
A public notebook (Kaggle code bliverrigpdoge/lb-0-22-3-tweaks-40-tool-calls-no-training) adds a "fast exit": answer with one
word after submit_patch, and submit at once when the call budget is exhausted.  This script measures what that could save.
Run from the repo root:  python3 analysis/claude_1115/exit_overhead.py . > analysis/claude_1115/exit_overhead_out.txt

Per run, from the trace:
  tail after submit   = end of the run - time of the step that made the last submit_patch call (the closing message, and any
                        steps after it).  Only runs whose last tool call is submit_patch.
  after budget used up = end of the run - time of the first step whose tool reply is BudgetExceeded.
The end of the run is agent_wall_s of records.jsonl.  A saving is an upper bound: a one-word answer still takes about a second.
"""
import contextlib, glob, io, json, os, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "budget_relief_model.py")).read(); marker = "\nCONFIGS = "; assert marker in src
B = {"__name__": "brm"}; old = sys.argv; sys.argv = ["brm", ROOT]
try:
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(src.split(marker)[0], "budget_relief_model.py", "exec"), B)
finally: sys.argv = old
rows, grades, recs, SKIP, cls, mixes, total_h, C3, nrun, N_HIDDEN, START_S = (B[k] for k in ("rows", "grades", "recs", "SKIP", "cls", "mixes", "total_h", "C3", "nrun", "N_HIDDEN", "START_S"))
out = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    steps = json.load(open(f))["steps"]; t0 = steps[1]["extra"]["elapsed_s"]
    wall = (recs.get((exp, b, task), {}) or {}).get("agent_wall_s")
    last_submit = None; first_exhausted = None; last_call = None; tail_tokens = 0; n_after = 0
    for s in steps:
        if s["source"] != "agent": continue
        t = s["extra"]["elapsed_s"] - t0
        o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
        try: d = json.loads(content) if isinstance(content, str) else {}
        except Exception: d = {}
        if not isinstance(d, dict): d = {}
        names = [c["function_name"] for c in (s.get("tool_calls") or [])]
        if names: last_call = (names[-1], t)
        if "submit_patch" in names and d.get("error_type") != "BudgetExceeded": last_submit = t; tail_tokens = 0; n_after = 0
        elif last_submit is not None:
            tail_tokens += (s.get("metrics") or {}).get("completion_tokens") or 0; n_after += 1
        if d.get("error_type") == "BudgetExceeded" and first_exhausted is None: first_exhausted = t
    if wall is None: continue
    out.append(dict(task=task, cls=cls[task], ok=grades[(exp, b, task)], wall=wall, budget=(recs.get((exp, b, task), {}) or {}).get("budget_hit"),
                    tail=(wall - last_submit) if (last_submit is not None and last_call and last_call[0] == "submit_patch") else None,
                    tail_tokens=tail_tokens, n_after=n_after, after_exh=(wall - first_exhausted) if first_exhausted is not None else None))
assert len(out) == len(rows), (len(out), len(rows))
tot = sum(r["wall"] for r in out)
print(f"runs {len(out)}; total agent time {tot:.0f} s")
sub = [r for r in out if r["tail"] is not None]
print(f"\n1) tail after the last submit_patch (runs that end with submit_patch as their last tool call: {len(sub)} of {len(out)})")
ts = sorted(r["tail"] for r in sub)
print(f"   seconds per such run: median {st.median(ts):.1f}, mean {st.mean(ts):.1f}, p90 {ts[int(.9 * (len(ts) - 1))]:.1f}, max {ts[-1]:.1f}; completion tokens in the tail: median {st.median(r['tail_tokens'] for r in sub):.0f}")
print(f"   total {sum(ts):.0f} s = {sum(ts) / tot:.1%} of all agent time; more than 30 s in {sum(1 for t in ts if t > 30)} runs")
for c in C3:
    rs = [r for r in sub if r["cls"] == c]
    if rs: print(f"   {c:10s}: {len(rs):3d} runs, mean tail {st.mean(r['tail'] for r in rs):5.1f} s; share of that class's agent time {sum(r['tail'] for r in rs) / sum(r['wall'] for r in out if r['cls'] == c):.1%}")
exh = [r for r in out if r["after_exh"] is not None]
print(f"\n2) time after the first BudgetExceeded reply (runs that got one: {len(exh)} of {len(out)}; resolved {sum(r['ok'] for r in exh)})")
if exh:
    es = sorted(r["after_exh"] for r in exh)
    print(f"   seconds per such run: median {st.median(es):.1f}, mean {st.mean(es):.1f}, max {es[-1]:.1f}; total {sum(es):.0f} s = {sum(es) / tot:.1%} of all agent time")
    both = [r for r in exh if r["tail"] is not None]
    print(f"   of these, {len(both)} also end with submit_patch; the two measures overlap there, so the totals below count each second once")
def saved(r):
    a = r["tail"] or 0.0; b = r["after_exh"] or 0.0
    return max(a, b)
print("\n3) upper bound of the saving per leaderboard run (120 hidden tasks), if the tail and the time after budget exhaustion were cut to zero")
per_cls = {c: sum(saved(r) for r in out if r["cls"] == c) / nrun[c] for c in C3}
print("   mean seconds saved per run by class: " + ", ".join(f"{c} {per_cls[c]:.1f}" for c in C3))
for k in ("V4", "A", "B", "C"):
    s = N_HIDDEN * sum(mixes[k][c] * per_cls[c] for c in C3); base = total_h(mixes[k])
    print(f"   mix {k:2s}: {s:5.0f} s = {s / 3600:.2f} h of {base:.2f} h (x{1 - s / 3600 / base:.3f})")
print("   for comparison: raising the time cap to 10 minutes costs x1.049-1.059, 40 tool calls x1.093-1.096 (timeout_risk.py and the 11/18 note)")

# 4) what the saving does to the 12-hour risk of the 40-call bundle (posterior of timeout_risk.py, v69 completions included)
src2 = open(os.path.join(HERE, "timeout_risk.py")).read(); marker2 = "\nfor lo, sd in ((9.8"; assert marker2 in src2
T = {"__name__": "tr"}; old = sys.argv; sys.argv = ["tr", ROOT]
try:
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(src2.split(marker2)[0], "timeout_risk.py", "exec"), T)
finally: sys.argv = old
posterior, risk, RATIO = T["posterior"], T["risk"], T["RATIO"]
k69 = 0
for line in open(f"{ROOT}/results/scoring_time.jsonl"):
    if line.strip():
        d = json.loads(line)
        if str(d.get("note")).startswith("v69") and d.get("status") == "COMPLETE" and d.get("score") not in (None, ""): k69 += 1
cut = {k: 1 - N_HIDDEN * sum(mixes[k][c] * per_cls[c] for c in C3) / 3600 / total_h(mixes[k]) for k in ("V4", "A", "B", "C")}
V72 = (1.093, 1.096)      # 40 tool calls, 8 minutes: ratio of mix C and the largest ratio (11/18 note)
print(f"\n4) chance that the first leaderboard run goes past 12 h (run-to-run SD 0.40 h; v69 completions counted: {k69}); two numbers = ratios of mix C / largest ratios")
print("   prior for the baseline total       40 calls as it is     40 calls with the whole saving     40 calls with half of the saving     10 minutes (v69)")
for lo in (9.8, 10.3):
    cells = []
    for idx in (0, 1):
        xs, w = posterior(lo, 11.8, 0.40, RATIO["v69: 10 min"][idx], k69=k69)
        c = (cut["C"], min(cut.values()))[idx] if idx == 0 else max(cut.values())
        full = V72[idx] * c; half = V72[idx] * (1 - (1 - c) / 2)
        cells.append((risk(xs, w, V72[idx], 0.40), risk(xs, w, full, 0.40), risk(xs, w, half, 0.40), risk(xs, w, RATIO["v69: 10 min"][idx], 0.40), full, half))
    print(f"   flat from {lo} to 11.8 h             {cells[0][0]:5.1%} / {cells[1][0]:5.1%}         {cells[0][1]:5.1%} / {cells[1][1]:5.1%} (x{cells[0][4]:.3f} / x{cells[1][4]:.3f})        {cells[0][2]:5.1%} / {cells[1][2]:5.1%} (x{cells[0][5]:.3f} / x{cells[1][5]:.3f})         {cells[0][3]:5.1%} / {cells[1][3]:5.1%}")
