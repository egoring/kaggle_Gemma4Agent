#!/usr/bin/env python3
"""What the v10 arm of the V4 108-task run of 11/26 did, call by call.  Written 2026-11-27 for the questions in the team's
summary of 11/27 (levers we missed, where the budget goes, flaws of the judging design).

Run from the repository root (python3 standard library only; reads, writes nothing):
  python3 -I analysis/claude_1115/v4_trace_probe_1127.py . <wrongfix_rows.json> > analysis/claude_1115/v4_trace_probe_1127_out.txt
  <wrongfix_rows.json>  the reviewer's table of 11/27 (outbox gemma4_wrongfix/wrongfix_rows.json): task, solved, class
                        (EMPTY / WRONG_PLACE / PARTIAL / RIGHT_PLACE by the files of the final patch), added lines of the reference patch

Reads: data/v4full_v78_gpu/k{1,2}/harness_records.jsonl and harness/base/traces/, results/v4full_v78/v4_grade_base.jsonl and
patches_base/, data/raw/tasks.jsonl (only the file names of the reference patch are used; nothing of it is printed),
data/compare_*_gpu/compare/ and results/lora_v*_verify*/raw/ (older runs of the plain bundle).
Prints task ids, counts, call numbers and seconds.  No problem text, no patch text, no reference file names.

Terms
  call            a tool call of the agent in trace order; get_status and submit_patch are not counted by the harness
  source edit     an edit_file / write_file call that returned ok on a file the final patch changes and that is not a test
                  or a new top-level helper script; also a shell command that writes a file (sed -i, redirection, git apply)
                  when the final patch has a source change
  scratch file    a file the agent wrote that is not such a source file (repro scripts and the like)
  budget warning  the harness adds 'budget_warning' to every tool result once 10 or fewer calls remain (swegemma tools/base.py);
                  with 28 calls that is from the 18th call on.  Before that the agent is shown no count, and it is never
                  shown the time left, unless it calls get_status (not counted: budget_gated(count_tool_call=False))
"""
import collections
import glob
import json
import os
import re
import statistics
import sys

ROOT, ROWS = sys.argv[1], sys.argv[2]
rows = {r["t"]: r for r in json.load(open(ROWS))}
grade = {}
for l in open(f"{ROOT}/results/v4full_v78/v4_grade_base.jsonl"):
    if l.strip():
        g = json.loads(l)
        grade[g["instance_id"]] = str(g.get("resolved")) == "True"
rec = {}
for k in ("k1", "k2"):
    for l in open(f"{ROOT}/data/v4full_v78_gpu/{k}/harness_records.jsonl"):
        if l.strip():
            r = json.loads(l)
            if r["bundle"] == "base":
                rec[r["instance_id"]] = (k, r)
gold = {}
for l in open(f"{ROOT}/data/raw/tasks.jsonl"):
    r = json.loads(l)
    if r["instance_id"] in rows:
        gold[r["instance_id"]] = r


def is_test(f):
    return f.startswith("tests/") or "/tests/" in f or os.path.basename(f).startswith("test_") or f.endswith("_test.py")


def diff_files(txt):
    mod, new = [], []
    for blk in re.split(r"^diff --git ", txt or "", flags=re.M)[1:]:
        m = re.match(r"a/(\S+) b/(\S+)", blk)
        if m:
            (new if re.search(r"^--- /dev/null", blk, re.M) or "new file mode" in blk else mod).append(m.group(2))
    return mod, new


