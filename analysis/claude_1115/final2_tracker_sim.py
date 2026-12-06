"""Final-2 selection re-run on the tracker's real per-team data (Gemma 4 Developer Agent, written 2026-11-15).

Input : docs/data/leaderboard.json of github.com/kawchar85/gemma4-agent-leaderboard (snapshot 2026-11-01T01:59Z, 4,298 teams).
Model : team i has a true public mean mu_i (tasks/58) and per-run SD sigma_f; its public best is the max of k_i runs.
        A prior over mu is fitted by EM to every team's own (k_i, best_i); mu_i is then drawn from team i's posterior.
        Private LB: 62 tasks, same solve rate; a team keeps 2 picks (1 if it has a single submission); final = max.
        Ties are ordered by the time the team first reached its public best (validated on the public LB: predicted
        rank 1043 vs tracker rank 1044 for our team).  Bronze = top 10 %.
Ours  : v10 (2026-10-10T12:48Z) and v12 (2026-10-13T09:52Z), public mean MU_O with run SD S_O; a late pick loses every tie.
Knobs : sigma_f (run-to-run SD of the field), k_eff (k or k/2: how many of a team's submissions count as tries at its
        final quality), field size at the deadline, our own mean/SD, one prior for all teams or one per submission-count band.
Run   : python final2_tracker_sim.py <leaderboard.json>      (fixed seed; the output is identical on every run)
Checks: final2_checks.py (fit to the public histogram, depth of the line inside the tie group), final2_sigma_scan.py, final2_sens.py
"""
import json, math, sys
import numpy as np
from scipy.stats import norm

PATH = sys.argv[1]
OUR = "17011731"
T1, T2 = "2026-10-10T12:48:50Z", "2026-10-13T09:52:42Z"
R = 62 / 58
MU_GRID = np.arange(0.0, 16.01, 0.25)
N_SIM = 1500
rng = np.random.default_rng(20261115)

d = json.load(open(PATH))
hist = d["history"]
tasks = lambda s: int(math.ceil(s * 58 - 1e-9))
ks, bests, tb, late_joiner = [], [], [], []
for r in d["leaderboard"]:
    tid = str(r["team_id"])
    if tid == OUR:
        continue
    ev = hist.get(tid, [])
    fb = next((e for e in ev if abs(e["score"] - r["score"]) < 1e-9), None)
    ks.append(max(1, r["submission_count"] or len(ev) or 1))
    bests.append(tasks(r["score"]))
    tb.append(fb["submitted_at"] if fb else r["submitted_at"])
    late_joiner.append(bool(ev) and not ev[0]["baseline"] and ev[0]["submitted_at"] >= "2026-10-18")
ks, bests, tb, late_joiner = np.array(ks), np.array(bests), np.array(tb), np.array(late_joiner)
N = len(ks)
before_T1, before_T2 = tb < T1, tb < T2
print(f"field: {N} teams (ours removed); late joiners (first submission >= 10/18): {late_joiner.sum()}")


K_BANDS = [(1, 2), (3, 5), (6, 10), (11, 16), (17, 10 ** 6)]


def fit(k_eff, sigma, by_band=False):
    """EM for a free-form prior over the true mean; by_band=True fits one prior per submission-count band."""
    if by_band:
        post = np.zeros((len(ks), len(MU_GRID)))
        for lo, hi in K_BANDS:
            m = (ks >= lo) & (ks <= hi)
            post[m] = _fit(k_eff[m], bests[m], sigma)[1]
        return None, post
    return _fit(k_eff, bests, sigma)


def _fit(k_eff, bests, sigma):
    Fb = norm.cdf((bests[:, None] + 0.5 - MU_GRID[None, :]) / sigma)
    Fb1 = norm.cdf((bests[:, None] - 0.5 - MU_GRID[None, :]) / sigma)
    Fb1[bests == 0] = 0.0
    L = np.maximum(Fb ** k_eff[:, None] - Fb1 ** k_eff[:, None], 1e-300)
    w = np.full(len(MU_GRID), 1 / len(MU_GRID))
    for _ in range(400):
        post = L * w
        post /= post.sum(1, keepdims=True)
        w = post.mean(0)
    post = L * w
    post /= post.sum(1, keepdims=True)
    return w, post


def draw_mu(post, n):
    c = np.cumsum(post, axis=1)
    u = rng.random((n, post.shape[0]))
    idx = (u[:, :, None] > c[None, :, :]).sum(2).clip(0, len(MU_GRID) - 1)
    return MU_GRID[idx]


def private_final(mu, sigma, two):
    a = np.rint(rng.normal(mu * R, sigma * math.sqrt(R))).clip(0, 62)
    b = np.rint(rng.normal(mu * R, sigma * math.sqrt(R))).clip(0, 62)
    return np.where(two, np.maximum(a, b), a)


