"""Final-two choice on a simulated private leaderboard, using the real public leaderboard of 2026-11-18.
Run from the repo root:
  python3 -I analysis/claude_1115/final2_private_1121.py <outbox>/gemma4_notion_20261118/publb_20261118.csv > analysis/claude_1115/final2_private_1121_out.txt
numpy only.  No team name is printed.

Field model.  Team i has a true mean mu_i (tasks of 58) and m_i draws round(N(mu_i, sf)); its public score is the best draw.
m_i is a share (all, three quarters, half) of its submission count.  The distribution of mu on a grid is fitted by EM to
every team's pair (best score, submissions).  Private leaderboard: 62 tasks at the same solve rate; a team's two picks are
two fresh draws and the better one counts (one draw for a team with one submission).
Ties are ordered by submission time: teams ahead of us = teams strictly above + tau x teams tied, tau = share of the tied
teams that are ahead.  tau is read from the public leaderboard itself: inside a score group the order is the time the
score was first reached, and a team with a single submission shows that time (section 1).
Bronze = top 10 %.
Our picks.  The 8-minute family: mean 9.56, SD 0.73 on the 58 public tasks (16 draws).  A v69 run: mean 9.56 + d.
What the model leaves out: a link between the public and the private score of the same run, and bundles whose rank
changes between the public and the private tasks.
"""
import collections, csv, math, sys
import numpy as np

PATH = sys.argv[1]
SEED, N_SIM = 20261121, 3000
PUB_N, PRIV_N = 58, 62
SM, SS = PRIV_N / PUB_N, math.sqrt(PRIV_N / PUB_N)
MU_OURS, SD_OURS = 9.56, 0.73
GRID = np.arange(0.0, 16.01, 0.5)
DS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)
TAU_V10, TAU_V12 = 0.05, 0.10
TAUS_LATE = (0.5, 0.7, 0.9)
erf = np.vectorize(math.erf)
Phi = lambda z: 0.5 * (1.0 + erf(np.asarray(z, dtype=float) / math.sqrt(2.0)))

rows = list(csv.DictReader(open(PATH, encoding="utf-8-sig")))
def tasks(score):
    c = round(float(score) * 100)
    ks = [k for k in range(PUB_N + 1) if math.floor(k * 100 / PUB_N) == c]
    assert len(ks) == 1, (score, ks)
    return ks[0]
for r in rows:
    r["k"] = tasks(r["Score"]); r["n"] = int(r["SubmissionCount"]); r["rank"] = int(r["Rank"])
ours = [r for r in rows if r["TeamName"] == "T1"]; assert len(ours) == 1
field = [r for r in rows if r["TeamName"] != "T1"]
N = len(field); CUT = int(math.floor(0.10 * (N + 1)))
print(f"public leaderboard file: {len(rows)} teams; field without us {N}; bronze = first {CUT} places")
hist = collections.Counter(r["k"] for r in rows)
print("teams by best public score (tasks of 58): " + ", ".join(f"{k}: {hist[k]}" for k in sorted(hist, reverse=True) if k >= 8))
ge = lambda k: sum(v for s, v in hist.items() if s >= k)
k_line = max(k for k in hist if ge(k) >= int(0.10 * len(rows)))
print(f"public line today: top 10 % = {int(0.10 * len(rows))} teams; it falls in the group with {k_line} tasks ({hist[k_line]} teams, {ge(k_line + 1)} teams above it)")

