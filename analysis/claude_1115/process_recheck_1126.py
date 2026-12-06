#!/usr/bin/env python3
"""Is the way we have been judging bundles wrong?  A re-check of every step the conclusion 'nothing is left to try' rests on.
Written 2026-11-26 after the user's request of 11:05 ('check the whole verification process once more').

Run from the repository root (numpy only; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/process_recheck_1126.py <public leaderboard csv> [repository root] > analysis/claude_1115/process_recheck_1126_out.txt
  <public leaderboard csv>  the file final_pick_check.py takes; our row is the one named T1
  [repository root]         with it, section 5 reads the GPU session records (data/compare_*_gpu/compare/records.jsonl and
                            results/lora_v*_verify*/raw/harness_records.jsonl); without it section 5 is skipped

Reads analysis/claude_1115/submission_sizes_20261123.txt (our submissions as the Kaggle page showed them on 11/23) and the
leaderboard file.  Uses the field model of final2_private_1121.py through final2_selected_1123.py, same seed.  Writes nothing.

Typed in (not read from a file):
  A  submissions after 11/23: v69 run 4 = 0.17 (results/scoring_time.jsonl); v74 run 1 still running on 11/26 10:58 KST
  B  rules, section 7 (docs/rules_원문_20261002.txt): winners are determined by the ranking on the Private Leaderboard;
     in the event of a tie the Submission that was entered first wins
  C  same-file draws of other teams: the census of public notebooks, pooled within-file SD 1.56 on 23 degrees of freedom
     (6 file sets, 29 draws; read 10/22); the v9 file set, 15 draws, SD 1.15 (v9_pick_check_1125.py)
  D  which bundles are one zip submitted more than once: v10 (2), v36 (2), v69 (4), v46 (2, the second ruled out: 0.03, 26 KiB)
  E  bundle groups (what was changed against v10 / v36): see GROUP below
  F  competition forum, topic 760126, read in the browser on 11/26 11:15 KST: asked how ties will be resolved in the final
     evaluation on the hidden test cases, Kaggle staff answered that ties are resolved by submission date and the earlier
     submission wins; the same reply thread says that submissions which are effectively the same will still get different
     scores on the private set
  G  the rules the GPU sessions were judged by: compare sessions (compare2_summary.json): solved on the CORE tasks at least
     base + 2, controls at least base - 1, time at most 1.15 x base, no harness error; LoRA sessions (verdict.json of
     results/lora_v7_verify_run2): mean tool calls at most 1.15 x base, tool-cap runs at most base + 2, empty patches not
     above base, time at most 1.10 x base (report only since 11/24).  The base arm of every LoRA session is the plain v10 bundle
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
SEED, N_SIM, CUT, SM, SS, PRIV_N, PUB_N = (g[k] for k in ("SEED", "N_SIM", "CUT", "SM", "SS", "PRIV_N", "PUB_N"))
MU, SD = g["MU_OURS"], g["SD_OURS"]
rows, groups, ge, hist, ours = g["rows"], g["groups"], g["ge"], g["hist"], g["ours"][0]


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def tasks(score):
    c = round(float(score) * 100)
    ks = [k for k in range(PUB_N + 1) if math.floor(k * 100 / PUB_N) == c]
    assert len(ks) == 1, score
    return ks[0]


def mean_sd(v):
    m = sum(v) / len(v)
    return m, (math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else float("nan"))


# ---------------------------------------------------------------- 1
subs = []
for line in open(os.path.join(HERE, "submission_sizes_20261123.txt"), encoding="utf-8"):
    if line.startswith("#") or not line.strip():
        continue
    name, when, status, score, kib, _ = [c.strip() for c in line.split("|")]
    if status == "Success" and score:
        subs.append((when[:10], name, tasks(score), int(kib)))
subs.append(("2026-11-23", "v69-nog-time10", tasks("0.17"), 0))          # run 4 (input A); its size is not in the file
subs.append(("2026-11-22", "v69-nog-time10", tasks("0.15"), 124))        # run 3: pending in the file, scored 0.15 on 11/23
subs.sort()
GROUP = {
    "v10-temp10": "base", "v36-nograph": "base",
    "v9-budgetfit": "sampling", "v27-topp10": "sampling", "v52-nog-topp090": "sampling",
    "v12-noscratch": "prompt", "v14-editfallback": "prompt", "v18-cmdedit": "prompt", "v31-act": "prompt", "v32-batch": "prompt",
    "v40-edit9": "prompt", "v46-argguard": "prompt", "v54-nog-argguard": "prompt", "v55-issue-pin": "prompt", "v59-fewshot-demo": "prompt",
    "v60-nog-hygiene": "prompt", "v65-nog-altcause": "prompt",
    "v15-time10": "budget", "v69-nog-time10": "budget", "v76-nog-time12-fx": "budget", "v73-nog-tools40-fx": "budget",
    "v13-pub022": "other public file", "v48-idris24": "other public file",
}
line8 = [(d, n, k) for d, n, k, kib in subs if n in GROUP and GROUP[n] in ("base", "sampling", "prompt") and kib != 26]
print(f"1) the measuring instrument: one leaderboard draw (tasks of {PUB_N})")
print(f"   scored submissions read: {len(subs)}; of the 8-minute single-agent line (base, sampling and prompt changes), without the run ruled out: {len(line8)}")
by = {}
for d, n, k in line8:
    by.setdefault(n, []).append(k)
for grp in ("base", "sampling", "prompt"):
    print(f"   {grp:9s}: " + ", ".join(f"{n.split('-')[0]} {'/'.join(map(str, v))}" for n, v in by.items() if GROUP[n] == grp))
bud = {}
for d, n, k, kib in subs:
    if GROUP.get(n) in ("budget", "other public file"):
        bud.setdefault(n, []).append(k)
print("   budget and other public files (not in the line): " + ", ".join(f"{n} {'/'.join(map(str, v))}" for n, v in bud.items()))

# (a) spread of one zip submitted again
rep = {"v10-temp10": by["v10-temp10"], "v36-nograph": by["v36-nograph"], "v69-nog-time10": bud["v69-nog-time10"]}
ss = sum(sum((x - sum(v) / len(v)) ** 2 for x in v) for v in rep.values())
df = sum(len(v) - 1 for v in rep.values())
sw = math.sqrt(ss / df)
# chi-square quantiles for df = 5 (0.025, 0.975) = 0.831, 12.833
assert df == 5
print(f"\n   (a) the same zip submitted again: " + "; ".join(f"{n.split('-')[0]} {v}" for n, v in rep.items()) + f" -> pooled SD {sw:.2f} on {df} degrees of freedom, 95% interval {math.sqrt(ss / 12.833):.2f} to {math.sqrt(ss / 0.831):.2f}")
print("       other teams, same files: 1.56 on 23 degrees of freedom (six file sets), 1.15 for the v9 files (15 draws)  [input C]")
print("       -> the SD of one draw is somewhere between 0.7 and 1.6; 0.73 (the value used so far) is at the low end")

# (b) drift
basel = [(d, n, k) for d, n, k in line8 if GROUP[n] == "base"]
print("\n   (b) the unchanged base over time: " + ", ".join(f"{d[5:]} {n.split('-')[0]} {k}" for d, n, k in basel))
xs = [(np.datetime64(d) - np.datetime64("2026-10-01")).astype(int) for d, n, k in line8]
ys = [k for d, n, k in line8]
r = float(np.corrcoef(xs, ys)[0, 1])
print(f"       all {len(line8)} draws of the line against the date: r {r:+.2f} (no drift would be 0; with {len(line8)} points |r| under {1.96 / math.sqrt(len(line8)):.2f} is noise)")

# (c) do the bundles differ at all?
allv = [k for d, n, k in line8]
m_all, s_all = mean_sd(allv)
means = [sum(v) / len(v) for v in by.values()]
print(f"\n   (c) do the bundles of the line differ from each other?  {len(by)} bundles, {len(allv)} draws: mean {m_all:.2f}, SD of the draws {s_all:.2f}")
for s_w in (0.71, 1.0, 1.15, 1.56):
    tb2 = max(0.0, s_all ** 2 - s_w ** 2)
    shrink = tb2 / (tb2 + s_w ** 2)
    print(f"       if one draw has SD {s_w:.2f}: spread of the bundles' true means {math.sqrt(tb2):.2f}; a single draw of 11 then stands for a true mean of {m_all + shrink * (11 - m_all):.2f}"
          f" (true effect against the base {m_all + shrink * (11 - m_all) - 9.75:+.2f} if the base is 9.75, {m_all + shrink * (11 - m_all) - m_all:+.2f} against the line's mean)")
lo3 = [k for k in allv if k <= 8]
print(f"       the spread comes from the low side: draws of 8 or less {len(lo3)} (v9, v27, v59, v65), draws of 11 or more {sum(k >= 11 for k in allv)}; without the four low ones mean {mean_sd([k for k in allv if k > 8])[0]:.2f}, SD {mean_sd([k for k in allv if k > 8])[1]:.2f}")
print(f"       unchanged base (4 draws): mean {mean_sd([k for d, n, k in basel])[0]:.2f}; prompt bundles ({sum(len(v) for n, v in by.items() if GROUP[n] == 'prompt')} draws): mean {mean_sd([k for n, v in by.items() if GROUP[n] == 'prompt' for k in v])[0]:.2f};"
      f" 10-minute bundles (v15, v69: {len(bud['v15-time10']) + len(bud['v69-nog-time10'])} draws): mean {mean_sd(bud['v15-time10'] + bud['v69-nog-time10'])[0]:.2f}")

# ---------------------------------------------------------------- 2
print("\n2) the tie rule: does an earlier submission really stand ahead inside a group of equal scores?")
print("   rule text (input B): ties go to the Submission entered first; winners are read from the Private Leaderboard")
tot_single = tot_inv = 0
for k in (13, 12, 11, 10, 9, 8):
    grp = sorted(groups[k], key=lambda r_: r_["rank"])
    single = [r_["LastSubmissionDate"] for r_ in grp if r_["n"] == 1]
    inv = sum(1 for a, b in zip(single, single[1:]) if b < a)
    tot_single += len(single)
    tot_inv += inv
    ranks = [r_["rank"] for r_ in grp]
    print(f"   group of {k:2d} tasks: {len(grp):4d} teams, ranks {min(ranks)} to {max(ranks)} without a gap: {ranks == list(range(min(ranks), max(ranks) + 1))}; teams with one submission {len(single):3d}, their dates out of order {inv}")
print(f"   -> {tot_single} single-submission teams in six groups, {tot_inv} out of date order: on the public board the order inside a group is the time the score was reached")
gi = sorted(groups[ours["k"]], key=lambda r_: r_["rank"])
pos = [i for i, r_ in enumerate(gi) if r_["TeamName"] == "T1"][0]
print(f"   our own row: {pos} of {len(gi)} ahead of us in the group of {ours['k']} tasks = {100 * pos / len(gi):.0f}%; our last submission is dated {ours['LastSubmissionDate'][:10]}, we first reached 11 on 11/08:")
single11 = [(i, r_["LastSubmissionDate"]) for i, r_ in enumerate(gi) if r_["n"] == 1]
for when, tag in (("2026-11-08 00:53", "a score first reached on 11/08"), (ours["LastSubmissionDate"], "a score reached at our last submission")):
    lo = max([i for i, x in single11 if x <= when], default=-1) + 1
    hi = min([i for i, x in single11 if x > when], default=len(gi))
    print(f"      {tag}: would stand at {100 * lo / len(gi):.0f}-{100 * hi / len(gi):.0f}% of the group")
print("   staff (input F): asked about the final evaluation on the hidden test cases, the answer was that ties are resolved by submission date and the earlier submission wins")
print("   what is NOT observed: the private board itself.  Rule text, staff answer and the public board's order all say the same; nothing says otherwise.")

CACHE = []
for sf, sh in F.SCEN:
    rng = np.random.default_rng(SEED)
    post, exp_ge, ll = fit(sf, sh)
    counts = simulate(post, sf, rng)
    cum_top = np.cumsum(counts[:, ::-1], axis=1)[:, ::-1]
    K = np.array([np.max(np.nonzero(row >= CUT)[0]) for row in cum_top])
    inside = np.array([(CUT - (cum_top[i, K[i] + 1] if K[i] + 1 <= PRIV_N else 0)) / counts[i, K[i]] for i in range(N_SIM)])
    z4 = rng.standard_normal((4, N_SIM))
    # expected number of teams whose best public score is exactly k, and the share of teams with a true mean of 10 or more
    w = post.mean(axis=1)
    m_eff = np.maximum(1, np.ceil(g["n"] * sh)).astype(int)

    def ge_k(k, w=w, m_eff=m_eff, sf=sf):
        Fk = g["Phi"]((k - 0.5 - g["GRID"]) / sf)
        return float((w[:, None] * (1 - Fk[:, None] ** m_eff[None, :])).sum())

    exp_at = {k: ge_k(k) - ge_k(k + 1) for k in range(8, 15)}
    CACHE.append((counts, z4, exp_ge, ll, K, inside, exp_at, float(w[g["GRID"] >= 10].sum())))
BEST = [i for i, (sf, sh) in enumerate(F.SCEN) if sf >= 1.5]


def draw(pick, zz):
    tau, mean, sd = pick
    return np.clip(np.rint(mean * SM + zz * math.sqrt(sd ** 2 - 1.0 / 12.0) * SS), 0, PRIV_N).astype(int)


def bronze_vals(a, b=None):
    vals = []
    for counts, z, *_ in CACHE:
        p = ahead(draw(a, z[0]), counts, a[0])
        if b is not None:
            p = np.minimum(p, ahead(draw(b, z[1]), counts, b[0]))
        vals.append(100 * float(np.mean(p + 1 <= CUT)))
    return vals


def bronze(a, b=None):
    vals = bronze_vals(a, b)
    return np.array([sum(vals) / 15, sum(vals[i] for i in BEST) / len(BEST)])


def cell(v):
    return f"{v[0]:5.1f} / {v[1]:5.1f}"


TAU = {"v9": 0.02, "v10": 0.06, "v12": 0.09, "v46r1": 0.57, "v69r2": 0.85, "new": 1.00}     # final_pick_check.py and v9_pick_check_1125.py on this file
print("\n   how much rests on the tie rule: bronze chance (15 cases / 9 cases) of the pairs, with the tie places as measured and with no date effect at all")
print("   (no date effect = every pick stands in the middle of its tie group; d = true effect of the second pick's file)")
print("   pair                                         tie places as measured     no date effect")
PAIRS = (("v10 + v12", "v12", 0.0), ("v10 + v9", "v9", 0.0), ("v10 + v46 run 1, d 0", "v46r1", 0.0), ("v10 + v46 run 1, d +0.17", "v46r1", 0.17),
         ("v10 + v69 run 2, d 0", "v69r2", 0.0), ("v10 + v69 run 2, d +0.44 (its four draws)", "v69r2", 0.44), ("v10 + v69 run 2, d +0.30", "v69r2", 0.30),
         ("v10 + a submission made now, d 0", "new", 0.0), ("v10 + a submission made now, d +0.5", "new", 0.5), ("v10 + a submission made now, d +1.0", "new", 1.0))
RES2 = {}
for name, key, d in PAIRS:
    a = bronze((TAU["v10"], MU, SD), (TAU[key], MU + d, SD))
    b = bronze((0.5, MU, SD), (0.5, MU + d, SD))
    RES2[name] = (a, b)
    print(f"   {name:44s} {cell(a)}            {cell(b)}")
one_a, one_b = bronze((TAU["v10"], MU, SD)), bronze((0.5, MU, SD))
print(f"   {'v10 alone':44s} {cell(one_a)}            {cell(one_b)}")
ka, kb = RES2["v10 + v12"]
va, vb = RES2["v10 + v69 run 2, d +0.44 (its four draws)"]
print(f"   swap v12 -> v69 run 2 at d +0.44: {va[0] - ka[0]:+.1f} / {va[1] - ka[1]:+.1f} with the tie places as measured, {vb[0] - kb[0]:+.1f} / {vb[1] - kb[1]:+.1f} with no date effect")
pb = [-(va[i] - ka[i]) / ((vb[i] - kb[i]) - (va[i] - ka[i])) for i in (0, 1)]
print(f"   -> keeping v12 is right as long as the chance that the private board ignores dates is under {100 * pb[0]:.0f}% / {100 * pb[1]:.0f}%")

# ---------------------------------------------------------------- 3
print("\n3) the simulated private leaderboard")
print("   (a) does the fitted field reproduce the public board?  teams with at least k tasks: actual / expected by the 15 cases (min to max), and by the 9 cases with a field SD of 1.5 or more")
N_field = g["N"]
for k in (11, 12, 13, 14):
    ex = [c[2][k] for c in CACHE]
    print(f"       k {k}: actual {ge(k) - (1 if ours['k'] >= k else 0):5d}   15 cases {min(ex):6.0f} to {max(ex):6.0f}   9 cases {min(ex[i] for i in BEST):6.0f} to {max(ex[i] for i in BEST):6.0f}")
print("       teams whose best score is exactly k: actual / expected by the 9 cases (min to max)")
for k in range(9, 15):
    ex = [CACHE[i][6][k] for i in BEST]
    act = int((g["b"] == k).sum())
    print(f"       k {k:2d}: actual {act:5d}   9 cases {min(ex):6.0f} to {max(ex):6.0f}   actual / middle of that range {act / ((min(ex) + max(ex)) / 2):.2f}")
print(f"       share of teams the fit gives a true mean of 10 tasks or more: {100 * min(CACHE[i][7] for i in BEST):.0f}% to {100 * max(CACHE[i][7] for i in BEST):.0f}% in the 9 cases,"
      f" {100 * min(c[7] for c in CACHE):.0f}% to {100 * max(c[7] for c in CACHE):.0f}% in all 15")
short = [1 - CACHE[i][6][k] / int((g["b"] == k).sum()) for i in BEST for k in (11, 12)]
print(f"       -> the 9 cases put {100 * min(short):.0f}% to {100 * max(short):.0f}% too few teams at 11 and 12, and they explain every score of 11 or more as the luck of a team whose true mean is under 10")
lines = [int(np.bincount(c[4], minlength=PRIV_N + 1).argmax()) for c in CACHE]
print(f"   (b) where the private bronze line falls (tasks of {PRIV_N}): most often at " + ", ".join(f"{k}: {lines.count(k)} cases" for k in sorted(set(lines))))
ins = [float(np.mean(c[5])) for c in CACHE]
print(f"       share of the line's tie group that is inside the medals, average over simulations: {100 * min(ins):.0f}% to {100 * max(ins):.0f}% by case -> where a pick stands inside that group decides a large part")
keep_c = bronze_vals((TAU["v10"], MU, SD), (TAU["v12"], MU, SD))
new_c = {d: bronze_vals((TAU["v10"], MU, SD), (TAU["new"], MU + d, SD)) for d in (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)}
keep_w = bronze_vals((TAU["v10"], MU, 1.05), (TAU["v12"], MU, 1.05))
print("       case by case (every 'x% / y%' of this folder is an average of these rows):")
print("       field SD  draws share   log-lik   line at 11 / 12   tie group inside   keep v10 + v12   v10 + a submission made now: d 0 / +0.5 / +1.0 / +1.5   keep, our draw SD 1.05")
for i, (sf, sh) in enumerate(F.SCEN):
    kc = np.bincount(CACHE[i][4], minlength=PRIV_N + 1) / N_SIM
    print(f"       {sf:4.2f}      {sh:4.2f}        {CACHE[i][3]:7.0f}    {100 * kc[11]:3.0f}% / {100 * kc[12]:3.0f}%         {100 * float(np.mean(CACHE[i][5])):3.0f}%            {keep_c[i]:5.1f}%"
          f"           " + " / ".join(f"{new_c[d][i]:4.1f}" for d in (0.0, 0.5, 1.0, 1.5)) + f"                     {keep_w[i]:5.1f}%")
KA = [i for i in range(15) if keep_c[i] >= 30]
KB = [i for i in range(15) if keep_c[i] < 30]


def avg(v, idx):
    return sum(v[i] for i in idx) / len(idx)


print(f"       -> two kinds of cases.  Kind A ({len(KA)} cases, {len([i for i in KA if i in BEST])} of the 9): the line is 11 and both early picks stand inside its tie group: keep {avg(keep_c, KA):.1f}%"
      f" ({avg(keep_w, KA):.1f}% if our draw SD is 1.05)")
print(f"          Kind B ({len(KB)} cases, {len([i for i in KB if i in BEST])} of the 9): the line is 12, or 11 with almost none of its tie group inside: keep {avg(keep_c, KB):.1f}% ({avg(keep_w, KB):.1f}%)")
print("          what separates them, for a field SD of 1.5 or more, is the draws share: 1.00 and 0.75 give kind A, 0.50 gives kind B; the public board cannot tell which is true")
print("          a submission made now against keeping v12, by kind: " + "; ".join(
    f"d {d:+.1f}: A {avg(new_c[d], KA) - avg(keep_c, KA):+.1f}, B {avg(new_c[d], KB) - avg(keep_c, KB):+.1f}" for d in (0.0, 0.5, 1.0, 1.5)))


def cross(idx):
    ds = sorted(new_c)
    col = [avg(new_c[d], idx) - avg(keep_c, idx) for d in ds]
    j = next(k for k in range(1, len(ds)) if col[k] >= 0)
    return ds[j - 1] + (ds[j] - ds[j - 1]) * (0 - col[j - 1]) / (col[j] - col[j - 1])


print(f"          -> it matches keeping v12 from d {cross(KA):+.2f} in kind A and {cross(KB):+.2f} in kind B (in kind B the whole chance stays under {max(avg(new_c[1.0], KB), avg(keep_c, KB)) + 0.5:.0f}% up to d +1.0)")
print("   (c) the SD of one draw (section 1a says 0.7 to 1.6): levels and the effect a later pick needs")
print("       SD of a draw   keep v10 + v12    v10 + v9     v10 + v69 run 2 d +0.44    a submission made now needs d =   v46 run 1 needs   v69 run 2 needs")
DG = np.arange(0.0, 2.51, 0.25)


def breakeven(tau, sd, keep):
    vals = [bronze((TAU["v10"], MU, sd), (tau, MU + d, sd)) for d in DG]
    out = []
    for i in (0, 1):
        col = [v[i] - keep[i] for v in vals]
        j = next((k for k in range(1, len(DG)) if col[k] >= 0), None)
        out.append("above +2.5" if j is None else f"{DG[j - 1] + 0.25 * (0 - col[j - 1]) / (col[j] - col[j - 1]):+.2f}")
    return " / ".join(out)


for sd in (0.73, 1.05, 1.30, 1.56):
    keep = bronze((TAU["v10"], MU, sd), (TAU["v12"], MU, sd))
    v9 = bronze((TAU["v10"], MU, sd), (TAU["v9"], MU, sd))
    v69 = bronze((TAU["v10"], MU, sd), (TAU["v69r2"], MU + 0.44, sd))
    print(f"       {sd:4.2f}           {cell(keep)}   {cell(v9)}   {cell(v69)}                {breakeven(TAU['new'], sd, keep):14s}          {breakeven(TAU['v46r1'], sd, keep):14s}   {breakeven(TAU['v69r2'], sd, keep)}")
print("       -> a larger SD raises every level and lowers what a later pick needs, but the order of the pairs stays")
print("   (d) one SD for every pick was assumed.  The v9 files have the better-measured SD (1.15 on 15 draws, input C); ours is 0.71 on 5 degrees of freedom")
print("       (1.15 / 0.71)^2 = 2.6; with 14 and 5 degrees of freedom ratios up to about 4.6 come up by chance at the 5% level, so a real difference is not shown")
print("       SD of v10 and v12 / SD of v9     keep v10 + v12     v10 + v9 at d -0.50        d -0.25           d 0")
for s_fam, s_v9 in ((0.73, 0.73), (0.73, 1.15), (1.05, 1.15), (1.15, 1.15)):
    keep = bronze((TAU["v10"], MU, s_fam), (TAU["v12"], MU, s_fam))
    row = [bronze((TAU["v10"], MU, s_fam), (TAU["v9"], MU + d, s_v9)) for d in (-0.5, -0.25, 0.0)]
    print(f"       {s_fam:4.2f} / {s_v9:4.2f}                      {cell(keep)}      " + "     ".join(cell(v) for v in row))
print("       -> if the v9 files really spread wider than ours, v9 as the second pick gains from it; with equal SDs v9 and v12 stay as close as before")

# ---------------------------------------------------------------- 4
print("\n4) what a rule with n draws can and cannot see (one bundle against a known base; pass = 5% false passes at no effect)")
print("   SD of a draw   n    passes if the mean of the n draws is at least    true +0.5   +1.0   +1.5")
for sd in (0.73, 1.05, 1.56):
    for n in (1, 3, 5, 8, 16):
        thr = 1.645 * sd / math.sqrt(n)
        pw = [1 - Phi((thr - d) / (sd / math.sqrt(n))) for d in (0.5, 1.0, 1.5)]
        print(f"       {sd:4.2f}       {n:2d}                base {thr:+.2f}                           " + "   ".join(f"{100 * p:4.0f}%" for p in pw))
n_done = len(subs)
print(f"   we have made {n_done} scored submissions; a bundle needs about {math.ceil((1.645 + 0.842) ** 2 * 0.73 ** 2 / 0.5 ** 2)} draws to show +0.5 and {math.ceil((1.645 + 0.842) ** 2 * 0.73 ** 2 / 1.0 ** 2)} to show +1.0 (80% power, SD 0.73),"
      f" {math.ceil((1.645 + 0.842) ** 2 * 1.56 ** 2 / 1.0 ** 2)} to show +1.0 if the SD is 1.56")
single = [n for n, v in by.items() if len(v) == 1] + [n for n in ("v15-time10", "v76-nog-time12-fx", "v73-nog-tools40-fx", "v13-pub022", "v48-idris24")]
print(f"   bundles judged on one draw: {len(single)}; bundles with three or more valid draws: " + ", ".join(n for n, v in {**by, **bud}.items() if len(v) >= 3))
s1 = math.sqrt(0.73 ** 2 - 1.0 / 12.0)          # the same rounding model as draw(): a draw is the rounded value, its SD is 0.73
print("   the rule most bundles met: a second draw only if the first is 11 or more.  Chance that a bundle gets its second draw (SD 0.73):")
for base_m, tag in ((9.75, "if the base is 9.75 (its four draws)"), (MU, f"if the base is the family mean {MU:.2f}")):
    print(f"       {tag}: " + ", ".join(f"true {d:+.1f}: {100 * (1 - Phi((10.5 - base_m - d) / s1)):.0f}%" for d in (0.0, 0.5, 1.0, 1.5)))


def lik10(m_):
    return Phi((10.5 - m_) / s1) - Phi((9.5 - m_) / s1)


print(f"       a single draw of 10 is {lik10(9.75 + 1.0) / lik10(9.75):.2f} times as likely under +1.0 as under no effect, a draw of 9 {(Phi((9.5 - 10.75) / s1) - Phi((8.5 - 10.75) / s1)) / (Phi((9.5 - 9.75) / s1) - Phi((8.5 - 9.75) / s1)):.2f} times (base 9.75):"
      " a 10 hardly separates the two, a 9 does")

# ---------------------------------------------------------------- 5
if len(sys.argv) > 2:
    import glob
    import json

    ROOT = sys.argv[2]
    files = sorted(glob.glob(os.path.join(ROOT, "data", "compare_*_gpu", "compare", "records.jsonl"))) \
        + sorted(glob.glob(os.path.join(ROOT, "results", "lora_v*_verify*", "raw", "harness_records.jsonl")))
    sess = {}
    for f in files:
        name = os.path.relpath(f, ROOT).split(os.sep)[1].replace("compare_", "").replace("_gpu", "")
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                sess.setdefault(name, {}).setdefault(r["bundle"], {})[r["instance_id"]] = r
    V10 = ("v10_temp10", "base")          # the base arm of a LoRA session is the plain v10 bundle (input G)

    def stat(rs):
        secs = [r["agent_wall_s"] for r in rs if r.get("agent_wall_s") is not None]
        return {"n": len(rs), "solved": sum(bool(r.get("resolved")) for r in rs), "calls": sum((r.get("tool_calls") or 0) for r in rs) / len(rs),
                "secs": sum(secs) / max(1, len(secs)), "cap": sum(r.get("budget_hit") == "tool" for r in rs),
                "empty": sum((r.get("agent_patch_chars") or 0) == 0 for r in rs)}

    print("\n5) the GPU sessions: what 6 to 12 local tasks can show")
    repos = sorted({r.get("repo") for arms in sess.values() for arm in arms.values() for r in arm.values() if r.get("repo")})
    alltasks = sorted({t for arms in sess.values() for arm in arms.values() for t in arm})
    print(f"   {len(sess)} sessions with records, {len(alltasks)} distinct tasks from {len(repos)} repositories ({', '.join(repos)}); solved = the in-kernel grading")
    print("   (a) every session: the base arm, then each candidate against it on the same tasks")
    print("       session              base  tasks  solved  calls  tool-cap  empty  seconds | candidate           solved  calls ratio  tool-cap  empty  time ratio")
    diffs = []
    for name, arms in sess.items():
        bname = next(a for a in arms if a in V10 or a == "v36_nograph")
        ts = sorted(arms[bname])
        sb = stat([arms[bname][t] for t in ts])
        first = True
        for a in arms:
            if a == bname:
                continue
            common = [t for t in ts if t in arms[a]]
            sa, sb2 = stat([arms[a][t] for t in common]), stat([arms[bname][t] for t in common])
            diffs.append((name, a, sa["solved"] - sb2["solved"], len(common)))
            left = (f"       {name:19s}  {('v10' if bname in V10 else 'v36'):4s}  {sb['n']:3d}    {sb['solved']:3d}   {sb['calls']:5.1f}     {sb['cap']:2d}      {sb['empty']:2d}    {sb['secs']:5.0f}   |"
                    if first else " " * 81 + "|")
            print(left + f" {a:18s}  {sa['solved'] - sb2['solved']:+3d}      {sa['calls'] / sb2['calls']:5.2f}        {sa['cap']:2d}      {sa['empty']:2d}      {sa['secs'] / sb2['secs']:5.2f}")
            first = False

    # (b) the same bundle on the same task in different sessions
    pool = {}
    nsess = 0
    for name, arms in sess.items():
        for a in V10:
            if a in arms:
                nsess += 1
                for t, r in arms[a].items():
                    pool.setdefault(t, []).append(r)
    cnt = {t: (sum(bool(r.get("resolved")) for r in v), len(v)) for t, v in pool.items() if len(v) >= 2}
    always = [t for t, (s, n_) in cnt.items() if s == n_]
    never = [t for t, (s, n_) in cnt.items() if s == 0]
    mixed = [t for t, (s, n_) in cnt.items() if 0 < s < n_]
    flip = sum(2 * s * (n_ - s) / (n_ * (n_ - 1)) for s, n_ in cnt.values()) / len(cnt)
    print(f"\n   (b) the same bundle (v10) on the same task in different sessions: {nsess} sessions, {sum(len(v) for v in pool.values())} runs, {len(pool)} tasks, {len(cnt)} of them run at least twice")
    print(f"       always solved {len(always)}, never solved {len(never)}, sometimes {len(mixed)}: " + ", ".join(f"{t} {cnt[t][0]}/{cnt[t][1]}" for t in sorted(mixed)))
    print(f"       two runs of v10 on the same task end differently with probability {100 * flip:.0f}% (average over the {len(cnt)} tasks)")
    for label, group in (("compare v23, v24, v28", ["v23", "v24", "v28"]), ("LoRA v5, v6, v7 run 2", ["lora_v5_verify", "lora_v6_verify", "lora_v7_verify_run2"])):
        arms_ = [next(sess[nm][a] for a in V10 if a in sess[nm]) for nm in group]
        same = all(set(x) == set(arms_[0]) for x in arms_)
        st = [stat(list(x.values())) for x in arms_]
        print(f"       {label} (same {len(arms_[0])} tasks: {same}), base arm only: solved {[s['solved'] for s in st]}, mean calls {[round(s['calls'], 1) for s in st]}, tool-cap {[s['cap'] for s in st]},"
              f" empty {[s['empty'] for s in st]}, seconds {[round(s['secs']) for s in st]}; largest calls ratio between two sessions {max(s['calls'] for s in st) / min(s['calls'] for s in st):.2f},"
              f" time ratio {max(s['secs'] for s in st) / min(s['secs'] for s in st):.2f}")

    # (c) the rules applied to v10 against v10
    rng5 = np.random.default_rng(SEED + 5)
    NB = 20000

    def boot(ts):
        """Two arms of the SAME bundle: for every task one of its recorded v10 runs, drawn independently for each arm."""
        arms_ = []
        for _ in (0, 1):
            m = {k: np.zeros((len(ts), NB)) for k in ("solved", "calls", "cap", "empty", "secs", "has")}
            for j, t in enumerate(ts):
                rs = pool[t]
                idx = rng5.integers(0, len(rs), NB)
                m["solved"][j] = np.array([bool(r.get("resolved")) for r in rs], float)[idx]
                m["calls"][j] = np.array([(r.get("tool_calls") or 0) for r in rs], float)[idx]
                m["cap"][j] = np.array([r.get("budget_hit") == "tool" for r in rs], float)[idx]
                m["empty"][j] = np.array([(r.get("agent_patch_chars") or 0) == 0 for r in rs], float)[idx]
                sv = np.array([float("nan") if r.get("agent_wall_s") is None else r["agent_wall_s"] for r in rs], float)[idx]
                m["has"][j] = ~np.isnan(sv)
                m["secs"][j] = np.nan_to_num(sv)
            arms_.append(m)
        return arms_

    def secs_mean(m):
        return m["secs"].sum(axis=0) / np.maximum(1, m["has"].sum(axis=0))

    print(f"\n   (c) the judging rules applied to v10 against v10 ({NB} pairs; each arm takes, for every task, one of the v10 runs recorded for that task)")
    LORA = sorted(next(sess["lora_v7_verify_run2"][a] for a in V10 if a in sess["lora_v7_verify_run2"]))
    A_, B_ = boot(LORA)
    f_calls = A_["calls"].mean(axis=0) > 1.15 * B_["calls"].mean(axis=0)
    f_cap = A_["cap"].sum(axis=0) > B_["cap"].sum(axis=0) + 2
    f_empty = A_["empty"].sum(axis=0) > B_["empty"].sum(axis=0)
    f_time = secs_mean(A_) > 1.10 * secs_mean(B_)
    dl = A_["solved"].sum(axis=0) - B_["solved"].sum(axis=0)
    print(f"       LoRA rules on the 12 tasks of the LoRA sessions (v10 runs per task: {min(len(pool[t]) for t in LORA)} to {max(len(pool[t]) for t in LORA)}):")
    print(f"         mean tool calls above 1.15 x base: {100 * f_calls.mean():.0f}%   tool-cap runs above base + 2: {100 * f_cap.mean():.0f}%   more empty patches than base: {100 * f_empty.mean():.0f}%"
          f"   -> at least one of the three: {100 * (f_calls | f_cap | f_empty).mean():.0f}%")
    print(f"         time above 1.10 x base (report only since 11/24): {100 * f_time.mean():.0f}%   at least one of the four: {100 * (f_calls | f_cap | f_empty | f_time).mean():.0f}%")
    print(f"         solved, one arm minus the other: SD {dl.std():.2f}; +2 or more {100 * (dl >= 2).mean():.0f}%, -2 or less {100 * (dl <= -2).mean():.0f}%, -3 or less {100 * (dl <= -3).mean():.1f}%, -5 or less {100 * (dl <= -5).mean():.2f}%")
    ratio_c = A_["calls"].mean(axis=0) / B_["calls"].mean(axis=0)
    ratio_t = secs_mean(A_) / secs_mean(B_)
    ex_cap = A_["cap"].sum(axis=0) - B_["cap"].sum(axis=0)
    ex_emp = A_["empty"].sum(axis=0) - B_["empty"].sum(axis=0)
    print("         how often v10 against v10 reaches what each LoRA arm showed (calls ratio / tool-cap excess / empty excess / time ratio / solved difference):")
    for nm in ("lora_v5_verify", "lora_v6_verify", "lora_v7_verify_run2"):
        la, ba = sess[nm]["lora"], sess[nm]["base"]
        common = [t for t in LORA if t in la and t in ba]
        sa, sb2 = stat([la[t] for t in common]), stat([ba[t] for t in common])
        c_, k_, e_, t_, d_ = sa["calls"] / sb2["calls"], sa["cap"] - sb2["cap"], sa["empty"] - sb2["empty"], sa["secs"] / sb2["secs"], sa["solved"] - sb2["solved"]
        print(f"           {nm.replace('lora_', '').replace('_verify', '').replace('_', ' '):9s} calls {c_:.2f}: {100 * (ratio_c >= c_).mean():4.1f}%   tool-cap {k_:+d}: {100 * (ex_cap >= k_).mean():4.1f}%   empty {e_:+d}: {100 * (ex_emp >= e_).mean():4.1f}%"
              f"   time {t_:.2f}: {100 * (ratio_t >= t_).mean():4.1f}%   solved {d_:+d}: {100 * ((dl <= d_) if d_ < 0 else (dl >= d_)).mean():4.1f}%")
    summ = json.load(open(os.path.join(ROOT, "data", "compare_v24_gpu", "compare2_summary.json"), encoding="utf-8"))
    CORE, CTRL = summ["core_tasks"], summ["control_tasks"]
    ALL11 = CORE + CTRL
    A_, B_ = boot(ALL11)
    nc = len(CORE)
    r2 = A_["solved"][:nc].sum(axis=0) >= B_["solved"][:nc].sum(axis=0) + 2
    r3 = A_["solved"][nc:].sum(axis=0) >= B_["solved"][nc:].sum(axis=0) - 1
    r4 = secs_mean(A_) <= 1.15 * secs_mean(B_)
    dc = A_["solved"].sum(axis=0) - B_["solved"].sum(axis=0)
    print(f"       compare rules on the {nc} CORE and {len(CTRL)} control tasks of v23, v24, v28 (v10 runs per task: {min(len(pool[t]) for t in ALL11)} to {max(len(pool[t]) for t in ALL11)}):")
    print(f"         CORE solved at least base + 2: {100 * r2.mean():.0f}%   controls at least base - 1: {100 * r3.mean():.0f}%   time within 1.15 x base: {100 * r4.mean():.0f}%   -> passes all three: {100 * (r2 & r3 & r4).mean():.1f}%")
    pc = np.array([sum(bool(r.get("resolved")) for r in pool[t]) / len(pool[t]) for t in CORE])
    line = []
    for dlt in (0.10, 0.20, 0.30):
        cand = (rng5.random((nc, NB)) < np.minimum(1.0, pc + dlt)[:, None]).sum(axis=0)
        base = (rng5.random((nc, NB)) < pc[:, None]).sum(axis=0)
        line.append(f"+{100 * dlt:.0f} points: {100 * (cand >= base + 2).mean():.0f}%")
    print(f"         a candidate that raises the chance of solving every CORE task (v10 solves {pc.sum():.1f} of {nc} on average) passes 'base + 2' with: " + ", ".join(line))
    fixed = [t for t in ALL11 if t in cnt and cnt[t][0] in (0, cnt[t][1])]
    print(f"         solved on the 11 tasks, one arm minus the other: SD {dc.std():.2f}; of the 11 tasks {len(fixed)} ended the same way in every recorded v10 run"
          f" ({sum(cnt[t][0] == cnt[t][1] for t in fixed)} always solved, {sum(cnt[t][0] == 0 for t in fixed)} never) -> 'base + 2' asks for two tasks v10 never solves")
    p_small = 1 - (1 - 0.02) ** (nc - 1) - (nc - 1) * 0.02 * (1 - 0.02) ** (nc - 2)
    print(f"         a gain of +1.0 of 58 on the leaderboard is about +2 points on each task the base does not solve (48 of 58); +2 points on the {nc - 1} never-solved CORE tasks passes 'base + 2' with {100 * p_small:.1f}%")

    # (d) the sessions read task by task: wins on tasks v10 never solves, losses on tasks v10 always solves
    print("\n   (d) candidate minus base in solved tasks, all sessions: " + ", ".join(f"{a} {d:+d}" for _, a, d, _ in diffs))
    big = [(nm, a, d) for nm, a, d, _ in diffs if abs(d) >= 3]
    print(f"       of {len(diffs)} comparisons {sum(abs(d) <= 2 for _, _, d, _ in diffs)} are within +-2; beyond it: " + (", ".join(f"{nm} {a} {d:+d}" for nm, a, d in big) or "none"))
    print("       task by task, every arm that is not plain v10 (never / always = how v10 ended on that task in all of its recorded runs, tasks with at least two v10 runs):")
    print("       session              arm                 solved on never-solved tasks          failed on always-solved tasks        on the sometimes-solved tasks (arm / base of that session)")
    tot_w = tot_l = tot_nv = tot_al = 0
    wins = []
    for name, arms in sess.items():
        bname = next(a for a in arms if a in V10 or a == "v36_nograph")
        for a in arms:
            if a in V10:
                continue
            ts = [t for t in arms[a] if t in arms[bname]]
            nv = [t for t in ts if t in never]
            al = [t for t in ts if t in always]
            mx = [t for t in ts if t in mixed]
            w = [t for t in nv if arms[a][t].get("resolved")]
            l_ = [t for t in al if not arms[a][t].get("resolved")]
            wins += [f"{t} by {a} in session {name} (v10: {cnt[t][0]} of {cnt[t][1]})" for t in w]
            tot_w += len(w); tot_l += len(l_); tot_nv += len(nv); tot_al += len(al)
            base_mx = "-" if a == bname else str(sum(bool(arms[bname][t].get("resolved")) for t in mx))
            print(f"       {name:19s}  {a:18s}  {len(w)} of {len(nv):2d} {('(' + ', '.join(w) + ')') if w else '':24s}   {len(l_)} of {len(al):2d} {('(' + ', '.join(l_) + ')') if l_ else '':28s}"
                  f"   {sum(bool(arms[a][t].get('resolved')) for t in mx)} / {base_mx} of {len(mx)}")
    print(f"       all of them together: solved a never-solved task {tot_w} times in {tot_nv} tries" + (f" ({'; '.join(wins)})" if wins else "") + f"; failed an always-solved task {tot_l} times in {tot_al} tries")
    print("       -> on these tasks an arm can only show a gain by solving a task v10 never solves, and a loss by failing one v10 always solves")
