"""Numbers behind my review (2026-11-19) of two team documents: previous-competition methods and submission candidates.
Run from the repo root:
  python3 analysis/claude_1115/plan_review_1119.py . > analysis/claude_1115/plan_review_1119_out.txt
Counts, seconds, probabilities and task ids only.

Model of one leaderboard draw: an integer number of solved tasks with mean 9.56 + effect and SD 0.73.
9.56 and 0.73 come from our 16 draws (lb_rule_numbers.py); the wider family with seven more draws has mean 9.41 and SD 0.94.
The integer is a rounded normal whose own SD is sqrt(SD^2 - 1/12), so that the rounded value has the SD measured on the
integer scores (rounding adds 1/12 to the variance).
"""
import collections, json, math, os, sys
from datetime import datetime, timedelta, timezone

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
MU, SD = 9.56, 0.73
MU_WIDE, SD_WIDE = 9.41, 0.94
Phi = lambda z: 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def pmf(mu, sd):
    sd = math.sqrt(sd * sd - 1.0 / 12.0)
    p = {k: Phi((k + 0.5 - mu) / sd) - Phi((k - 0.5 - mu) / sd) for k in range(0, 30)}
    t = sum(p.values())
    return {k: v / t for k, v in p.items() if v > 1e-15}


def add(a, b):
    o = collections.defaultdict(float)
    for x, px in a.items():
        for y, py in b.items(): o[x + y] += px * py
    return dict(o)


def series(mu, sd, need=42):
    """Rules of the candidates document: stop after draw 1 if it is 9 or less; stop after draw 2 if the first two add up
    to 19 or less; otherwise four draws; pass if the four add up to `need` or more.
    (The extra draw after a 6 or 7, and after 5 or less, is left out: it needs extra slots and is rare.)"""
    p = pmf(mu, sd); two = add(p, p); four = add(two, two)
    plain = sum(v for k, v in four.items() if k >= need)
    stop1 = sum(v for k, v in p.items() if k <= 9)
    stop2 = sum(p[a] * p[b] for a in p for b in p if a >= 10 and a + b <= 19)
    ok = 0.0
    for a in p:
        if a <= 9: continue
        for b in p:
            if a + b <= 19: continue
            ok += p[a] * p[b] * sum(v for k, v in two.items() if a + b + k >= need)
    return plain, ok, stop1, stop2, stop1 * 1 + stop2 * 2 + (1 - stop1 - stop2) * 4


print("1) the 4-draw rule: chance that four draws add up to 42 or more")
print("   base mean, SD   effect   without stop rules   with the stop rules   stops after draw 1   stops after draw 2   slots used on average")
for mu0, sd in ((MU, SD), (MU_WIDE, SD_WIDE)):
    for d in (0.0, 0.24, 0.45, 0.72, 0.78, 1.0, 1.3):
        pl, ok, s1, s2, sl = series(mu0 + d, sd)
        print(f"   {mu0:4.2f}, {sd:4.2f}      +{d:4.2f}   {100 * pl:17.1f}%   {100 * ok:18.1f}%   {100 * s1:17.1f}%   {100 * s2:17.1f}%   {sl:20.2f}")
