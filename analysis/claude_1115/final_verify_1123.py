#!/usr/bin/env python3
"""Checks before the final two are picked.  (2026-11-23; "최종제출전에 검증을 최대한 하고싶어서")

Run from the repository root:
  python3 -I analysis/claude_1115/final_verify_1123.py . > analysis/claude_1115/final_verify_1123_out.txt

Read-only.  Counts, seconds, tokens and task ids only.

The pick rests on one assumption: a run's public score says nothing about the same run's private score beyond what the
bundle is.  If instead a whole run had a good or a bad day (a faster or slower server), a run with 11 public tasks would
also be ahead on the private tasks, and the two runs with 11 could be the better pick despite their late dates.
 1  does the server speed change from one GPU session to the next?  (13 sessions, arms without an adapter)
 2  do runs of the same session agree with each other more than runs of different sessions do?  (local graded runs:
    two arms of one session, and the repeated runs of the sessions that ran a single arm)
 3  leaderboard: time until the score arrived against the score, runs of the 8-minute family
 4  how large the run-level share of the variance would have to be for another pair to beat the planned one
    (simulation of final2_selected_1123.py, 11/23 leaderboard)
"""
import collections
import contextlib
import glob
import importlib.util
import io
import json
import os
import random
import statistics as st
import sys
import tempfile

import numpy as np

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.join(ROOT, "analysis", "claude_1115")


def scan(path):
    steps = json.load(open(path))["steps"]
    user_ts = [(s.get("extra") or {}).get("timestamp") for s in steps if s.get("source") == "user"]
    prev = user_ts[0] if user_ts and user_ts[0] is not None else None
    calls = []
    for s in steps:
        if s.get("source") != "agent":
            continue
        e, m = s.get("extra") or {}, s.get("metrics") or {}
        ts = e.get("timestamp")
        if ts is None or m.get("completion_tokens") is None:
            continue
        o = s.get("observation")
        oe = (o.get("extra") or {}) if isinstance(o, dict) else {}
        end = oe.get("timestamp")
        calls.append((ts - prev if prev is not None else None, m.get("prompt_tokens") or 0, m["completion_tokens"]))
        prev = end if end is not None else ts
    return calls


