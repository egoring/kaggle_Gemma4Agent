"""Why do graded runs fail?  For every graded single-agent run (28-call bundles) compare the agent's patch with the reference
patch (file names and sizes only) and read the grader's pytest log to see which tests failed.
Run from the repo root:  python3 analysis/claude_1115/fail_anatomy.py . > analysis/claude_1115/fail_anatomy_out.txt
Reads data/raw/tasks.jsonl for file names / line counts / test names only; prints no patch bodies.
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
def files_of(patch): return set(re.findall(r"^(?:\+\+\+ b|--- a)/(\S+)", patch or "", flags=re.M))   # the reference patches carry only ---/+++ headers
def is_test(p): return bool(re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$", p))
def changed_lines(patch):
    return sum(1 for l in (patch or "").splitlines() if (l.startswith("+") and not l.startswith("+++")) or (l.startswith("-") and not l.startswith("---")))
def touched_tests(test_patch):
    """Names of test functions whose text the test patch adds, removes or changes.  Walks each hunk and keeps track of the
    function the current line belongs to (hunk header first, then every `def test...` line met on the way)."""
    names = set(); cur = None
    for l in (test_patch or "").splitlines():
        if l.startswith("@@"):
            m = re.match(r"^@@ .* @@\s*(?:async\s+)?def (test\w*)", l); cur = m.group(1) if m else None; continue
        if l.startswith(("+++", "---")): cur = None; continue
        m = re.match(r"^[ +-]\s*(?:async\s+)?def (\w+)", l)
        if m: cur = m.group(1) if m.group(1).startswith("test") else None
        if l.startswith(("+", "-")) and l[1:].strip() and cur: names.add(cur)
    return names
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = d
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
rows = []
for (exp, b, task), gr in sorted(grades.items()):
    if b in SKIP or task not in tasks: continue
    pf = f"{ROOT}/data/{exp}_gpu/compare/{b}/patches/{task}.patch"
    tf = f"{ROOT}/data/{exp}_gpu/compare/{b}/traces/trace_{task}.json"
    if not os.path.exists(tf): continue
    ap = open(pf, errors="replace").read() if os.path.exists(pf) else ""
    t = tasks[task]
    gold_src = {f for f in files_of(t["patch"]) if not is_test(f)}
    # files written at the top level of the repo (repro.py and the like) are scratch files unless the reference patch touches them
    agent_src = {f for f in files_of(ap) if not is_test(f) and ("/" in f or f in gold_src)}
    scratch = {f for f in files_of(ap) if not is_test(f) and "/" not in f and f not in gold_src}
    agent_test = {f for f in files_of(ap) if is_test(f)}
    lf = f"{ROOT}/results/{exp}/v4_grade_{b}.logs/{task}.log"
    log = open(lf, errors="replace").read() if os.path.exists(lf) else ""
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", log, flags=re.M)
    tnames = touched_tests(t["test_patch"])
    new_fail = [x for x in failed if re.sub(r"\[.*$", "", x.split("::")[-1]) in tnames]
    old_fail = [x for x in failed if x not in new_fail]
    whole = [x for x in old_fail if "::" not in x]          # the test file itself could not be imported
    summ = [l for l in log.splitlines() if re.search(r"\b(passed|failed|errors?)\b.* in [\d.]+s", l)]
    sl = summ[-1] if summ else ""          # pytest's last summary line, e.g. "1 failed, 7 passed in 0.04s"
    m = re.search(r"(\d+) failed", sl); nf = int(m.group(1)) if m else 0
    m = re.search(r"(\d+) passed", sl); npass = int(m.group(1)) if m else 0
    m = re.search(r"(\d+) errors?", sl); nerr = int(m.group(1)) if m else 0
    rows.append(dict(exp=exp, b=b, task=task, res=bool(gr["resolved"]), gold_src=gold_src, agent_src=agent_src, agent_test=agent_test, scratch=scratch,
                     hit=bool(gold_src & agent_src), full=gold_src <= agent_src, extra=bool(agent_src - gold_src),
                     gold_lines=changed_lines(t["patch"]), agent_lines=changed_lines(ap), new_fail=len(new_fail), old_fail=len(old_fail), nf=nf, npass=npass, nerr=nerr,
                     nfail_listed=len(failed), whole=len(whole), code=gr.get("test_exit_code")))
print(f"graded single-agent runs with a trace: {len(rows)}, resolved {sum(r['res'] for r in rows)}")
def loc(r):
    if not r["agent_src"]: return "A no source file in the patch (empty, or scratch files only)"
    if not r["hit"]: return "B edited only other source files than the reference"
    if not r["full"]: return "C edited some but not all reference files"
    return "D edited every reference file"
print("\n1) Did the patch touch the files the reference patch touches?  (file names only)")
tab = collections.defaultdict(lambda: [0, 0])
for r in rows:
    tab[loc(r)][0] += 1; tab[loc(r)][1] += r["res"]
for k in sorted(tab): print(f"  {k:62s} runs {tab[k][0]:3d}  resolved {tab[k][1]:3d} ({tab[k][1] / tab[k][0]:.0%})")
un = [r for r in rows if not r["res"]]
print(f"\n2) Unresolved runs ({len(un)}): which tests failed in the grader log")
def ft(r):
    bad = r["nf"] + r["nerr"]
    if r["code"] in (137, 124, -9): return "test run killed or timed out (exit 137/124)"
    if r["nfail_listed"] == 0 and bad == 0: return "no patch, or the patch was not graded"
    if r["whole"] and r["whole"] == r["old_fail"] and r["new_fail"] == 0: return "test file could not be imported (collection error)"
    if r["old_fail"] == 0: return "only tests that the test patch adds or changes"
    if r["new_fail"] == 0: return "only test functions that existed before"
    return "added/changed tests and test functions that existed before"
tab2 = collections.defaultdict(lambda: collections.Counter())
for r in un: tab2[loc(r)][ft(r)] += 1
for k in sorted(tab2):
    print(f"  {k}: {sum(tab2[k].values())}")
    for kk, v in tab2[k].most_common(): print(f"      {kk:52s} {v:3d}")
tot = collections.Counter(ft(r) for r in un)
print("  all unresolved runs together:")
for kk, v in tot.most_common(): print(f"      {kk:52s} {v:3d} ({v / len(un):.0%})")
print("\n3) Per task: reference patch size, and what the runs did")
print(f"  {'task':15s} {'ref files':>9s} {'ref lines':>9s} {'runs':>4s} {'res':>3s} | {'noedit':>6s} {'other':>5s} {'part':>4s} {'all':>3s} | median agent lines | median failed/passed in grader")
bt = collections.defaultdict(list)
for r in rows: bt[r["task"]].append(r)
for task in sorted(bt):
    g = bt[task]; c = collections.Counter(loc(r)[0] for r in g)
    al = sorted(r["agent_lines"] for r in g); u = [r for r in g if not r["res"]]
    fl = sorted(r["nf"] + r["nerr"] for r in u); ps = sorted(r["npass"] for r in u)
    print(f"  {task:15s} {len(g[0]['gold_src']):9d} {g[0]['gold_lines']:9d} {len(g):4d} {sum(r['res'] for r in g):3d} | {c['A']:6d} {c['B']:5d} {c['C']:4d} {c['D']:3d} | {al[len(al) // 2]:6d} | " + (f"{fl[len(fl) // 2]} failed / {ps[len(ps) // 2]} passed" if u else "-"))
never = [t for t, g in bt.items() if not any(r["res"] for r in g)]; always = [t for t, g in bt.items() if all(r["res"] for r in g)]
def med(xs): xs = sorted(xs); return xs[len(xs) // 2]
print(f"\n4) Reference patch size by outcome: always solved ({len(always)} tasks) median {med(bt[t][0]['gold_lines'] for t in always)} changed lines, {med(len(bt[t][0]['gold_src']) for t in always)} file(s); "
      f"never solved ({len(never)} tasks) median {med(bt[t][0]['gold_lines'] for t in never)} changed lines, {med(len(bt[t][0]['gold_src']) for t in never)} file(s)")
print("   never-solved tasks with a reference patch of <= 15 changed lines in 1 file:", sorted(t for t in never if bt[t][0]['gold_lines'] <= 15 and len(bt[t][0]['gold_src']) == 1))
print("   never-solved tasks where no run ever touched a reference file:", sorted(t for t in never if not any(r['hit'] for r in bt[t])))
print("   never-solved tasks where every run touched every reference file:", sorted(t for t in never if all(r['full'] for r in bt[t])))
sc = [r for r in rows if r["scratch"]]
print(f"\n   runs whose patch carries top-level scratch files: {len(sc)} of {len(rows)} (resolved {sum(r['res'] for r in sc)}); runs with scratch files and no source file: {sum(1 for r in sc if not r['agent_src'])}")
multi = [r for r in rows if len(r["gold_src"]) >= 2]
print(f"   runs on tasks whose reference patch touches 2+ source files: {len(multi)}; edited every reference file {sum(r['full'] for r in multi)}; resolved {sum(r['res'] for r in multi)}")
at = sum(bool(r["agent_test"]) for r in rows)
print(f"\n5) Runs whose patch also touches test files (the grader resets these): {at} of {len(rows)}; resolved among them {sum(r['res'] for r in rows if r['agent_test'])}")
