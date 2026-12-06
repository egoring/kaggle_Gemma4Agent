"""Which per-run SD of the field does the tracker data itself prefer, and where does our bronze chance flip?
Run: python final2_sigma_scan.py <leaderboard.json>   (imports final2_tracker_sim.py from the same folder)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.stats import norm
import final2_tracker_sim as M

def loglik(k_eff, sigma):
    Fb = norm.cdf((M.bests[:, None] + 0.5 - M.MU_GRID[None, :]) / sigma)
    Fb1 = norm.cdf((M.bests[:, None] - 0.5 - M.MU_GRID[None, :]) / sigma)
    Fb1[M.bests == 0] = 0.0
    L = np.maximum(Fb ** k_eff[:, None] - Fb1 ** k_eff[:, None], 1e-300)
    w = np.full(len(M.MU_GRID), 1 / len(M.MU_GRID))
    for _ in range(600):
        post = L * w; post /= post.sum(1, keepdims=True); w = post.mean(0)
    return float(np.log((L * w).sum(1)).sum())

print("log-likelihood of every team's (submission count, public best) under a free-form prior over true means:")
print(f"{'sigma_f':>8s} {'k_eff = k':>12s} {'k_eff = k/2':>12s}")
rows = []
for s in (0.35, 0.5, 0.7, 0.85, 1.0, 1.2, 1.5, 2.0):
    a = loglik(M.ks.astype(float), s); b = loglik(np.ceil(M.ks / 2), s)
    rows.append((s, a, b)); print(f"{s:8.2f} {a:12.1f} {b:12.1f}")
best = max(max(r[1], r[2]) for r in rows)
print("relative to the best:", ", ".join(f"{s}: {a - best:.0f} / {b - best:.0f}" for s, a, b in rows))

print("\nwhere the current picks (v10 + v12) flip, finer grid:")
print(f"{'sigma_f':>8s} {'k_eff':>5s} | line above / on / below our score | v10+v12 | v10 + late X(+1) | v10 + late lottery")
for half in (False, True):
    for s in (0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0):
        r, w = M.scenario(s, half, M.N + 1, 9.9, 0.4, verbose=False)
        print(f"{s:8.2f} {'k/2' if half else 'k':>5s} | {w[0]:.2f} / {w[1]:.2f} / {w[2]:.2f} | {r['v10 + v12 (now)']:.2f} | {r['v10 + late X mean+1']:.2f} | {r['v10 + late lottery X (same mean, SD 1.6)']:.2f}")