print("\n1) where a submission time stands inside a tie group (public leaderboard, groups in rank order; single-submission teams give dates)")
groups = collections.defaultdict(list)
for r in rows: groups[r["k"]].append(r)
MARKS = (("v10, 10/10", "2026-10-10 12:48"), ("v12, 10/13", "2026-10-13 09:52"), ("10/31", "2026-10-31 17:36"), ("11/08", "2026-11-08 00:53"), ("v69 draw 1, 11/18", "2026-11-18 00:20"))
for k in (11, 10, 9):
    g = sorted(groups[k], key=lambda r: r["rank"]); G = len(g)
    single = [(i, r["LastSubmissionDate"]) for i, r in enumerate(g) if r["n"] == 1]
    inv = sum(1 for a, b_ in zip(single, single[1:]) if b_[1] < a[1])
    cells = []
    for name, d in MARKS:
        lo = max([i for i, x in single if x <= d], default=-1); hi = min([i for i, x in single if x > d], default=G)
        cells.append(f"{name}: {100 * (lo + 1) / G:.0f}-{100 * hi / G:.0f}%")
    print(f"   group of {k} tasks: {G} teams, {len(single)} with one submission, their dates out of order {inv} times; share of the group ahead of a score first reached on  " + ";  ".join(cells))
gi = sorted(groups[ours[0]["k"]], key=lambda r: r["rank"])
pos = [i for i, r in enumerate(gi) if r["TeamName"] == "T1"][0]
print(f"   our own place: {pos + 1} of {len(gi)} in the group of {ours[0]['k']} tasks ({100 * pos / len(gi):.0f}% of the group ahead); we first reached it on 11/08")

b = np.array([r["k"] for r in field]); n = np.array([r["n"] for r in field])
def fit(sf, share):
    m = np.maximum(1, np.ceil(n * share)).astype(int)
    ks = np.arange(-1, PUB_N + 1)
    F = Phi((ks[None, :] + 0.5 - GRID[:, None]) / sf)          # F[j, k + 1] = P(draw <= k | mu_j)
    L = np.clip(F[:, b + 1] ** m[None, :] - F[:, b] ** m[None, :], 1e-300, None)
    w = np.full(len(GRID), 1.0 / len(GRID))
    for _ in range(400):
        r_ = w[:, None] * L; r_ /= r_.sum(axis=0, keepdims=True); w = r_.mean(axis=1)
    mix = (w[:, None] * L).sum(axis=0)
    post = w[:, None] * L / mix[None, :]
    exp_ge = {k: float((w[:, None] * (1.0 - F[:, k][:, None] ** m[None, :])).sum(axis=0).sum()) for k in (11, 12, 13, 14)}
    return post, exp_ge, float(np.log(mix).sum())

def simulate(post, sf, rng):
    cdf = np.cumsum(post, axis=0)
    counts = np.zeros((N_SIM, PRIV_N + 1), dtype=np.int32)
    two = n >= 2
    for s in range(N_SIM):
        j = np.minimum((rng.random(N)[None, :] > cdf).sum(axis=0), len(GRID) - 1)
        mu = GRID[j] * SM
        d1 = np.rint(mu + rng.standard_normal(N) * sf * SS); d2 = np.rint(mu + rng.standard_normal(N) * sf * SS)
        counts[s] = np.bincount(np.clip(np.where(two, np.maximum(d1, d2), d1), 0, PRIV_N).astype(int), minlength=PRIV_N + 1)
    return counts

def ahead(score, counts, tau):
    idx = np.arange(len(score)); s = np.clip(score, 0, PRIV_N)
    return counts.sum(axis=1) - np.cumsum(counts, axis=1)[idx, s] + tau * counts[idx, s]

