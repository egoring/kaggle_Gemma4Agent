#!/usr/bin/env python3
"""v9_budgetfit of 10/08 (submission 56960461) as a third candidate for the final two.  Written 2026-11-25.

Why: the reviewer's re-audit of 11/25 (outbox gemma4_reject_audit_1125) found that v9 was never put into the final-pick
calculation, although it is our earliest scored run of the 8-minute line.  final_pick_check.py is left as it is; this
script adds the v9 rows with the same field model, the same seed and the same leaderboard file.

Run from the repository root (numpy only; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/v9_pick_check_1125.py <public leaderboard csv> [--v9-new 9,10] [--v12-new 10] [--no-a2] > analysis/claude_1115/v9_pick_check_1125_out.txt
  <public leaderboard csv>  the file final_pick_check.py takes; our row is the one named T1
  --v9-new   tasks solved (of 58) by re-draws of the v9 zip made after 11/25, in the order submitted
  --v12-new  the same for re-draws of the v12 zip
  --no-a2    leave out input A2 below (if the six draws turn out not to be the v9 files)

No team name and no person's name is printed.  Nothing is written.

Typed in here (not read from a file):
  A  draws of the v9 file set, tasks of 58.  The files are the public Budget-Fit V5 files, hash c9829b6a...; our v9 zip
     gives the same hash (audit, group2 section 2-2).
     A1 the census of public notebooks, dataset read 2026-10-22: 8 scored public versions 11 9 11 10 11 8 11 9
        (7 created 10/05 to 10/08, the eighth on 10/13) and the census author's own 2 runs 10 10 (audit, group2 2-1)
     A2 the census notebook's log, version 6, read on the Kaggle page 2026-11-25 about 16:20 KST: one line lists six
        Budget-Fit draws, 10 10 8 10 11 10 (mean 9.83); the table of contents has a new section 9, a late-November
        update on two of the author's own configs with six draws each.  Taken as the author's own six runs of the
        same files, the first two being the 10 10 of A1.  NOT CONFIRMED: the notebook's prose could not be opened
        in this session.
     A3 our own run: 8 (0.13); submitted 2026-10-08 15:30Z, still pending 10/10 11:40Z, scored by 12:41Z; output 112,960 bytes
  B  our no-effect family: mean 9.56, SD 0.73 (16 draws; final2_private_1121.py).  With v65's 7: 9.41, 0.94 (audit)
  C  public score of our three early runs: v9 8, v10 10, v12 10
  D  what is not measured and is set by judgement: the spread of the true means of near-identical bundles (SD 0.35 and
     0.30 below), the SD of one draw of the v9 files (1.0), and rho, the share of a run's deviation that is common to
     its public and private half
"""
import argparse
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
ap = argparse.ArgumentParser()
ap.add_argument("csv")
ap.add_argument("--v9-new", default="")
ap.add_argument("--v12-new", default="")
ap.add_argument("--no-a2", action="store_true")
args = ap.parse_args()
V9_NEW = [int(x) for x in args.v9_new.split(",") if x.strip()]
V12_NEW = [int(x) for x in args.v12_new.split(",") if x.strip()]
with contextlib.redirect_stdout(io.StringIO()):
    g = F.load(args.csv)
np = g["np"]
fit, simulate, ahead = g["fit"], g["simulate"], g["ahead"]
SEED, N_SIM, CUT, SM, SS, PRIV_N = (g[k] for k in ("SEED", "N_SIM", "CUT", "SM", "SS", "PRIV_N"))
MU, SD = g["MU_OURS"], g["SD_OURS"]
assert (MU, SD) == (9.56, 0.73)
rows, groups, ours = g["rows"], g["groups"], g["ours"][0]
last_day = max(r["LastSubmissionDate"] for r in rows)

# ---------------------------------------------------------------- 1
CAND = (("v9", "v9_budgetfit of 10/08", "2026-10-08 15:30", 8), ("v10", "v10_temp10 of 10/10", "2026-10-10 12:48", 10),
        ("v12", "v12_noscratch of 10/13", "2026-10-13 09:52", 10), ("v74", "v74 run 1 of 11/25", "2026-11-25 00:29", None))
