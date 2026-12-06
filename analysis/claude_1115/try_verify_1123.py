#!/usr/bin/env python3
"""Can a new try still be checked before the deadline?  (2026-11-23; question: "시도해서 확인할 방법도 없나")

Run from the repository root:
  python3 -I analysis/claude_1115/try_verify_1123.py analysis/claude_1115 > analysis/claude_1115/try_verify_1123_out.txt

Reads only files of the folder given as the argument:
  submission_sizes_20261123.txt   what the Kaggle submissions page showed for our 37 submissions (read on the page, nothing downloaded)
  lb_rule_numbers_out.txt         the no-effect family of leaderboard draws (n, mean, SD) and the 4-draw rule
  plan_review_1119_out.txt        mean and SD of the wider family
  community_checks_1123_out.txt   number of draws in the wider family
  adapter_time_cost_out.txt       what an adapter costs in time (our measurement)
  lora_v5_verify_recount_out.txt  the gates of our GPU check and what LoRA v5 measured
  lora_sft_design_1121_out.txt    wall minutes per run in our Kaggle GPU kernels, weekly quota
  v69_schedule_1123_out.txt       when the v69 draws come in
Numbers from outside the repository are constants below, each with its source.

Sections
  1  output size per submission: which runs returned little output
  2  what leaderboard draws can tell apart
  3  what the GPU quota can tell apart on local tasks
  4  the smallest reinforcement-learning run with a visible learning signal, in our hours
  5  submission days left
  6  an adapter that somebody else trained: what we have already measured about adapters
"""
import datetime as dt
import math
import re
import statistics
import sys
from pathlib import Path

D = Path(sys.argv[1])
TASKS = 58                                   # public leaderboard tasks; the score is k/58 cut to two decimals
Z_ALPHA, Z_BETA = 1.6449, 0.8416             # one-sided 5%, power 80%


def text(name):
    return (D / name).read_text(encoding="utf-8")


def must(pattern, name, flags=re.M):
    m = re.search(pattern, text(name), flags)
    if not m:
        sys.exit(f"source changed: {name} has no match for {pattern!r}")
    return m


def phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def pct(x):
    return f"{100 * x:.1f}%"


def tasks_of(score):
    ks = [k for k in range(TASKS + 1) if math.floor(100 * k / TASKS + 1e-9) == round(100 * score)]
    assert len(ks) == 1, score
    return ks[0]


def draws_needed(mu, sd, n_fam, e, n_max=3000):
    """Smallest number of draws n for which a whole-number threshold on the n-draw sum lets a no-effect bundle through
    in at most 5% of cases and a +e bundle in at least 80%.  The family mean is itself uncertain (sd / sqrt(n_fam));
    that error is shared by all n draws."""
    se0 = sd / math.sqrt(n_fam)
    for n in range(1, n_max + 1):
        s_ = math.sqrt(n * sd ** 2 + (n * se0) ** 2)
        t = math.ceil(n * mu + 0.5 + Z_ALPHA * s_)
        while 1 - phi((t - 0.5 - n * mu) / s_) > 0.05:
            t += 1
        if 1 - phi((t - 0.5 - n * (mu + e)) / s_) >= 0.80:
            return n, t
    return None, None


def pearson(xs, ys):
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))


# ---------------------------------------------------------------- 1
rows = []
for line in text("submission_sizes_20261123.txt").splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    name, when, status, score, kib, ticked = [c.strip() for c in line.split("|")]
    rows.append(dict(name=name, when=when, status=status, score=float(score) if score else None,
                     kib=int(kib) if kib else None, ticked=bool(ticked)))
assert len(rows) == 37
scored = [r for r in rows if r["score"] is not None]
assert len(scored) == 35 and all(r["kib"] is not None for r in scored)
for r in scored:
    r["tasks"] = tasks_of(r["score"])
