"""Verdict for a bundle that adds the "files that changed together" check (written before any such run exists).
Usage:  python3 analysis/claude_1115/cochange_verdict.py . <exp> <candidate bundle> <baseline bundle>
  e.g.  python3 analysis/claude_1115/cochange_verdict.py . compare_v67 v67_nog_cochange v36_nograph
Reads  data/<exp>_gpu/compare/<bundle>/{traces,patches}/ ,  results/<exp>/v4_grade_<bundle>.jsonl ,
       data/raw/tasks.jsonl (file names of the reference patch only).

The check the bundle carries (one line):
  git log --first-parent -m --full-diff -n 30 --name-only --format= -- PATH | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10

Criteria, fixed in advance:
  1 followed : in at least 75% of its runs the candidate ran the check AND it worked: the command (recognised by "git log",
               "--name-only" and "uniq -c" together) ended with exit code 0 and printed at least one "<count> <path>.py" line.
               A command that was typed but broke (stray backtick, lost quote, empty output) does not count.
  2 reached  : on rich_3535, rich_3777, rich_3935 (0 of 16 earlier runs touched every reference file) the candidate
               touches every reference file in at least 2 of the 3
  3 kept     : fastapi_14463, rich_3006, rich_3718, rich_3905 are all resolved by the candidate; its mean agent time is at
               most 1.10 x the baseline's on the tasks both ran; no harness error
Also printed, not judged: fastapi_14986 (history names the missed file, 6 of 8 earlier runs already touched both files) and
rich_3675 (history does not name the missed file).

Revised 2026-11-16 after review, before any run of such a bundle exists: criterion 1 used to count any command containing
"git diff-tree"; it now requires that the check worked.  The check itself was shortened to a single pipeline.
Self-test of the detector:  python3 analysis/claude_1115/cochange_verdict.py --selftest
"""
import ast, glob, json, os, re, sys
def check_state(steps):
    """(attempted, worked) for one trace: did the agent run the changed-together check, and did it work?"""
    attempted = worked = False
    for s in steps:
        if s.get("source") != "agent": continue
        for c in s.get("tool_calls") or []:
            if c.get("function_name") != "run_command": continue
            cmd = str((c.get("arguments") or {}).get("command", ""))
            if not ("git log" in cmd and "--name-only" in cmd and "uniq -c" in cmd): continue
            attempted = True
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            code, out = d.get("exit_code"), d.get("stdout", "")
            if d.get("details"):                      # failed commands carry stdout / exit code inside "details"
                try:
                    dd = ast.literal_eval(d["details"]) if isinstance(d["details"], str) else d["details"]
                    if isinstance(dd, dict): code, out = dd.get("exit_code", code), dd.get("stdout", out)
                except Exception: pass
            try: code = int(code)
            except Exception: code = None
            if d.get("status") == "ok" and code == 0 and re.search(r"^\s*\d+\s+\S+\.py\s*$", str(out), flags=re.M): worked = True
    return attempted, worked
if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
    CHECK = "git log --first-parent -m --full-diff -n 30 --name-only --format= -- pkg/a.py | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10"
    def step(cmd, obs): return [{"source": "agent", "tool_calls": [{"function_name": "run_command", "arguments": {"command": cmd}}], "observation": {"content": json.dumps(obs)}}]
    cases = [
        ("check typed correctly, prints a list", step(CHECK, {"status": "ok", "stdout": "     28 pkg/a.py\n      9 pkg/b.py\n", "stderr": "", "exit_code": 0}), (True, True)),
        ("check with a stray closing backtick, shell syntax error", step(CHECK + "`", {"status": "error", "error_type": "CommandError", "error_message": "unexpected EOF while looking for matching", "details": "{'stdout': '', 'stderr': 'bash: -c: line 1: unexpected EOF', 'exit_code': 2}"}), (True, False)),
        ("check runs but prints nothing", step(CHECK, {"status": "ok", "stdout": "", "stderr": "", "exit_code": 0}), (True, False)),
        ("check prints only an error text", step(CHECK, {"status": "ok", "stdout": "fatal: bad revision\n", "stderr": "", "exit_code": 0}), (True, False)),
        ("some other command", step("git grep -n foo -- '*.py' | head -20", {"status": "ok", "stdout": "a.py:1:foo\n", "stderr": "", "exit_code": 0}), (False, False)),
    ]
    bad = 0
    for name, steps, want in cases:
        got = check_state(steps); bad += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} {name}: attempted={got[0]} worked={got[1]}")
    print("selftest:", "all passed" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)