sd_latent = math.sqrt(SD_OURS ** 2 - 1.0 / 12.0)
print("\n2) simulated private leaderboard and our chance of bronze")
print(f"   tau: v10 {TAU_V10}, v12 {TAU_V12} (section 1).  A v69 run of 11/18 is last in its group today; with two more weeks of arrivals 0.5 ... 0.9 is tried")
SCEN = [(sf, sh) for sf in (0.75, 1.05, 1.5, 1.75, 2.0) for sh in (1.0, 0.75, 0.5)]
RES = []
for sf, sh in SCEN:
    rng = np.random.default_rng(SEED)
    post, exp_ge, ll = fit(sf, sh)
    counts = simulate(post, sf, rng)
    cum_top = np.cumsum(counts[:, ::-1], axis=1)[:, ::-1]                 # teams with a score of at least s
    K = np.array([np.max(np.nonzero(row >= CUT)[0]) for row in cum_top])
    f = np.array([(CUT - (cum_top[i, K[i] + 1] if K[i] < PRIV_N else 0)) / max(1, counts[i, K[i]]) for i in range(N_SIM)])
    z = rng.standard_normal((4, N_SIM))
    draw = lambda mean, zz: np.clip(np.rint(mean * SM + zz * sd_latent * SS), 0, PRIV_N).astype(int)
    a10, a12 = draw(MU_OURS, z[0]), draw(MU_OURS, z[1])
    p10, p12 = ahead(a10, counts, TAU_V10), ahead(a12, counts, TAU_V12)
    bronze = lambda p: float(np.mean(p + 1 <= CUT))
    keep = bronze(np.minimum(p10, p12))
    swap = {tl: [bronze(np.minimum(p10, ahead(draw(MU_OURS + d, z[2]), counts, tl))) for d in DS] for tl in TAUS_LATE}
    both = [bronze(np.minimum(ahead(draw(MU_OURS + d, z[2]), counts, 0.7), ahead(draw(MU_OURS + d, z[3]), counts, 0.7))) for d in DS]
    kc = collections.Counter(K.tolist()); k_mode = kc.most_common(1)[0][0]
    RES.append(dict(sf=sf, sh=sh, keep=keep, swap=swap, both=both, k=k_mode, f=float(np.median(f)), ll=ll))
    print(f"\n   field SD per draw {sf}, draws per team = {sh:.2f} x submissions   (log-likelihood of the fit {ll:.0f})")
    print("      fit, teams with a best public score of at least k: " + ", ".join(f"{k}: model {exp_ge[k]:.0f} / seen {int((b >= k).sum())}" for k in (11, 12, 13, 14)))
    print("      private bronze line (tasks of 62): " + ", ".join(f"{k} in {100 * v / N_SIM:.0f}% of runs" for k, v in sorted(kc.items())) + f"; share of the line's tie group that gets bronze: median {np.median(f):.2f}")
    print(f"      keep v10 + v12: bronze {100 * keep:.1f}%   (v10 alone {100 * bronze(p10):.1f}%)")
    for tl in TAUS_LATE:
        print(f"      v10 + one v69 run, tau {tl}: " + ", ".join(f"d +{d:.2f}: {100 * v:.1f}%" for d, v in zip(DS, swap[tl]) if d in (0.0, 0.5, 1.0, 1.5)))
    print(f"      two v69 runs, tau 0.7 both: " + ", ".join(f"d +{d:.2f}: {100 * v:.1f}%" for d, v in zip(DS, both) if d in (0.0, 0.5, 1.0, 1.5)))
print(f"\n   our family run on the private 62 tasks: " + ", ".join(f"{k}: {100 * np.mean(a10 == k):.0f}%" for k in range(8, 14)))

print(f"\n3) the {len(SCEN)} cases side by side (tau of the v69 run 0.7): bronze with v10 + v12, with v10 + one v69 run, and the smallest d at which the swap is not worse")
print("   field SD  draws   log-lik   line  tie share   keep    d+0.00  d+0.50  d+1.00  d+1.50   swap not worse from")
for r in RES:
    sw = r["swap"][0.7]; be = next((f"d +{d:.2f}" for d, v in zip(DS, sw) if v >= r["keep"] - 1e-9), "above +1.50")
    print(f"   {r['sf']:7.2f}  {r['sh']:5.2f}  {r['ll']:8.0f}  {r['k']:5d}  {r['f']:9.2f}  {100 * r['keep']:5.1f}%  " + "  ".join(f"{100 * sw[DS.index(d)]:5.1f}%" for d in (0.0, 0.5, 1.0, 1.5)) + f"   {be}")