med = statistics.median(r["kib"] for r in scored)
SMALL, EMPTY = 0.60, 0.15
PLANNED = {("v10-temp10", "2026-10-10"): "planned final (v10)", ("v12-noscratch", "2026-10-13"): "planned final (v12)"}
ENDED = {("v46-argguard", "2026-11-09"), ("v65-nog-altcause", "2026-11-17"), ("v76-nog-time12-fx", "2026-11-20"),
         ("v73-nog-tools40-fx", "2026-11-21")}

print("1) output size per submission (Kaggle submissions page, 2026-11-23 15:50-15:58 KST; size of the file the scoring run wrote)")
print(f"   submissions {len(rows)}: scored {len(scored)}, pending {sum(r['status'] == 'Pending' for r in rows)}, error {sum(r['status'] == 'Error' for r in rows)}")
print(f"   median of the {len(scored)} scored runs: {med:g} KiB; flags: SMALL under {SMALL:.0%} of the median ({SMALL * med:.1f} KiB), EMPTY under {EMPTY:.0%} ({EMPTY * med:.1f} KiB)")
print("   notebook              submitted (KST)       tasks   KiB   of median   note")
for r in rows:
    key = (r["name"], r["when"][:10])
    if r["score"] is None:
        print(f"   {r['name']:<21} {r['when']}   {'-':>5}   {'-':>3}   {'-':>9}   {r['status'].lower()}: no size shown")
        continue
    ratio = r["kib"] / med
    notes = []
    if ratio < EMPTY:
        notes.append("EMPTY")
    elif ratio < SMALL:
        notes.append("SMALL")
    if r["ticked"]:
        notes.append("ticked by Kaggle today")
    if key in PLANNED:
        notes.append(PLANNED[key])
    if key in ENDED:
        notes.append("low draw that ended a candidate")
    print(f"   {r['name']:<21} {r['when']}   {r['tasks']:>5}   {r['kib']:>3}   {ratio:>8.0%}    {'; '.join(notes)}")

flagged = [r for r in scored if r["kib"] / med < SMALL]
normal = [r for r in scored if r["kib"] / med >= SMALL]
print(f"   flagged: {len(flagged)} of {len(scored)}: " + ", ".join(f"{r['name']} {r['when'][:10]} ({r['kib']} KiB, {r['tasks']} tasks)" for r in flagged))
nxt = sorted(normal, key=lambda r: r["kib"])[:2]
print("   the next smallest: " + ", ".join(f"{r['name']} ({r['kib']} KiB = {r['kib'] / med:.1%}, {r['tasks']} tasks)" for r in nxt))
since_v9 = [r for r in normal if r["when"] >= "2026-10-09"]
print(f"   runs since v9 (10/09) without the flagged one: n {len(since_v9)}, {min(r['kib'] for r in since_v9)}-{max(r['kib'] for r in since_v9)} KiB,"
      f" tasks {min(r['tasks'] for r in since_v9)}-{max(r['tasks'] for r in since_v9)}")
print("   the four runs that can become the final two: " + ", ".join(
    f"{r['name']} {r['when'][5:10]} {r['kib']} KiB" for r in scored if r["ticked"] or (r["name"], r["when"][:10]) in PLANNED))
print("   the low draws that ended a candidate: " + ", ".join(
    f"{r['name']} {r['when'][5:10]} {r['tasks']} tasks {r['kib']} KiB" for r in scored if (r["name"], r["when"][:10]) in ENDED))
print(f"   size against tasks solved: Pearson r {pearson([r['kib'] for r in normal], [r['tasks'] for r in normal]):+.2f} over the {len(normal)} unflagged runs,"
      f" {pearson([r['kib'] for r in since_v9], [r['tasks'] for r in since_v9]):+.2f} over the {len(since_v9)} since v9")
low_normal = [r for r in normal if r["tasks"] <= 4]
print("   low score with a full-size file (so the size does not flag a weak bundle, only a run that wrote little): "
      + ", ".join(f"{r['name']} {r['when'][5:10]} {r['tasks']} tasks {r['kib']} KiB" for r in low_normal))
