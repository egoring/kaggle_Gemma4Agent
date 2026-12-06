"""Tie-break position (tau) from the tracker snapshot: among teams near our score, how many reached their best earlier than a given pick?"""
import json, sys, math, collections
d = json.load(open(sys.argv[1]))
hist, lb = d["history"], d["leaderboard"]
OUR = "17011731"
tasks = lambda s: int(math.ceil(s * 58 - 1e-9))
teams = []
for r in lb:
    tid = str(r["team_id"]); ev = hist.get(tid, [])
    best = r["score"]
    first_best = next((e for e in ev if abs(e["score"] - best) < 1e-9), None)
    t_best = first_best["submitted_at"] if first_best else r["submitted_at"]
    best_is_baseline = bool(first_best and first_best["baseline"])
    t_first = ev[0]["submitted_at"] if ev else r["submitted_at"]
    first_is_baseline = bool(ev and ev[0]["baseline"])
    k0 = ev[0]["submission_count"] if ev else None
    teams.append(dict(tid=tid, rank=r["rank"], best=tasks(best), k=r["submission_count"] or len(ev), t_best=t_best, t_first=t_first,
                      best_is_baseline=best_is_baseline, first_is_baseline=first_is_baseline, k0=k0, last=r["submitted_at"]))
N = len(teams)
print(f"teams {N}; snapshot {d['meta']['updated_at']}")
hist_best = collections.Counter(t["best"] for t in teams)
print("public best (tasks/58) -> teams:", dict(sorted(hist_best.items(), reverse=True)))
cut = int(N * 0.10)
print(f"top 10% = rank <= {cut}; score at that rank: {sorted(teams, key=lambda t: t['rank'])[cut - 1]['best']} tasks")
us = next(t for t in teams if t["tid"] == OUR)
print("us:", {k: us[k] for k in ("rank", "best", "k", "t_best", "t_first")})

picks = {"v10 (10/10)": "2026-10-10T12:48:50Z", "v12 (10/13)": "2026-10-13T09:52:42Z", "a 10/31 pick": "2026-10-31T12:00:00Z"}
print("\nshare of teams whose best public score was first reached BEFORE the pick (central tau), and whose first tracked submission was before it (upper bound):")
print(f"  {'group':22s} {'teams':>6s} | " + " | ".join(f"{k:>22s}" for k in picks))
for name, pred in (("best = 9", lambda t: t["best"] == 9), ("best = 10", lambda t: t["best"] == 10), ("best = 11", lambda t: t["best"] == 11),
                   ("best = 12", lambda t: t["best"] == 12), ("best >= 13", lambda t: t["best"] >= 13), ("best 9..12", lambda t: 9 <= t["best"] <= 12), ("all", lambda t: True)):
    g = [t for t in teams if pred(t) and t["tid"] != OUR]
    cells = []
    for k, ts in picks.items():
        c = sum(t["t_best"] < ts for t in g) / len(g); u = sum(t["t_first"] < ts for t in g) / len(g)
        cells.append(f"{c:6.3f} (upper {u:5.3f})")
    print(f"  {name:22s} {len(g):6d} | " + " | ".join(f"{c:>22s}" for c in cells))

# sanity check of the tie-break reading with the public LB itself: our rank among the 0.17 group
g10 = [t for t in teams if t["best"] == 10]
above = sum(t["best"] > 10 for t in teams)
earlier = sum(t["t_best"] < us["t_best"] for t in g10)
print(f"\ncheck: teams above 10 tasks = {above}; 10-task teams with an earlier best than ours = {earlier}; predicted rank = {above + earlier + 1}; tracker rank = {us['rank']}")

# growth of the field and when teams reached their best
print("\nteams by week of first tracked submission (baseline rows = already present on 10/01):")
wk = collections.Counter()
for t in teams:
    wk["<=10/01 (baseline)" if t["first_is_baseline"] else t["t_first"][:10][:8] + ("0x" if t["t_first"][8:10] < "08" else "1x" if t["t_first"][8:10] < "15" else "2x" if t["t_first"][8:10] < "22" else "3x")] += 1
for k, v in sorted(wk.items()):
    print(f"  {k:22s} {v}")
ks = sorted(t["k"] for t in teams)
q = lambda p: ks[int(p * (len(ks) - 1))]
print(f"\nsubmission counts: median {q(0.5)}, p75 {q(0.75)}, p90 {q(0.9)}, max {ks[-1]}; by public best:")
for b in (8, 9, 10, 11, 12, 13, 14):
    g = sorted(t["k"] for t in teams if t["best"] == b)
    if g: print(f"  best {b:2d}: teams {len(g):4d}, median k {g[len(g) // 2]:3d}, mean k {sum(g) / len(g):5.1f}, k=1 or 2: {sum(x <= 2 for x in g)}")
