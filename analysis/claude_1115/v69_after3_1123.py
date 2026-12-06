#!/usr/bin/env python3
"""v69 after its third draw (10, 11, 9): what the fourth draw has to be, and how likely.  Written 2026-11-23 23:00 KST.

  python3 -I analysis/claude_1115/v69_after3_1123.py > analysis/claude_1115/v69_after3_1123_out.txt

Draw model as in final2_private_1121.py section 5: a draw is round(N(9.56 + d, 0.73)) public tasks of 58; d = the true
effect of v69 over the 8-minute family.  Priors as in final_pick_check.py.  No input files.
"""
import collections
import math

MU, SD = 9.56, 0.73
DRAWS = (10, 11, 9)
DS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)


def pmf(mu, sd):
    s = math.sqrt(sd * sd - 1.0 / 12.0)
    P1 = lambda zz: 0.5 * (1.0 + math.erf(zz / math.sqrt(2.0)))
    p = {k: P1((k + 0.5 - mu) / s) - P1((k - 0.5 - mu) / s) for k in range(0, 30)}
    t = sum(p.values())
    return {k: v / t for k, v in p.items()}


def sum_of(p, k):
    out = {0: 1.0}
    for _ in range(k):
        nxt = collections.defaultdict(float)
        for a, pa in out.items():
            for c, pc in p.items():
                nxt[a + c] += pa * pc
        out = dict(nxt)
    return out


S = sum(DRAWS)
fam = pmf(MU, SD)
print(f"v69 draws {list(DRAWS)}: sum {S}, mean {S / len(DRAWS):.2f}; the 8-minute family: mean {MU}, SD {SD}")
print(f"a family draw (d = 0) is 9 or fewer in {100 * sum(v for k, v in fam.items() if k <= 9):.1f}% of draws, exactly 9 in {100 * fam[9]:.1f}%, 11 or more in {100 * sum(v for k, v in fam.items() if k >= 11):.1f}%")
print(f"the mean of three draws has a standard error of {SD / math.sqrt(3):.2f}; the three draws stand {S / 3 - MU:+.2f} above the family mean")
print(f"rule A (team): the four draws add up to 42 or more -> draw 4 must be {42 - S} or more")
print(f"rule B (proposed): the first four add up to 41 or more -> draw 4 must be {41 - S} or more; then the eight must add up to 83 or more")
print()
print("chance in %, by the true effect d:            " + "  ".join(f"+{d:.2f}" for d in DS))
ROWS = (("draw 4 is 11 or more", lambda p: sum(v for k, v in p.items() if S + k >= 41)),
        ("draw 4 is 12 or more (rule A passes)", lambda p: sum(v for k, v in p.items() if S + k >= 42)),
        ("draw 4 is 11 or more and the eight reach 83", lambda p: sum(v1 * sum(v4 for k4, v4 in sum_of(p, 4).items() if S + k1 + k4 >= 83) for k1, v1 in p.items() if S + k1 >= 41)),
        ("draw 4 is 11 or more and the eight reach 87", lambda p: sum(v1 * sum(v4 for k4, v4 in sum_of(p, 4).items() if S + k1 + k4 >= 87) for k1, v1 in p.items() if S + k1 >= 41)))
table = []
for label, f in ROWS:
    vals = [100 * f(pmf(MU + d, SD)) for d in DS]
    table.append(vals)
    print(f"   {label:44s}" + "  ".join(f"{v:5.1f}" for v in vals))
print()
like = [math.prod(pmf(MU + d, SD)[x] for x in DRAWS) for d in DS]
for name, prior in (("every d from 0 to +1.5 equally likely beforehand", [1.0] * len(DS)),
                    ("prior centred on +0.30 (SD 0.35)", [math.exp(-(d - 0.30) ** 2 / (2 * 0.35 ** 2)) for d in DS])):
    w = [a * b for a, b in zip(prior, like)]
    t = sum(w)
    w = [x / t for x in w]
    print(f"{name}: mean of d after the three draws +{sum(d * x for d, x in zip(DS, w)):.2f}")
    for (label, _), vals in zip(ROWS, table):
        print(f"   {label}: {sum(x * v for x, v in zip(w, vals)):.1f}%")
