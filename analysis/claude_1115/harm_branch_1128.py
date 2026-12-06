#!/usr/bin/env python3
"""What the HARM branch of the 11/28 plan does, outcome by outcome (written 2026-11-28 01:50 KST).
The swap rule is the one of outbox/gemma4_wrongfix/harm_swap_check.py (reviewer, 11/27), typed in unchanged:
  LB evidence for v12 +0.44 (SE 0.73); V4 evidence (W-L)*58/108 with SE sqrt(W+L)*58/108; precision-weighted mean = posterior;
  a swap v12 -> v69 run 1 is called justified when 0.48 - posterior >= 0.64 (uniform prior) and 0.38 - posterior >= 0.72 (budget prior).
That script prints W = 1, 2, 3 only.  Here W starts at 0.
The chance model is the team's own (analysis/v4sub_v78_summary.py): 108 pairs, a pair is discordant with probability q
(two runs of one bundle differ on 4.85% of pairs: 10 of 206; and 6.2%: 8 of 130 between days), split W/L by the true effect."""
import math
from math import comb

S = 58 / 108
LB, LBSE = 10 - 9.56, 0.73


def post(w, l):
    if w + l == 0:
        return LB
    v4, v4se = (w - l) * S, math.sqrt(w + l) * S
    w1, w2 = 1 / LBSE ** 2, 1 / v4se ** 2
    return (w1 * LB + w2 * v4) / (w1 + w2)


def swap_both(w, l):
    p = post(w, l)
    return (0.48 - p >= 0.64) and (0.38 - p >= 0.72)


def sign_p(k, n):
    return sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n if n else 1.0


def harm(w, l):
    return l - w >= 3 and sign_p(l, w + l) < 0.10


def passed(w, l):
    return w - l >= 3 and sign_p(w, w + l) < 0.10


print("1) the rule, outcome by outcome (HARM outcomes only; posterior = v12 on the LB scale in tasks)")
print("   W  L  L-W  sign p   posterior   both priors favour the swap")
for w in range(0, 4):
    for l in range(w + 3, w + 14):
        if harm(w, l) and (l <= w + 8 or swap_both(w, l) != swap_both(w, l - 1)):
            print(f"   {w}  {l:2d}  {l - w:2d}   {sign_p(l, w + l):.4f}   {post(w, l):+.2f}       {'YES' if swap_both(w, l) else 'no'}")
print("   smallest L with a YES: " + ", ".join(f"W={w}: L={next(l for l in range(w, 80) if harm(w, l) and swap_both(w, l))}" for w in range(0, 4)))
print("   for comparison, the v78 result W=2 L=8: posterior %+.2f -> %s" % (post(2, 8), "YES" if swap_both(2, 8) else "no"))

print("\n2) how often each branch is reached (108 pairs)")
print("   q      true effect   PASS    HARM    HARM and swap favoured by both priors    of which W = 0")
for q in (0.0485, 0.062):
    for eff in (0.0, +0.0076, -0.01, -0.02, -0.03):
        a, b = q / 2 + eff / 2, q / 2 - eff / 2
        ph = pp = ps = ps0 = 0.0
        for w in range(0, 45):
            for l in range(0, 45):
                pr = comb(108, w) * comb(108 - w, l) * a ** w * b ** l * (1 - a - b) ** (108 - w - l)
                if harm(w, l):
                    ph += pr
                    if swap_both(w, l):
                        ps += pr
                        ps0 += pr * (w == 0)
                if passed(w, l):
                    pp += pr
        print(f"   {100 * q:.2f}%  {100 * eff:+5.2f} %p     {100 * pp:5.1f}%  {100 * ph:5.1f}%  {100 * ps:5.1f}%                                   {100 * ps0:5.1f}%")
print("   (+0.76 %p is the LB evidence for v12, +0.44 of 58 tasks, read as a solve-rate difference)")

print("\n3) the same question with the exact likelihood of (W, L) instead of a normal approximation whose SE comes from the outcome")
print("   d = v12 on the LB scale (tasks of 58), prior N(+0.44, 0.73) (the same LB evidence); a pair is W with probability q/2 + d/116, L with q/2 - d/116")
print("   (the script's scaling, 58/108 per pair of 108); q has the prior Beta(19, 319): 18 differing pairs of 336 between two runs of one bundle")
try:
    import numpy as np
    ds = np.linspace(-4, 4, 1601)
    qs = np.linspace(0.002, 0.25, 500)
    D, Q = np.meshgrid(ds, qs, indexing="ij")
    E = D / 58
    prior = np.exp(-0.5 * ((D - LB) / LBSE) ** 2) * Q ** 18 * (1 - Q) ** 318
    ok = Q > np.abs(E) + 1e-9

    def exact(w, l, n=108):
        a = np.where(ok, Q / 2 + E / 2, 1e-12)
        b = np.where(ok, Q / 2 - E / 2, 1e-12)
        ll = w * np.log(a) + l * np.log(b) + (n - w - l) * np.log(1 - a - b)
        p = np.where(ok, prior * np.exp(ll - ll[ok].max()), 0.0)
        pd = p.sum(axis=1)
        pd /= pd.sum()
        m = float((pd * ds).sum())
        return m, float(pd[ds <= -0.34].sum())

    print("   W  L  L-W   exact posterior mean   P(d <= -0.34)   the script's posterior")
    for w, l in ((3, 3), (0, 3), (0, 4), (1, 5), (1, 6), (2, 7), (2, 8), (3, 9), (0, 5), (1, 7), (2, 9), (3, 10), (0, 6), (1, 8), (2, 10), (1, 12)):
        m, pr = exact(w, l)
        print(f"   {w}  {l:2d}  {l - w:2d}     {m:+.2f}                 {100 * pr:5.1f}%          {post(w, l):+.2f}{'   HARM' if harm(w, l) else ''}")
    print("   smallest L - W at which the exact posterior mean is at or below -0.34: " + ", ".join(
        f"W={w}: {next(l for l in range(w, 60) if exact(w, l)[0] <= -0.34) - w}" for w in range(0, 5)))
    thr = {w: next(l for l in range(w, 70) if exact(w, l)[0] <= -0.34) for w in range(0, 13)}
    print("   how often HARM comes with an exact posterior mean at or below -0.34 (108 pairs):")
    for q in (0.0485, 0.062):
        for eff in (0.0, -0.01, -0.03):
            a, b = q / 2 + eff / 2, q / 2 - eff / 2
            tot = sum(comb(108, w) * comb(108 - w, l) * a ** w * b ** l * (1 - a - b) ** (108 - w - l)
                      for w in range(0, 13) for l in range(0, 60) if harm(w, l) and l >= thr[w])
            print(f"      q {100 * q:.2f}%, true effect {100 * eff:+.0f} %p: {100 * tot:4.1f}%")
except ImportError:
    print("   numpy is not installed here; section 3 skipped")