print(f"1) leaderboard file: {len(rows)} teams, latest submission in it {last_day[:16]}; our row: rank {ours['rank']}, {ours['k']} tasks, {ours['n']} submissions")
print("   share of a tie group that stands ahead of a score first reached at the time of each candidate (rule of final_pick_check.py)")
print("   candidate                 " + "   ".join(f"group of {k:2d}" for k in (12, 11, 10, 9)) + "    used (mean of the middles of 11 and 10)")
info = {}
for k in (12, 11, 10, 9):
    grp = sorted(groups[k], key=lambda r: r["rank"])
    info[k] = (len(grp), [(i, r["LastSubmissionDate"]) for i, r in enumerate(grp) if r["n"] == 1])
TAU = {}
for key, label, when, _ in CAND:
    cells, mids = [], {}
    for k in (12, 11, 10, 9):
        G, single = info[k]
        lo = max([i for i, x in single if x <= when], default=-1) + 1
        hi = min([i for i, x in single if x > when], default=G)
        cells.append(f"{100 * lo / G:3.0f}-{100 * hi / G:3.0f}%  ")
        mids[k] = (lo + hi) / (2 * G)
    TAU[key] = round((mids[11] + mids[10]) / 2, 2)
    print(f"   {label:25s} " + "   ".join(cells) + f"   {TAU[key]:.2f}")
print("   v74 run 1 is later than every row of the file, so its place is the back of each group")

# ---------------------------------------------------------------- 2
A1_PUBLIC = [11, 9, 11, 10, 11, 8, 11, 9]          # scored public versions, oldest first; the last one created 10/13
A1_OWN = [10, 10]                                  # the census author's own runs, dates not given
A2_OWN6 = [10, 10, 8, 10, 11, 10]                  # the census author's six (log of version 6); assumed to start with A1_OWN
OURS = [8]
assert A2_OWN6[:2] == A1_OWN


def stat(v):
    m = sum(v) / len(v)
    s = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else float("nan")
    return m, s


SETS = (
    ("the audit's main estimate: 8 public versions + author's 2 + ours", A1_PUBLIC + A1_OWN + OURS),
    ("the same without ours (the census table)", A1_PUBLIC + A1_OWN),
    ("all 15: 8 public versions + author's 6 + ours (needs A2)", A1_PUBLIC + A2_OWN6 + OURS),
    ("not chosen for publication: author's 6 + ours (needs A2)", A2_OWN6 + OURS),
    ("the same without A2: author's 2 + ours", A1_OWN + OURS),
    ("published versions only (the 8)", A1_PUBLIC),
    ("the 7 published versions created before the harness update of 10/09", A1_PUBLIC[:7]),
    ("after the update for certain or late: ours, the 10/13 version, author's last 4 (needs A2)", OURS + A1_PUBLIC[7:] + A2_OWN6[2:]),
)
SIG9 = 1.0
print("\n2) draws of the v9 file set (tasks of 58) against our family mean 9.56")
print("   (SE of d = 1.0 / sqrt(n), a draw SD of 1.0; the family's own SE 0.18 is common to every comparison with v12 and is left out)")
print("   set                                                                                      n    mean    SD    d = mean - 9.56   SE of d")
EST = {}
for name, v in SETS:
    m, s = stat(v)
    se = SIG9 / math.sqrt(len(v))
    EST[name] = (m - MU, se, len(v))
    print(f"   {name:88s} {len(v):2d}   {m:5.2f}  {s:5.2f}      {m - MU:+5.2f}            {se:4.2f}")
m_all, s_all = stat(A1_PUBLIC + A2_OWN6 + OURS)
print(f"   SD of the 15 draws {s_all:.2f}; of the author's six {stat(A2_OWN6)[1]:.2f}; our family 0.73 (same zip only: 0.71, audit)")
print("   the published versions average 10.00 and 10.14, the runs nobody chose to publish 9.57: the lead of the v9 files is in the published ones")

# ---------------------------------------------------------------- simulation, shared by 3 to 8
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


def bronze(a, b=None):
    """a, b: (tie place, mean on 58 tasks, SD on 58 tasks).  a uses the first random stream, b the second, as in final2_selected_1123.run."""
    vals = []
    for counts, z in CACHE:
        p = ahead(draw(a, z[0]), counts, a[0])
        if b is not None:
            p = np.minimum(p, ahead(draw(b, z[1]), counts, b[0]))
        vals.append(float(np.mean(p + 1 <= CUT)))
    return 100 * sum(vals) / 15, 100 * sum(vals[i] for i in BEST) / len(BEST)


