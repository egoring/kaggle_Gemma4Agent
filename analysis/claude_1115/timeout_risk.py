"""How likely is a larger per-task budget to run past the 12-hour limit, given only what we can observe?
Written 2026-11-17.  The scoring run time of our bundles cannot be read (no API field, not shown on the page), so the
baseline total B is unknown.  What we do know: our 8-minute / 28-call bundles have always completed, and the 10-minute
bundle v15_time10 completed once.  This script turns that into a range for B and a timeout chance per candidate.
A planning model, not a measurement.
Run from the repo root:  python3 analysis/claude_1115/timeout_risk.py . > analysis/claude_1115/timeout_risk_out.txt

Model: a run's total (hours, as the scorer counts it) ~ Normal(ratio x B, SD).  Ratio = the candidate's total divided by
the 8 / 28 total, from budget_relief_model.py section 5 (mix C and the largest of four task mixes).  SD 0.40 h is the
run-to-run SD of a 120-task total from tool_cap_projection.py.  B has a flat prior between a lower end (our projection of
agent time only, 9.8 h, or 10.3 h if per-task setup adds at least half an hour) and 11.8 h.  Evidence: every completed run.
"""
import glob, json, math, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
def Phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
# completed leaderboard runs of 8-minute / 28-call bundles (eval_config read from the bundle folder); the 0.03 run is left out
done = []
for line in open(f"{ROOT}/results/scoring_time.jsonl"):
    if not line.strip(): continue
    d = json.loads(line); name = str(d.get("note")).split(" ")[0]
    if d.get("status") != "COMPLETE" or d.get("score") in (None, "", "0.03"): continue
    cand = [p for p in glob.glob(f"{ROOT}/submissions/{name}*/eval_config.yaml")]
    if not cand: continue
    cfg = open(sorted(cand, key=len)[0]).read()
    t = re.search(r"max_time_minutes:\s*(\d+)", cfg); c = re.search(r"max_tool_calls:\s*(\d+)", cfg)
    if t and c and (int(t[1]), int(c[1])) == (8, 28): done.append((d["ref"], name))
print(f"completed leaderboard runs of 8-minute / 28-call bundles in results/scoring_time.jsonl: {len(done)}")
print("   " + ", ".join(n for _, n in done))
N8 = len(done)
RATIO = {"v69: 10 min": (1.049, 1.059), "12 min": (1.085, 1.101), "10 min + 34 calls": (1.125, 1.127), "15 min": (1.122, 1.143), "v68: 34 calls": (1.055, 1.057)}
def posterior(lo, hi, sd, r10, k69=0, n=4000):
    xs = [lo + (i + 0.5) * (hi - lo) / n for i in range(n)]
    w = [Phi((12 - b) / sd) ** N8 * Phi((12 - r10 * b) / sd) ** (1 + k69) for b in xs]
    s = sum(w); return xs, [v / s for v in w]
def summary(xs, w):
    cum = 0.0; q = {}
    for x, v in zip(xs, w):
        cum += v
        for p in (0.05, 0.5, 0.95):
            if p not in q and cum >= p: q[p] = x
    return q
def risk(xs, w, r, sd, draws=1): return sum(v * (1 - Phi((12 - r * b) / sd) ** draws) for b, v in zip(xs, w))
for lo, sd in ((9.8, 0.40), (10.3, 0.40), (9.8, 0.60)):
    print(f"\nprior for the baseline total: flat from {lo} to 11.8 h; run-to-run SD {sd:.2f} h")
    for which, idx in (("ratios of mix C", 0), ("largest ratios", 1)):
        xs, w = posterior(lo, 11.8, sd, RATIO["v69: 10 min"][idx]); q = summary(xs, w)
        print(f"  {which}: baseline after the evidence: median {q[0.5]:.2f} h, 90% range {q[0.05]:.2f} to {q[0.95]:.2f} h")
        print("    candidate            chance the first draw runs out of time   chance of at least one in four draws")
        for name, rr in RATIO.items():
            print(f"    {name:20s} {risk(xs, w, rr[idx], sd):6.1%}                                    {risk(xs, w, rr[idx], sd, 4):6.1%}")
        for k in (1, 4):
            xs2, w2 = posterior(lo, 11.8, sd, RATIO["v69: 10 min"][idx], k69=k)
            print(f"    after v69 completes {k} time(s): first draw of 12 min {risk(xs2, w2, RATIO['12 min'][idx], sd):5.1%}, of 10 min + 34 calls {risk(xs2, w2, RATIO['10 min + 34 calls'][idx], sd):5.1%}")

# the 4-draw rule together with the time limit: a series must finish four draws without a timeout and then reach 42
out = open(f"{ROOT}/analysis/claude_1115/budget_relief_model_out.txt").read()
CFG = {"v69: 10 min": (10, 28), "12 min": (12, 28), "10 min + 34 calls": (10, 34), "v68: 34 calls": (8, 34)}
cons = {}
for m in re.finditer(r"^\s+(\d+) / (\d+)\s+[\d.]+ / [\d.]+\s+\+([\d.]+)\s+\+[\d.]+\s+\+[\d.]+\s+\+([\d.]+)\s+([\d.]+)% \.\.\. ([\d.]+)%", out, re.M):
    cons[(int(m[1]), int(m[2]))] = (m[3], m[4], float(m[5]) / 100, float(m[6]) / 100)
opt = {(int(m[1]), int(m[2])): (m[3], int(m[4]) / 100) for m in re.finditer(r"^\s+(\d+) / (\d+)\s+\+([\d.]+)\s+(\d+)%", out.split("3b)")[1].split("\n4)")[0], re.M)}
print("\nseries outcome with the time limit included (prior 9.8 to 11.8 h, SD 0.40 h; the two numbers = ratios of mix C / largest ratios)")
print("  candidate            gain per draw (conservative; optimistic)   four draws without a timeout   passes the rule: conservative low .. high; optimistic")
for name, key in CFG.items():
    c, o = cons[key], opt[key]; fin = []
    for idx in (0, 1):
        xs, w = posterior(9.8, 11.8, 0.40, RATIO["v69: 10 min"][idx]); fin.append(1 - risk(xs, w, RATIO[name][idx], 0.40, 4))
    lo, hi = min(fin), max(fin)
    print(f"  {name:20s} +{c[0]}~{c[1]}; +{o[0]}                        {lo:4.0%} ~ {hi:4.0%}                    {c[2] * lo:5.1%} .. {c[3] * hi:5.1%}; {o[1] * lo:4.0%} ~ {o[1] * hi:4.0%}")
