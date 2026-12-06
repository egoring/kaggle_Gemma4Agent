#!/usr/bin/env python3
"""Re-measuring v46_argguard on the leaderboard: what the proposed rule can and cannot decide.  Written 2026-11-26.

Proposal under review (team, 11/26 09:50): submit the v46 zip three more times; if the four draws (the 11 of 11/08 and
the three new ones) add to 42 or more, discuss v46 as a final pick.  The pick itself would be the run of 11/08
(submission 58109935, public 11), because a re-draw stands at the back of its tie group.

Run from the repository root (numpy only; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/v46_remeasure_check_1126.py <public leaderboard csv> [--v46-new 10,11,9] > analysis/claude_1115/v46_remeasure_check_1126_out.txt
  <public leaderboard csv>  the file final_pick_check.py takes; our row is the one named T1
  --v46-new   tasks solved (of 58) by re-draws of the v46 zip, in the order submitted (section 5 then uses them)

Same field model, seed and leaderboard file as final_pick_check.py and v9_pick_check_1125.py.  Nothing is written.

Typed in (not read from a file):
  A  our family: mean 9.56, SD 0.73.  v46 run 1 scored 11; its second run (0.03) was ruled out afterwards.
     v54 (v36 + the same two prompt lines) scored 9.
  B  what the two lines aim at: write/edit calls rejected because an argument is lost.  From the GPU traces
     (trace_checks3.py, re-run 2026-11-26 on 205 graded single-agent runs): runs with a chain of 3 or more rejected
     calls solved 9 of 15, the same tasks' other runs predict 10.0; runs with 1 or 2 rejected calls 7 of 17, predicted 6.6.
     Together 0.6 run short in 205 runs = 0.17 task of 58 per draw if every rejection were removed.
     trace_checks2.py (11/15): rejected steps are 3.7% of all agent time.  Whether v46 removes them was never measured.
     Bundles that did remove them: v18 (none left) scored 9, v14 (22 -> 4 in the same GPU session) scored 10.
     The shortfall of 0.6 run has an SD of about 1.2 runs (only the tasks that are solved sometimes can move), so
     removing every rejection is worth +0.17 task with an SE of 0.34.
  C  beliefs about the true effect d of v46 used below (judgement, stated so that they can be argued with):
     'traces'     N(+0.17, 0.35): input B, as if v46 removed every rejection (the belief the check of section 5 uses)
     'skeptical'  N(+0.10, 0.20): input B with the leaderboard draws of v18, v14 and v54 counted in
     'generous'   N(+0.30, 0.35): the prior used for the budget bundles
"""
import argparse
import contextlib
import importlib.util
import io
import math
import os

