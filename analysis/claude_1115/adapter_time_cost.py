"""What does attaching a LoRA adapter cost our 8-minute / 28-call bundle: lost solves, total run time, chance of a run past 12 h?
Written 2026-11-19.  A planning model with stated assumptions, not a measurement and not a score.
Run from the repo root:  python3 analysis/claude_1115/adapter_time_cost.py . > analysis/claude_1115/adapter_time_cost_out.txt

Inputs: the graded 8-minute / 28-call runs and task mixes of budget_relief_model.py (its first part is executed as is),
the baseline-total posterior of timeout_risk.py (its first part is executed as is), results/scoring_time.jsonl,
and our own speed measurement data/lorabench_gpu/lorabench_summary.json (zero-weight rank-16 adapters, 68 request pairs).
Slowdown factors m (time of a run with the adapter / without):
  1.12  our measurement: generation time per request with a zero-weight adapter.  Applied to the whole run time here, so it is
        an upper bound for an adapter that changes nothing (tool time does not slow down).
  1.175 a public report for this model: 15-20% more time per call (Kaggle discussion 751596).
  1.25  our trained adapter v4: median time per task (6 tasks).
  1.29  a public report: about 29% longer per task with a rank-16 adapter on all projections (Kaggle discussion 755677).
Model per run: a run that already ends at the 8-minute cap takes no longer (it does less work); any other run takes
min(480, m x its time).  A resolved run is lost if m x (time of its winning edit) passes 480 s.  Behaviour is otherwise unchanged.
"""
import contextlib, io, json, math, os, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.dirname(os.path.abspath(__file__))
def head(name, marker):
    src = open(os.path.join(HERE, name)).read()
    assert marker in src, (name, marker)
    g = {"__name__": name}; old = sys.argv; sys.argv = [name, ROOT]
    try:
        with contextlib.redirect_stdout(io.StringIO()): exec(compile(src.split(marker)[0], name, "exec"), g)
    finally: sys.argv = old
    return g
B = head("budget_relief_model.py", "\nCONFIGS = ")
T = head("timeout_risk.py", "\nfor lo, sd in ((9.8")
rows, mixes, total_h, C3, nrun, S, S_up, some = (B[k] for k in ("rows", "mixes", "total_h", "C3", "nrun", "S", "S_up", "some"))
posterior, risk, summary, RATIO, N8 = (T[k] for k in ("posterior", "risk", "summary", "RATIO", "N8"))
lb = json.load(open(f"{ROOT}/data/lorabench_gpu/lorabench_summary.json"))
print(f"our speed measurement (data/lorabench_gpu): generation time with a zero-weight adapter / without = {lb['R']['A1']:.3f} (attention only) and {lb['R']['A2']:.3f} (attention + MLP), "
      f"{lb['pairs']['A1']['n_pairs']} request pairs each; server with the LoRA flag but no adapter in the request: {lb['s1_base_vs_a0']['R']:.3f}")
k69 = 0
for line in open(f"{ROOT}/results/scoring_time.jsonl"):
    if line.strip():
        d = json.loads(line)
        if str(d.get("note")).startswith("v69") and d.get("status") == "COMPLETE" and d.get("score") not in (None, ""): k69 += 1
print(f"graded runs used: {len(rows)}; completed leaderboard runs: {N8} at 8 minutes, v15_time10 once, v69 (10 minutes) {k69} time(s)")
MS = (1.12, 1.175, 1.25, 1.29)
print("\n1) solves lost to the slowdown alone (resolved runs whose winning edit would pass the 8-minute cap)")
wins = sorted(round(r["win_t"]) for r in some if r["ok"] and r["win_t"] is not None)
print(f"   winning-edit times of the resolved runs on sometimes-solved tasks (s): {wins}; number of such tasks among the 58: {S:.1f} (at most {S_up:.1f})")
print("   m       resolved runs lost: always-solved / sometimes-solved tasks     loss per leaderboard draw (sometimes-solved tasks only)")
for m in MS:
    lost = {c: sum(1 for r in rows if r["cls"] == c and r["ok"] and r["win_t"] is not None and r["win_t"] * m >= 480.0) for c in C3}
    n_al = sum(1 for r in rows if r["cls"] == "always"); ls = lost["sometimes"] / len(some)
    print(f"   {m:5.3f}   {lost['always']} of {n_al} / {lost['sometimes']} of {sum(1 for r in some if r['ok'])} resolved ({len(some)} runs)                         -{S * ls:.2f} ... -{S_up * ls:.2f}")
