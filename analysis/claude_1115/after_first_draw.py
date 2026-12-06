"""After the first draw of a 4-draw series is known: how likely is the series still to pass the rule?
Written 2026-11-17.  Rule (card t_b061d337): same zip on 4 days; stop if the first two draws sum to 19 or less; pass if all four sum to 42 or more.
Per-draw model as in lb_rule_numbers.py section 8: normal, mean and SD of our 16 family draws, with the same half-point corrections.
Run:  python3 analysis/claude_1115/after_first_draw.py > analysis/claude_1115/after_first_draw_out.txt
"""
import itertools, math
fam = [9] * 6 + [10] * 8 + [11] + [8]; n = len(fam); mu = sum(fam) / n; sd = math.sqrt(sum((x - mu) ** 2 for x in fam) / (n - 1))
def Phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def given_first(x, m, s, steps=4000):
    """P(second draw keeps the series going), P(pass) when the first draw was x and later draws have mean m, SD s"""
    lo = 19.5 - x; hi = m + 8 * s; h = (hi - lo) / steps; tot = 0.0
    for i in range(steps):
        d2 = lo + (i + 0.5) * h
        tot += math.exp(-0.5 * ((d2 - m) / s) ** 2) / (s * math.sqrt(2 * math.pi)) * (1 - Phi((41.5 - x - d2 - 2 * m) / (s * math.sqrt(2)))) * h
    return 1 - Phi((lo - m) / s), tot
print(f"family: {n} draws, mean {mu:.2f}, SD {sd:.2f}; values {sorted(set(fam))} with counts {[fam.count(v) for v in sorted(set(fam))]}")
print("\n1) chance that the series still passes, by the first draw (normal model); columns = true effect of the candidate per draw")
effects = (0.0, 0.2, 0.3, 0.5)
print("   first draw   " + "   ".join(f"+{d:.1f}" for d in effects) + "      chance the second draw keeps it going (no effect / +0.3)")
for x in (8, 9, 10, 11, 12):
    cells = [given_first(x, mu + d, sd)[1] for d in effects]
    print(f"   {x:2d}           " + "  ".join(f"{c:5.1%}" for c in cells) + f"      {given_first(x, mu, sd)[0]:4.0%} / {given_first(x, mu + 0.3, sd)[0]:4.0%}")
print("\n2) the same with no effect, counted exactly from the 16 family draws (each later draw is one of those 16 values)")
for x in (8, 9, 10, 11):
    ok = sum(1 for d2, d3, d4 in itertools.product(fam, repeat=3) if x + d2 >= 20 and x + d2 + d3 + d4 >= 42)
    print(f"   first draw {x:2d}: passes in {ok} of {n ** 3} = {ok / n ** 3:.2%}")
print(f"\n3) how often the first draw is 9 or less: no effect {Phi((9.5 - mu) / sd):.0%} (in the family {sum(1 for v in fam if v <= 9)} of {n}), effect +0.3 {Phi((9.5 - mu - 0.3) / sd):.0%}")