print("   for comparison, competition forum thread 761004 (other teams, not ours): COMPLETE with 0.00 and total_bytes 3,230; a 0.03 run at about a third of the usual size; usual 84-103 KB")

# ---------------------------------------------------------------- 2
fam = must(r"n=(\d+), mean ([\d.]+), SD ([\d.]+); the rule for small true effects", "lb_rule_numbers_out.txt")
n0, mu0, sd0 = int(fam.group(1)), float(fam.group(2)), float(fam.group(3))
wide = must(r"SD ([\d.]+) \(the wider family, (\d+) draws\)", "community_checks_1123_out.txt")
sd1, n1 = float(wide.group(1)), int(wide.group(2))
mu1 = float(must(rf"^\s+([\d.]+), {sd1:.2f}\s+\+0\.00", "plan_review_1119_out.txt").group(1))
FAMILIES = ((f"8-minute family, {n0} draws", mu0, sd0, n0), (f"wider family, {n1} draws", mu1, sd1, n1))
EFFECTS = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)

print()
print("2) what leaderboard draws can tell apart (normal approximation with continuity correction)")
for label, mu, sd, n in FAMILIES:
    se0 = sd / math.sqrt(n)
    print(f"   {label}: mean {mu:.2f}, SD {sd:.2f} (mean known to +-{se0:.2f})")
    print("   true effect   one draw >= 11   one draw >= 12   one draw >= 13   draws needed to show it (no-effect bundle passes <= 5%, this one >= 80%)")
    for e in EFFECTS:
        p = [1 - phi((k - 0.5 - (mu + e)) / sd) for k in (11, 12, 13)]
        if e == 0:
            need = "-"
        else:
            nn, tt = draws_needed(mu, sd, n, e)
            need = "more than 3000" if nn is None else f"{nn} (sum >= {tt})"
        print(f"   +{e:<4g}         {pct(p[0]):>8}         {pct(p[1]):>8}         {pct(p[2]):>8}         {need}")
rule = text("lb_rule_numbers_out.txt").split("8) with v60's 9", 1)[1]
got = {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(r"^\s+\+([\d.]+)\s+([\d.]+)%\s+([\d.]+)%\s+[\d.]+\s*$", rule, re.M)}
print("   the rule v69 runs under (lb_rule_numbers_out.txt 8): 4-draw sum >= 42 after an early stop; chance to pass with a true effect of "
      + ", ".join(f"+{k}: {got[k][1]}%" for k in ("0", "0.5", "1")))

# ---------------------------------------------------------------- 3
m = must(r"= ([\d.]+) minutes -> 24 runs", "lora_sft_design_1121_out.txt")
MIN_RUN = float(m.group(1))
q = must(r"quota: (\d+) h a week; since the 11/21 reset about [\d.]+ \+ [\d.]+ = ([\d.]+) h used \(team estimate\).*next reset is (11/28 09:00 KST)",
         "lora_sft_design_1121_out.txt")
