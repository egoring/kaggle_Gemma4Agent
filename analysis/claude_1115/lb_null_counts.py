"""How much of the top of the public leaderboard can submission-to-submission variance produce?
Written 2026-11-19.  Input: the public leaderboard CSV of 2026-11-18 (one row per team: best public score, number of submissions).
What-if, not a measurement: suppose every team whose best score is at least 0.15 ran an agent whose every submission is one
draw from Normal(mean, SD) solved tasks out of 58.  Then the expected number of teams whose best draw reaches k tasks is
  sum over teams of 1 - P(one draw < k) ** (number of submissions of that team).
The leaderboard shows floor(k / 58, 2 decimals): 0.20 = 12, 0.22 = 13, 0.24 = 14.
Run:  python3 -I lb_null_counts.py <publb.csv>
"""
import csv, math, sys
def Phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
score_of = {k: math.floor(k / 58 * 100) / 100 for k in range(59)}
k_of = {}
for k, s in score_of.items(): k_of.setdefault(f"{s:.2f}", []).append(k)
rows = []
with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        try: s = float(r["Score"]); n = int(r["SubmissionCount"])
        except Exception: continue
        ks = k_of.get(f"{s:.2f}")
        if not ks: continue
        rows.append((r["TeamName"], max(ks), n))
print(f"teams read: {len(rows)}; total submissions {sum(n for _, _, n in rows)}")
amb = {s: ks for s, ks in k_of.items() if len(ks) > 1 and any(k_ in ks for _, k_, _ in rows)}
print(f"scores that map to more than one task count among those present: {amb}")
typ = [(t, k, n) for t, k, n in rows if k >= 9]
print(f"teams whose best is at least 0.15 (9 tasks): {len(typ)}; their submissions: {sum(n for _, _, n in typ)}; median per team {sorted(n for _, _, n in typ)[len(typ) // 2]}")
obs = {k: sum(1 for _, kk, _ in rows if kk >= k) for k in (12, 13, 14, 15)}
print(f"observed teams with best >= 12 / 13 / 14 / 15 tasks: {obs[12]} / {obs[13]} / {obs[14]} / {obs[15]}   (the one team above 14 was rescored on 2026-11-18 after a metric fix and is now ranked 41st)")
for k in (12, 13, 14):
    ns = sorted(n for _, kk, n in rows if kk == k)
    print(f"   teams whose best is exactly {k}: {len(ns)}; submissions per team: median {ns[len(ns) // 2]}, min {ns[0]}, max {ns[-1]}")
ns_all = sorted(n for _, _, n in typ)
print(f"   all teams at 0.15 or more: submissions per team median {ns_all[len(ns_all) // 2]}, 90th percentile {ns_all[int(.9 * (len(ns_all) - 1))]}")
def expected(mu, sd, k): return sum(1 - Phi((k - 0.5 - mu) / sd) ** n for _, _, n in typ)
print("\nexpected number of teams whose best reaches k, if all those teams drew from the same Normal(mean, SD)")
print("   mean   SD     >=12     >=13     >=14     >=15    note")
for mu, sd, note in ((9.56, 0.73, "our bundle family, 16 draws"), (9.41, 0.94, "our family incl. the draw of 7"), (9.5, 1.2, ""), (9.5, 1.5, "SD another team reports for repeated draws"),
                     (10.5, 0.94, "one task better than ours, our SD"), (10.5, 1.2, ""), (11.5, 0.94, "two tasks better, our SD")):
    print(f"   {mu:5.2f}  {sd:4.2f}  {expected(mu, sd, 12):7.0f}  {expected(mu, sd, 13):7.0f}  {expected(mu, sd, 14):7.1f}  {expected(mu, sd, 15):7.2f}    {note}")
print(f"   observed                {obs[12]:7d}  {obs[13]:7d}  {obs[14] - obs[15]:7d}  {0:7d}    (after the rescoring: nobody above 14)")
print("\nmean a team needs for an even chance of at least one draw of 14, by its number of submissions")
print("   submissions   SD 0.94   SD 1.2   SD 1.5")
def need(n, sd):
    lo, hi = 5.0, 16.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if 1 - Phi((13.5 - mid) / sd) ** n >= 0.5: hi = mid
        else: lo = mid
    return hi
for n in (5, 9, 20, 40, 80):
    print(f"   {n:5d}        {need(n, 0.94):6.2f}   {need(n, 1.2):6.2f}   {need(n, 1.5):6.2f}")
top = sorted(((n, t) for t, k, n in rows if k == 14))
print(f"\nsubmission counts of the {len(top)} teams whose best is 14: {[n for n, _ in top]}")