ap = argparse.ArgumentParser()
ap.add_argument("csv")
ap.add_argument("--v46-new", default="")
args = ap.parse_args()
NEW = [int(x) for x in args.v46_new.split(",") if x.strip()]

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("f2sel", os.path.join(HERE, "final2_selected_1123.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)
with contextlib.redirect_stdout(io.StringIO()):
    g = F.load(args.csv)
np = g["np"]
fit, simulate, ahead = g["fit"], g["simulate"], g["ahead"]
SEED, N_SIM, CUT, SM, SS, PRIV_N = (g[k] for k in ("SEED", "N_SIM", "CUT", "SM", "SS", "PRIV_N"))
MU, SD = g["MU_OURS"], g["SD_OURS"]
rows, groups = g["rows"], g["groups"]


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------------------------------------------------------------- 1
CAND = (("v10", "v10_temp10 of 10/10", "2026-10-10 12:48"), ("v12", "v12_noscratch of 10/13", "2026-10-13 09:52"),
        ("v46", "v46_argguard run 1 of 11/08", "2026-11-08 00:53"))
TAU = {}
for key, label, when in CAND:
    mids = {}
    for k in (11, 10):
        grp = sorted(groups[k], key=lambda r: r["rank"])
        single = [(i, r["LastSubmissionDate"]) for i, r in enumerate(grp) if r["n"] == 1]
        lo = max([i for i, x in single if x <= when], default=-1) + 1
        hi = min([i for i, x in single if x > when], default=len(grp))
        mids[k] = (lo + hi) / (2 * len(grp))
    TAU[key] = round((mids[11] + mids[10]) / 2, 2)
print(f"1) tie places (rule of final_pick_check.py, {len(rows)} teams): " + ", ".join(f"{k} {v:.2f}" for k, v in TAU.items()))

CACHE = []
for sf, sh in F.SCEN:
    rng = np.random.default_rng(SEED)
    post, _, ll = fit(sf, sh)
    counts = simulate(post, sf, rng)
    CACHE.append((counts, rng.standard_normal((4, N_SIM))))
BEST = [i for i, (sf, sh) in enumerate(F.SCEN) if sf >= 1.5]


def draw(pick, zz):
    tau, mean, sd = pick
    return np.clip(np.rint(mean * SM + zz * math.sqrt(sd ** 2 - 1.0 / 12.0) * SS), 0, PRIV_N).astype(int)


def bronze(a, b):
    vals = []
    for counts, z in CACHE:
        p = np.minimum(ahead(draw(a, z[0]), counts, a[0]), ahead(draw(b, z[1]), counts, b[0]))
        vals.append(float(np.mean(p + 1 <= CUT)))
    return np.array([100 * sum(vals) / 15, 100 * sum(vals[i] for i in BEST) / len(BEST)])


# ---------------------------------------------------------------- 2
XG = np.arange(-1.0, 2.51, 0.25)
RHOS = (0.0, 0.1, 0.2)
KEEP, CURVE, BE = {}, {}, {}
print("\n2) v12 replaced by v46 run 1 whose file has the true effect d: bronze chance, 15 cases / 9 cases")
print("   (rho = share of a run's deviation common to its public and private half; v46 run 1 scored 11, v10 and v12 scored 10)")
print("   rho    keep v10 + v12     " + "  ".join(f"   d {d:+.2f}   " for d in (0.0, 0.25, 0.5, 0.75, 1.0)) + "   not worse than keeping from d =")
for rho in RHOS:
    a = (TAU["v10"], MU + rho * (10 - MU), SD)
    KEEP[rho] = bronze(a, (TAU["v12"], MU + rho * (10 - MU), SD))
    CURVE[rho] = np.array([bronze(a, (TAU["v46"], MU + x + rho * (11 - MU - x), SD)) for x in XG])
    be = []
    for i in (0, 1):
        col = CURVE[rho][:, i] - KEEP[rho][i]
        j = next(k for k in range(1, len(XG)) if col[k] >= 0)
        be.append(XG[j - 1] + 0.25 * (0 - col[j - 1]) / (col[j] - col[j - 1]))
    BE[rho] = be
    cells = "  ".join(f"{CURVE[rho][list(XG).index(d)][0]:5.1f} / {CURVE[rho][list(XG).index(d)][1]:5.1f}" for d in (0.0, 0.25, 0.5, 0.75, 1.0))
    print(f"   {rho:4.2f}   {KEEP[rho][0]:5.1f} / {KEEP[rho][1]:5.1f}      {cells}     {be[0]:+.2f} / {be[1]:+.2f}")
print("   with no effect the swap costs " + " ; ".join(f"rho {rho}: {CURVE[rho][list(XG).index(0.0)][0] - KEEP[rho][0]:+.1f} / {CURVE[rho][list(XG).index(0.0)][1] - KEEP[rho][1]:+.1f}" for rho in RHOS) + " points")

# ---------------------------------------------------------------- 3
S1 = math.sqrt(SD ** 2 - 1.0 / 12.0)


def pmf(mu):
    return {k: Phi((k + 0.5 - mu) / S1) - Phi((k - 0.5 - mu) / S1) for k in range(0, 31)}


def sum3(d):
    p = pmf(MU + d)
    cur = dict(p)
    for _ in range(2):
        nxt = {}
        for a_, pa in cur.items():
            for b_, pb in p.items():
                nxt[a_ + b_] = nxt.get(a_ + b_, 0.0) + pa * pb
        cur = nxt
    return cur


print("\n3) the proposed rule: three more draws, pass if the four add to 42 or more, i.e. the three new ones add to 31 or more")
print("   true effect d:        " + "  ".join(f"{d:+.2f}" for d in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)))
print("   passes:               " + "  ".join(f"{100 * sum(v for k, v in sum3(d).items() if k >= 31):4.1f}%" for d in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)))
P11 = 1 - Phi((10.5 - MU) / S1)
print(f"   the 11 of 11/08 is the highest of the eleven leaderboard draws of our prompt-line bundles (v12, v14, v18, v31, v32, v40, v46, v54, v55, v59, v60);")
print(f"   a no-effect bundle scores 11 or more with chance {100 * P11:.1f}%, so at least one of eleven does with chance {100 * (1 - (1 - P11) ** 11):.0f}%")

