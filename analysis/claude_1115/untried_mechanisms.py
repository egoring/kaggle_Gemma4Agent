"""Which rules that the top public notebooks use and we have not measured have something to act on in our own runs?
Written 2026-11-19.  Counts, seconds and task ids only.  The same 191 graded 8-minute / 28-call runs as
budget_relief_model.py (its first part is executed as is, for the run list and task classes).
Run from the repo root:  python3 analysis/claude_1115/untried_mechanisms.py . > analysis/claude_1115/untried_mechanisms_out.txt

Per run, from the trace and records.jsonl:
  state at the end   no source edit / edit with nothing run after the last edit / last run after the last edit failed / passed
                     (a "run" = a run_command with pytest, unittest or python in it; same rule as submit_timing.py)
  end mode           time cap / tool cap / ended by itself (budget_hit of records.jsonl)
  get_status calls   the free call that reports remaining time and calls
  hang               a command that ran into the 240-second command timeout
  grader exit        test_exit_code of records.jsonl: 0 pass, 1 tests failed, 2 the test file could not be collected,
                     124 the test run timed out, -1 no patch
A rule can only add solves where a run failed for the reason the rule addresses, so each block counts those runs.
The conservative reading (as in budget_relief_model.py) counts gains on sometimes-solved tasks only:
one such run turned into a solve is worth S / (number of sometimes-task runs) tasks per leaderboard draw.
"""
import collections, contextlib, glob, io, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "budget_relief_model.py")).read(); marker = "\nCONFIGS = "; assert marker in src
B = {"__name__": "brm"}; old = sys.argv; sys.argv = ["brm", ROOT]
try:
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(src.split(marker)[0], "budget_relief_model.py", "exec"), B)
finally: sys.argv = old
grades, recs, SKIP, cls, S, S_up, some = (B[k] for k in ("grades", "recs", "SKIP", "cls", "S", "S_up", "some"))
C3 = ("always", "sometimes", "never")
def is_test_path(fp): return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))
out = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    steps = json.load(open(f))["steps"]; t0 = steps[1]["extra"]["elapsed_s"]
    rec = recs.get((exp, b, task), {}) or {}
    last_edit = None; verif = None; n_status = 0; hangs = 0; used = 0; submitted = False; edits = 0; t_last_edit = None
    compile_after = False; long_turns = 0; t_prev = 0.0; last_gap = 0.0; any_timeout_prefix = 0; n_cmd = 0; hang_cmds = []; ew_try = 0; ew_other = 0; ew_bad = 0; cmd_write = 0
    for s in steps:
        if s["source"] != "agent": continue
        t = s["extra"]["elapsed_s"] - t0
        if ((s.get("metrics") or {}).get("completion_tokens") or 0) >= 2500: long_turns += 1
        o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
        try: d = json.loads(content) if isinstance(content, str) else {}
        except Exception: d = {}
        if not isinstance(d, dict): d = {}
        for c in s.get("tool_calls") or []:
            name = c["function_name"]; args = c.get("arguments") or {}
            if name in ("edit_file", "write_file"):
                ew_try += 1
                if d.get("status") == "ok":
                    fp0 = str(args.get("filepath", ""))
                    if not ("/" in fp0 and not is_test_path(fp0)): ew_other += 1
                else: ew_bad += 1
            if name == "run_command" and re.search(r"cat\s*>|>\s*\S+\.py|sed -i|\btee\b|open\([^)]*['\"][wa]['\"]|write_text\(", str(args.get("command", ""))): cmd_write += 1
            if name == "get_status": n_status += 1; continue
            if name == "submit_patch": submitted = True; continue
            if d.get("error_type") == "TimeoutExceeded" and "240 seconds" in str(d.get("error_message")):
                hangs += 1; hang_cmds.append((round(t), bool(re.search(r"pytest|unittest", str(args.get("command", "")))), bool(re.search(r"python3? ", str(args.get("command", ""))))))
            if d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            used += 1
            if name in ("edit_file", "write_file") and d.get("status") == "ok":
                fp = str(args.get("filepath", ""))
                if "/" in fp and not is_test_path(fp): last_edit = used; verif = None; compile_after = False; edits += 1; t_last_edit = t
            elif name == "run_command":
                cmd = str(args.get("command", "")); n_cmd += 1
                if re.search(r"(^|[;&|]\s*)timeout\s+(-k\s+\S+\s+)?\d", cmd): any_timeout_prefix += 1
                if last_edit is not None:
                    if re.search(r"pytest|unittest|python3? ", cmd): verif = (d.get("status") == "ok" and d.get("exit_code", 0) == 0)
                    if re.search(r"py_compile|compileall|python3? -c ['\"]import|python3? -m py_compile", cmd): compile_after = True
    state = "no source edit" if last_edit is None else ("nothing run after the last edit" if verif is None else ("last run passed" if verif else "last run failed"))
    out.append(dict(task=task, cls=cls[task], ok=grades[(exp, b, task)], end=rec.get("budget_hit") or "none", wall=rec.get("agent_wall_s") or 0.0, state=state, n_status=n_status,
                    hangs=hangs, used=used, submitted=submitted, exit=rec.get("test_exit_code"), long_turns=long_turns, t_last_edit=t_last_edit, n_cmd=n_cmd, tp=any_timeout_prefix, hang_cmds=hang_cmds, ew=(ew_try, ew_other, ew_bad), cmd_write=cmd_write, patch=rec.get("agent_patch_chars"), bundle=b, exp=exp, verify=rec.get("verify_s")))
