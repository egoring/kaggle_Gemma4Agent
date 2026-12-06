"""Did runs go on editing after they already had a working state?  Written 2026-11-21.
Question behind it: if failures are right-file-wrong-fix, could a rule 'stop editing once it works' have helped?
The same 191 graded 8-minute / 28-call runs as budget_relief_model.py (its first part is executed as is).
Run from the repo root:  python3 analysis/claude_1115/overedit_check.py . > analysis/claude_1115/overedit_check_out.txt
Counts and task ids only.

Per run, in the order of the trace:
  E   a successful edit_file / write_file on a source path (not a test path, inside a folder)
  C+  a run_command with pytest, unittest or python that came back with exit code 0, after at least one E
  C-  the same kind of command with a non-zero exit code or an error, after at least one E
'own check passed' is the agent's own command, not the hidden test: a C+ does not mean the state was correct.
"""
import collections, contextlib, glob, io, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "budget_relief_model.py")).read(); marker = "\nCONFIGS = "; assert marker in src
B = {"__name__": "brm"}; old = sys.argv; sys.argv = ["brm", ROOT]
try:
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(src.split(marker)[0], "budget_relief_model.py", "exec"), B)
finally: sys.argv = old
grades, recs, SKIP, cls = (B[k] for k in ("grades", "recs", "SKIP", "cls"))
def is_test_path(fp): return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))
runs = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    seq = []; submit_at = None
    for s in json.load(open(f))["steps"]:
        if s["source"] != "agent": continue
        o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
        try: d = json.loads(content) if isinstance(content, str) else {}
        except Exception: d = {}
        if not isinstance(d, dict): d = {}
        for c in s.get("tool_calls") or []:
            name = c["function_name"]; args = c.get("arguments") or {}
            if name == "submit_patch" and submit_at is None: submit_at = len(seq)
            if d.get("error_type") == "BudgetExceeded" or "status" not in d: continue
            if name in ("edit_file", "write_file") and d.get("status") == "ok":
                fp = str(args.get("filepath", ""))
                if "/" in fp and not is_test_path(fp): seq.append("E")
            elif name == "run_command" and "E" in seq and re.search(r"pytest|unittest|python3? ", str(args.get("command", ""))):
                seq.append("C+" if (d.get("status") == "ok" and d.get("exit_code", 0) == 0) else "C-")
    n_e = seq.count("E")
    first_pass = seq.index("C+") if "C+" in seq else None
    edits_after_pass = seq[first_pass:].count("E") if first_pass is not None else 0
    last_e = max((i for i, x in enumerate(seq) if x == "E"), default=None)
    tail = [x for x in seq[last_e + 1:]] if last_e is not None else []
    end = "no source edit" if last_e is None else ("nothing run after the last edit" if not tail else ("last run passed" if tail[-1] == "C+" else "last run failed"))
    edit_after_submit = submit_at is not None and "E" in seq[submit_at:]
    runs.append(dict(task=task, cls=cls[task], ok=grades[(exp, b, task)], n_e=n_e, had_pass=first_pass is not None, edits_after_pass=edits_after_pass, end=end, edit_after_submit=edit_after_submit))
N = len(runs); un = [r for r in runs if not r["ok"]]; so = [r for r in runs if r["ok"]]
print(f"runs {N}: resolved {len(so)}, unresolved {len(un)}")
print("\n1) source edits per run")
for name, rs in (("resolved", so), ("unresolved", un)):
    c = collections.Counter(min(r["n_e"], 6) for r in rs)
    print(f"   {name:10s}: " + ", ".join(f"{k if k < 6 else '6+'} edits: {c[k]}" for k in sorted(c)))
print("\n2) runs whose own check passed at some point after a source edit, and what they did next")
print("   group        runs   own check passed at least once   of those: edited source again afterwards   of those: ended on a passing check / a failing check / no check")
for name, rs in (("resolved", so), ("unresolved", un)):
    hp = [r for r in rs if r["had_pass"]]; ea = [r for r in hp if r["edits_after_pass"] > 0]
    e = collections.Counter(r["end"] for r in ea)
    print(f"   {name:10s}  {len(rs):5d}   {len(hp):30d}   {len(ea):41d}   {e['last run passed']} / {e['last run failed']} / {e['nothing run after the last edit']}")
cand = [r for r in un if r["had_pass"] and r["edits_after_pass"] > 0 and r["end"] != "last run passed"]
print(f"\n3) unresolved runs that had a passing own check, edited source again and did not end on a passing check: {len(cand)}")
print("   by task: " + str(dict(collections.Counter(r["task"] for r in cand))) + "; by class: " + str(dict(collections.Counter(r["cls"] for r in cand))))
never_pass = [r for r in un if not r["had_pass"]]
print(f"   unresolved runs whose own check never passed after a source edit: {len(never_pass)} (no source edit {sum(1 for r in never_pass if r['n_e'] == 0)}, edits but no passing check {sum(1 for r in never_pass if r['n_e'] > 0)})")
one = [r for r in un if r["had_pass"] and r["edits_after_pass"] == 0]
print(f"   unresolved runs that stopped editing at their first passing check: {len(one)}")
print(f"\n4) source edits after the first submit_patch: resolved {sum(r['edit_after_submit'] for r in so)} of {len(so)}, unresolved {sum(r['edit_after_submit'] for r in un)} of {len(un)}")
