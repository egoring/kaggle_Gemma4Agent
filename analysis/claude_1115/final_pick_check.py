#!/usr/bin/env python3
"""The numbers for the final pick, from a fresh public leaderboard file and the v69 draws so far.  Written 2026-11-23.

Run from the repository root (numpy only; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/final_pick_check.py <public leaderboard csv> --v69 10,11,<draw 3>,... [--invalid 3,...] [--tau-v69 0.7]

  <public leaderboard csv>  the file Kaggle gives for the public leaderboard (columns Rank, TeamId, TeamName,
                            LastSubmissionDate, Score, SubmissionCount, ...); our row is the one named T1
  --v69      tasks solved (of 58) by the v69 draws in the order they were submitted
  --invalid  1-based numbers of draws that are not counted (a run the user ruled out, e.g. output under 62 KiB)
  --tau-v69  only for checking this script against the 11/21 document: fixes the tie place of the v69 runs

No team name is printed.  Nothing is written.  It prints
 1  the board: teams, bronze line, the groups around it, our place
 2  where our candidate submissions stand inside a tie group today (share of the group that is ahead)
 3  bronze chance of the pairs, with those tie places (simulation of final2_private_1121.py, same seed)
 4  the v69 series: the team's 4-draw rule and the proposed 8-draw rule, what the draws say about its true effect d,
    keep against swap
 5  the two submissions each outcome points to, and whether the calculation of section 4 supports the swap
The choice itself is the user's.

Changed 2026-11-23 20:00 KST after fable-bot's read-only review: section 5 used to count in how many of 8 comparisons the swap
was ahead and warned only below 4 of 8.  The 8 were 2 priors x 2 runs x 2 case sets, the two runs nearly the same, so a rule
that is just passed gave exactly 4 of 8 (one prior for the swap, one against) and no warning.  Section 5 now shows the two
priors separately, calls the swap supported only if it is ahead under both, and gives the outcome for rule A alone and
for rule B.  A line that starts with NOTE means that the rule and the calculation disagree.  Sections 1 to 4 compute what
they did before.
"""
import argparse
import contextlib
import importlib.util
import io
import math
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("csv")
ap.add_argument("--v69", default="10,11")
ap.add_argument("--invalid", default="")
ap.add_argument("--tau-v69", type=float, default=None)
args = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("f2sel", os.path.join(HERE, "final2_selected_1123.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)
g = F.load(args.csv)
MU, SD = g["MU_OURS"], g["SD_OURS"]

# our candidate submissions: label, time submitted (UTC, as in the leaderboard file), Kaggle submission id, public tasks
CAND = {
    "v10": ("v10_temp10 of 10/10", "2026-10-10 12:48", "57042593", 10),
    "v12": ("v12_noscratch of 10/13", "2026-10-13 09:52", "57138844", 10),
    "v46r1": ("v46_argguard run 1 of 11/08", "2026-11-08 00:53", "58109935", 11),
    "v69r1": ("v69_nog_time10 run 1 of 11/18", "2026-11-18 00:20", "58487052", 10),
    "v69r2": ("v69_nog_time10 run 2 of 11/19", "2026-11-19 00:06", "58530977", 11),
}

# ---------------------------------------------------------------- 1
rows, hist, ge, ours = g["rows"], g["hist"], g["ge"], g["ours"][0]
n_all = len(rows)
cut = int(0.10 * n_all)
k_line = g["k_line"]
last_day = max(r["LastSubmissionDate"] for r in rows)[:10]
print(f"1) public leaderboard file: {n_all} teams, latest submission date in it {last_day}; bronze = first {cut} places")
print("   teams with at least k tasks: " + ", ".join(f"{k}: {ge(k)}" for k in (14, 13, 12, 11, 10, 9)))
inside = cut - ge(k_line + 1)
print(f"   the line falls in the group with {k_line} tasks: {hist[k_line]} teams, {inside} of them inside, {hist[k_line] - inside} outside")
print(f"   our row: rank {ours['rank']}, best public score {ours['k']} tasks, {ours['n']} submissions; {ours['rank'] - cut} places from the line")

# ---------------------------------------------------------------- 2
groups = g["groups"]
print("\n2) share of a tie group that stands ahead of a score first reached at the time of each candidate")
print("   (order inside a group = time the score was reached; teams with one submission show that time)")
TAU = {}
print("   candidate                        " + "   ".join(f"group of {k:2d}" for k in (12, 11, 10, 9)) + "    used (mean of the middles of 11 and 10)")
info = {}
for k in (12, 11, 10, 9):
    grp = sorted(groups[k], key=lambda r: r["rank"])
    single = [(i, r["LastSubmissionDate"]) for i, r in enumerate(grp) if r["n"] == 1]
    info[k] = (len(grp), single, sum(1 for a, b in zip(single, single[1:]) if b[1] < a[1]))
for key, (label, when, ref, pub) in CAND.items():
    cells, mids = [], {}
    for k in (12, 11, 10, 9):
        G, single, _ = info[k]
        lo = max([i for i, x in single if x <= when], default=-1) + 1
        hi = min([i for i, x in single if x > when], default=G)
        cells.append(f"{100 * lo / G:3.0f}-{100 * hi / G:3.0f}%  ")
        mids[k] = (lo + hi) / (2 * G)
    TAU[key] = round((mids[11] + mids[10]) / 2, 2)
    print(f"   {label:32s} " + "   ".join(cells) + f"   {TAU[key]:.2f}")
print("   teams with one submission in the groups of 12, 11, 10, 9: " + ", ".join(f"{len(info[k][1])} of {info[k][0]}" for k in (12, 11, 10, 9))
      + "; their dates out of order: " + ", ".join(str(info[k][2]) for k in (12, 11, 10, 9)))
gi = sorted(groups[ours["k"]], key=lambda r: r["rank"])
pos = [i for i, r in enumerate(gi) if r["TeamName"] == "T1"][0]
print(f"   check with our own row: {pos} of {len(gi)} ahead of us in the group of {ours['k']} tasks = {100 * pos / len(gi):.0f}% (we reached 11 tasks on 11/08)")
if args.tau_v69 is not None:
    TAU["v69r1"] = TAU["v69r2"] = args.tau_v69
    print(f"   --tau-v69 given: the v69 runs are placed at {args.tau_v69:.2f} instead")

print("   tie places used below: " + ", ".join(f"{CAND[k][0].split(' of ')[0]}{' ' + CAND[k][0].split(' of ')[1] if k.startswith('v69') else ''} {TAU[k]:.2f}" for k in CAND))

# ---------------------------------------------------------------- 3
DS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)
pairs = [("keep", (TAU["v10"], 0.0), (TAU["v12"], 0.0))]
pairs += [(f"swap1 {d}", (TAU["v10"], 0.0), (TAU["v69r1"], d)) for d in DS]
pairs += [(f"swap2 {d}", (TAU["v10"], 0.0), (TAU["v69r2"], d)) for d in DS]
pairs += [("v10+v46", (TAU["v10"], 0.0), (TAU["v46r1"], 0.0)), ("auto", (TAU["v46r1"], 0.0), (TAU["v69r2"], 0.0)), ("v10 alone", (TAU["v10"], 0.0), None)]
F.PAIRS = pairs
with contextlib.redirect_stdout(io.StringIO()):
    res = F.run(g, "now")
best = [i for i, (sf, sh) in enumerate(F.SCEN) if sf >= 1.5]
ALL = list(range(15))


def av(j, idx):
    return sum(res[j][i] for i in idx) / len(idx)


def pair(j):
    return f"{100 * av(j, ALL):5.1f}% / {100 * av(j, best):5.1f}%"


print("\n3) bronze chance on the simulated private leaderboard: average of the 15 field cases / of the 9 cases with a field SD of 1.5 or more")
print("   (3,000 simulated leaderboards per case, so about one point of noise)")
print(f"   keep v10 + v12:                                  {pair(0)}")
print("   v12 replaced by a v69 run whose true effect is d:  " + "  ".join(f"d +{d:.2f}" for d in DS))
for name, off in (("run 1 (11/18)", 1), ("run 2 (11/19)", 1 + len(DS))):
    for idx, tag in ((ALL, "15 cases"), (best, " 9 cases")):
        print(f"      {name}, {tag}:                          " + "  ".join(f"{100 * av(off + i, idx):6.1f}%" for i in range(len(DS))))
j0 = 1 + 2 * len(DS)
print(f"   v10 + v46 run 1:                                 {pair(j0)}")
print(f"   the pair Kaggle shows ticked (v46 run 1 + v69 run 2, d 0): {pair(j0 + 1)}")
print(f"   v10 alone:                                       {pair(j0 + 2)}")


def break_even(off, idx):
    keep = av(0, idx)
    vals = [av(off + i, idx) for i in range(len(DS))]
    if vals[0] >= keep:
        return 0.0
    for i in range(1, len(DS)):
        if vals[i] >= keep:
            return DS[i - 1] + (DS[i] - DS[i - 1]) * (keep - vals[i - 1]) / (vals[i] - vals[i - 1])
    return None


BE = {(off, tag): break_even(off, idx) for off in (1, 1 + len(DS)) for idx, tag in ((ALL, "all"), (best, "best"))}
fmt = lambda x: "above +1.50" if x is None else f"+{x:.2f}"
print(f"   the swap to run 1 is not worse than keeping from d = {fmt(BE[(1, 'all')])} (15 cases), {fmt(BE[(1, 'best')])} (9 cases); to run 2 from {fmt(BE[(1 + len(DS), 'all')])}, {fmt(BE[(1 + len(DS), 'best')])}")

# ---------------------------------------------------------------- 4
draws = [int(x) for x in args.v69.split(",") if x.strip()]
invalid = {int(x) for x in args.invalid.split(",") if x.strip()}
valid = [x for i, x in enumerate(draws, 1) if i not in invalid]
print(f"\n4) v69 draws given: {draws}" + (f"; not counted: draw {sorted(invalid)}" if invalid else "") + f"; counted {len(valid)}, sum {sum(valid)}, mean {sum(valid) / len(valid):.2f} (family {MU}, SD {SD})")
# rule A, the team's (gemma4_최종정리_20261121.md 2-2): four draws of the same zip add up to 42 or more -> the swap of v12 is discussed
# rule B, proposed in final-choice-1121 section 4: if the first four add up to 41 or more, four more draws are made and
#         the swap is a candidate only if the eight add up to 83 or more
if len(valid) >= 4:
    s4 = sum(valid[:4])
    rule4 = "PASS" if s4 >= 42 else "FAIL"
    print(f"   rule A (team): the first four add up to {s4}; 42 or more is needed -> {rule4}")
else:
    left = 4 - len(valid)
    rule4 = "OPEN"
    print(f"   rule A (team): {len(valid)} of four draws are in; the remaining {left} must add up to {42 - sum(valid)} or more -> OPEN")
if len(valid) >= 8:
    s4, s8 = sum(valid[:4]), sum(valid[:8])
    rule8 = "PASS" if s4 >= 41 and s8 >= 83 else "FAIL"
    print(f"   rule B (proposed): first four {s4} (41 or more needed), eight {s8} (83 or more needed) -> {rule8}")
elif len(valid) >= 4:
    s4 = sum(valid[:4])
    left = 8 - len(valid)
    need = 83 - sum(valid)
    rule8 = "FAIL" if s4 < 41 else "OPEN"
    print(f"   rule B (proposed): first four {s4} -> " + ("the series ends -> FAIL" if s4 < 41 else f"four more draws; the remaining {left} must add up to {need} or more ({need / left:.2f} each) -> OPEN"))
else:
    left = 4 - len(valid)
    rule8 = "OPEN"
    print(f"   rule B (proposed): the remaining {left} of the first four must add up to {41 - sum(valid)} or more for draws 5 to 8 to be made -> OPEN")


def pmf(mu, sd):
    s = math.sqrt(sd * sd - 1.0 / 12.0)
    P1 = lambda zz: 0.5 * (1.0 + math.erf(zz / math.sqrt(2.0)))
    p = {k: P1((k + 0.5 - mu) / s) - P1((k - 0.5 - mu) / s) for k in range(0, 30)}
    t = sum(p.values())
    return {k: v / t for k, v in p.items()}


like = []
for d in DS:
    p = pmf(MU + d, SD)
    like.append(math.prod(p[x] for x in valid))
PRIOR_FN = (lambda d: 1.0, lambda d: math.exp(-(d - 0.30) ** 2 / (2 * 0.35 ** 2)))
PRIORS = (("every d from 0 to +1.5 equally likely beforehand", [PRIOR_FN[0](d) for d in DS]),
          ("prior centred on +0.30 (SD 0.35), the budget model", [PRIOR_FN[1](d) for d in DS]))
SHORT = ("every d equally likely", "prior centred on +0.30")
EXT = tuple(-1.0 + 0.25 * i for i in range(4)) + DS                 # the grid with harmful bundles added, for the one line below
prior_mean = [sum(d * x for d, x in zip(DS, pr)) / sum(pr) for _, pr in PRIORS]
below = []
for fn in PRIOR_FN:
    we = [fn(d) * math.prod(pmf(MU + d, SD)[x] for x in valid) for d in EXT]
    below.append(sum(x for d, x in zip(EXT, we) if d < 0) / sum(we))
print("   what the counted draws say about d (grid 0 to +1.5 in steps of 0.25), and the bronze chance of keeping v12 against swapping it for a v69 run")
print(f"   (before any draw the two priors put the mean of d at +{prior_mean[0]:.2f} and +{prior_mean[1]:.2f}; the grid stops at 0, so a bundle that does harm is not on it:"
      f" on a grid from -1 the weight below 0 would be {100 * below[0]:.1f}% and {100 * below[1]:.1f}% with these draws)")
VERDICT = {}
for pi, (name, prior) in enumerate(PRIORS):
    w = [a * c for a, c in zip(prior, like)]
    t = sum(w)
    w = [x / t for x in w]
    mean_d = sum(d * x for d, x in zip(DS, w))
    print(f"   {name}: mean of d +{mean_d:.2f}; P(d >= 0.5) {100 * sum(x for d, x in zip(DS, w) if d >= 0.5):.0f}%, P(d >= 1) {100 * sum(x for d, x in zip(DS, w) if d >= 1.0):.0f}%")
    for ri, (off, run_name) in enumerate(((1, "run 1"), (1 + len(DS), "run 2"))):
        cells = []
        for si, (idx, tag) in enumerate(((ALL, "15 cases"), (best, "9 cases"))):
            keep = av(0, idx)
            swap = sum(x * av(off + i, idx) for i, x in enumerate(w))
            cells.append(f"{tag}: keep {100 * keep:.1f}%, swap {100 * swap:.1f}% ({100 * (swap - keep):+.1f})")
            VERDICT[(pi, ri, si)] = 100 * (swap - keep)
        print(f"      swap to {run_name}: " + "; ".join(cells))

# ---------------------------------------------------------------- 5
print("\n5) what each outcome points to (the user decides)")
c = CAND
EVEN = 1.0                                                           # points of bronze chance; a smaller difference counts as even
print(f"   no rule passed: {c['v10'][0]} (id {c['v10'][2]}, public 0.17) + {c['v12'][0]} (id {c['v12'][2]}, public 0.17)")
print(f"   a rule passed and the calculation supports the swap: {c['v10'][0]} (id {c['v10'][2]}) + {c['v69r1'][0]} (id {c['v69r1'][2]}, public 0.17); run 2 (id {c['v69r2'][2]}, public 0.18) stands one day later")
print(f"   today: rule A {rule4}, rule B {rule8}")
print(f"   the calculation of section 4, swap to run 1 minus keep in points of bronze chance (15 cases / 9 cases); under {EVEN:.0f} point either way counts as even")
words = []
for pi in range(len(PRIORS)):
    a, b = VERDICT[(pi, 0, 0)], VERDICT[(pi, 0, 1)]
    words.append("swap ahead" if min(a, b) >= EVEN else "keep ahead" if max(a, b) <= -EVEN else "even or mixed")
    print(f"      {SHORT[pi] + ':':24s} {a:+5.1f} / {b:+5.1f} -> {words[-1]}")
supported = all(x == "swap ahead" for x in words)
print(f"   the swap is supported only if it is ahead under both priors in both case sets (plan, section 3-3) -> {'supported' if supported else 'not supported'}")


def verdict(state, open_text):
    if state == "PASS":
        return ("passed, and the calculation supports the swap -> candidate pair v10 + v69 run 1" if supported else
                "NOTE passed, but the calculation does not support the swap -> v10 + v12 stay by the plan's reading; put both in front of the user")
    if state == "FAIL":
        return ("NOTE failed, but the calculation supports the swap -> v10 + v12 stay by the rule; put both in front of the user" if supported else
                "failed -> v10 + v12")
    return open_text


print("   if only rule A is in use: " + verdict(rule4, "open -> v10 + v12 until the four draws are in"))
print("   if rule B is in use:      " + verdict(rule8, "open -> v10 + v12 until the eight draws are in; if they are not all scored by 12/02 20:59 KST, the line of rule A applies"))