QUOTA, USED, RESET = float(q.group(1)), float(q.group(2)), q.group(3)
L4X4 = 2.0                                   # one hour on L4x4 takes two quota hours (same file: "quota x2")
upper = (QUOTA - USED) + QUOTA               # the rest of this week if nothing was used after the estimate, plus the week from the reset
print()
print("3) what the GPU quota can tell apart on local tasks (two arms on the same tasks, solved or not)")
print(f"   quota {QUOTA:g} h a week, L4x4 counts double -> {QUOTA / L4X4:g} h of wall time; {MIN_RUN:g} wall minutes per run in our last two GPU kernels")
print(f"   upper bound until the deadline: ({QUOTA:g} - {USED:g} used by 11/21, team estimate) + {QUOTA:g} from the reset on {RESET} = {upper:g} quota h = {upper / L4X4:g} h wall")
print("   assumption: a local task varies from run to run like a leaderboard task (variance per task = SD^2 / 58)")
print("   tasks per arm (how)                                     SD     +1 per 58 shown   +2 per 58   +3 per 58   (chance at one-sided 5%)")
arms = (("12 (one check as the team runs it)", 12),
        (f"{int(QUOTA / L4X4 * 60 / MIN_RUN) // 2} (a whole quota week)", int(QUOTA / L4X4 * 60 / MIN_RUN) // 2),
        (f"{int(upper / L4X4 * 60 / MIN_RUN) // 2} (the upper bound above)", int(upper / L4X4 * 60 / MIN_RUN) // 2))
for how, n in arms:
    for _, _, sd, _ in FAMILIES:
        sd_diff = math.sqrt(2 * n * sd ** 2 / TASKS)
        pw = [phi(e * n / TASKS / sd_diff - Z_ALPHA) for e in (1, 2, 3)]
        print(f"   {how:<55} {sd:.2f}   {pct(pw[0]):>8}          {pct(pw[1]):>8}    {pct(pw[2]):>8}")

som = must(r"^\s+1\.120\s+0 of \d+ / \d+ of (\d+) resolved \((\d+) runs\)", "adapter_time_cost_out.txt")
res_s, runs_s = int(som.group(1)), int(som.group(2))
p_s = res_s / runs_s
mm = must(r"number of such tasks among the 58: ([\d.]+) \(at most ([\d.]+)\)", "adapter_time_cost_out.txt")
m_lo, m_hi = float(mm.group(1)), float(mm.group(2))
k_s = int(must(r"sometimes-solved (\d+): \d+\)", "lora_v5_verify_recount_out.txt").group(1))
print(f"   the most sensitive local design: only sometimes-solved tasks, repeated. Base solves {res_s} of {runs_s} such runs (p {p_s:.2f}); the check set has {k_s} such tasks")
print(f"   runs per arm   smallest rise of p that shows (5% / 80%)   as leaderboard tasks if the 58 hold {m_lo:g} to {m_hi:g} such tasks")
for _, n in arms[1:]:
    dp = (Z_ALPHA + Z_BETA) * math.sqrt(2 * p_s * (1 - p_s) / n)
    print(f"   {n:>4}           +{dp:.3f} ({p_s:.2f} -> {p_s + dp:.2f})                        +{dp * m_lo:.2f} to +{dp * m_hi:.2f}")
print(f"   that answers for those {k_s} tasks; more runs do not tell whether the hidden tasks behave like them")

# ---------------------------------------------------------------- 4
BLOG_SAMPLES, BLOG_STEPS = 78114, 598        # Hugging Face blog "harness adapters" (2026-11-20): three adapters together
SIGNAL_STEP = 40                             # same blog, 50-step runs: correctness 0.49 -> 0.60 by step 40
MIN_ROLLOUT = ((4.75, "project doc lora-v2-plan-1101"), (MIN_RUN, "wall per run in our GPU kernels"))
NOW = dt.datetime(2026, 11, 23, 16, 0)       # KST
DEADLINE = dt.datetime(2026, 12, 3, 8, 59)   # KST = 12/02 23:59 UTC
per_step = BLOG_SAMPLES / BLOG_STEPS
rollouts = per_step * SIGNAL_STEP
print()
print("4) the smallest reinforcement-learning run with a visible learning signal, in our hours")
print(f"   blog: {BLOG_SAMPLES:,} samples in {BLOG_STEPS} steps = {per_step:.1f} rollouts per step; first visible gain by step {SIGNAL_STEP} -> {rollouts:,.0f} rollouts")
print(f"   wall time we can have before the deadline: at most {upper / L4X4:g} h (section 3); days left {(DEADLINE - NOW).total_seconds() / 86400:.1f}")
print("   minutes per rollout (source)                 one at a time    4 at once (if 4x)    8 at once (if 8x)    quota weeks one at a time / 8 at once")
for mins, src in MIN_ROLLOUT:
    h = rollouts * mins / 60
    wk = QUOTA / L4X4
    print(f"   {mins:<5g} ({src + ')':<36} {h:>7.0f} h        {h / 4:>7.0f} h            {h / 8:>7.0f} h           {h / wk:.1f} / {h / 8 / wk:.1f}")
print("   this counts rollouts only: no training steps (each needs the trainer; our three TPU jobs waited 22.84, 35.4 and 62.1 h in the queue), no evaluation;")
print("   the speed-up from running several rollouts at once on L4x4 has not been measured by us")

# ---------------------------------------------------------------- 5
days = []
d = dt.date(2026, 11, 23)
while d <= dt.date(2026, 12, 2):
    days.append(d)
    d += dt.timedelta(days=1)
sched = text("v69_schedule_1123_out.txt")
spare = re.findall(r"^([\d.]+) h\s+11/2\d \d\d:\d\d\s.*\(([\d.]+) days\)\s*$", sched, re.M)
assert len(spare) == 3, spare
print()
print("5) submission days left (one submission per UTC day; the day changes at 09:00 KST)")
print(f"   UTC days from {days[0]:%m/%d} to {days[-1]:%m/%d}: {len(days)}; today's is still free, draw 3 of v69 (submitted 11/22) is being scored")
print(f"   v69 draws 4 to 8 take 5 of them; left for anything else: at most {len(days) - 5}")
print("   each next v69 draw waits for the previous score (v69_schedule_1123_out.txt A): spare days after draw 8 with waits of "
      + ", ".join(f"{w} h: {s}" for w, s in spare))
for label, mu, sd, n in FAMILIES:
    print(f"   draws a second candidate needs before its effect shows (section 2, {label}): "
          + ", ".join(f"+{e:g}: {draws_needed(mu, sd, n, e)[0]}" for e in (1.0, 1.5, 2.0, 3.0)))

# ---------------------------------------------------------------- 6
atc = text("adapter_time_cost_out.txt")
zero = must(r"zero-weight adapter / without = ([\d.]+) \(attention only\) and ([\d.]+) \(attention \+ MLP\), (\d+) request pairs", "adapter_time_cost_out.txt")
loss = must(r"^\s+1\.120\s+0 of \d+ / \d+ of \d+ resolved \(\d+ runs\)\s+(-[\d.]+) \.\.\. (-[\d.]+)", "adapter_time_cost_out.txt")
over = [(float(a), float(b)) for a, b in re.findall(r"m 1\.120: ([\d.]+)% / ([\d.]+)%", atc)]
assert len(over) == 4, over
v5 = text("lora_v5_verify_recount_out.txt")
g_calls = must(r"tool calls ratio ([\d.]+) \(gate <= ([\d.]+)\)", "lora_v5_verify_recount_out.txt")
g_time = must(r"ratio ([\d.]+) \(gate <= ([\d.]+)\); over all 12", "lora_v5_verify_recount_out.txt")
g_solved = must(r"base: solved (\d+)/12 .*\n\s+lora: solved (\d+)/12", "lora_v5_verify_recount_out.txt")
print()
print("6) an adapter that somebody else trained: what we have already measured about adapters")
print(f"   generation time with an adapter of zero weights / without: {zero.group(1)} and {zero.group(2)} ({zero.group(3)} request pairs each) (adapter_time_cost_out.txt)")
print(f"   gates of our GPU check (12 local tasks, base against adapter): time ratio <= {g_time.group(2)}, tool calls ratio <= {g_calls.group(2)}")
print(f"   so an adapter passes the time gate only if it makes the model write fewer tokens than the base: {zero.group(1)} > {g_time.group(2)} before it changes anything")
print(f"   our own LoRA v5 (teacher runs in our harness and tool format): time {g_time.group(1)}, tool calls {g_calls.group(1)}, solved {g_solved.group(2)}/12 against {g_solved.group(1)}/12 for the base")
print(f"   at 1.12 on the leaderboard: {loss.group(1)} to {loss.group(2)} tasks per draw from the slowdown alone; chance that a run passes 12 h: "
      f"{min(a for a, _ in over):g}-{max(a for a, _ in over):g}% for one draw, {min(b for _, b in over):g}-{max(b for _, b in over):g}% for at least one of four")