N = len(out); ns = sum(1 for r in out if r["cls"] == "sometimes")
print(f"runs {N}: " + ", ".join(f"{c} {sum(1 for r in out if r['cls'] == c)}" for c in C3) + f"; one sometimes-task run turned into a solve = +{S / ns:.2f} ... +{S_up / ns:.2f} tasks per leaderboard draw")
def tab(title, key, order):
    print(f"\n{title}")
    print("   " + " " * 34 + "".join(f"{c:>22s}" for c in C3))
    for k in order:
        cells = []
        for c in C3:
            rs = [r for r in out if r["cls"] == c and key(r) == k]
            cells.append(f"{len(rs):3d} runs, resolved {sum(r['ok'] for r in rs):2d}")
        print(f"   {k:34s}" + "".join(f"{x:>22s}" for x in cells))
tab("1) state at the end of the run", lambda r: r["state"], ("last run passed", "last run failed", "nothing run after the last edit", "no source edit"))
tab("2) how the run ended", lambda r: r["end"], ("none", "tool", "time"))
print("\n3) unresolved runs on sometimes-solved tasks, one line each (the runs where a rule could add a solve in the conservative reading)")
print("   task        end    state                              calls  last edit s  hangs  long-think turns  grader exit")
for r in sorted((r for r in out if r["cls"] == "sometimes" and not r["ok"]), key=lambda r: (r["task"], r["end"], r["state"])):
    te = "-" if r["t_last_edit"] is None else f"{r['t_last_edit']:.0f}"
    print(f"   {r['task']:10s}  {r['end']:5s}  {r['state']:33s}  {r['used']:4d}  {te:>10s}  {r['hangs']:5d}  {r['long_turns']:10d}        {r['exit']}")
un_s = [r for r in out if r["cls"] == "sometimes" and not r["ok"]]
print(f"   total {len(un_s)}: " + ", ".join(f"{k} {v}" for k, v in collections.Counter(r["state"] for r in un_s).most_common()))
print("   by end mode and state: " + ", ".join(f"{e}/{s_} {v}" for (e, s_), v in sorted(collections.Counter((r["end"], r["state"]) for r in un_s).items())))
print("\n4) what each untried rule would have to act on")
a = [r for r in out if r["state"] == "nothing run after the last edit"]
print(f"   reserve calls and time for a final check (Patchsmith): runs that ended with an edit and nothing run after it: {len(a)} (resolved {sum(r['ok'] for r in a)});"
      f" by class {dict(collections.Counter(r['cls'] for r in a))}; by end mode {dict(collections.Counter(r['end'] for r in a))}")
a_s = [r for r in a if r["cls"] == "sometimes"]
print(f"      on sometimes-solved tasks: {len(a_s)} -> at most +{S * len(a_s) / ns:.2f} ... +{S_up * len(a_s) / ns:.2f} per draw if every one of them became a solve")
bk = [r for r in out if r["exit"] == 2]
print(f"   compile or import check after the last edit: runs whose final patch could not be collected by the grader (exit 2): {len(bk)}; by class {dict(collections.Counter(r['cls'] for r in bk))};"
      f" by task {dict(collections.Counter(r['task'] for r in bk))}; state {dict(collections.Counter(r['state'] for r in bk))}")
