"""If the per-task budget is raised (minutes, tool calls, or both), how many more solves and how much more total time?
Written 2026-11-17.  Uses the graded single-agent runs of the 28-call / 8-minute bundles (the set of tool_cap_projection.py).
Counts, seconds and task ids only.  A planning model with stated assumptions, not a measurement and not a score.
Run from the repo root:  python3 analysis/claude_1115/budget_relief_model.py . > analysis/claude_1115/budget_relief_model_out.txt

What is observed (sections 1, 2, 4): on the sometimes-solved tasks the edit that wins comes late, close to the 8-minute cap,
and most of their runs end at a cap.
Model (section 3), per run that ended at a cap and is unresolved:
  extra seconds = what the new caps allow: a time-capped run gets the added minutes (if it still has calls left, at its own
                  pace); a tool-capped run gets the added calls at the pace of its last 6 calls, inside the new time cap.
  chance to win in those seconds = 1 - exp(-rate x extra seconds), with rate = winning edits per second of "still working" run
                  time of sometimes-task runs, taken twice: over the last 2 minutes (360-480 s, low) and over the last 3
                  minutes (300-480 s, high).  Never-solved tasks get rate 0 (0 wins seen).
  Runs that ended by themselves are unchanged.  A run that was resolved stays resolved.
Section 3b is the other reading: one rate for every capped unresolved run, whatever the class of its task (never-solved tasks
respond like the rest).  The truth should lie between section 3 and section 3b.
Section 5: time under four task mixes.  Section 6: the one leaderboard draw of a 10-minute bundle.  Section 7: the command
timeout.  Section 8: a public anytime curve (numbers typed in from its RESULTS.md) scaled to our mean, for comparison.
"""
import collections, glob, json, math, os, re, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
START_S, N_HIDDEN, LB_TASKS = 476.5, 120, 58
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
recs = {}
for rf in glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl"):
    exp = rf.split("data/")[1].split("/")[0].replace("_gpu", "")
    for line in open(rf):
        if line.strip():
            x = json.loads(line); recs[(exp, x.get("bundle"), x.get("instance_id"))] = x
def is_test_path(fp): return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    steps = json.load(open(f))["steps"]; t0 = steps[1]["extra"]["elapsed_s"]; call_t = []; edit_t = []; hang = 0
    for s in steps:
        if s["source"] != "agent": continue
        t = s["extra"]["elapsed_s"] - t0
        o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
        try: d = json.loads(content) if isinstance(content, str) else {}
        except Exception: d = {}
        if not isinstance(d, dict): d = {}
        if d.get("error_type") == "TimeoutExceeded" and "240 seconds" in str(d.get("error_message")): hang += 1
        for c in s.get("tool_calls") or []:
            name = c["function_name"]
            if name == "submit_patch" or d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            call_t.append(t); fp = str((c.get("arguments") or {}).get("filepath", ""))
            if name in ("edit_file", "write_file") and d.get("status") == "ok" and "/" in fp and not is_test_path(fp): edit_t.append(t)
    x = recs.get((exp, b, task), {})
    rows.append(dict(task=task, ok=grades[(exp, b, task)], wall=x.get("agent_wall_s") or (call_t[-1] if call_t else 0.0), budget=x.get("budget_hit"),
                     n=len(call_t), call_t=call_t, win_t=(edit_t[-1] if edit_t else None), hang=hang))
by_task = collections.defaultdict(list)
for r in rows: by_task[r["task"]].append(r["ok"])
cls = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in by_task.items()}
for r in rows: r["cls"] = cls[r["task"]]
C3 = ("always", "sometimes", "never"); N = len(rows)
some = [r for r in rows if r["cls"] == "sometimes"]

print(f"graded single-agent runs with the 28-call / 8-minute budget: {N} on {len(by_task)} tasks")
print("\n1) when the winning edit is made (time of the last accepted source edit in resolved runs)")
for c in ("always", "sometimes"):
    ts = sorted(r["win_t"] for r in rows if r["cls"] == c and r["ok"] and r["win_t"] is not None)
    print(f"   {c:10s} resolved runs {len(ts):3d}: median {st.median(ts):4.0f}s, p90 {ts[int(.9 * (len(ts) - 1))]:4.0f}s, max {ts[-1]:4.0f}s; after 300 s: {sum(1 for t in ts if t >= 300)}")