def summary(name, sel):
    av = lambda key: sum(key(r) for r in sel) / len(sel)
    print(f"   {name} ({len(sel)} cases): keep {100 * av(lambda r: r['keep']):.1f}% (from {100 * min(r['keep'] for r in sel):.1f} to {100 * max(r['keep'] for r in sel):.1f}%); swap " + ", ".join(f"d +{d:.2f}: {100 * av(lambda r: r['swap'][0.7][DS.index(d)]):.1f}%" for d in DS))
    print(f"      with tau 0.5: " + ", ".join(f"d +{d:.2f}: {100 * av(lambda r: r['swap'][0.5][DS.index(d)]):.1f}%" for d in (0.0, 0.5, 1.0)) + "; with tau 0.9: " + ", ".join(f"d +{d:.2f}: {100 * av(lambda r: r['swap'][0.9][DS.index(d)]):.1f}%" for d in (0.0, 0.5, 1.0)) + f"; swap at d +1.00 from {100 * min(r['swap'][0.7][4] for r in sel):.1f} to {100 * max(r['swap'][0.7][4] for r in sel):.1f}%")
    print(f"      two v69 runs (tau 0.7): " + ", ".join(f"d +{d:.2f}: {100 * av(lambda r: r['both'][DS.index(d)]):.1f}%" for d in (0.0, 0.5, 1.0)) + f"; line at 11 in {sum(1 for r in sel if r['k'] == 11)} cases, at 12 in {sum(1 for r in sel if r['k'] == 12)}, at 13 in {sum(1 for r in sel if r['k'] == 13)}")
    return av
ALL = RES; BEST = [r for r in RES if r["sf"] >= 1.5]
avg = summary("plain average of all cases", ALL)
avg_best = summary("plain average of the cases with a field SD of 1.5 or more (the better fits)", BEST)

print("\n4) v69 after draws of 10 and 11: rules for the swap, value = plain average of the cases (tau 0.7), time-outs left out")
def pmf(mu, sd):
    s = math.sqrt(sd * sd - 1.0 / 12.0); P1 = lambda zz: 0.5 * (1.0 + math.erf(zz / math.sqrt(2.0)))
    p = {k: P1((k + 0.5 - mu) / s) - P1((k - 0.5 - mu) / s) for k in range(0, 30)}
    t = sum(p.values()); return {k: v / t for k, v in p.items()}
like = []; p21 = []; p20 = []
for d in DS:
    p = pmf(MU_OURS + d, SD_OURS)
    like.append(p[10] * p[11])
    p21.append(sum(p[a] * p[c] for a in p for c in p if a + c >= 21)); p20.append(sum(p[a] * p[c] for a in p for c in p if a + c >= 20))
print("   true d:                               " + "  ".join(f"+{d:.2f}" for d in DS))
print("   next two draws add up to 21 or more:  " + "  ".join(f"{100 * v:4.0f}%" for v in p21))
print("   next two draws add up to 20 or more:  " + "  ".join(f"{100 * v:4.0f}%" for v in p20))
PRIORS = (("every d on the grid equally likely before the two draws", [1.0] * len(DS)), ("prior centred on +0.30 (SD 0.35), my budget model", [math.exp(-(d - 0.30) ** 2 / (2 * 0.35 ** 2)) for d in DS]))
for set_name, av in (("all cases", avg), ("cases with a field SD of 1.5 or more", avg_best)):
    keep_avg = av(lambda r: r["keep"]); swap_avg = [av(lambda r: r["swap"][0.7][i]) for i in range(len(DS))]
    for name, prior in PRIORS:
        w = [a * c for a, c in zip(prior, like)]; t = sum(w); w = [x / t for x in w]
        mean_d = sum(d * x for d, x in zip(DS, w)); p1 = sum(x for d, x in zip(DS, w) if d >= 1.0)
        now = sum(x * s_ for x, s_ in zip(w, swap_avg))
        r42 = sum(x * (q * s_ + (1 - q) * keep_avg) for x, q, s_ in zip(w, p21, swap_avg)); r41 = sum(x * (q * s_ + (1 - q) * keep_avg) for x, q, s_ in zip(w, p20, swap_avg))
        print(f"   {set_name}; {name}: mean of d after 10 and 11 is +{mean_d:.2f}, P(d >= 1) {100 * p1:.0f}%")
        print(f"      bronze: never swap {100 * keep_avg:.1f}%, swap today {100 * now:.1f}%, swap if the four add up to 42 {100 * r42:.1f}%, swap if they add up to 41 {100 * r41:.1f}%")