print("\n2) total run time for 120 hidden tasks (ratio to the same task mix without an adapter)")
def add_for(m):
    add = {c: 0.0 for c in C3}
    for r in rows:
        if r["budget"] != "time": add[r["cls"]] += min(480.0, r["wall"] * m) - r["wall"]
    return add
ratio = {}
print("   m       V4 mix    mix A     mix B     mix C     largest")
for m in MS:
    rs = {k: total_h(mixes[k], add_for(m)) / total_h(mixes[k]) for k in ("V4", "A", "B", "C")}
    ratio[m] = (rs["C"], max(rs.values()))
    print(f"   {m:5.3f}   x{rs['V4']:.3f}    x{rs['A']:.3f}    x{rs['B']:.3f}    x{rs['C']:.3f}    x{max(rs.values()):.3f}")
print(f"   for comparison (timeout_risk.py): 10 minutes x{RATIO['v69: 10 min'][0]:.3f}-{RATIO['v69: 10 min'][1]:.3f}, 12 minutes x{RATIO['12 min'][0]:.3f}-{RATIO['12 min'][1]:.3f}")
print("\n3) chance that a leaderboard run goes past 12 h (baseline posterior of timeout_risk.py, updated with the v69 completions; run-to-run SD 0.40 h)")
for lo in (9.8, 10.3):
    print(f"   prior for the baseline total: flat from {lo} to 11.8 h")
    for which, idx in (("ratios of mix C", 0), ("largest ratios", 1)):
        xs, w = posterior(lo, 11.8, 0.40, RATIO["v69: 10 min"][idx], k69=k69); q = summary(xs, w)
        cells = "   ".join(f"m {m:5.3f}: {risk(xs, w, ratio[m][idx], 0.40):5.1%} / {risk(xs, w, ratio[m][idx], 0.40, 4):5.1%}" for m in MS)
        print(f"     {which}: baseline median {q[0.5]:.2f} h (90% {q[0.05]:.2f}-{q[0.95]:.2f});  first draw / at least one of four draws:   {cells}")
print("\n4) the same adapter with the time cap cut so that the total stays at the no-adapter level: the cap that keeps the largest ratio at or under 1.00")
def add_cap(m, cap):
    add = {c: 0.0 for c in C3}
    for r in rows: add[r["cls"]] += min(cap, r["wall"] * m) - r["wall"]
    return add
for m in MS:
    best = None
    for cap in range(480, 239, -10):
        if max(total_h(mixes[k], add_cap(m, cap)) / total_h(mixes[k]) for k in ("V4", "A", "B", "C")) <= 1.0: best = cap; break
    lostc = sum(1 for r in some if r["ok"] and r["win_t"] is not None and r["win_t"] * m >= best) if best else None
    al = [r for r in rows if r["cls"] == "always" and r["ok"] and r["win_t"] is not None]; lost_al = sum(1 for r in al if r["win_t"] * m >= best)
    print(f"   m {m:5.3f}: cap {best} s = {best / 60:.1f} min; resolved runs on sometimes-solved tasks lost at that cap: {lostc} of {sum(1 for r in some if r['ok'])}"
          f" = -{S * lostc / len(some):.2f} ... -{S_up * lostc / len(some):.2f} per leaderboard draw; resolved runs on always-solved tasks lost: {lost_al} of {len(al)}")
