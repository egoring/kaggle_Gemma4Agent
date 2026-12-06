"""Two sensitivities for final2_tracker_sim.py: (a) effective tries 0.75*k, (b) tie order by a team's FIRST tracked
submission instead of the time it first reached its best (an upper bound on how many tied teams are ahead of us).
Run: python final2_sens.py <leaderboard.json>
"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import final2_tracker_sim as M

print("(a) effective number of tries = 0.75 * k")
orig_ks = M.ks.copy()
for s in (1.05, 1.2, 1.5):
    M.ks = np.maximum(1, np.ceil(orig_ks * 0.75)).astype(int)
    r, w = M.scenario(s, False, M.N + 1, 9.9, 0.4, verbose=False)
    print(f"  sigma_f={s}: line above/on/below {w[0]:.2f}/{w[1]:.2f}/{w[2]:.2f} | v10+v12 {r['v10 + v12 (now)']:.2f} | v10 + late X(+1) {r['v10 + late X mean+1']:.2f}")
M.ks = orig_ks

print("(b) tie order by first tracked submission (upper bound on teams ahead of us)")
d = json.load(open(sys.argv[1])); hist = d["history"]
tf = []
for r in d["leaderboard"]:
    tid = str(r["team_id"])
    if tid == M.OUR: continue
    ev = hist.get(tid, [])
    tf.append(ev[0]["submitted_at"] if ev else r["submitted_at"])
tf = np.array(tf)
b1, b2 = M.before_T1.copy(), M.before_T2.copy()
M.before_T1, M.before_T2 = tf < M.T1, tf < M.T2
print(f"  share of all teams ahead of v10: {M.before_T1.mean():.2f} (central reading {b1.mean():.2f}); ahead of v12: {M.before_T2.mean():.2f} ({b2.mean():.2f})")
for s in (1.05, 1.5, 2.0):
    r, w = M.scenario(s, False, M.N + 1, 9.9, 0.4, verbose=False)
    print(f"  sigma_f={s}: v10+v12 {r['v10 + v12 (now)']:.2f} | v10 only {r['v10 only']:.2f}")
