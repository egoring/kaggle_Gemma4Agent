#!/usr/bin/env python3
"""The proposal of 2026-11-26 noon: submit v78 (v10 + the LoRA v7 adapter, zip sha c3e67d79) unchanged once v74 run 1 has
finished, cancel the v46 / v12 / v9 re-draws, and, if v78 goes into the final two, pick v10 + v78.
Three questions: how likely is the run to pass the 12 hours, what is one leaderboard draw of v78 worth, and what does it
cost to put v78 among the final two.

Run from the repository root (numpy only; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/v78_submit_check_1126.py <public leaderboard csv> > analysis/claude_1115/v78_submit_check_1126_out.txt

Uses the field model of final2_private_1121.py through final2_selected_1123.py, same seed.  Reads nothing else.  Writes nothing.

Typed in (not read from a file):
  A  total-time ratios of a 120-task run against the 8-minute base, from the model of adapter_time_cost.py as the reviewer's
     audit of 11/25 lists them (outbox gemma4_reject_audit_1125/group4.md, section 3-4): 10 minutes (v15, v69) 1.049 to 1.059,
     12 minutes (v76) 1.085 to 1.101, 10 minutes + 34 calls (v74) 1.125 to 1.127; a slowdown m of every step gives
     m 1.12 -> 1.085, m 1.181 -> 1.124, m 1.251 -> 1.165 (tasks that end at the time limit do not get longer)
  B  completed runs: 8-minute bundles 20, v15 1, v69 4 of 4, v76 1; v74 run 1 still running on 11/26 11:59 KST
     (submitted 11/25 00:29 UTC; read on the Kaggle submissions page)
  C  the GPU check of v78 (results/lora_v7_verify_run2): time ratio 1.135 on 11 pairs = tokens 0.929 x time per token 1.221;
     v10 against v10 reaches a time ratio of 1.15 in 13.8% of pairs (process_recheck_1126.py, section 5)
  D  the run time of the 8-minute base on the scorer is not observed.  Values in use: 9.16 h (work log line 2888),
     9.36 to 9.63 h (local extrapolations, work log lines 542 to 545), 9.8 to 11.8 h and 10.3 to 11.8 h (timeout_risk.py and
     the audit), 10.1 to 10.6 h (lora_v7_cost_check_1126.py: shortest submit-to-score time minus validation)
  E  beliefs about the true effect d of the v78 file (tasks of 58 against our family mean): see BELIEFS below
"""
import contextlib
import importlib.util
import io
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("f2sel", os.path.join(HERE, "final2_selected_1123.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)
with contextlib.redirect_stdout(io.StringIO()):
    g = F.load(sys.argv[1])
np = g["np"]
fit, simulate, ahead = g["fit"], g["simulate"], g["ahead"]
SEED, N_SIM, CUT, SM, SS, PRIV_N = (g[k] for k in ("SEED", "N_SIM", "CUT", "SM", "SS", "PRIV_N"))
MU, SD = g["MU_OURS"], g["SD_OURS"]


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------------------------------------------------------------- 1
print("1) the 12 hours.  Model of timeout_risk.py: the base run takes B hours (uniform prior), a bundle takes ratio x B,")
print("   run-to-run SD 0.40 h, every completed run multiplies the prior by its chance of finishing (inputs A, B)")
DONE = [(1.0, 20), (1.054, 5), (1.093, 1)]          # 8-minute x20, v15 + v69 x4, v76
R74 = 1.126
m_pts, t_pts = (1.0, 1.12, 1.181, 1.251), (1.0, 1.085, 1.124, 1.165)


def total_ratio(m):
    return float(np.interp(m, m_pts, t_pts))


V78 = (("1.135 as a slowdown of every step (tokens 0.929 x time per token 1.221), after the time limits", total_ratio(1.135)),
       ("1.135 taken as the ratio of the whole run (the proposal's reading)", 1.135),
       ("time per token 1.221 without the token saving, after the time limits", total_ratio(1.221)))
SDR = 0.40


def post_B(lo, hi, extra=()):
    Bs = np.arange(lo, hi + 1e-9, 0.01)
    w = np.ones_like(Bs)
    for r, n in DONE:
        w *= np.array([Phi((12 - r * b) / SDR) for b in Bs]) ** n
    for r, done in extra:
        p = np.array([Phi((12 - r * b) / SDR) for b in Bs])
        w *= p if done else (1 - p)
    return Bs, w / w.sum()


def p_over(Bs, w, r):
    return float((w * np.array([1 - Phi((12 - r * b) / SDR) for b in Bs])).sum())


print("   the ratio of v78 is not one number:")
for name, r in V78:
    print(f"      x{r:5.3f}   {name}")
print(f"   chance that the run passes 12 hours (v74 = x{R74})")
print("   prior for B         B after the completed runs   v74 itself    v78 x%.3f: now / if v74 finishes / if v74 times out      v78 x%.3f: now / finishes / times out      v78 x%.3f: now / finishes / times out"
      % tuple(r for _, r in V78))
for lo, hi in ((9.0, 11.8), (9.8, 11.8), (10.3, 11.8)):
    Bs, w = post_B(lo, hi)
    Bs1, w1 = post_B(lo, hi, ((R74, True),))
    Bs0, w0 = post_B(lo, hi, ((R74, False),))
    cells = []
    for _, r in V78:
        cells.append(f"{100 * p_over(Bs, w, r):5.1f}% / {100 * p_over(Bs1, w1, r):5.1f}% / {100 * p_over(Bs0, w0, r):5.1f}%")
    print(f"   {lo:4.1f} to {hi:4.1f} h      mean {float((Bs * w).sum()):5.2f} h                 {100 * p_over(Bs, w, R74):5.1f}%        " + "                      ".join(cells))
print("   fixed B, no prior:  " + "; ".join(f"B {b:5.2f} h: " + " / ".join(f"{100 * (1 - Phi((12 - r * b) / SDR)):4.1f}%" for _, r in V78) for b in (9.16, 9.63, 10.2, 10.6)))
print("   -> 'a margin of 1.6 h' holds only for B = 9.16 h, the lowest value in use (input D); with the audit's own priors the chance is in the table")
print("   -> v74 finishing lowers the chance for v78 but does not remove it; v74 timing out makes a timeout of v78 likely")

# ---------------------------------------------------------------- 2
CACHE = []
for sf, sh in F.SCEN:
    rng = np.random.default_rng(SEED)
    post, exp_ge, ll = fit(sf, sh)
    counts = simulate(post, sf, rng)
    CACHE.append((counts, rng.standard_normal((4, N_SIM))))
BEST = [i for i, (sf, sh) in enumerate(F.SCEN) if sf >= 1.5]


def draw(pick, zz):
    tau, mean, sd = pick
    return np.clip(np.rint(mean * SM + zz * math.sqrt(sd ** 2 - 1.0 / 12.0) * SS), 0, PRIV_N).astype(int)


def bronze(a, b=None):
    vals = []
    for counts, z in CACHE:
        p = ahead(draw(a, z[0]), counts, a[0])
        if b is not None:
            p = np.minimum(p, ahead(draw(b, z[1]), counts, b[0]))
        vals.append(100 * float(np.mean(p + 1 <= CUT)))
    return np.array([sum(vals) / 15, sum(vals[i] for i in BEST) / len(BEST)])


TAU = {"v10": 0.06, "v12": 0.09, "new": 1.00}
XG = np.arange(-1.5, 4.01, 0.25)
RHOS = (0.0, 0.1)
KEEP, CURVE = {}, {}
for rho in RHOS:
    a = (TAU["v10"], MU + rho * (10 - MU), SD)                       # v10 and v12 both scored 10 on the public half
    KEEP[rho] = bronze(a, (TAU["v12"], MU + rho * (10 - MU), SD))
    CURVE[rho] = np.array([bronze(a, (TAU["new"], MU + x, SD)) for x in XG])      # second pick with private mean MU + x

print("\n2) v78 among the final two: v10 + v78 against keeping v10 + v12 (bronze chance, 15 cases / 9 cases; rho 0)")
print(f"   keep v10 + v12: {KEEP[0.0][0]:.1f} / {KEEP[0.0][1]:.1f}")
print("   true effect d of the v78 file:   " + "   ".join(f"{d:+.1f}" for d in (-0.5, 0.0, 0.5, 1.0, 1.5, 2.0)))
row = [CURVE[0.0][list(np.round(XG, 2)).index(d)] for d in (-0.5, 0.0, 0.5, 1.0, 1.5, 2.0)]
print("   v10 + v78, 15 cases:             " + "   ".join(f"{v[0]:4.1f}" for v in row))
print("   v10 + v78,  9 cases:             " + "   ".join(f"{v[1]:4.1f}" for v in row))
print("   minus keep:                      " + "   ".join(f"{v[0] - KEEP[0.0][0]:+5.1f}/{v[1] - KEEP[0.0][1]:+5.1f}" for v in row))
be = []
for i in (0, 1):
    col = CURVE[0.0][:, i] - KEEP[0.0][i]
    j = next(k for k in range(1, len(XG)) if col[k] >= 0)
    be.append(XG[j - 1] + 0.25 * (0 - col[j - 1]) / (col[j] - col[j - 1]))
print(f"   v78 in place of v12 is not worse from d = {be[0]:+.2f} / {be[1]:+.2f}")

# ---------------------------------------------------------------- 3
DG = np.arange(-2.5, 4.501, 0.05)


def norm(mu, s):
    w = np.exp(-0.5 * ((DG - mu) / s) ** 2)
    return w / w.sum()


BELIEFS = (
    ("pieces: edit gain +0.17 less the time loss, N(-0.2, 0.4)", norm(-0.2, 0.4)),
    ("no change expected, N(0, 0.4)", norm(0.0, 0.4)),
    ("optimist: training is what works, N(+0.5, 0.8)", norm(0.5, 0.8)),
    ("big jump with chance 5%: 0.95 N(-0.2, 0.4) + 0.05 N(+1.5, 0.5)", 0.95 * norm(-0.2, 0.4) + 0.05 * norm(1.5, 0.5)),
    ("big jump with chance 15%: 0.85 N(-0.2, 0.4) + 0.15 N(+1.5, 0.5)", 0.85 * norm(-0.2, 0.4) + 0.15 * norm(1.5, 0.5)),
)
S1 = math.sqrt(SD ** 2 - 1.0 / 12.0)
XS = list(range(5, 18))
LIK = np.array([[Phi((x + 0.5 - MU - d) / S1) - Phi((x - 0.5 - MU - d) / S1) for d in DG] for x in XS])       # [x, d]


def gain_given(x, w, rho):
    """Expected change of the bronze chance when the v78 run that scored x replaces v12 (posterior of d after that one draw)."""
    post = w * LIK[XS.index(x)]
    post = post / post.sum()
    d_eff = (1 - rho) * DG + rho * (x - MU)
    return np.array([float((post * (np.interp(d_eff, XG, CURVE[rho][:, i]) - KEEP[rho][i])).sum()) for i in (0, 1)])


print("\n3) one leaderboard draw of v78, then decide (tie place 1.00; draw SD 0.73; swap only if ahead in both case sets)")
print("   belief about d                                                     P(d >= break-even)   v78 in without a draw      rho   first draw needed   chance of it   expected gain of 'draw, then decide'")
NEED = {}
for name, w in BELIEFS:
    blind = np.array([float((w * (np.interp(DG, XG, CURVE[0.0][:, i]) - KEEP[0.0][i])).sum()) for i in (0, 1)])
    for rho in RHOS:
        px = LIK @ w                                                # predictive chance of each score
        gains = {x: gain_given(x, w, rho) for x in XS}
        need = next((x for x in XS if all(min(gains[y]) > 0 for y in XS if y >= x)), None)
        p_need = float(sum(px[XS.index(x)] for x in XS if need is not None and x >= need))
        voi = sum(px[XS.index(x)] * gains[x] for x in XS if need is not None and x >= need) if need is not None else np.zeros(2)
        NEED[(name, rho)] = need
        head = f"   {name:66s}   {100 * float(w[DG >= max(be)].sum()):6.1f}%          {blind[0]:+5.1f} / {blind[1]:+5.1f}      " if rho == 0.0 else " " * 118
        print(head + f"   {rho:3.1f}        {need if need is not None else 'none':>4}          {100 * p_need:5.1f}%          {voi[0]:+5.2f} / {voi[1]:+5.2f}")
print("   for comparison: three re-draws of v12 or v9 at most +1.4 / +1.0 (v9_pick_check_1125.py), the v46 re-draws +0.39 / +0.07 (v46_remeasure_check_1126.py)")
print("   the expected gain is before the chance of a timeout; a run that passes 12 hours gives no score and uses the slot")

print("\n   the same, score by score: expected change if the v78 run that scored x replaces v12 (rho 0; 15 cases / 9 cases), and the chance of that score")
print("   belief                                                                   " + "              ".join(f"x = {x}" for x in (10, 11, 12, 13)))
for name, w in BELIEFS:
    px = LIK @ w
    print(f"   {name:66s}   " + "   ".join(f"{gain_given(x, w, 0.0)[0]:+5.1f}/{gain_given(x, w, 0.0)[1]:+5.1f} ({100 * px[XS.index(x)]:4.1f}%)" for x in (10, 11, 12, 13)))

print("\n   two draws of v78 (the series goes on after a first draw of 11): smallest sum of the two for which the swap is ahead in both case sets, rho 0")
for name, w in BELIEFS:
    ok = {}
    for x1 in XS:
        for x2 in XS:
            post = w * LIK[XS.index(x1)] * LIK[XS.index(x2)]
            if post.sum() <= 0:
                continue
            post = post / post.sum()
            gn = [float((post * (np.interp(DG, XG, CURVE[0.0][:, i]) - KEEP[0.0][i])).sum()) for i in (0, 1)]
            ok.setdefault(x1 + x2, []).append(min(gn) > 0)
    sums = sorted(ok)
    need2 = next((t for t in sums if all(all(ok[u]) for u in sums if u >= t)), None)
    print(f"   {name:66s}   {need2}")

print("\n   what one draw of v78 says (chance of each first draw, draw SD 0.73):")
print("   true d     " + "  ".join(f"{x:>5d}" for x in range(8, 15)) + "   12 or more   13 or more")
for d in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
    pm = [Phi((x + 0.5 - MU - d) / S1) - Phi((x - 0.5 - MU - d) / S1) for x in range(8, 15)]
    print(f"   {d:+.1f}       " + "  ".join(f"{100 * p:4.0f}%" for p in pm) + f"     {100 * (1 - Phi((11.5 - MU - d) / S1)):5.1f}%      {100 * (1 - Phi((12.5 - MU - d) / S1)):5.1f}%")