# ---------------------------------------------------------------- 4
DG = np.arange(-1.0, 2.5001, 0.01)
PRIORS = (("traces     N(+0.17, 0.35)", 0.17, 0.35), ("skeptical  N(+0.10, 0.20)", 0.10, 0.20), ("generous   N(+0.30, 0.35)", 0.30, 0.35))
S3 = {round(float(d), 2): sum3(float(d)) for d in DG}


def gain_curve(rho):
    return np.stack([np.interp(DG, XG, CURVE[rho][:, i]) - KEEP[rho][i] for i in (0, 1)], axis=1)      # [d, case set]


print("\n4) what the rule would do under three beliefs about d (points of bronze chance, 15 cases / 9 cases)")
print("   belief                      rho   P(d >= break-even)   swap today     rule passes   d >= break-even given a pass   if a pass meant a swap   decided by the posterior instead: needs new sum >=, chance, gain")
RES = {}
for name, m0, s0 in PRIORS:
    w = np.exp(-0.5 * ((DG - m0) / s0) ** 2)
    w /= w.sum()
    for rho in (0.0, 0.1):
        G = gain_curve(rho)
        be = max(BE[rho])
        today = (w[:, None] * G).sum(axis=0)
        ppass = np.array([sum(v for k, v in S3[round(float(d), 2)].items() if k >= 31) for d in DG])
        p_rule = float((w * ppass).sum())
        p_good = float((w * ppass * (DG >= be)).sum()) / p_rule
        auto = (w[:, None] * ppass[:, None] * G).sum(axis=0)
        # Bayes: for each possible sum of the three new draws, posterior over d and the expected gain of the swap
        need, p_sup, voi = None, 0.0, np.zeros(2)
        for s in range(15, 46):
            lik = np.array([S3[round(float(d), 2)].get(s, 0.0) for d in DG])
            ps = float((w * lik).sum())
            if ps <= 0:
                continue
            e = (w[:, None] * lik[:, None] * G).sum(axis=0) / ps
            if e[0] > 0 and e[1] > 0:
                need = s if need is None else min(need, s)
                p_sup += ps
            voi += ps * np.maximum(e, 0.0)
        RES[(name, rho)] = need
        print(f"   {name}   {rho:3.1f}   {100 * float(w[DG >= be].sum()):10.1f}%        {today[0]:+5.1f} / {today[1]:+5.1f}    {100 * p_rule:6.1f}%        {100 * p_good:10.1f}%             {auto[0]:+5.2f} / {auto[1]:+5.2f}          "
              f"{need if need is not None else 'never'}, {100 * p_sup:4.1f}%, {voi[0]:+4.2f} / {voi[1]:+4.2f}")
print("   'if a pass meant a swap' = expected change of the bronze chance when every pass of the rule is followed by the swap")
print("   'decided by the posterior' = the swap is made only when it is ahead in both case sets after the three draws; the gain is the expected rise over keeping")
print("   for comparison, three re-draws of v12 or v9 were worth at most +1.4 / +1.0 (v9_pick_check_1125.py section 7)")