def cell(v):
    return f"{v[0]:5.1f}% / {v[1]:5.1f}%"


def diff(v, w):
    return f"{v[0] - w[0]:+5.1f} / {v[1] - w[1]:+5.1f}"


v10 = (TAU["v10"], MU, SD)
v12 = (TAU["v12"], MU, SD)
keep = bronze(v10, v12)

# ---------------------------------------------------------------- 3
print("\n3) bronze chance on the simulated private leaderboard, average of the 15 field cases / of the 9 cases with a field SD of 1.5 or more")
print("   (3,000 simulated leaderboards per case; the second pick of every pair uses the same random stream, so differences between pairs are less noisy than the levels)")
print(f"   keep v10 + v12:                {cell(keep)}     (final_pick_check.py of 11/25 07:53: 27.0% / 40.3%)")
DS3 = (-0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75)
AUDIT = {-0.5: (19.8, 29.5), -0.25: (23.1, 34.0), 0.0: (28.4, 40.4)}
print("   v10 + v9 if the true mean of the v9 files is the family's + d (v9 takes the place of v12)")
print("      d        pair                 minus keep        the audit's wrapper")
SWAP0 = {}
for d in DS3:
    SWAP0[d] = bronze(v10, (TAU["v9"], MU + d, SD))
    aud = f"{AUDIT[d][0]:5.1f}% / {AUDIT[d][1]:5.1f}%" if d in AUDIT else "(+0.26: 35.2% / 48.3%; +0.44: 41.1% / 54.7%)" if d == 0.25 else ""
    print(f"      {d:+5.2f}   {cell(SWAP0[d])}     {diff(SWAP0[d], keep)}       {aud}")
print(f"   v12 + v9, d 0:                 {cell(bronze(v12, (TAU['v9'], MU, SD)))}")
print(f"   v9 alone, d 0:                 {cell(bronze((TAU['v9'], MU, SD)))}")
print(f"   v10 alone:                     {cell(bronze(v10))}")
slope = [(SWAP0[0.25][i] - SWAP0[-0.25][i]) / 0.5 for i in (0, 1)]
print(f"   near d 0 one tenth of a task in the mean of the second pick is worth {slope[0] / 10:.1f} / {slope[1] / 10:.1f} points; the earlier date of v9 alone {diff(SWAP0[0.0], keep)}")

# ---------------------------------------------------------------- 4
print("\n4) if part of a run's deviation is common to its public and private half (share rho), the run's own public score counts")
print("   expected private mean of a run = file mean + rho x (its public score - file mean); v9's run scored 8, v10's and v12's 10")
print("   swap v12 -> v9 minus keep, points of bronze chance (15 cases / 9 cases)")
RHOS = (0.0, 0.05, 0.1, 0.2, 0.3)
DS4 = (-0.25, 0.0, 0.25, 0.5)
print("      rho     keep v10 + v12        " + "   ".join(f"   d {d:+.2f}    " for d in DS4))
for rho in RHOS:
    a = (TAU["v10"], MU + rho * (10 - MU), SD)
    k_ = bronze(a, (TAU["v12"], MU + rho * (10 - MU), SD))
    cells = [diff(bronze(a, (TAU["v9"], MU + d + rho * (8 - MU - d), SD)), k_) for d in DS4]
    print(f"      {rho:4.2f}    {cell(k_)}      " + "   ".join(cells))
print("   rho is not measured.  The local re-runs give no sign of a common part (run-to-run SD below what independent tasks would give), which does not rule out a small one")

# ---------------------------------------------------------------- 5
print("\n5) the family numbers themselves (the audit: the 16 draws were picked after the fact; v65's 7 was left out)")
print("   family mean, SD            keep v10 + v12        v10 + v9 (d 0)        minus keep")
for mu, sd, note in ((9.56, 0.73, "as used"), (9.41, 0.94, "with v65's 7"), (9.56, 0.94, ""), (9.56, 1.05, "SD of the v9 files"), (9.75, 0.73, "v10 and v36 re-runs only (4 draws)")):
    k_ = bronze((TAU["v10"], mu, sd), (TAU["v12"], mu, sd))
    s_ = bronze((TAU["v10"], mu, sd), (TAU["v9"], mu, sd))
    print(f"   {mu:5.2f}, {sd:4.2f}  {note:34s} {cell(k_)}      {cell(s_)}      {diff(s_, k_)}")