hg = [r for r in out if r["exit"] == 124]
print(f"   grader test run timed out (exit 124): {len(hg)}; by class {dict(collections.Counter(r['cls'] for r in hg))}; by task {dict(collections.Counter(r['task'] for r in hg))}; state {dict(collections.Counter(r['state'] for r in hg))}")
h = [r for r in out if r["hangs"]]
print(f"   bound your own commands (timeout prefix): runs with a command that ran into the 240-second limit: {len(h)} (resolved {sum(r['ok'] for r in h)}); by class {dict(collections.Counter(r['cls'] for r in h))};"
      f" by task {dict(collections.Counter(r['task'] for r in h))}; unresolved and time-capped among them {sum(1 for r in h if not r['ok'] and r['end'] == 'time')}")
print(f"      commands the agent already started with a timeout prefix: {sum(r['tp'] for r in out)} of {sum(r['n_cmd'] for r in out)} run_command calls")
print(f"   get_status (free, shows remaining time and calls): called in {sum(1 for r in out if r['n_status'])} of {N} runs; {sum(r['n_status'] for r in out)} calls in all")
ne = [r for r in out if r["state"] == "no source edit"]
print(f"   time-based 'edit by minute N' rule: runs with no source edit: {len(ne)} (resolved {sum(r['ok'] for r in ne)}); by class {dict(collections.Counter(r['cls'] for r in ne))}; by end mode {dict(collections.Counter(r['end'] for r in ne))}")
ne_s = [r for r in ne if r["cls"] == "sometimes"]
print(f"      on sometimes-solved tasks: {len(ne_s)} (time cap {sum(r['end'] == 'time' for r in ne_s)}, calls used {sorted(r['used'] for r in ne_s)}, long-think turns {sorted(r['long_turns'] for r in ne_s)}) -> at most +{S * len(ne_s) / ns:.2f} ... +{S_up * len(ne_s) / ns:.2f} per draw")
fl = [r for r in out if r["state"] == "last run failed"]
print(f"   do not stop on a failing check: runs whose last run after the last edit failed: {len(fl)} (resolved {sum(r['ok'] for r in fl)}); by class {dict(collections.Counter(r['cls'] for r in fl))}; by end mode {dict(collections.Counter(r['end'] for r in fl))}")

print("\n5) the runs with a command that ran into the 240-second limit (time is when the agent step that follows the command arrives)")
print("   task        class      resolved  end    hang seen at s (pytest? python?)        last edit s  calls")
for r in sorted(h, key=lambda r: (r["task"], r["ok"])):
    te = "-" if r["t_last_edit"] is None else f"{r['t_last_edit']:.0f}"
    hc = "; ".join(f"{t_} ({'pytest' if p_ else 'python' if q_ else 'other'})" for t_, p_, q_ in r["hang_cmds"])
    print(f"   {r['task']:10s}  {r['cls']:9s}  {str(r['ok']):8s}  {r['end']:5s}  {hc:38s}  {te:>10s}  {r['used']:4d}")
mixes, total_h, nrun, N_HIDDEN = (B[k] for k in ("mixes", "total_h", "nrun", "N_HIDDEN"))
for bound in (60, 120):
    per = {c: sum((240 - bound) * r["hangs"] for r in out if r["cls"] == c and r["end"] != "time") / nrun[c] for c in C3}
    line = ", ".join(f"mix {k} {N_HIDDEN * sum(mixes[k][c] * per[c] for c in C3) / 3600:.2f} h" for k in ("V4", "A", "B", "C"))
    freed = sum((240 - bound) * r["hangs"] for r in out if r["end"] == "time")
    print(f"   with every such command stopped at {bound} s: total time saved per leaderboard run (runs that did not end at the time cap): {line}; seconds given back to runs that ended at the time cap: {freed} in {sum(1 for r in out if r['hangs'] and r['end'] == 'time')} run(s)")
