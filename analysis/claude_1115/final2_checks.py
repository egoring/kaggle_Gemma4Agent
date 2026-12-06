"""Checks on final2_tracker_sim.py: (1) does the fitted field reproduce the public histogram, (2) how deep inside our
tie group the bronze line falls (the share of tied teams that can be ahead of us before we drop out), (3) arithmetic spot checks.
Run: python final2_checks.py <leaderboard.json>
"""
import math, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.stats import norm
import final2_tracker_sim as M

print("(1) public best histogram: actual vs expected under the fitted prior (teams' real submission counts)")
actual = collections.Counter(M.bests.tolist())
for sigma, half in ((0.7, False), (1.05, False), (1.5, False), (1.5, True)):
    k_eff = np.ceil(M.ks / 2) if half else M.ks.astype(float)
    w, post = M.fit(k_eff, sigma)
    exp = collections.Counter()
    for b in range(0, 18):
        Fb = norm.cdf((b + 0.5 - M.MU_GRID[None, :]) / sigma) ** k_eff[:, None]
        Fb1 = (norm.cdf((b - 0.5 - M.MU_GRID[None, :]) / sigma) ** k_eff[:, None]) if b > 0 else 0.0
        exp[b] = float(((Fb - Fb1) * w[None, :]).sum())
    row = " ".join(f"{b}:{actual.get(b, 0)}/{exp[b]:.0f}" for b in range(6, 15))
    print(f"  sigma_f={sigma} k_eff={'k/2' if half else 'k'}: tasks:actual/expected  {row}   max abs error {max(abs(actual.get(b, 0) - exp[b]) for b in range(0, 18)):.0f}")

print("\n(2) depth of the bronze line inside the 11-task private tie group (when the line is at 11)")
print("    we stay inside bronze if the share of tied teams ahead of us is below this depth; our share: v10 0.10-0.12, v12 0.23-0.24 (public-score groups 9..12)")
rng = M.rng
for sigma, half in ((0.7, False), (0.9, False), (1.05, False), (1.5, False), (1.2, True), (1.5, True)):
    k_eff = np.ceil(M.ks / 2) if half else M.ks.astype(float)
    w, post = M.fit(k_eff, sigma)
    depths = []; share_early1 = []; share_early2 = []
    cut = int(math.floor(0.10 * (M.N + 1)))
    for _ in range(4):
        mu = M.draw_mu(post, 250)
        fin = M.private_final(mu, sigma, M.ks[None, :] >= 2)
        above = (fin > 11).sum(1); tie = (fin == 11)
        ok = (above < cut) & (above + tie.sum(1) >= cut)
        depths.extend(((cut - above[ok]) / tie.sum(1)[ok]).tolist())
        share_early1.extend(((tie & M.before_T1[None, :]).sum(1)[ok] / tie.sum(1)[ok]).tolist())
        share_early2.extend(((tie & M.before_T2[None, :]).sum(1)[ok] / tie.sum(1)[ok]).tolist())
    d = np.array(depths)
    if len(d):
        print(f"  sigma_f={sigma} k_eff={'k/2' if half else 'k'}: line at 11 in {len(d) / 1000:.2f} of runs; depth p10/median/p90 = {np.quantile(d, 0.1):.2f}/{np.median(d):.2f}/{np.quantile(d, 0.9):.2f}; "
              f"tied teams ahead of v10 {np.mean(share_early1):.2f}, ahead of v12 {np.mean(share_early2):.2f}")
    else:
        print(f"  sigma_f={sigma} k_eff={'k/2' if half else 'k'}: line never at 11")

print("\n(3) spot checks")
R = M.R
p11 = 1 - norm.cdf((10.5 - 9.9 * R) / (0.4 * math.sqrt(R)))
p12 = 1 - norm.cdf((11.5 - 9.9 * R) / (0.4 * math.sqrt(R)))
print(f"  our private mean {9.9 * R:.2f}, SD {0.4 * math.sqrt(R):.2f}: P(one run >= 11) = {p11:.3f}, P(>= 12) = {p12:.4f}, P(max of two >= 11) = {1 - (1 - p11) ** 2:.3f}")
print(f"  bronze cut for {M.N + 1} teams: rank <= {int(math.floor(0.10 * (M.N + 1)))}")