print("   sometimes-solved tasks, per task: runs / resolved / ended at the 8-minute cap / ended at the tool cap / time-capped with no source edit yet")
for t in sorted({r["task"] for r in some}):
    rs = [r for r in some if r["task"] == t]
    print(f"     {t:12s} {len(rs)} / {sum(r['ok'] for r in rs)} / {sum(r['budget'] == 'time' for r in rs)} / {sum(r['budget'] == 'tool' for r in rs)} / {sum(1 for r in rs if r['budget'] == 'time' and r['win_t'] is None)}")
print(f"   all sometimes-task runs: {len(some)}; resolved {sum(r['ok'] for r in some)}; ended at a cap {sum(r['budget'] in ('time', 'tool') for r in some)}"
      f" (time {sum(r['budget'] == 'time' for r in some)}, tool {sum(r['budget'] == 'tool' for r in some)})")

# rate of winning edits per second of still-working run time, sometimes-task runs
def overlap(a, b, lo, hi): return max(0.0, min(b, hi) - max(a, lo))
def end_t(r): return r["win_t"] if (r["ok"] and r["win_t"] is not None) else r["wall"]
def rate_in(lo, hi=480.0):
    w = sum(1 for r in some if r["ok"] and r["win_t"] is not None and lo <= r["win_t"] < hi)
    act = sum(overlap(0.0, end_t(r), lo, hi) for r in some)
    return w, act, w / act
print("\n2) winning edits per minute of still-working run time, sometimes-task runs (a run counts until its winning edit, or until it ends)")
for lo, hi in ((0, 120), (120, 240), (240, 360), (360, 480)):
    w, act, rt = rate_in(lo, hi)
    print(f"   {lo:3d}-{hi:3d} s: runs still working at the start {sum(1 for r in some if end_t(r) > lo):2d}, winning edits {w}, still-working seconds {act:5.0f}, per minute {rt * 60:.3f}")
wA, actA, rA = rate_in(300.0); wB, actB, rB = rate_in(360.0)
print(f"   two rates used below: last 2 minutes (360-480 s) {wB} in {actB:.0f} s = {rB * 60:.3f} per minute (low); last 3 minutes (300-480 s) {wA} in {actA:.0f} s = {rA * 60:.3f} per minute (high)")
assert (wA, wB) == (5, 2)   # the exact 95% limits below are those of counts of 5 and 2
print(f"   these are counts of {wB} and {wA} events: exact 95% limits x{0.2422 / 2:.2f} to x{7.2247 / 2:.2f} and x{1.6235 / 5:.2f} to x{11.668 / 5:.2f} of the rate")
print(f"   winning-edit times of the resolved sometimes-task runs (s): {sorted(round(r['win_t']) for r in some if r['ok'] and r['win_t'] is not None)}")

def extra_s(r, T, C):
    """seconds a capped, unresolved run could go on under a time cap of T seconds and a tool cap of C calls"""
    if r["ok"] or r["budget"] not in ("time", "tool") or len(r["call_t"]) < 3: return 0.0
    k = min(6, len(r["call_t"]) - 1); pace = max(1.0, (r["call_t"][-1] - r["call_t"][-1 - k]) / k)
    by_time = max(0.0, T - r["wall"]); by_calls = max(0, C - r["n"]) * pace
    return min(by_time, by_calls)
def run(T, C, rate):
    add_t = {c: 0.0 for c in C3}; add_w = 0.0
    for r in rows:
        e = extra_s(r, T, C); add_t[r["cls"]] += e
        if r["cls"] == "sometimes": add_w += 1 - math.exp(-rate * e)
    return add_t, add_w
def Phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def rule_at(m, s, n=4000):
    """the 4-draw rule (first two draws sum >= 20, all four >= 42) for a candidate whose per-draw mean is m; same as lb_rule_numbers.py"""
    s2 = s * math.sqrt(2); p_stop = Phi((19.5 - 2 * m) / s2)
    lo = 19.5; hi = 2 * m + 10 * s2; h = (hi - lo) / n; tot = 0.0
    for i in range(n):
        x = lo + (i + 0.5) * h
        tot += math.exp(-0.5 * ((x - 2 * m) / s2) ** 2) / (s2 * math.sqrt(2 * math.pi)) * (1 - Phi((41.5 - x - 2 * m) / s2)) * h
    return p_stop, tot
fam = [9] * 6 + [10] * 8 + [11] + [8]; mu = sum(fam) / len(fam); var = sum((x - mu) ** 2 for x in fam) / (len(fam) - 1); sd = math.sqrt(var)
p_s = sum(r["ok"] for r in some) / len(some); S = var / (p_s * (1 - p_s)); S_up = (len(fam) - 1) * var / 6.262 / (p_s * (1 - p_s))
base = {c: st.mean(r["wall"] for r in rows if r["cls"] == c) for c in C3}; nrun = {c: sum(1 for r in rows if r["cls"] == c) for c in C3}
LB_MEAN = 9.6; a = (LB_MEAN / LB_TASKS - (5 / 19) * (6 / 28)) / (1 - (5 / 19) * (6 / 28))        # the four task mixes of tool_cap_projection.py
mixes = {"V4": {c: nrun[c] / N for c in C3}, "A": {"always": a, "sometimes": (1 - a) * 5 / 19, "never": (1 - a) * 14 / 19},
         "B": {"always": LB_MEAN / LB_TASKS, "sometimes": 0.0, "never": 1 - LB_MEAN / LB_TASKS},
         "C": {"always": (mu - S * p_s) / LB_TASKS, "sometimes": S / LB_TASKS, "never": 1 - (mu - S * p_s) / LB_TASKS - S / LB_TASKS}}
def total_h(w, add_t=None): return (N_HIDDEN * sum(w[c] * (base[c] + (add_t[c] / nrun[c] if add_t else 0.0)) for c in C3) + START_S) / 3600
mix = mixes["C"]; B = total_h(mix)
CONFIGS = ((8, 34), (8, 40), (9, 28), (10, 28), (11, 28), (12, 28), (15, 28), (10, 34), (12, 34), (10, 40), (12, 40))
print(f"\n3) configurations (time cap in minutes / tool cap in calls); gain per leaderboard draw = added solve rate on sometimes-tasks x their number on the leaderboard")
print(f"   number of sometimes-solved tasks among the 58: {S:.1f} from the spread of our {len(fam)} draws (variance {var:.2f}), at most {S_up:.1f} (95% upper bound of that variance); solve rate there now {p_s:.3f}")
print(f"   baseline 8 / 28 on mix C (always {mix['always']:.0%}, sometimes {mix['sometimes']:.0%}, never {mix['never']:.0%}): projected total {B:.2f} h for 120 hidden tasks")
print("   config    extra wins in the 28 runs (low / high rate)   gain per draw: low rate x %.1f tasks ... high rate x %.1f tasks   passes the 4-draw rule   projected total h (added)" % (S, S_up))
gains = {}
for T, C in CONFIGS:
    add_t, wl = run(T * 60.0, C, rB); _, wh = run(T * 60.0, C, rA)
    g = [S * wl / len(some), S * wh / len(some), S_up * wl / len(some), S_up * wh / len(some)]; gains[(T, C)] = (g, add_t)
    tot = total_h(mix, add_t)
    print(f"   {T:2d} / {C:2d}   {wl:4.2f} / {wh:4.2f}                                   +{g[0]:.2f}  +{g[1]:.2f}  +{g[2]:.2f}  +{g[3]:.2f}                              {rule_at(mu + g[0], sd)[1]:4.1%} ... {rule_at(mu + g[3], sd)[1]:4.1%}          {tot:5.2f} (+{tot - B:.2f})")