SCRATCH = re.compile(r"(repro|reproduce|scratch|tmp|demo|check_|verify_)")
T = {}
for t in rows:
    k, h = rec[t]
    p = f"{ROOT}/data/v4full_v78_gpu/{k}/harness/base/traces/trace_{t}.json"
    if not os.path.exists(p):
        continue
    tr = json.load(open(p))
    pp = f"{ROOT}/results/v4full_v78/patches_base/{t}.patch"
    mod, new = diff_files(open(pp, errors="replace").read() if os.path.exists(pp) else "")
    real_new = [f for f in new if "/" in f and not is_test(f) and not SCRATCH.search(os.path.basename(f))]
    src = set([f for f in mod if not is_test(f)] + real_new)
    gsrc = sorted(f for f in set(re.findall(r"^\+\+\+ b/(\S+)", gold[t]["patch"] or "", re.M)) if not is_test(f))
    calls, steps = [], []
    prev_ts = None
    for st in tr["steps"]:
        if st.get("source") != "agent":
            continue
        obs = st.get("observation")
        oc = obs.get("content", "") if isinstance(obs, dict) else str(obs or "")
        oe = (obs.get("extra") or {}) if isinstance(obs, dict) else {}
        tcs = st.get("tool_calls") or []
        t_call = (tcs[0].get("extra") or {}).get("timestamp") if tcs else None
        ct = (st.get("metrics") or {}).get("completion_tokens") or 0
        tool_d = (oe["timestamp"] - t_call) if (t_call is not None and "timestamp" in oe) else None
        llm_d = (t_call - prev_ts) if (t_call is not None and prev_ts is not None) else None
        steps.append((ct, llm_d, tool_d))
        prev_ts = oe.get("timestamp", t_call if t_call is not None else prev_ts)
        for tc in tcs:
            calls.append((tc.get("function_name"), tc.get("arguments") or {}, oc))
    first_edit = warn_at = gold_seen = gold_open = None
    refused = False
    scratch_w = 0
    after = None
    i = 0
    for j, (fn, a, oc) in enumerate(calls):
        if fn not in ("get_status", "submit_patch"):
            i += 1                                     # the harness counts every call but these two
        path = str(a.get("filepath") or a.get("path") or "").replace("/workspace/", "")
        cmd = str(a.get("command") or "")
        ok = '"status": "ok"' in oc[:40]
        if warn_at is None and "budget_warning" in oc:
            warn_at = i
        for gf in gsrc:
            if gold_seen is None and (gf in oc or gf in cmd or path.endswith(gf)):
                gold_seen = i
            if gold_open is None and fn == "read_file" and ok and path.endswith(gf):
                gold_open = i
        if fn in ("edit_file", "write_file"):
            if "BudgetExceeded" in oc:
                refused = True
            elif ok and path in src:
                if first_edit is None:
                    first_edit, after = i, calls[j + 1:]
            elif ok:
                scratch_w += 1
        if first_edit is None and fn == "run_command" and ok and src and re.search(r"(sed -i|>\s*\S+\.py|git apply|patch -p|python3? -c .*open\()", cmd):
            first_edit, after = i, calls[j + 1:]      # a source file changed through the shell
    pyt = own = 0
    last_clean = None
    for fn, a, oc in (after or []):
        cmd = str(a.get("command") or "")
        if fn == "run_command" and re.search(r"\bpytest\b|unittest", cmd):
            pyt += 1
            last_clean = ('"exit_code": 0' in oc) and not re.search(r"\b(failed|error)\b", oc[:4000], re.I)
        elif fn == "run_command" and re.search(r"\bpython3?\b", cmd) and "py_compile" not in cmd:
            own += 1
    T[t] = dict(solved=grade.get(t, False), cls=rows[t]["cls"], gadd=rows[t]["gadd"], budget=h.get("budget_hit"), secs=h.get("agent_wall_s"),
                n=len(calls), src=len(src), empty=(len(mod) + len(new) == 0), scratch_only=(len(src) == 0 and len(new) > 0), first_edit=first_edit,
                warn_at=warn_at, refused=refused, scratch_w=scratch_w, gold_seen=gold_seen, gold_open=gold_open, pyt=pyt, own=own, last_clean=last_clean,
                steps=steps, kres=bool(h.get("resolved")), gs=sum(1 for fn, a, oc in calls if fn == "get_status"),
                same_dir=any(os.path.dirname(a_) == os.path.dirname(b_) for a_ in gsrc for b_ in src))
V = list(T.values())
S = [x for x in V if x["solved"]]
U = [x for x in V if not x["solved"]]


def frac(g):
    return f"{sum(x['solved'] for x in g):2d} of {len(g):2d}"