print("\n6) the runs that ended with an edit and nothing run after it, by what the grader then saw")
for c in ("sometimes", "never"):
    rs = [r for r in a if r["cls"] == c]
    print(f"   {c:9s}: {len(rs)} runs; grader exit {dict(collections.Counter(r['exit'] for r in rs))}; end mode {dict(collections.Counter(r['end'] for r in rs))}; tasks {dict(collections.Counter(r['task'] for r in rs))}")
print(f"   of all {len(a)}: could not be collected (exit 2) {sum(1 for r in a if r['exit'] == 2)}, tests failed (exit 1) {sum(1 for r in a if r['exit'] == 1)}, grader timed out (124) {sum(1 for r in a if r['exit'] == 124)}, resolved {sum(r['ok'] for r in a)}")


print("\n7) sometimes-solved tasks, run by run totals, and the runs that ended without a source edit through edit_file / write_file")
for t_ in sorted({r["task"] for r in out if r["cls"] == "sometimes"}):
    rs = [r for r in out if r["task"] == t_]
    print(f"   {t_}: {len(rs)} runs, resolved {sum(r['ok'] for r in rs)}; unresolved by end mode {dict(collections.Counter(r['end'] for r in rs if not r['ok']))}; unresolved by grader exit {dict(collections.Counter(r['exit'] for r in rs if not r['ok']))}")
print("   task        end    calls  edit/write calls: all, ok on a non-source path, not ok   shell commands that write a file   final patch chars  grader exit")
nz = [r for r in out if r["cls"] == "sometimes" and r["state"] == "no source edit"]
for r in sorted(nz, key=lambda r: (r["task"], r["end"], r["used"])):
    print(f"   {r['task']:10s}  {r['end']:5s}  {r['used']:5d}  {r['ew'][0]:17d}, {r['ew'][1]:24d}, {r['ew'][2]:6d}   {r['cmd_write']:32d}   {str(r['patch']):>17s}  {str(r['exit']):>11s}")
print(f"   of these {len(nz)}: no edit/write call at all {sum(1 for r in nz if r['ew'][0] == 0)}; with edit/write calls {sum(1 for r in nz if r['ew'][0] > 0)} (not ok in {sum(1 for r in nz if r['ew'][2] > 0)}, ok only on test or top-level paths in {sum(1 for r in nz if r['ew'][1] > 0 and r['ew'][2] == 0)}); with a non-empty final patch {sum(1 for r in nz if (r['patch'] or 0) > 0)}")
un = [r for r in out if r["cls"] == "sometimes" and not r["ok"]]
lim = [r for r in un if r["end"] in ("time", "tool")]; own = [r for r in un if r["end"] == "none"]
print(f"   unresolved runs on sometimes-solved tasks: {len(un)}; ended at a harness limit {len(lim)} (time {sum(1 for r in lim if r['end'] == 'time')}, tool {sum(1 for r in lim if r['end'] == 'tool')}); ended by themselves {len(own)}: state {dict(collections.Counter(r['state'] for r in own))}, grader exit {dict(collections.Counter(r['exit'] for r in own))}")
hu = [r for r in un if r["hangs"]]
print(f"   unresolved runs with a 240-second hang: {len(hu)}: " + "; ".join(f"{r['task']} end {r['end']}, state {r['state']}, grader exit {r['exit']}" for r in hu))