def fit(traces):
    rows = []
    for c in traces:
        for i in range(1, len(c)):
            if c[i][0] is None or not 0 < c[i][0] < 400:
                continue
            new = c[i][1] - c[i - 1][1] - c[i - 1][2]
            if new >= 0:
                rows.append((c[i][0], c[i][2], new))
    y = np.array([r[0] for r in rows])
    X = np.c_[np.ones(len(rows)), [r[1] for r in rows], [r[2] for r in rows]].astype(float)
    co, *_ = np.linalg.lstsq(X, y, rcond=None)
    r2 = 1 - ((y - X @ co) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return 1000 * co[1], 1000 * co[2], len(rows), r2


# ---------------------------------------------------------------- 1
print("1) server speed per GPU session: milliseconds per completion token (arms without an adapter; fit as in lora_v5_time_split_1123.py)")
sessions = []
starts = {}
for rf in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl")):
    exp = rf.split("data/")[1].split("/")[0].replace("_gpu", "")
    xs = [json.loads(l) for l in open(rf) if l.strip()]
    starts[exp] = min(x["start_utc"] for x in xs if x.get("start_utc"))[:10]
    tr = [scan(f) for f in sorted(glob.glob(f"{ROOT}/data/{exp}_gpu/compare/*/traces/trace_*.json"))]
    sessions.append((starts[exp], exp, len(tr)) + fit(tr))
for chk in ("lora_v3_verify", "lora_v4_verify", "lora_v5_verify"):
    raw = os.path.join(ROOT, "results", chk, "raw")
    day = min(json.loads(l)["start_utc"] for l in open(os.path.join(raw, "harness_records.jsonl")) if l.strip())[:10]
    tr = [scan(f) for f in sorted(glob.glob(f"{raw}/harness/base/traces/trace_*.json"))]
    sessions.append((day, chk + " (base arm)", len(tr)) + fit(tr))
sessions.sort()
print("   day (UTC)    session                        runs   ms per completion token   ms per new prompt token   calls fitted   R2")
for day, name, n, a, b, k, r2 in sessions:
    print(f"   {day}   {name:30s} {n:4d}        {a:6.1f}                   {b:5.2f}                {k:5d}       {r2:.2f}")
v = sorted(s[3] for s in sessions)
usual = [x for x in v if x < 40]
print(f"   {len(usual)} of {len(v)} sessions: {usual[0]:.1f} to {usual[-1]:.1f} ms, mean {st.fmean(usual):.2f}, SD {st.pstdev(usual):.2f} ms = {100 * st.pstdev(usual) / st.fmean(usual):.1f}% of the mean")
slow = [s for s in sessions if s[3] >= 40]
print("   sessions outside that range: " + ("; ".join(f"{s[1]} on {s[0]}: {s[3]:.1f} ms" for s in slow) if slow else "none"))

# ---------------------------------------------------------------- 2
# One row of a grade file = one graded run of one task.  Five sessions ran a single arm and repeated its tasks (their rows
# carry a run_index).  Every row is counted.  Until 2026-11-23 20:00 KST this section keyed the rows by session, arm and task
# and so kept one repeat per task: 257 of the 316 rows (36 same-session pairs instead of 111).  Found by fable-bot's read-only review.
graded = []
for g in sorted(glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl")):
    exp = g.split("results/")[1].split("/")[0]
    b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line)
            graded.append((exp, b, d["instance_id"], d.get("run_index"), int(bool(d.get("resolved")))))
seen = collections.Counter(x[:4] for x in graded)
assert max(seen.values()) == 1, [k for k, v_ in seen.items() if v_ > 1][:3]     # the same run listed twice
by_task = collections.defaultdict(lambda: collections.defaultdict(list))        # task -> session -> outcomes of its runs
arms_of = collections.defaultdict(lambda: collections.defaultdict(list))        # task -> session -> arm of each of those runs
for exp, b, t, ri, r in graded:
    by_task[t][exp].append(r)
    arms_of[t][exp].append(b)
n_arms = len({(e, b) for e, b, *_ in graded})
rep = [x for x in graded if x[3] is not None]
rep_max = max(collections.Counter((x[0], x[2]) for x in rep).values()) if rep else 0
print()
print(f"2) local graded runs: {len(graded)} task-runs in {n_arms} arms of {len({x[0] for x in graded})} sessions, {len(by_task)} tasks (every row of the grade files of the comparison kernels)")
print(f"   {len({x[0] for x in rep})} of the sessions ran one arm and repeated its tasks: {len(rep)} of the task-runs, up to {rep_max} runs of a task in one session")
cls = collections.Counter()
mixed = []
for t, d in by_task.items():
    xs = [x for v_ in d.values() for x in v_]
    if len(xs) < 2:
        cls["seen once"] += 1
    elif all(xs):
        cls["always solved"] += 1
    elif not any(xs):
        cls["never solved"] += 1
    else:
        cls["sometimes solved"] += 1
        mixed.append(t)
print("   tasks by what the runs did: " + ", ".join(f"{k} {v_}" for k, v_ in cls.most_common()))
n_mixed_runs = sum(len(x) for t in mixed for x in by_task[t].values())
print(f"   the sometimes-solved tasks: {len(mixed)} tasks, {n_mixed_runs} runs, {sum(x for t in mixed for v_ in by_task[t].values() for x in v_)} solved")


def agreement(table):
    same = diff = same_ag = diff_ag = 0
    for t in mixed:
        items = [(e, x) for e, v_ in table[t].items() for x in v_]
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                if items[i][0] == items[j][0]:
                    same += 1
                    same_ag += items[i][1] == items[j][1]
                else:
                    diff += 1
                    diff_ag += items[i][1] == items[j][1]
    return same, same_ag, diff, diff_ag


same, same_ag, diff, diff_ag = agreement(by_task)
print(f"   pairs of runs on the same sometimes-solved task: same session {same} pairs, same outcome in {same_ag} = {100 * same_ag / same:.0f}%; different sessions {diff} pairs, same outcome in {diff_ag} = {100 * diff_ag / diff:.0f}%")
rep_n = rep_ag = arm_n = arm_ag = 0
for t in mixed:
    items = [(e, a, x) for e in by_task[t] for a, x in zip(arms_of[t][e], by_task[t][e])]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i][0] == items[j][0]:
                if items[i][1] == items[j][1]:
                    rep_n += 1
                    rep_ag += items[i][2] == items[j][2]
                else:
                    arm_n += 1
                    arm_ag += items[i][2] == items[j][2]
assert rep_n + arm_n == same and rep_ag + arm_ag == same_ag
print(f"   of the same-session pairs: {rep_n} are two runs of one arm (same outcome in {rep_ag}), {arm_n} are runs of two arms (same outcome in {arm_ag})")
rng = random.Random(20261123)
obs = same_ag / same
hits = low = 0
tot = 0.0
N_PERM = 20000
for _ in range(N_PERM):
    tab = {}
    for t in mixed:
        vals = [x for v_ in by_task[t].values() for x in v_]
        rng.shuffle(vals)
        tab[t] = {}
        k = 0
        for e, v_ in by_task[t].items():
            tab[t][e] = vals[k:k + len(v_)]
            k += len(v_)
    s, sa, _, _ = agreement(tab)
    hits += sa / s >= obs
    low += sa / s <= obs
    tot += sa / s
print(f"   if the outcomes of a task are shuffled over its runs ({N_PERM} times), same-session pairs agree in {100 * tot / N_PERM:.0f}% on average; at least as often as seen in {100 * hits / N_PERM:.0f}% of the shuffles, at most as often in {100 * low / N_PERM:.0f}%")
print("   a whole-run effect would make same-session pairs agree more often than the shuffles do")

# ---------------------------------------------------------------- 3
print()
print("3) leaderboard runs of the 8-minute family: hours until the score was seen against the score")
sizes = {}
for line in open(os.path.join(HERE, "submission_sizes_20261123.txt"), encoding="utf-8"):
    if line.startswith("#") or not line.strip():
        continue
    name, when, status, score, kib, _ = [c.strip() for c in line.split("|")]
    if score:
        assert when[:16] not in sizes, when                # keyed by the minute: two submissions can share a KST date (10/08)
        sizes[when[:16]] = (name, float(score), int(kib))