s_ = bronze(v10, (TAU["v9"], MU, 1.05))
print(f"   only the v9 run with SD 1.05 (others 0.73), same mean:              v10 + v9 {cell(s_)}      {diff(s_, keep)}")
print("   a wider spread helps a pick whose mean is below the line; the levels move by more than any difference between the pairs")

# ---------------------------------------------------------------- 6
XG = np.arange(-2.0, 2.01, 0.25)
CURVE = {}
for rho in (0.0, 0.1, 0.2):
    a = (TAU["v10"], MU + rho * (10 - MU), SD)
    f9 = np.array([bronze(a, (TAU["v9"], MU + x, SD)) for x in XG])
    f12 = np.array([bronze(a, (TAU["v12"], MU + x, SD)) for x in XG])
    CURVE[rho] = (f9, f12)
QZ = np.linspace(-4.0, 4.0, 161)
QW = np.exp(-0.5 * QZ ** 2)
QW /= QW.sum()


def expect(curve_col, rho, pub, m, s):
    """E[bronze] when the file's d ~ N(m, s^2); the run's mean offset is (1 - rho) d + rho (pub - 9.56)."""
    x = (1 - rho) * (m + s * QZ) + rho * (pub - MU)
    return np.array([float(np.dot(QW, np.interp(x, XG, curve_col[:, i]))) for i in (0, 1)])


def shrink(dhat, se, s0):
    if s0 is None:
        return dhat, se
    w = 1 / se ** 2 + 1 / s0 ** 2
    return dhat / se ** 2 / w, math.sqrt(1 / w)


S0_9, S0_12 = 0.35, 0.30
M12, S12 = shrink(10 - MU, 0.73, S0_12)
print("\n6) expected gain of the swap v12 -> v9 under what the draws say (points of bronze chance, 15 cases / 9 cases)")
print(f"   v12: one draw of 10; as a member of the family its d is taken as N({M12:+.2f}, {S12:.2f}) (spread of true means {S0_12}, one draw of SD 0.73)")
print(f"   v9: d from the set named; 'shrunk' adds the same kind of spread ({S0_9}) around the family")
print("   belief about the v9 files                                             d mean, SD        rho 0             rho 0.1           rho 0.2")
BELIEFS = []
SHORT = {SETS[0][0]: "8 published + author's 2 + ours (the audit's set)", SETS[2][0]: "all 15 (8 published + author's 6 + ours)",
         SETS[3][0]: "not published: author's 6 + ours", SETS[7][0]: "after the update or late: the 6 of section 2"}
for full in (SETS[0][0], SETS[2][0], SETS[3][0], SETS[7][0]):
    dhat, se, n = EST[full]
    name = SHORT[full]
    for s0, tag in ((None, "as measured"), (S0_9, "shrunk")):
        m9, s9 = shrink(dhat, se, s0)
        BELIEFS.append((name, tag, m9, s9))
        cells = []
        for rho in (0.0, 0.1, 0.2):
            f9, f12 = CURVE[rho]
            gdiff = expect(f9, rho, 8, m9, s9) - expect(f12, rho, 10, M12, S12)
            cells.append(f"{gdiff[0]:+5.1f} / {gdiff[1]:+5.1f}")
        print(f"   {name:52s} {tag:11s}   {m9:+5.2f}, {s9:4.2f}     " + "     ".join(cells))
print("   the audit's +10.1 / +9.5 is the first row at rho 0, with SD 0.40 and with v12 fixed at the family mean")

# ---------------------------------------------------------------- 7
print("\n7) what more draws could add: expected bronze chance if the swap is decided after n more draws, minus deciding today")
print("   (the better of swap and keep by expectation each time; points, 15 cases / 9 cases; one draw = one scoring slot)")
MG = np.linspace(-5.0, 5.0, 401)
MW = np.exp(-0.5 * MG ** 2)
MW /= MW.sum()