print("\n8) leaderboard record of bundles that differ from a base bundle by one change (8 minutes, 28 calls, temperature 1.0)")
import csv, itertools, math
SUBS = sys.argv[2] if len(sys.argv) > 2 else None
if not SUBS: print("   (pass the submissions csv as the second argument)")
else:
    late = {}
    stp = os.path.join(ROOT, "results", "scoring_time.jsonl")
    if os.path.exists(stp):
        for line in open(stp):
            if line.strip():
                x = json.loads(line)
                if x.get("score"): late[str(x["ref"])] = x["score"]
    GROUPS = [("base", ["v10_temp10 =", "v10_temp10 rerun", "v36_nograph =", "v36_nograph (re-run"]),
              ("one change on v10", ["v12_noscratch", "v18_cmdedit", "v14_editfallback", "v27_topp10", "v31_act", "v32_batch", "v40_edit9", "v46_argguard ="]),
              ("one change on v36", ["v54_nog_argguard", "v55_issue_pin", "v52_nog_topp090", "v59_fewshot_demo", "v60_nog_hygiene", "v65_nog_altcause"]),
              ("time limit only", ["v15_time10", "v69_nog_time10"]),
              ("whole prompt or bundle replaced", ["v13_pub022", "v48_idris24"]),
              ("same file again", ["v46_argguard (re-run"])]
    rows = sorted(csv.DictReader(open(SUBS, encoding="utf-8-sig")), key=lambda r: r["date"])
    def tasks(score):
        c = round(float(score) * 100); ks = [k for k in range(59) if math.floor(k * 100 / 58) == c]; assert len(ks) == 1, (score, ks); return ks[0]
    got = {}
    for g, prefs in GROUPS:
        got[g] = []
        for pref in prefs:
            m = [r for r in rows if r["description"].startswith(pref)]; assert len(m) == 1, (pref, len(m))
            sc = m[0]["publicScore"] or late.get(str(m[0]["ref"]))
            got[g].append((m[0]["date"][:10], pref.split(" ")[0], tasks(sc) if sc else None))
        vals = [v for _, _, v in got[g] if v is not None]
        print(f"   {g:32s} n {len(vals):2d}  mean {sum(vals) / len(vals):5.2f}  " + ", ".join(f"{n_} {v}" for _, n_, v in got[g]))
    base = [v for _, _, v in got["base"]]; ch = [v for g in ("one change on v10", "one change on v36") for _, _, v in got[g]]
    print(f"   one-change bundles: {len(ch)}; above 10: {sum(1 for v in ch if v > 10)}, equal to 10: {sum(1 for v in ch if v == 10)}, below 10: {sum(1 for v in ch if v < 10)}; mean {sum(ch) / len(ch):.2f} against the base's {sum(base) / len(base):.2f} ({len(base)} draws)")
    allv = base + ch; obs = sum(base) / len(base) - sum(ch) / len(ch); hit = tot = 0
    for idx in itertools.combinations(range(len(allv)), len(base)):
        b_ = [allv[i] for i in idx]; c_ = [allv[i] for i in range(len(allv)) if i not in idx]
        tot += 1; hit += (sum(b_) / len(b_) - sum(c_) / len(c_)) >= obs - 1e-12
    print(f"   if the {len(allv)} draws were exchangeable, a gap this large or larger in favour of the base ({obs:.2f}) appears in {hit} of {tot} splits = {hit / tot:.3f}")
    v36 = [v for _, n_, v in got["base"] if n_ == "v36_nograph"]; c36 = [v for _, _, v in got["one change on v36"]]
    print(f"   v36 alone: base {v36}, one change {c36}; with v69 (time limit only) {[v for _, n_, v in got['time limit only'] if n_ == 'v69_nog_time10']}")

print("\n9) how long the grading test run took in these runs (verify_s of records.jsonl; our kernel stops it at 300 seconds)")
import statistics
vv = [r for r in out if r["verify"] is not None]
okv = sorted(float(r["verify"]) for r in vv if r["exit"] != 124); tov = [float(r["verify"]) for r in vv if r["exit"] == 124]
print(f"   runs with a time: {len(vv)} of {len(out)}; not timed out {len(okv)}: median {statistics.median(okv):.1f} s, 90% point {okv[int(0.9 * (len(okv) - 1))]:.1f} s, longest {okv[-1]:.1f} s; timed out {len(tov)}: {min(tov):.0f} ... {max(tov):.0f} s")

print("\n10) hours from submission to score, last ten scored submissions (results/scoring_time.jsonl; queue time is inside these numbers)")
from datetime import datetime
stp = os.path.join(ROOT, "results", "scoring_time.jsonl"); st_rows = []
if os.path.exists(stp):
    for line in open(stp):
        if line.strip():
            x = json.loads(line)
            if x.get("score") and x.get("submitted") and x.get("done_seen"):
                f_ = lambda z: datetime.fromisoformat(z.replace("Z", "+00:00"))
                st_rows.append((x["submitted"][:10], (f_(x["done_seen"]) - f_(x["submitted"])).total_seconds() / 3600, x["score"]))
print("   " + "; ".join(f"{d_[5:]} {h_:.1f} h" for d_, h_, _ in st_rows[-10:]))