# ---------------------------------------------------------------- 5
print("\n5) check with the re-draws given (written 2026-11-26, before any re-draw of v46)")
if not NEW:
    print("   no re-draws given yet.  The check uses the 'traces' belief.  Smallest sum of three new draws for which the swap is ahead in both case sets:")
    for name, m0, s0 in PRIORS:
        print(f"      {name}: rho 0 -> {RES[(name, 0.0)]}, rho 0.1 -> {RES[(name, 0.1)]}")
    print("   the three new draws of a no-effect bundle add to 28.7 on average (SD 1.25)")
else:
    ok = True
    for j, (name, m0, s0) in enumerate(PRIORS):
        w = np.exp(-0.5 * ((DG - m0) / s0) ** 2)
        lik = np.ones(len(DG))
        for x in NEW:
            lik = lik * np.array([Phi((x + 0.5 - MU - d) / S1) - Phi((x - 0.5 - MU - d) / S1) for d in DG])
        post = w * lik
        post /= post.sum()
        for rho in (0.0, 0.1):
            e = (post[:, None] * gain_curve(rho)).sum(axis=0)
            if j == 0:
                ok = ok and e[0] > 0 and e[1] > 0
            print(f"   {name}, rho {rho}: d after the draws {float((post * DG).sum()):+.2f}; swap minus keep {e[0]:+5.1f} / {e[1]:+5.1f}" + ("" if j == 0 else "   (shown only)"))
    print(f"   re-draws {NEW}, sum {sum(NEW)} (the 11 of 11/08 is not counted: it is the draw v46 was picked for)")
    print("   the swap is supported only if it is ahead under the 'traces' belief for rho 0 and 0.1 in both case sets -> " + ("supported" if ok else "not supported: v10 + v12 stays"))
print("   (the choice itself is the user's)")

# ---------------------------------------------------------------- 6
NEED = 33
print(f"\n6) the same test with an early stop: the swap needs the three new draws to add to {NEED}; stop as soon as that is out of reach")
print(f"   stop after the first new draw if it is 10 or less (the other two would have to add to {NEED - 10} or more), after the second if the two add to {NEED - 13} or less")
print("   true effect d   ends after 1   after 2   uses 3   slots used on average   reaches the sum   reaches it without the early stop")


def early(d):
    p = pmf(MU + d)
    e1 = sum(v for k, v in p.items() if k <= 10)
    e2 = hit = 0.0
    for a_, pa in p.items():
        if a_ <= 10:
            continue
        for b_, pb in p.items():
            if a_ + b_ <= NEED - 13:
                e2 += pa * pb
            else:
                hit += pa * pb * sum(v for k, v in p.items() if a_ + b_ + k >= NEED)
    e3 = 1 - e1 - e2
    full = sum(v for k, v in sum3(d).items() if k >= NEED)
    return e1, e2, e3, 1 * e1 + 2 * e2 + 3 * e3, hit, full


for d in (0.0, 0.17, 0.5, 1.0):
    e1, e2, e3, n, hit, full = early(d)
    print(f"      {d:+.2f}        {100 * e1:6.1f}%    {100 * e2:5.1f}%   {100 * e3:5.1f}%        {n:4.2f}                {100 * hit:5.1f}%            {100 * full:5.1f}%")
for name, m0, s0 in PRIORS:
    grid = [m0 + s0 * (-3 + 0.1 * i) for i in range(61)]
    w = [math.exp(-0.5 * ((x - m0) / s0) ** 2) for x in grid]
    tot = sum(w)
    r = [early(x) for x in grid]
    print(f"   belief {name}: slots used on average {sum(wi * ri[3] for wi, ri in zip(w, r)) / tot:4.2f}; reaches the sum {100 * sum(wi * ri[4] for wi, ri in zip(w, r)) / tot:4.1f}% (without the early stop {100 * sum(wi * ri[5] for wi, ri in zip(w, r)) / tot:4.1f}%)")
print("   a run ruled out afterwards (output far below the usual size) is not a draw: the same zip is submitted again")