print(f"   (no effect: passes {rule_at(mu, sd)[1]:.1%}, stops after two draws {rule_at(mu, sd)[0]:.0%})")
nv = [r for r in rows if r["cls"] == "never"]
print(f"   never-solved tasks get no gain above. They hold most capped unresolved runs: {({c: sum(1 for r in rows if r['cls'] == c and r['budget'] in ('time', 'tool') and not r['ok']) for c in C3})}")
print(f"   never-solved tasks: {len(nv)} runs, ended at the time cap {sum(r['budget'] == 'time' for r in nv)}, at the tool cap {sum(r['budget'] == 'tool' for r in nv)}; if a share q of those capped runs were won with a larger budget, the gain per draw would be about {LB_TASKS * mix['never'] * sum(r['budget'] in ('time', 'tool') for r in nv) / len(nv):.0f} x q tasks")
def rate_all(lo, hi=480.0):
    w = sum(1 for r in rows if r["ok"] and r["win_t"] is not None and lo <= r["win_t"] < hi)
    act = sum(overlap(0.0, end_t(r), lo, hi) for r in rows)
    return w, act, w / act
wP, actP, rP = rate_all(360.0); lb_n = {c: LB_TASKS * mix[c] for c in C3}
print(f"\n3b) the other reading: never-solved tasks respond to more budget like the rest.  One rate for every capped unresolved run: {wP} winning edits in {actP:.0f} s of still-working time")
print(f"    of all runs between 360 and 480 s = {rP * 60:.3f} per minute.  Capped unresolved runs per leaderboard draw (mix C): at the time cap "
      f"{sum(lb_n[c] * sum(1 for r in rows if r['cls'] == c and r['budget'] == 'time' and not r['ok']) / nrun[c] for c in C3):.1f}, at the tool cap "
      f"{sum(lb_n[c] * sum(1 for r in rows if r['cls'] == c and r['budget'] == 'tool' and not r['ok']) / nrun[c] for c in C3):.1f}")
print("    config    gain per draw   passes the 4-draw rule")
for T, C in CONFIGS:
    g = sum(lb_n[c] * sum(1 - math.exp(-rP * extra_s(r, T * 60.0, C)) for r in rows if r["cls"] == c) / nrun[c] for c in C3)
    print(f"    {T:2d} / {C:2d}   +{g:.2f}           {rule_at(mu + g, sd)[1]:4.0%}")
tcap = [r for r in rows if r["budget"] == "time" and not r["ok"]]; lcap = [r for r in rows if r["budget"] == "tool" and not r["ok"]]
print(f"    who is at which cap: of {len(tcap)} unresolved runs at the time cap {sum(r['cls'] == 'sometimes' for r in tcap)} are on sometimes-solved tasks; of {len(lcap)} unresolved runs at the tool cap {sum(r['cls'] == 'sometimes' for r in lcap)} are")
tc = [r for r in some if r["budget"] == "time"]; tl = [r for r in some if r["budget"] == "tool" and not r["ok"]]
print(f"\n4) capped runs of sometimes-solved tasks: {len(tc)} ended at the 8-minute cap having used {sorted(r['n'] for r in tc)} of 28 calls ({sum(1 for r in tc if r['win_t'] is None)} of them had made no source edit yet);")
print(f"   {len(tl)} unresolved runs ended at the tool cap with {sorted(round(480 - r['wall']) for r in tl)} s of the 8 minutes left; the resolved runs that used all 28 calls: {sorted((r['task'], round(r['win_t']), round(r['wall'])) for r in some if r['ok'] and r['n'] >= 28)} (task, winning edit s, end s)")

