"""Numbers behind the 4-draw swap rule recorded on 2026-11-17 (card t_b061d337): the same zip is submitted on 4 different
days; the candidate replaces slot 2 when its 4 public scores (tasks solved out of 58) sum to 42 or more; it is dropped
after 2 draws when those sum to 19 or less.  Baseline: our no-effect family, 15 public draws
(five 9s, eight 10s, one 11, plus v59's 8): mean 9.60, SD 0.74.
Two calculations: a normal approximation with a half-point continuity correction, and exact counting on the 15 observed
draws shifted by the true effect.  No file is read.
Run:  python3 analysis/claude_1115/lb_rule_numbers.py > analysis/claude_1115/lb_rule_numbers_out.txt
"""
from itertools import product
from math import erf, exp, pi, sqrt
fam = [9] * 5 + [10] * 8 + [11] + [8]
mu = sum(fam) / len(fam); sd = sqrt(sum((x - mu) ** 2 for x in fam) / (len(fam) - 1))
def Phi(z): return 0.5 * (1 + erf(z / sqrt(2)))
def normal_rule(d, s, stop=True, n=4000):
    """P(stopped after 2), P(pass) for true effect d and per-draw SD s; sum of 2 ~ N(2m, 2s^2), integrate over it."""
    m = mu + d; s2 = s * sqrt(2)
    p_stop = Phi((19.5 - 2 * m) / s2) if stop else 0.0
    lo = 19.5 if stop else 2 * m - 10 * s2; hi = 2 * m + 10 * s2; h = (hi - lo) / n; tot = 0.0
    for i in range(n):
        x = lo + (i + 0.5) * h
        dens = exp(-0.5 * ((x - 2 * m) / s2) ** 2) / (s2 * sqrt(2 * pi))
        tot += dens * (1 - Phi((41.5 - x - 2 * m) / s2)) * h
    return p_stop, tot
print(f"baseline family: n={len(fam)}, mean {mu:.2f}, SD {sd:.2f}")
print("\n1) the card's three figures (normal approximation, continuity correction, each condition on its own, SD 0.74)")
print(f"   no-effect bundle reaches a 4-draw sum >= 42: {1 - Phi((41.5 - 4 * mu) / (2 * 0.74)):.1%}")
print(f"   +1 bundle reaches a 4-draw sum >= 42:        {1 - Phi((41.5 - 4 * (mu + 1)) / (2 * 0.74)):.1%}")
print(f"   +1 bundle dropped at the early stop:         {Phi((19.5 - 2 * (mu + 1)) / (0.74 * sqrt(2))):.1%}")
print(f"   no-effect bundle, if the per-draw SD were 1.5: {1 - Phi((41.5 - 4 * mu) / (2 * 1.5)):.1%}")
print("\n2) both conditions together (a candidate passes only if it is not dropped after 2 draws AND its 4-draw sum is >= 42)")
print("   per-draw SD   true effect   dropped after 2   passes   mean submissions used")
for s in (0.74, 1.0, 1.5):
    for d in (0, 0.5, 1, 2):
        ps, pp = normal_rule(d, s)
        print(f"   {s:10.2f}   +{d:<10}   {ps:14.1%}   {pp:6.1%}   {2 + 2 * (1 - ps):.2f}")
print("\n3) the old rule for comparison (two draws on different days, both >= 11), SD 0.74")
for d in (0, 0.5, 1, 2):
    p1 = 1 - Phi((10.5 - (mu + d)) / 0.74); print(f"   true +{d}: passes {p1 * p1:.1%}")
print("\n4) exact counting on the 15 observed draws, each shifted by the true effect (new rule with the early stop)")
for d in (0, 1, 2):
    tot = stop = ok = 0
    for c in product(fam, repeat=4):
        v = [x + d for x in c]; tot += 1
        if v[0] + v[1] <= 19: stop += 1
        elif sum(v) >= 42: ok += 1
    old = sum(1 for c in product(fam, repeat=2) if min(c) + d >= 11) / len(fam) ** 2
    print(f"   true +{d}: dropped after 2: {stop / tot:.1%}, passes {ok / tot:.1%}   (old rule: {old:.1%})")
print("\n5) several candidates: chance that at least one no-effect candidate passes (SD 0.74, both conditions)")
p0 = normal_rule(0, 0.74)[1]
for k in (1, 2, 3, 4, 5): print(f"   {k} candidates: {1 - (1 - p0) ** k:.1%}")
print("\n6) submissions needed: each no-effect candidate uses %.2f on average, each +1 candidate %.2f" % (2 + 2 * (1 - normal_rule(0, 0.74)[0]), 2 + 2 * (1 - normal_rule(1, 0.74)[0])))
print("\n7) checking the baseline with a v36 re-draw before a swap: chance that the re-draw scores 11 or more (SD 0.74)")
print("   baseline shift   one re-draw >= 11   two re-draws both >= 11")
for d in (0, 0.5, 1):
    p1 = 1 - Phi((10.5 - (mu + d)) / 0.74); print(f"   +{d:<14}   {p1:15.1%}   {p1 * p1:10.1%}")
print(f"   in the 15 observed draws, {sum(x >= 11 for x in fam)} was 11 or more")


# ---- added 2026-11-17 (morning), after v60 scored 9 and compare_v67 / the local stand-in both failed: only leaderboard draws are left
fam2 = fam + [9]                                  # v60_nog_hygiene, 9 of 58
mu2 = sum(fam2) / len(fam2); sd2 = sqrt(sum((x - mu2) ** 2 for x in fam2) / (len(fam2) - 1))
def rule_at(m, s, n=4000):
    """Same rule as normal_rule, for a candidate whose own per-draw mean is m."""
    s2 = s * sqrt(2); p_stop = Phi((19.5 - 2 * m) / s2)
    lo = 19.5; hi = 2 * m + 10 * s2; h = (hi - lo) / n; tot = 0.0
    for i in range(n):
        x = lo + (i + 0.5) * h
        tot += exp(-0.5 * ((x - 2 * m) / s2) ** 2) / (s2 * sqrt(2 * pi)) * (1 - Phi((41.5 - x - 2 * m) / s2)) * h
    return p_stop, tot
print(f"\n8) with v60's 9 the no-effect family has n={len(fam2)}, mean {mu2:.2f}, SD {sd2:.2f}; the rule for small true effects (both conditions)")
print("   true effect   dropped after 2   passes   mean submissions used")
for d in (0, 0.1, 0.2, 0.3, 0.5, 1):
    ps, pp = rule_at(mu2 + d, sd2)
    print(f"   +{d:<10}   {ps:14.1%}   {pp:6.1%}   {2 + 2 * (1 - ps):.2f}")
tot = stop = ok = 0
for c in product(fam2, repeat=4):
    tot += 1
    if c[0] + c[1] <= 19: stop += 1
    elif sum(c) >= 42: ok += 1
print(f"   exact counting on the 16 observed draws, no effect: dropped after 2: {stop / tot:.1%}, passes {ok / tot:.1%}")
p0 = rule_at(mu2, sd2)[1]
print("   chance that at least one of k no-effect candidates passes: " + ", ".join(f"k={k}: {1 - (1 - p0) ** k:.1%}" for k in (1, 2, 3)))