chk = pmf(MU, SD); m_ = sum(k * v for k, v in chk.items()); v_ = sum((k - m_) ** 2 * v for k, v in chk.items())
print(f"   check of the draw model: mean {m_:.2f}, SD {math.sqrt(v_):.2f}; chance of each value: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in sorted(chk.items()) if v >= 0.005))
z = (41.5 - 4 * (MU + 1.0)) / (2 * SD)
print(f"   the document's formula (normal sum, continuity 41.5) for +1.00: {100 * (1 - Phi(z)):.1f}%  (the document says about 73%)")
z0 = (41.5 - 4 * MU) / (2 * SD)
print(f"   the same formula for no effect: {100 * (1 - Phi(z0)):.2f}%  (the document says about 1.3%)")

print("\n2) v69 after a first draw of 10: chance that the four draws reach 42 (the next three must add up to 32)")
for d in (0.0, 0.14, 0.45, 0.72):
    p = pmf(MU + d, SD); two = add(p, p)
    plain = sum(p[b] * v for b in p for k, v in two.items() if 10 + b + k >= 42)
    ok = sum(p[b] * v for b in p if 10 + b > 19 for k, v in two.items() if 10 + b + k >= 42)
    stop = sum(v for b, v in p.items() if 10 + b <= 19)
    print(f"   effect +{d:4.2f}: {100 * plain:5.1f}% without the stop rule, {100 * ok:5.1f}% with it; the series stops after draw 2 (9 or less) with {100 * stop:4.1f}%")

print("\n3) compare_v72never: 25 runs on 5 never-solved tasks, L' = runs solved by an edit made after billed call 28 (PASS at 2 or more)")
N = 25
binom = lambda k, n, c: math.comb(n, k) * c ** k * (1 - c) ** (n - k)
for c in (0.02, 0.05, 0.08, 0.10):
    p0, p1 = binom(0, N, c), binom(1, N, c)
    print(f"   true rate {c:4.2f} per run: L'=0 {100 * p0:4.1f}%, L'=1 {100 * p1:4.1f}%, L'>=2 (PASS) {100 * (1 - p0 - p1):4.1f}%")
rs = json.load(open(os.path.join(ROOT, "results", "indeprepro", "summary_runs.json")))
by = collections.defaultdict(list)
for r in rs: by[r["iid"]].append(r)
never = {t: v for t, v in by.items() if not any(x["resolved"] for x in v)}
maj = sorted(t for t, v in never.items() if 2 * sum(1 for x in v if x["cls"] == "U") > len(v))
NEVER_SHARE_LB = 0.79   # mix C of budget_relief_model.py: 79% of leaderboard tasks never solved
n_lo = 58 * len(maj) / len(by); n_hi = 58 * NEVER_SHARE_LB * len(maj) / len(never)
print(f"   tasks in results/indeprepro: {len(by)}; never solved {len(never)}; never-solved tasks where most runs do not reach a reference file: {len(maj)} {maj}")
print(f"   scaled to the 58 leaderboard tasks: {n_lo:.1f} (share of all {len(by)} local tasks) ... {n_hi:.1f} (share of the never-solved tasks, with 79% of leaderboard tasks never solved)")
print("   chance to pass the 4-draw rule (stop rules on, time-outs left out) if the per-run rate c carries over to that many tasks:")
for c in (0.05, 0.10):
    print(f"      c fixed at {c:4.2f}: " + ", ".join(f"{n_:.1f} tasks -> +{n_ * c:.2f} per draw -> {100 * series(MU + n_ * c, SD)[1]:.0f}%" for n_ in (n_lo, n_hi)))
grid = [i / 1000 for i in range(0, 301)]
for label, prior in (("flat prior on 0 ... 0.30", lambda c: 1.0), ("prior with mean 0.05 (density (1-c)^19)", lambda c: (1 - c) ** 19)):
    for obs in (2, 3):
        w = [prior(c) * binom(obs, N, c) for c in grid]; tw = sum(w)
        mean = sum(c * x for c, x in zip(grid, w)) / tw
        acc = 0.0; q10 = q90 = None
        for c, x in zip(grid, w):
            acc += x / tw
            if q10 is None and acc >= 0.10: q10 = c
            if q90 is None and acc >= 0.90: q90 = c
        ps = [sum(x * series(MU + n_ * c, SD)[1] for c, x in zip(grid, w)) / tw for n_ in (n_lo, n_hi)]
        print(f"      L'={obs} observed, {label}: rate {mean:.3f} (10%..90%: {q10:.3f}..{q90:.3f}); pass {100 * ps[0]:.0f}% ({n_lo:.1f} tasks) ... {100 * ps[1]:.0f}% ({n_hi:.1f} tasks)")

print("\n4) hours from submission to score (results/scoring_time.jsonl) and what longer waits do to the schedule")
f_ = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
hrs = []
for line in open(os.path.join(ROOT, "results", "scoring_time.jsonl")):
    if line.strip():
        x = json.loads(line)
        if x.get("submitted") and x.get("done_seen") and x.get("status") == "COMPLETE":
            hrs.append((x["submitted"][:10], (f_(x["done_seen"]) - f_(x["submitted"])).total_seconds() / 3600))
print(f"   completed submissions with both times: {len(hrs)}; 24 hours or more: {sum(1 for _, h in hrs if h >= 24)} " + str([(d[5:], round(h, 1)) for d, h in hrs if h >= 24]))
print(f"   longest {max(h for _, h in hrs):.1f} h; last four: " + ", ".join(f"{d[5:]} {h:.1f} h" for d, h in hrs[-4:]))
DEADLINE = datetime(2026, 12, 2, 23, 59, tzinfo=timezone.utc); FIRST = datetime(2026, 11, 20, 0, 10, tzinfo=timezone.utc)
print("   submitting only after the previous score is in (needed for the stop rules), first slot 11/20 00:10 UTC, deadline 12/02 23:59 UTC:")
for L in (23.2, 26.0, 30.0, 36.0, 48.0):
    t = FIRST; n = scored = 0
    while t <= DEADLINE:
        n += 1; res = t + timedelta(hours=L); scored += res <= DEADLINE
        nxt = (t + timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0)
        t = max(nxt, res + timedelta(minutes=15))
    print(f"      wait {L:4.1f} h: {n} submissions, {scored} of them scored before the deadline")
print("   four draws on four consecutive days without waiting: last day the series can start so that the fourth score is in 6 hours before the deadline")
for L in (23.2, 36.0, 48.0, 72.0, 93.4):
    d = datetime(2026, 12, 2, 0, 10, tzinfo=timezone.utc)
    while d + timedelta(days=3, hours=L) > DEADLINE - timedelta(hours=6): d -= timedelta(days=1)
    print(f"      wait {L:4.1f} h: start by {d.strftime('%m/%d')} (fourth draw {(d + timedelta(days=3)).strftime('%m/%d')}, its score {(d + timedelta(days=3, hours=L)).strftime('%m/%d %H:%M')} UTC)")
slots = [(datetime(2026, 11, 20, tzinfo=timezone.utc) + timedelta(days=i)).strftime("%m/%d") for i in range(13)]
print(f"   slots from 11/20 to 12/02: {len(slots)}; after v69 draws 3 and 4 (11/20, 11/21) and two 4-draw series (11/22-25, 11/26-29) left over: {slots[10:]}")

print("\n5) compare_v71late (12 minutes, 28 calls): how the 21 runs ended (results/compare_v71late/raw/compare/records.jsonl)")
rec = [json.loads(l) for l in open(os.path.join(ROOT, "results", "compare_v71late", "raw", "compare", "records.jsonl")) if l.strip()]
tool = [r for r in rec if r.get("budget_hit") == "tool"]
print(f"   runs {len(rec)}; ended at the tool cap {len(tool)}, of them before 480 s {sum(1 for r in tool if (r.get('agent_wall_s') or 0) < 480)}; ended at the 12-minute cap {sum(1 for r in rec if r.get('budget_hit') == 'time')}; ran past 480 s {sum(1 for r in rec if (r.get('agent_wall_s') or 0) > 480)}")

print("\n6) compare_v23 (2026-11-03): v23_sibling against v10, the rows of results/compare_v23/report.txt")
for line in open(os.path.join(ROOT, "results", "compare_v23", "report.txt"), encoding="utf-8"):
    if line.startswith("| ①") or line.startswith("| ②") or line.startswith("| ③") or line.startswith("OOS"): print("   " + line.rstrip())