def voi(rho, m9, s9, n9, n12):
    f9, f12 = CURVE[rho]
    base = expect(f9, rho, 8, m9, s9) - expect(f12, rho, 10, M12, S12)
    now = np.maximum(base, 0.0)
    s9p = math.sqrt(1 / (1 / s9 ** 2 + n9 / SIG9 ** 2))
    s12p = math.sqrt(1 / (1 / S12 ** 2 + n12 / SD ** 2))
    u9 = math.sqrt(max(s9 ** 2 - s9p ** 2, 0.0))       # spread of the posterior mean before the draws are seen
    u12 = math.sqrt(max(S12 ** 2 - s12p ** 2, 0.0))
    tot = np.zeros(2)
    if n12 == 0:
        e12 = expect(f12, rho, 10, M12, S12)
        for w, zz in zip(MW, MG):
            tot += w * np.maximum(expect(f9, rho, 8, m9 + u9 * zz, s9p) - e12, 0.0)
    else:
        e9 = expect(f9, rho, 8, m9, s9)
        for w, zz in zip(MW, MG):
            tot += w * np.maximum(e9 - expect(f12, rho, 10, M12 + u12 * zz, s12p), 0.0)
    return base, tot - now


print("   belief about the v9 files (section 6)                              rho    swap today      v9 x2         v9 x3         v9 x5         v12 x2        v12 x3")
for name, tag, m9, s9 in (BELIEFS[5], BELIEFS[0], BELIEFS[1]):
    for rho in (0.0, 0.1):
        cells = []
        base = None
        for n9, n12 in ((2, 0), (3, 0), (5, 0), (0, 2), (0, 3)):
            base, gain = voi(rho, m9, s9, n9, n12)
            cells.append(f"{gain[0]:+4.1f} / {gain[1]:+4.1f}")
        print(f"   {(name + ', ' + tag):66s} {rho:4.2f}   {base[0]:+5.1f} / {base[1]:+5.1f}   " + "   ".join(cells))
print("   re-runs of v9 or v12 stand at the back of their tie group and are not picks themselves; they only move the estimate of the file's mean")

# ---------------------------------------------------------------- 8
print("\n8) v74 (10 minutes, 34 tool calls, fast exit), first draw submitted 11/25 00:29Z")
DS8 = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)
v74 = [bronze(v10, (TAU["v74"], MU + d, SD)) for d in DS8]
print("   v12 replaced by v74 run 1 whose true effect is d: " + "  ".join(f"d +{d:.2f}" for d in DS8))
print("      15 cases:                                       " + "  ".join(f"{v[0]:6.1f}%" for v in v74))
print("       9 cases:                                       " + "  ".join(f"{v[1]:6.1f}%" for v in v74))
be = []
for i in (0, 1):
    vals = [v[i] for v in v74]
    j = next((k for k in range(1, len(DS8)) if vals[k] >= keep[i]), None)
    be.append("above +1.50" if j is None else f"+{DS8[j - 1] + 0.25 * (keep[i] - vals[j - 1]) / (vals[j] - vals[j - 1]):.2f}")
print(f"   not worse than keeping from d = {be[0]} (15 cases), {be[1]} (9 cases)")


def pmf(mu, sd, lo=0, hi=30):
    s = math.sqrt(sd ** 2 - 1.0 / 12.0)
    Phi = lambda t: 0.5 * (1 + math.erf(t / math.sqrt(2)))
    return {k: Phi((k + 0.5 - mu) / s) - Phi((k - 0.5 - mu) / s) for k in range(lo, hi + 1)}


def series(d, sd, n=5, need=52):
    p = pmf(MU + d, sd)
    first = {k: v for k, v in p.items() if k >= 10}             # a first draw of 9 or less ends the series
    cur = first
    for _ in range(n - 1):
        nxt = {}
        for a_, pa in cur.items():
            for b_, pb in p.items():
                nxt[a_ + b_] = nxt.get(a_ + b_, 0.0) + pa * pb
        cur = nxt
    return sum(first.values()), sum(v for k, v in cur.items() if k >= need)


