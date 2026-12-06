"""Does the agent run the test file that the grader runs?  The grader runs the whole test file(s) touched by the task's test
patch.  Those files exist in the sandbox before the new tests are added, so the agent can run them.
Run from the repo root:  python3 analysis/claude_1115/target_test_run.py . > analysis/claude_1115/target_test_run_out.txt
Reads data/raw/tasks.jsonl for test file names only.
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
def new_file(test_patch, path):   # True when the test patch creates the file (it does not exist in the sandbox)
    return bool(re.search(r"^--- /dev/null\n\+\+\+ b/" + re.escape(path) + r"$", test_patch, flags=re.M))
def touched_tests(test_patch):
    """Names of test functions whose text the test patch adds, removes or changes.  Walks each hunk and keeps track of the
    function the current line belongs to (hunk header first, then every `def test...` line met on the way)."""
    names = set(); cur = None
    for l in test_patch.splitlines():
        if l.startswith("@@"):
            m = re.match(r"^@@ .* @@\s*(?:async\s+)?def (test\w*)", l); cur = m.group(1) if m else None; continue
        if l.startswith(("+++", "---")): cur = None; continue
        m = re.match(r"^[ +-]\s*(?:async\s+)?def (\w+)", l)
        if m: cur = m.group(1) if m.group(1).startswith("test") else None
        if l.startswith(("+", "-")) and l[1:].strip() and cur: names.add(cur)
    return names
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
rows = []
for g in sorted(glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl")):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    if b in SKIP: continue
    for line in open(g):
        if not line.strip(): continue
        gr = json.loads(line); task = gr["instance_id"]
        tf = f"{ROOT}/data/{exp}_gpu/compare/{b}/traces/trace_{task}.json"
        if not os.path.exists(tf) or task not in tasks: continue
        tp = tasks[task]["test_patch"]
        targets = sorted(set(re.findall(r"^\+\+\+ b/(\S+)", tp, flags=re.M)))
        existing = [t for t in targets if not new_file(tp, t)]
        st = json.load(open(tf))["steps"]
        last_edit = -1; runs_of_target = []      # (position, ok) of commands that name an existing target test file
        pos = 0; any_pytest_after = False
        for s in st:
            if s["source"] != "agent": continue
            for c in s.get("tool_calls") or []:
                o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
                try: d = json.loads(content) if isinstance(content, str) else {}
                except Exception: d = {}
                if not isinstance(d, dict): d = {}
                name = c["function_name"]; a = c.get("arguments") or {}
                if "status" not in d: continue
                pos += 1
                if name in ("edit_file", "write_file") and d.get("status") == "ok":
                    fp = str(a.get("filepath", ""))
                    if "/" in fp and not re.search(r"(^|/)tests?/", fp): last_edit = pos
                if name == "run_command":
                    cmd = str(a.get("command", ""))
                    if re.search(r"\bpytest\b|unittest", cmd):
                        if any(os.path.basename(t) in cmd or t in cmd for t in existing): runs_of_target.append((pos, d.get("status") == "ok"))
        lf = f"{ROOT}/results/{exp}/v4_grade_{b}.logs/{task}.log"
        log = open(lf, errors="replace").read() if os.path.exists(lf) else ""
        names = touched_tests(tp)
        failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", log, flags=re.M)
        old_fail = [x for x in failed if re.sub(r"\[.*$", "", x.split("::")[-1]) not in names]
        after = [ok for p, ok in runs_of_target if p > last_edit] if last_edit > 0 else []
        new_fail = [x for x in failed if x not in old_fail]
        whole = [x for x in old_fail if "::" not in x]      # an entry without "::" is the test file itself: it could not be imported
        m = re.search(r"^E\s+(\w+Error)", log, flags=re.M)
        rows.append(dict(task=task, res=bool(gr["resolved"]), has_existing=bool(existing), edited=last_edit > 0, first_err=m.group(1) if m else None,
                         ran_any=bool(runs_of_target), ran_after=bool(after), after_ok=(after[-1] if after else None), old_fail=len(old_fail), new_fail=len(new_fail), whole=len(whole)))
R = [r for r in rows if r["has_existing"] and r["edited"]]
print(f"graded single-agent runs: {len(rows)}; with a source edit and a target test file that already exists in the sandbox: {len(R)}")
def line(name, g): print(f"  {name:66s} runs {len(g):3d}  resolved {sum(r['res'] for r in g):3d} ({(sum(r['res'] for r in g) / len(g) if g else 0):.0%})")
line("ran the grader's test file after the last source edit, it passed", [r for r in R if r["ran_after"] and r["after_ok"]])
line("ran it after the last source edit, it failed", [r for r in R if r["ran_after"] and not r["after_ok"]])
line("ran it only before the last source edit", [r for r in R if r["ran_any"] and not r["ran_after"]])
line("never ran it", [r for r in R if not r["ran_any"]])
pool = [r for r in rows if not r["res"] and r["old_fail"] > 0]
print(f"\nunresolved runs with a failed entry that is not an added or changed test: {len(pool)}")
coll = [r for r in pool if r["old_fail"] == r["whole"]]
print(f"  the test file could not even be imported (collection error): {len(coll)}; first error {dict(collections.Counter(r['first_err'] for r in coll))}; tasks {dict(collections.Counter(r['task'] for r in coll))}")
broke = [r for r in coll if r["first_err"] in ("SyntaxError", "NameError", "IndentationError")]
print(f"    of these, the patch left a source file that does not import (syntax error or undefined name): {len(broke)} of {len(rows)} runs")
real = [r for r in pool if r["old_fail"] > r["whole"]]
print(f"  a test function that existed before fails: {len(real)}; tasks {dict(collections.Counter(r['task'] for r in real))}; of these with every added or changed test passing: {sum(r['new_fail'] == 0 for r in real)}")
print(f"  the agent had run that test file after its last edit in {sum(r['ran_after'] for r in pool)} of the {len(pool)}")
bt = collections.defaultdict(list)
for r in rows: bt[r["task"]].append(r["res"])
kind = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in bt.items()}
print("\nsame table by task type (resolved/runs):")
for k in ("always", "sometimes", "never"):
    g = [r for r in R if kind[r["task"]] == k]
    a = [r for r in g if r["ran_after"] and r["after_ok"]]; n = [r for r in g if not r["ran_any"]]
    print(f"  {k:9s} tasks: ran the grader's file after the last edit and it passed {sum(r['res'] for r in a)}/{len(a)}; never ran it {sum(r['res'] for r in n)}/{len(n)}")