FAMILY = ("v10-temp10", "v12-noscratch", "v14-editfallback", "v15-time10", "v18-cmdedit", "v31-act", "v32-batch", "v36-nograph", "v40-edit9",
          "v54-nog-argguard", "v55-issue-pin", "v60-nog-hygiene", "v69-nog-time10", "v52-nog-topp090", "v27-topp10", "v46-argguard")
rows = []
for line in open(os.path.join(ROOT, "results", "scoring_time.jsonl"), encoding="utf-8"):
    if not line.strip():
        continue
    d = json.loads(line)
    if d.get("status") != "COMPLETE" or not d.get("lower_s"):
        continue
    sub = d["submitted"]                                   # UTC
    kst = str(np.datetime64(sub.replace("Z", "")) + np.timedelta64(9, "h")).replace("T", " ")[:16]
    if kst in sizes and sizes[kst][0] in FAMILY and sizes[kst][2] >= 62:
        rows.append((kst[:10], sizes[kst][0], round(58 * sizes[kst][1] + 0.49), d["lower_s"] / 3600, sizes[kst][2]))
rows.sort()
if rows:
    hrs = np.array([r[3] for r in rows])
    tk = np.array([r[2] for r in rows], dtype=float)
    kb = np.array([r[4] for r in rows], dtype=float)
    print(f"   runs with a recorded wait: {len(rows)}; hours min {hrs.min():.1f}, median {np.median(hrs):.1f}, max {hrs.max():.1f}")
    print(f"   Pearson r, hours against tasks: {np.corrcoef(hrs, tk)[0, 1]:+.2f}; output size against tasks: {np.corrcoef(kb, tk)[0, 1]:+.2f}")
    short = [r for r in rows if r[3] < 26]
    if len(short) >= 5:
        print(f"   only the runs scored within 26 h ({len(short)}): r {np.corrcoef([r[3] for r in short], [r[2] for r in short])[0, 1]:+.2f}")
    print("   (the wait is queue plus run, so this is a weak check)")
else:
    print("   no rows could be matched")

# ---------------------------------------------------------------- 4
print()
print("4) how much of the run-to-run variance would have to be a whole-run effect for another pair to win")
spec = importlib.util.spec_from_file_location("f2sel", os.path.join(HERE, "final2_selected_1123.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)
MU, D10, D11 = 9.56, 10 - 9.56, 11 - 9.56
RHOS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0)
pairs = []
for rho in RHOS:
    pairs.append((f"planned v10+v12 rho {rho}", (0.05, rho * D10), (0.10, rho * D10)))
    pairs.append((f"v10 + v46 run 1 rho {rho}", (0.05, rho * D10), (0.60, rho * D11)))
    pairs.append((f"v10 + v69 run 2 rho {rho}", (0.05, rho * D10), (0.90, rho * D11)))
    pairs.append((f"v46 run 1 + v69 run 2 rho {rho}", (0.60, rho * D11), (0.90, rho * D11)))
F.PAIRS = pairs
tmp = os.path.join(tempfile.mkdtemp(), "publb_20261123_from_counts.csv")
F.counts_to_csv(os.path.join(HERE, "publb_counts_20261123.txt"), tmp)
g23 = F.load(tmp)
with contextlib.redirect_stdout(io.StringIO()):
    res = F.run(g23, "11/23")
best = [i for i, (sf, sh) in enumerate(F.SCEN) if sf >= 1.5]
print("   a run's public score is 10 (v10, v12) or 11 (v46 run 1, v69 run 2); family mean 9.56.  With a whole-run share rho of the variance,")
print("   the run's expected private score is shifted by rho x (public - 9.56).  Tie places as on 11/23: v10 0.05, v12 0.10, v46 run 1 0.60, v69 run 2 0.90.")
print("   bronze chance, average of all 15 field cases / of the 9 cases with a field SD of 1.5 or more")
print("   rho     planned v10 + v12     v10 + v46 run 1      v10 + v69 run 2      v46 run 1 + v69 run 2")
tab = {}
for k, rho in enumerate(RHOS):
    cells = []
    for j in range(4):
        vals = res[4 * k + j]
        a, b = 100 * sum(vals) / 15, 100 * sum(vals[i] for i in best) / len(best)
        tab[(rho, j)] = (a, b)
        cells.append(f"{a:5.1f}% / {b:5.1f}%")
    print(f"   {rho:<5g}   " + "      ".join(cells))
for j, label in ((1, "v10 + v46 run 1"), (2, "v10 + v69 run 2"), (3, "v46 run 1 + v69 run 2")):
    out = []
    for w in (0, 1):
        cross = next((rho for rho in RHOS if tab[(rho, j)][w] > tab[(rho, 0)][w]), None)
        out.append("never on this grid" if cross is None else f"from rho {cross:g}")
    print(f"   {label} beats the planned pair: {out[0]} (all cases), {out[1]} (the 9 cases)")