print(f"v10 arm of the V4 run of 11/26: {len(rec)} tasks, {sum(grade.get(t, False) for t in rec)} solved by the local grading; traces for {len(V)} ({len(rec) - len(V)} were cut at the task wall cap)")

# ---------------------------------------------------------------- 1
print("\n1) what the final patch contains")
ns = [x for x in U if x["src"] == 0]
print(f"   unsolved tasks with a trace: {len(U)}.  No source file changed in the final patch: {len(ns)} (empty {sum(x['empty'] for x in ns)}, scratch files only {sum(x['scratch_only'] for x in ns)}); solved tasks without a source change: {sum(x['src'] == 0 for x in S)}")
print("   the reviewer's classes against that: " + ", ".join(f"{c}: {sum(x['cls'] == c for x in U)} of which no source change {sum(x['cls'] == c and x['src'] == 0 for x in U)}" for c in ("EMPTY", "WRONG_PLACE", "PARTIAL", "RIGHT_PLACE")))
print(f"   of the {len(ns)}: an edit call came after the tool budget was gone and was refused in {sum(x['refused'] for x in ns)}; budget hit: {dict(collections.Counter(x['budget'] for x in ns))}")
print(f"   added lines of the reference patch for the {len(ns)}: {sorted(x['gadd'] for x in ns)}")
wp = [x for x in U if x["cls"] == "WRONG_PLACE" and x["src"] > 0]
print(f"   WRONG_PLACE with a real source edit: {len(wp)}; the reference file never appeared in any tool result in {sum(x['gold_seen'] is None for x in wp)}, appeared but was never opened in {sum(x['gold_seen'] is not None and x['gold_open'] is None for x in wp)}, was opened in {sum(x['gold_open'] is not None for x in wp)}")
print(f"      in {sum(x['same_dir'] for x in wp)} of the {len(wp)} a reference file sits in the same directory as a file the agent edited")

# ---------------------------------------------------------------- 2
print("\n2) when the first source edit comes (the prompt says: by the 12th call)")
print(f"   first source edit by call 12: {sum(1 for x in V if x['first_edit'] and x['first_edit'] <= 12)} of {len(V)} tasks")
print("   first source edit at call    solved")
for lo, hi in ((1, 8), (9, 12), (13, 16), (17, 20), (21, 24), (25, 28)):
    print(f"      {lo:2d} to {hi:2d}                 {frac([x for x in V if x['first_edit'] and lo <= x['first_edit'] <= hi])}")
print(f"      never                    {frac([x for x in V if not x['first_edit']])}")
print(f"   by call 16: {frac([x for x in V if x['first_edit'] and x['first_edit'] <= 16])};  later: {frac([x for x in V if x['first_edit'] and x['first_edit'] > 16])};  never: {frac([x for x in V if not x['first_edit']])}")
print(f"   by budget hit: none {frac([x for x in V if x['budget'] == 'none'])}, tool cap {frac([x for x in V if x['budget'] == 'tool'])}, time cap {frac([x for x in V if x['budget'] == 'time'])}")
rp = [x for x in U if x["cls"] == "RIGHT_PLACE" and x["first_edit"]]
rps = [x for x in rp if x["gadd"] <= 8]
print(f"   unsolved RIGHT_PLACE (right files, wrong content), {len(rp)} tasks: first source edit at call {statistics.median(x['first_edit'] for x in rp):.0f} (median); "
      f"those with a reference patch of 8 lines or fewer, {len(rps)} tasks: at call {statistics.median(x['first_edit'] for x in rps):.0f}; solved tasks: at call {statistics.median(x['first_edit'] for x in S if x['first_edit']):.0f}")

# ---------------------------------------------------------------- 3
print("\n3) the budget warning (shown from the 18th of 28 calls)")
W = [x for x in V if x["warn_at"]]
ne = [x for x in W if not x["first_edit"] or x["first_edit"] > x["warn_at"]]
print(f"   tasks that reach it: {len(W)} (solved {frac(W)}); never reach it: {frac([x for x in V if not x['warn_at']])}")
print(f"   reach it with a source edit already made: {frac([x for x in W if x['first_edit'] and x['first_edit'] <= x['warn_at']])}")
print(f"   reach it with no source edit yet: {frac(ne)}")
b = collections.Counter()
for x in ne:
    b["never"] += x["first_edit"] is None
    if x["first_edit"]:
        d = x["first_edit"] - x["warn_at"]
        b["within 3 calls" if d <= 3 else "4 to 7 calls later" if d <= 7 else "in the last 3 calls"] += 1