print("\n5) from the present state (two draws, sum 21): the 4-draw rule (sum 42) against an 8-draw rule (sum 83, mean 10.4)")
def sum_of(p, k):
    out = {0: 1.0}
    for _ in range(k):
        nxt = collections.defaultdict(float)
        for a, pa in out.items():
            for c, pc in p.items(): nxt[a + c] += pa * pc
        out = dict(nxt)
    return out
P42 = []; P83 = []; PSEQ = []; SLOTS = []
for d in DS:
    p = pmf(MU_OURS + d, SD_OURS); s2 = sum_of(p, 2); s4 = sum_of(p, 4); s6 = sum_of(p, 6)
    P42.append(sum(v for k, v in s2.items() if 21 + k >= 42))
    P83.append(sum(v for k, v in s6.items() if 21 + k >= 83))
    PSEQ.append(sum(v2 * sum(v4 for k4, v4 in s4.items() if 21 + k2 + k4 >= 83) for k2, v2 in s2.items() if 21 + k2 >= 41))
    SLOTS.append(2 + 4 * sum(v for k, v in s2.items() if 21 + k >= 41))
print("   true d:                                                        " + "  ".join(f"+{d:.2f}" for d in DS))
print("   four draws reach 42:                                           " + "  ".join(f"{100 * v:4.0f}%" for v in P42))
print("   eight draws reach 83:                                          " + "  ".join(f"{100 * v:4.0f}%" for v in P83))
print("   eight reach 83, draws 5-8 made only if the first four reach 41: " + "  ".join(f"{100 * v:4.0f}%" for v in PSEQ))
print("   slots that last rule uses from now on, on average:             " + "  ".join(f"{v:5.1f}" for v in SLOTS))
for set_name, av in (("all cases", avg), ("cases with a field SD of 1.5 or more", avg_best)):
    keep_avg = av(lambda r: r["keep"]); swap_avg = [av(lambda r: r["swap"][0.7][i]) for i in range(len(DS))]
    for name, prior in PRIORS:
        w = [a * c for a, c in zip(prior, like)]; t = sum(w); w = [x / t for x in w]
        val = lambda P: sum(x * (q * s_ + (1 - q) * keep_avg) for x, q, s_ in zip(w, P, swap_avg))
        wrong = lambda P: sum(x * q for x, q, d in zip(w, P, DS) if d <= 0.25) / max(1e-12, sum(x * q for x, q in zip(w, P)))
        print(f"   {set_name}; {name}: bronze with the 4-draw rule {100 * val(P42):.1f}%, with the 8-draw rule {100 * val(PSEQ):.1f}% (never swap {100 * keep_avg:.1f}%); when the rule says swap, d is +0.25 or less in {100 * wrong(P42):.0f}% (4 draws) and {100 * wrong(PSEQ):.0f}% (8 draws) of the cases")
print("   mean of d once the four draws are in, by their sum (prior centred on +0.30; in brackets: every d equally likely): " + ", ".join(
    f"{t_}: +{sum(d * x for d, x in zip(DS, w_)) / sum(w_):.2f} (+{sum(d * x for d, x in zip(DS, u_)) / sum(u_):.2f})"
    for t_ in (39, 40, 41, 42, 43, 44)
    for w_, u_ in [([PRIORS[1][1][i] * sum_of(pmf(MU_OURS + d, SD_OURS), 4).get(t_, 0.0) for i, d in enumerate(DS)], [sum_of(pmf(MU_OURS + d, SD_OURS), 4).get(t_, 0.0) for d in DS])]))
