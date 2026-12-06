#!/usr/bin/env python3
"""Numbers for last_tries_plan_1123.md: how many more leaderboard draws can be scored, what a v74 series could show,
the team-merger count and the GPU quota left.  Written 2026-11-23 23:40 KST.

  python3 -I analysis/claude_1115/last_tries_numbers_1123.py > analysis/claude_1115/last_tries_numbers_1123_out.txt

Draw model as in v69_after3_1123.py: a draw is round(N(9.56 + d, 0.73)) public tasks of 58; d = the true effect of the
bundle over the 8-minute family.  No input files.  Times are KST.
Sections 5 and 6 (added 2026-11-23 23:50) are about the checks the LoRA v6 design sets for itself
(reviewer-bot outbox gemma4_lora_v6/design.md): the 40-task A/B and the two-draw leaderboard rule.
"""
import collections
import datetime as dt
import math

MU, SD = 9.56, 0.73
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


print("1) draws that can still be scored")
print("   one submission is scored at a time; the next one goes in when the score of the previous one is out")
START = dt.datetime(2026, 11, 24, 0, 0)          # assumed time of the next submission (KST)
LAST = dt.datetime(2026, 12, 2, 20, 59)          # a score counts if it is out by then (plan of 11/23, section 3-1)
COUNT = {}
for wait in (24.1, 28.2, 31.5):                  # waits seen: v69 run 2, v69 run 3, v73 run 1
    for gap in (0.0, 3.0):                       # hours between a score and the next submission
        t, times = START, []
        while True:
            t = t + dt.timedelta(hours=wait)
            if t > LAST:
                break
            times.append(t)
            t = t + dt.timedelta(hours=gap)
        COUNT[(wait, gap)] = len(times)
        print(f"   wait {wait:4.1f} h, {gap:.0f} h before the next submission: {len(times)} scored by 12/02 20:59; scores at "
              + ", ".join(x.strftime("%m/%d %H:%M") for x in times))
print(f"   so after v69 draw 4 there is room for {min(COUNT.values()) - 1} to {max(COUNT.values()) - 1} more draws")
print()

print("2) a v74 series after v69 has ended (first draw 9 or fewer -> stop, as in the team's rule for trial bundles)")
print("   chance in %, by the true effect d:                 " + "  ".join(f"+{d:.2f}" for d in DS))
fam = pmf(MU, SD)
RULES = (("first draw is 10 or more", 1, None),
         ("five scored, sum 52 or more (mean 10.4)", 5, 52),
         ("six scored, sum 62 or more (mean 10.33)", 6, 62),
         ("five scored, sum 54 or more (mean 10.8)", 5, 54),
         ("six scored, sum 65 or more (mean 10.83)", 6, 65))
for label, n, need in RULES:
    vals = []
    for d in DS:
        p = pmf(MU + d, SD)
        if need is None:
            vals.append(100 * sum(v for k, v in p.items() if k >= 10))
        else:
            rest = sum_of(p, n - 1)
            vals.append(100 * sum(v1 * sum(v for s, v in rest.items() if k1 + s >= need) for k1, v1 in p.items() if k1 >= 10))
    print(f"   {label:48s}" + "  ".join(f"{v:5.1f}" for v in vals))
print("   (the mean of the 8-minute family is itself known to +-0.18; a family 0.18 higher is the column between 0 and +0.25)")
print()

print("3) team merger")
days = (dt.date(2026, 11, 25) - dt.date(2026, 9, 23)).days + 1
OURS = 37                                        # rows on the submissions page on 11/23 16:12 KST
print(f"   days from the start date 9/23 to the merger deadline 11/25, both counted: {days}; one submission a day -> the merged team may have {days} at most")
print(f"   ours: {OURS} (11/23 16:12 KST) -> the other team may have {days - OURS} at most; {days - OURS - 1} if v69 draw 4 goes in before the merger")
print()

print("4) Kaggle GPU quota (estimate; the real number is on the Kaggle screen)")
WEEK, USED_1121, V5_WALL = 30.0, 9.4, 9034.3 / 3600.0
left = WEEK - USED_1121 - 2 * V5_WALL
print(f"   {WEEK:.0f} h a week, a 4xL4 session counts double; team estimate of use by 11/21: {USED_1121} h; the LoRA v5 check of 11/23 ran {V5_WALL:.2f} h")
print(f"   left until the reset of 11/28 09:00: about {left:.1f} quota hours = {left / 2:.1f} h of 4xL4; one 12-task check needs about 6.5 quota hours")

print()

print("5) the 40-task A/B of the LoRA v6 design: 40 tasks, one run per arm; pass = the adapter arm solves 3 or more tasks")
print("   more AND a one-sided sign test on the tasks where the two arms differ gives p < 0.10")
def ab_pass(n, p, q):
    a_p, b_p = q * (1 - p), p * (1 - q)              # adapter only / base only, per task
    c_p = 1 - a_p - b_p
    tot = 0.0
    for a in range(n + 1):
        for b in range(n + 1 - a):
            if a - b < 3:
                continue
            m = a + b
            sign = sum(math.comb(m, x) for x in range(a, m + 1)) / 2 ** m
            if sign >= 0.10:
                continue
            tot += math.comb(n, a) * math.comb(n - a, b) * a_p ** a * b_p ** b * c_p ** (n - a - b)
    return tot
QS = (0.00, 0.05, 0.10, 0.15, 0.20, 0.30)
print("   chance to pass in %; rows: solve rate of the base arm on those tasks; columns: how much higher the adapter arm's rate is")
print("   base rate    " + "  ".join(f"+{x:.2f}" for x in QS))
for p0 in (0.10, 0.20, 0.30):
    print(f"   {p0:.2f}         " + "  ".join(f"{100 * ab_pass(40, p0, p0 + x):5.1f}" for x in QS))
print("   smallest outcomes that pass: 4 tasks to 0, 5 to 0, 6 to 1, 7 to 2, 8 to 2 (3 to 0 gives p = 0.125, 5 to 1 gives 0.109)")
print()

print("6) the leaderboard rule of the LoRA v6 design: first draw 10 or fewer -> stop; two draws add up to 22 or more -> talk about the swap")
print("   chance in %, by the net effect d on the leaderboard:   " + "  ".join(f"+{d:.2f}" for d in DS))
r1, r2 = [], []
for d in DS:
    pm = pmf(MU + d, SD)
    r1.append(100 * sum(v for k, v in pm.items() if k >= 11))
    r2.append(100 * sum(v1 * sum(v2 for k2, v2 in pm.items() if k1 + k2 >= 22) for k1, v1 in pm.items() if k1 >= 11))
print(f"   {'first draw is 11 or more':52s}" + "  ".join(f"{v:5.1f}" for v in r1))
print(f"   {'first is 11 or more and the two reach 22':52s}" + "  ".join(f"{v:5.1f}" for v in r2))
print("   an adapter that is 1.12 times slower per request loses 0.22 to 0.54 tasks a draw to the time cap and goes past 12 h in")
print("   13 to 23% of runs (adapter_time_cost_out.txt); d above is what is left after that")