print("      what follows the warning in those: first source edit " + ", ".join(f"{k} {b[k]}" for k in ("within 3 calls", "4 to 7 calls later", "in the last 3 calls", "never")))
print(f"      added lines of the reference patch in those: 5 or fewer {sum(x['gadd'] <= 5 for x in ne)}, 6 to 20 {sum(5 < x['gadd'] <= 20 for x in ne)}, more than 20 {sum(x['gadd'] > 20 for x in ne)}")
op = [x for x in ne if x["gold_open"] is not None and x["gold_open"] <= x["warn_at"]]
print(f"      a file of the reference patch had been opened before the warning in {len(op)} of the {len(ne)} (solved {frac(op)}); among those with a reference patch of 5 lines or fewer: {sum(x['gadd'] <= 5 for x in op)}")
print(f"      get_status (free, shows calls used and seconds left) was called in {sum(x['gs'] > 0 for x in V)} of {len(V)} tasks")
easy = [x for x in V if x["gadd"] <= 5]
print(f"   tasks whose reference patch adds 5 lines or fewer: solved {frac(easy)}; of the unsolved ones {sum(1 for x in easy if not x['solved'] and x in ne)} are in the group above")
print(f"   scratch files written per task: solved {sum(x['scratch_w'] for x in S) / len(S):.2f}, unsolved {sum(x['scratch_w'] for x in U) / len(U):.2f}; tasks with three or more: solved {sum(x['scratch_w'] >= 3 for x in S)}, unsolved {sum(x['scratch_w'] >= 3 for x in U)}")

# ---------------------------------------------------------------- 4
print("\n4) what is run after the first source edit (tasks with a source edit)")
E = [x for x in V if x["first_edit"]]
for name, f in (("pytest on repository tests, last run clean", lambda x: x["last_clean"] is True), ("pytest, last run not clean", lambda x: x["last_clean"] is False),
                ("only the agent's own script or python -c", lambda x: x["pyt"] == 0 and x["own"] > 0), ("nothing", lambda x: x["pyt"] == 0 and x["own"] == 0)):
    print(f"   {name:44s} solved {frac([x for x in E if f(x)])}")

# ---------------------------------------------------------------- 5
print("\n5) where the time goes")
tool_s = sum(d for x in V for _, _, d in x["steps"] if d is not None and 0 <= d < 2000)
tot_s = sum(x["secs"] or 0 for x in V)
print(f"   inside tool calls {100 * tool_s / tot_s:.0f}% of the agent seconds, generation and prompt reading {100 * (1 - tool_s / tot_s):.0f}%")
for thr in (30, 60, 200):
    g = [x for x in V if any(d is not None and d >= thr for _, _, d in x["steps"])]
    print(f"   tasks with a tool call of {thr:3d} s or more: {len(g)} (solved {sum(x['solved'] for x in g)})")
print("   agent seconds     tasks   solved")
for lo, hi in ((0, 240), (240, 360), (360, 420), (420, 450), (450, 479.9), (479.9, 9999)):
    g = [t for t, (k, r) in rec.items() if r.get("agent_wall_s") is not None and lo <= r["agent_wall_s"] < hi]
    print(f"   {lo:5.0f} to {min(hi, 480):5.0f}     {len(g):3d}     {sum(grade.get(t, False) for t in g):3d}")