ROOT, EXP, CAND, BASE = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
TARGET_NEW = ["rich_3535", "rich_3777", "rich_3935"]
SHOWN = ["fastapi_14986", "rich_3675"]
CONTROL = ["fastapi_14463", "rich_3006", "rich_3718", "rich_3905"]
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
def is_test(p): return bool(re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$", p))
def files_of(patch): return set(re.findall(r"^(?:\+\+\+ b|--- a)/(\S+)", patch or "", flags=re.M))
def load(bundle):
    out = {}
    gf = f"{ROOT}/results/{EXP}/v4_grade_{bundle}.jsonl"
    grades = {}
    if os.path.exists(gf):
        for line in open(gf):
            if line.strip():
                d = json.loads(line); grades[d["instance_id"]] = d
    for tf in sorted(glob.glob(f"{ROOT}/data/{EXP}_gpu/compare/{bundle}/traces/trace_*.json")):
        task = tf.split("/trace_")[1][:-5]
        if task not in tasks: continue
        st = json.load(open(tf))["steps"]
        ag = [s for s in st if s["source"] == "agent" and (s.get("extra") or {}).get("elapsed_s") is not None]
        t0 = st[1]["extra"]["elapsed_s"] if len(st) > 1 and (st[1].get("extra") or {}).get("elapsed_s") is not None else (ag[0]["extra"]["elapsed_s"] if ag else 0)
        secs = (ag[-1]["extra"]["elapsed_s"] - t0) if ag else 0.0
        attempted, followed = check_state(st)
        pf = f"{ROOT}/data/{EXP}_gpu/compare/{bundle}/patches/{task}.patch"
        ap = open(pf, errors="replace").read() if os.path.exists(pf) else ""
        gold = {f for f in files_of(tasks[task]["patch"]) if not is_test(f)}
        mine = {f for f in files_of(ap) if not is_test(f) and ("/" in f or f in gold)}
        g = grades.get(task, {})
        out[task] = dict(secs=secs, attempted=attempted, followed=followed, full=bool(gold) and gold <= mine, some=bool(gold & mine), n_ref=len(gold),
                         resolved=bool(g.get("resolved")), graded=task in grades, herr=bool(g.get("harness_error")))
    return out
cand, base = load(CAND), load(BASE)
print(f"experiment {EXP}: candidate {CAND} ({len(cand)} runs), baseline {BASE} ({len(base)} runs)")
if not cand:
    print("no candidate traces found -> nothing to judge"); sys.exit(0)
missing = [t for t in TARGET_NEW + CONTROL if t not in cand]
if missing: print("required tasks without a candidate run:", missing)
def row(t, r): return f"  {t:14s} check typed: {'yes' if r['attempted'] else 'no ':3s} worked: {'yes' if r['followed'] else 'no ':3s} | reference files {r['n_ref']}, touched all: {'yes' if r['full'] else 'no ':3s} (some: {'yes' if r['some'] else 'no'}) | resolved: {('yes' if r['resolved'] else 'no') if r['graded'] else 'not graded'} | {r['secs']:.0f}s"
print("\ncandidate runs")
for t in TARGET_NEW + SHOWN + CONTROL + sorted(set(cand) - set(TARGET_NEW + SHOWN + CONTROL)):
    if t in cand: print(row(t, cand[t]))
nf = sum(r["followed"] for r in cand.values()); c1 = nf >= 0.75 * len(cand)
reach = [t for t in TARGET_NEW if t in cand and cand[t]["full"]]; c2 = len(reach) >= 2 and all(t in cand for t in TARGET_NEW)
ctrl_ok = all(t in cand and cand[t]["graded"] and cand[t]["resolved"] for t in CONTROL)
common = sorted(set(cand) & set(base))
ratio = (sum(cand[t]["secs"] for t in common) / max(1e-9, sum(base[t]["secs"] for t in common))) if common else float("nan")
herr = sum(r["herr"] for r in cand.values())
c3 = ctrl_ok and bool(common) and ratio <= 1.10 and herr == 0
na = sum(r["attempted"] for r in cand.values())
print(f"\n1 followed : the check worked in {nf} of {len(cand)} candidate runs (typed in {na}, broken or empty in {na - nf}); need >= 75% -> {'PASS' if c1 else 'FAIL'}")
print(f"2 reached  : touched every reference file on {len(reach)} of the 3 target tasks {reach} (need >= 2)  -> {'PASS' if c2 else 'FAIL'}")
print(f"3 kept     : controls all resolved: {ctrl_ok}; agent time ratio {ratio:.3f} on {len(common)} common tasks (need <= 1.10); harness errors {herr} -> {'PASS' if c3 else 'FAIL'}")
print(f"\nVERDICT: {'PASS' if (c1 and c2 and c3) else 'FAIL'}" + ("  (incomplete: required tasks missing)" if missing else ""))
print("A PASS says the mechanism works. It does not say the score goes up: next is 2 leaderboard draws, swap slot 2 only if both are 11 or more.")
