#!/usr/bin/env python3
"""What final_pick_check.py says for v69 series that have not happened yet, on a given public leaderboard file.  2026-11-23.

Run from the repository root (about two minutes; the leaderboard file is downloaded data, hence -I):
  python3 -I analysis/claude_1115/final_pick_scenarios_1123.py <public leaderboard csv> > analysis/claude_1115/final_pick_scenarios_1123_out.txt

Part 1 runs final_pick_check.py once per made-up series and keeps the lines that carry the verdict (its sections 3, 4, 5).
Part 2: from the present state (draws 10 and 11), how often a series reaches a sum, by the true effect d.  Draw model as in
final2_private_1121.py section 5: a draw is round(N(9.56 + d, 0.73)); draws 5 to 8 are made only if the first four reach 41.
The series are examples, not forecasts.  No team name is printed.  Nothing is written.
"""
import collections
import math
import os
import subprocess
import sys

CSV = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
SERIES = ("10,11", "10,11,10,10", "10,11,10,11", "10,11,11,12", "10,11,10,11,10,10,10,10", "10,11,10,11,10,11,10,10",
          "10,11,10,11,11,11,11,11", "10,11,11,11,11,11,11,11")
KEEP = ("every d equally likely:", "prior centred on +0.30:", "the swap is supported only", "if only rule A is in use:", "if rule B is in use:")

print("1) final_pick_check.py on made-up v69 series (the first two draws are the real ones)")
first = True
for v in SERIES:
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "final_pick_check.py"), CSV, "--v69", v], capture_output=True, text=True, check=True).stdout.splitlines()
    if first:
        for line in out:
            if line.startswith("1) ") or "tie places used below" in line or line.strip().startswith("keep v10 + v12:") or "is not worse than keeping from" in line:
                print("   " + line.strip())
        first = False
    xs = [int(x) for x in v.split(",")]
    print(f"   series {v}: {len(xs)} draws, sum {sum(xs)}")
    for line in out:
        t = line.strip()
        if t.startswith(KEEP):
            print("      " + t)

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


print("\n2) from draws 10 and 11 (sum 21): chance in % that the series reaches a sum, by the true effect d")
print("   true d:                                                    " + "  ".join(f"+{d:.2f}" for d in DS))
rows = [("the four draws reach 42 (rule A)", None, 42)] + [(f"the first four reach 41 and the eight reach {t}" + (" (rule B)" if t == 83 else ""), 41, t) for t in (83, 85, 86, 87, 88)]
for label, gate, target in rows:
    cells = []
    for d in DS:
        p = pmf(MU + d, SD)
        s2, s4 = sum_of(p, 2), sum_of(p, 4)
        if gate is None:
            val = sum(v for k, v in s2.items() if 21 + k >= target)
        else:
            val = sum(v2 * sum(v4 for k4, v4 in s4.items() if 21 + k2 + k4 >= target) for k2, v2 in s2.items() if 21 + k2 >= gate)
        cells.append(f"{100 * val:5.1f}")
    print(f"   {label:58s} " + "  ".join(cells))