print("   the plan's rule: a first draw of 9 or less ends it; five draws adding to 52 or more are discussed (needs every slot left)")
print("   per-draw SD   true d     first draw >= 10    five draws >= 52    >= 54    >= 55")
for sd in (0.73, 1.05):
    for d in (0.0, 0.5, 1.0, 1.5):
        p1, p5 = series(d, sd)
        print(f"   {sd:10.2f}   +{d:4.2f}     {100 * p1:10.1f}%      {100 * p5:10.1f}%      {100 * series(d, sd, need=54)[1]:5.1f}%   {100 * series(d, sd, need=55)[1]:5.1f}%")
print("   what a five-draw sum would say (the calculation of final_pick_check.py section 4: d on the grid 0 to +1.5, SD 0.73), swap to v74 run 1 minus keep")
print("   sum   mean    every d equally likely     prior centred on +0.30 (SD 0.35)")
PRIORS = (lambda d: 1.0, lambda d: math.exp(-0.5 * ((d - 0.30) / 0.35) ** 2))
need_both = None
for S in (50, 52, 53, 54, 55, 56, 57):
    cells = []
    allpos = True
    for pr in PRIORS:
        w = [pr(d) * math.exp(-0.5 * ((S / 5 - MU - d) / (SD / math.sqrt(5))) ** 2) for d in DS8]
        tot = sum(w)
        e = [sum(wi * v[i] for wi, v in zip(w, v74)) / tot - keep[i] for i in (0, 1)]
        allpos = allpos and e[0] > 0 and e[1] > 0
        cells.append(f"{e[0]:+5.1f} / {e[1]:+5.1f}")
    if allpos and need_both is None:
        need_both = S
    print(f"   {S:3d}  {S / 5:5.2f}      {cells[0]}              {cells[1]}")
print(f"   ahead under both priors in both case sets from a five-draw sum of {need_both} (mean {need_both / 5:.1f})")
DG = [-1.0 + 0.01 * i for i in range(351)]
for m0, s0, tag in ((0.30, 0.35, "the budget model's prior"), (0.44, 0.37, "what the four v69 draws gave for 10 minutes alone")):
    w = [math.exp(-0.5 * ((d - m0) / s0) ** 2) for d in DG]
    tot = sum(w)
    pr = [sum(wi * series(d, SD, need=nd)[1] for wi, d in zip(w, DG)) / tot for nd in (52, need_both)]
    print(f"   if d ~ N({m0:+.2f}, {s0}) ({tag}): five draws reach 52 with chance {100 * pr[0]:.1f}%, {need_both} with {100 * pr[1]:.1f}%")

# ---------------------------------------------------------------- 9
print("\n9) the check for the swap v12 -> v9 (rule written 2026-11-25, before any re-draw of v9 or v12)")
own = A1_OWN if args.no_a2 else A2_OWN6
set9 = own + OURS + V9_NEW
set12 = [10] + V12_NEW
m9_, _ = stat(set9)
m12_, _ = stat(set12)
b9 = shrink(m9_ - MU, SIG9 / math.sqrt(len(set9)), S0_9)
b12 = shrink(m12_ - MU, SD / math.sqrt(len(set12)), S0_12)
print(f"   v9 files: the census author's own {len(own)} + our run + re-draws {V9_NEW} -> {len(set9)} draws, mean {m9_:.2f}; d taken as N({b9[0]:+.2f}, {b9[1]:.2f})"
      + ("" if not args.no_a2 else "   (--no-a2)"))
print(f"   v12 files: the run of 10/13 + re-draws {V12_NEW} -> {len(set12)} draws, mean {m12_:.2f}; d taken as N({b12[0]:+.2f}, {b12[1]:.2f})")
print("   published versions of other teams are not used (people choose what to publish); our own public scores enter through rho only")
ok = True
for rho in (0.0, 0.1):
    f9, f12 = CURVE[rho]
    gdiff = expect(f9, rho, 8, b9[0], b9[1]) - expect(f12, rho, 10, b12[0], b12[1])
    ok = ok and gdiff[0] > 0 and gdiff[1] > 0
    print(f"   rho {rho:.1f}: swap minus keep {gdiff[0]:+5.1f} / {gdiff[1]:+5.1f} points (15 cases / 9 cases)")
print("   the swap is supported only if it is ahead in all four cells -> " + ("supported" if ok else "not supported: v10 + v12 stays"))
print("   (the choice itself is the user's)")