# ---------------------------------------------------------------- 6
def speed(files):
    per = []
    for p in files:
        try:
            tr = json.load(open(p))
        except Exception:
            continue
        prev = None
        for st in tr.get("steps", []):
            if st.get("source") != "agent":
                continue
            ct = (st.get("metrics") or {}).get("completion_tokens") or 0
            tcs = st.get("tool_calls") or []
            obs = st.get("observation") or {}
            oe = (obs.get("extra") or {}) if isinstance(obs, dict) else {}
            t_call = (tcs[0].get("extra") or {}).get("timestamp") if tcs else None
            if prev is not None and t_call is not None and ct >= 150 and 1 < t_call - prev < 400:
                per.append(ct / (t_call - prev))
            prev = oe.get("timestamp", t_call if t_call is not None else prev)
    return (statistics.median(per), len(per)) if per else (None, 0)


print("\n6) host speed by session: median completion tokens per second of a step (steps of 150 tokens or more), plain bundle unless marked")
sp = []
for k in ("k1", "k2"):
    for arm in ("base", "v78"):
        m, n = speed(glob.glob(f"{ROOT}/data/v4full_v78_gpu/{k}/harness/{arm}/traces/trace_*.json"))
        sp.append((f"11/26 {k} {'plain' if arm == 'base' else 'v78 (adapter)'}", m, n, arm == "base"))
for d in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/v10_temp10")) + sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/v36_nograph")):
    m, n = speed(glob.glob(d + "/**/trace_*.json", recursive=True))
    sp.append((d.split("/")[-3].replace("compare_", "").replace("_gpu", ""), m, n, True))
for d in sorted(glob.glob(f"{ROOT}/results/lora_v*_verify*/raw/harness/base")):
    m, n = speed(glob.glob(d + "/**/trace_*.json", recursive=True))
    sp.append((d.split("/")[-4], m, n, True))
print("   " + "; ".join(f"{name} {m:.1f}" for name, m, n, plain in sp if m))
pl = sorted(m for name, m, n, plain in sp if m and plain)
print(f"   plain bundle, {len(pl)} sessions: lowest {pl[0]:.1f}, second lowest {pl[1]:.1f}, highest {pl[-1]:.1f}; without the lowest the spread is {100 * (pl[-1] / pl[1] - 1):.1f}%")
ms = {}
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl")) + sorted(glob.glob(f"{ROOT}/results/lora_v*_verify*/raw/harness_records.jsonl")):
    name = os.path.relpath(f, ROOT).split(os.sep)[1]
    v = [json.loads(l) for l in open(f) if l.strip()]
    v = [r["agent_wall_s"] for r in v if r["bundle"] in ("v10_temp10", "base") and r.get("agent_wall_s")]
    if v:
        ms[name] = sum(v) / len(v)
print(f"   mean agent seconds per task of the plain bundle over the same sessions: {min(ms.values()):.0f} to {max(ms.values()):.0f} (the task sets differ; on one task set, v23 / v24 / v28: "
      + " / ".join(f"{ms[n]:.0f}" for n in ("compare_v23_gpu", "compare_v24_gpu", "compare_v28_gpu")) + ")")

# ---------------------------------------------------------------- 7
print("\n7) how much two runs of the plain bundle differ")
old = collections.defaultdict(list)
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl")) + sorted(glob.glob(f"{ROOT}/results/lora_v*_verify*/raw/harness_records.jsonl")):
    for l in open(f):
        if l.strip():
            r = json.loads(l)
            if r["bundle"] in ("v10_temp10", "base"):
                old[r["instance_id"]].append(bool(r.get("resolved")))
pairs = dis = 0
for t, runs in old.items():
    if t in rec:
        for res in runs:
            pairs += 1
            dis += res != bool(rec[t][1].get("resolved"))
print(f"   older runs against the 11/26 run on the same task (in-kernel grading both): {pairs} pairs on {sum(1 for t in old if t in rec)} tasks, different result in {dis} = {100 * dis / pairs:.1f}%")
print(f"   the noise figure of the judging rule (4.9%) comes from 9 runs on 38 tasks; the other {len(rec) - 38} tasks of the 108 have one run of the plain bundle")
kk = collections.Counter((bool(rec[t][1].get("resolved")), grade.get(t, False)) for t in rec)
print(f"   in-kernel grading against local grading of the same 11/26 patches: both solved {kk[(True, True)]}, kernel only {kk[(True, False)]}, local only {kk[(False, True)]}, neither {kk[(False, False)]}")