print("\n5) time under the four task mixes of tool_cap_projection.py (hours for 120 hidden tasks; x = ratio to the same mix at 8 / 28)")
print("   config     V4 mix            mix A             mix B             mix C             largest ratio   8-minute baseline must show at most (for an 11.5 h target)")
ratio = {}
for T, C in ((8, 34), (10, 28), (11, 28), (12, 28), (15, 28), (10, 34), (12, 34)):
    add_t = gains[(T, C)][1]; cells = []; rs = []
    for k in ("V4", "A", "B", "C"):
        b0 = total_h(mixes[k]); t1 = total_h(mixes[k], add_t); rs.append(t1 / b0); cells.append(f"{b0:5.2f}->{t1:5.2f} x{t1 / b0:.3f}")
    ratio[(T, C)] = max(rs)
    print(f"   {T:2d} / {C:2d}   " + "  ".join(cells) + f"   x{max(rs):.3f}          {11.5 / max(rs):5.2f} h")
r12 = max(total_h(mixes[k], gains[(12, 28)][1]) / total_h(mixes[k], gains[(10, 28)][1]) for k in mixes)
d12 = max(total_h(mixes[k], gains[(12, 28)][1]) - total_h(mixes[k], gains[(10, 28)][1]) for k in mixes)
print(f"   from 10 to 12 minutes: at most +{d12:.2f} h (x{r12:.3f}).  v15_time10 (10 minutes) completed on the leaderboard, so a 12-minute run goes over 12 h only if")
print(f"   the 10-minute run itself took more than {12 / r12:.2f} h; it stays under 11.5 h if the 10-minute run took at most {11.5 / r12:.2f} h.  Run-to-run SD of a total is about 0.40 h (tool_cap_projection.py).")

print("\n6) the one leaderboard draw of a 10-minute bundle (v15_time10, 9 of 58): how likely is a draw of 9 or less?")
print(f"   in our {len(fam)} draws at 8 minutes: {sum(1 for x in fam if x <= 9)} of {len(fam)}")
for d in (0.0, gains[(10, 28)][0][0], 0.30, gains[(10, 28)][0][3], 0.70, 1.00):
    print(f"   normal model, mean {mu:.2f} + {d:.2f}, SD {sd:.2f}: {Phi((9.5 - mu - d) / sd):.0%}")

hg = [r for r in rows if r["hang"]]
print(f"\n7) commands that ran into the 240-second command timeout: {sum(r['hang'] for r in hg)} in {len(hg)} of {N} runs; by task {dict(collections.Counter(r['task'] for r in hg))}; resolved {sum(r['ok'] for r in hg)}")
hs = [r for r in hg if r["cls"] == "sometimes" and not r["ok"] and r["budget"] == "time"]
gl = S * sum(1 - math.exp(-rB * 120.0 * r["hang"]) for r in hs) / len(some); gh = S_up * sum(1 - math.exp(-rA * 120.0 * r["hang"]) for r in hs) / len(some)
print(f"   with a 120-second command timeout each such command gives 120 s back: {len(hs)} unresolved time-capped run(s) of sometimes-solved tasks would get them -> gain per draw +{gl:.2f} ... +{gh:.2f};")
print(f"   total time saved: {120.0 * sum(r['hang'] for r in hg) / N:.1f} s per task = {N_HIDDEN * 120.0 * sum(r['hang'] for r in hg) / N / 3600:.2f} h for 120 tasks (V4 mix)")

print("\n8) a public anytime curve for comparison (github.com/thorOdinson16/SolvedButHowLate, docs/RESULTS.md section 9: Kaggle 4xL4, one task at a time,")
print("   71 public tasks, one run per task, budgets 40 calls / 30 minutes; resolved = resolved within the cap, a lower bound)")
pub = {8: (39.4, 4.8), 10: (40.8, 5.0), 15: (43.7, 5.4), None: (45.1, 5.5)}
for cap in (10, 15, None):
    r_, t_ = pub[cap][0] / pub[8][0], pub[cap][1] / pub[8][1]
    print(f"   cap {str(cap):4s}: resolved {pub[cap][0]}% vs {pub[8][0]}% at 8 minutes = x{r_:.3f}; mean minutes per task {pub[cap][1]} vs {pub[8][1]} = x{t_:.3f}; the same ratio on our mean of {mu:.2f} = +{mu * (r_ - 1):.2f}")