def scenario(sigma_f, half_k, n_final, mu_o, s_o, verbose=True, by_band=False):
    k_eff = np.ceil(ks / 2) if half_k else ks.astype(float)
    w, post = fit(k_eff, sigma_f, by_band)
    res ={k: 0 for k in ("v10 only", "v10 + v12 (now)", "v10 + v12 if both were late", "v10 + late X same mean", "v10 + late X mean+1", "v10 + late X mean+2",
                          "v10 + late lottery X (same mean, SD 1.6)")}
    worlds = np.zeros(3)
    line_scores = []
    n_new = max(0, n_final - N - 1)
    lj = np.flatnonzero(late_joiner)
    B = 250
    done = 0
    while done < N_SIM:
        n = min(B, N_SIM - done)
        mu = draw_mu(post, n)
        fin = private_final(mu, sigma_f, ks[None, :] >= 2)
        if n_new:
            pick = rng.choice(lj, size=(n, n_new))
            # newcomers until the deadline: resampled from the late joiners, with mu drawn from those teams' posteriors
            mu_all = draw_mu(post, n)
            mu_new = np.take_along_axis(mu_all, pick, axis=1)
            fin_new = private_final(mu_new, sigma_f, ks[pick] >= 2)
        n_field = N + n_new
        cut = int(math.floor(0.10 * (n_field + 1)))
        A = np.rint(rng.normal(mu_o * R, s_o * math.sqrt(R), n))
        C = np.rint(rng.normal(mu_o * R, s_o * math.sqrt(R), n))
        sx = math.sqrt(s_o ** 2 + 0.4 ** 2)
        X0 = np.rint(rng.normal(mu_o * R, sx * math.sqrt(R), n))
        X1 = np.rint(rng.normal((mu_o + 1) * R, sx * math.sqrt(R), n))
        X2 = np.rint(rng.normal((mu_o + 2) * R, sx * math.sqrt(R), n))
        XL = np.rint(rng.normal(mu_o * R, 1.6 * math.sqrt(R), n))

        def rank(score, early1, late):
            above = (fin > score[:, None]).sum(1) + ((fin_new > score[:, None]).sum(1) if n_new else 0)
            tie = fin == score[:, None]
            tie_new = (fin_new == score[:, None]).sum(1) if n_new else 0
            e1 = (tie & before_T1[None, :]).sum(1)
            e2 = (tie & before_T2[None, :]).sum(1)
            allt = tie.sum(1) + 0.5 * tie_new          # a late pick loses to the snapshot field and to half of the newcomers
            return above + np.where(late, allt, np.where(early1, e1, e2)) + 1

        def bronze(second, late_second=True, both_late=False):
            if second is None:
                s = A; e1 = np.ones(n, bool); late = np.zeros(n, bool)
            else:
                s = np.maximum(A, second)
                a_wins = A >= second
                e1 = a_wins
                late = (~a_wins) & late_second
            if both_late:
                late = np.ones(n, bool)
            return (rank(s, e1, late) <= cut)

        res["v10 only"] += bronze(None).sum()
        res["v10 + v12 (now)"] += bronze(C, late_second=False).sum()
        res["v10 + v12 if both were late"] += bronze(C, both_late=True).sum()
        res["v10 + late X same mean"] += bronze(X0).sum()
        res["v10 + late X mean+1"] += bronze(X1).sum()
        res["v10 + late X mean+2"] += bronze(X2).sum()
        res["v10 + late lottery X (same mean, SD 1.6)"] += bronze(XL).sum()
        # where does the line fall relative to our (v10, v12) score?
        allfin = np.concatenate([fin, fin_new], axis=1) if n_new else fin
        line = -np.sort(-allfin, axis=1)[:, cut - 1]
        ours = np.maximum(A, C)
        worlds += [(line > ours).sum(), (line == ours).sum(), (line < ours).sum()]
        line_scores.extend(line.tolist())
        done += n
    for k in res:
        res[k] /= N_SIM
    worlds /= N_SIM
    ls = np.array(line_scores)
    if verbose:
        mean_mu = (post * MU_GRID).sum(1)
        print(f"\nsigma_f={sigma_f} k_eff={'k/2' if half_k else 'k'} prior={'per k band' if by_band else 'shared'} teams_at_deadline={N + 1 + n_new} ours: mean {mu_o}, SD {s_o}")
        print(f"  fitted true mean of the field: median {np.median(mean_mu):.1f}, p90 {np.quantile(mean_mu, 0.9):.1f}, share with true mean above ours: {(mean_mu > mu_o).mean():.3f}")
        print(f"  private bronze line (tasks/62): " + ", ".join(f"{int(v)}: {(ls == v).mean():.2f}" for v in np.unique(ls)))
        print(f"  line above our score {worlds[0]:.2f} | line on our score {worlds[1]:.2f} | line below our score {worlds[2]:.2f}")
        for k, v in res.items():
            print(f"  P(bronze) {k:42s} {v:.2f}")
    return res, worlds


if __name__ == "__main__":
    grid = [(0.5, False), (0.7, False), (1.05, False), (1.5, False), (0.7, True), (1.05, True), (1.5, True)]
    summary = []
    for sigma_f, half_k in grid:
        r, w = scenario(sigma_f, half_k, N + 1, 9.9, 0.4)
        summary.append((sigma_f, half_k, "snapshot", r, w))
    for sigma_f, half_k in [(0.7, False), (1.05, False), (1.5, False)]:
        r, w = scenario(sigma_f, half_k, 6000, 9.9, 0.4)
        summary.append((sigma_f, half_k, "6000 teams", r, w))
    for sigma_f, half_k in [(0.7, False), (1.05, False), (1.5, False)]:
        r, w = scenario(sigma_f, half_k, N + 1, 9.7, 0.6)
        summary.append((sigma_f, half_k, "ours 9.7/0.6", r, w))
    for sigma_f, half_k in [(0.7, False), (1.05, False), (1.5, False), (2.0, False)]:
        r, w = scenario(sigma_f, half_k, N + 1, 9.9, 0.4, by_band=True)
        summary.append((sigma_f, half_k, "prior per k", r, w))
    print("\n=== summary: P(bronze) ===")
    keys = list(summary[0][3].keys())
    print(f"{'sigma_f':>7s} {'k_eff':>5s} {'variant':>13s} | above  on    below | " + " | ".join(f"{k[:24]:>24s}" for k in keys))
    for s, h, v, r, w in summary:
        print(f"{s:7.2f} {'k/2' if h else 'k':>5s} {v:>13s} | {w[0]:.2f}  {w[1]:.2f}  {w[2]:.2f} | " + " | ".join(f"{r[k]:24.2f}" for k in keys))
