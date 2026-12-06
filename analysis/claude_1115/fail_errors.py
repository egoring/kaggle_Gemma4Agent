"""What do the failing tests complain about?  Reads the grader's pytest logs of unresolved runs and sorts the first error
of each failed test into: missing API (a name, attribute, parameter or import the test expects), wrong value (assertion on
behaviour), killed / timed out, other.  For a missing API it checks whether the missing name is written in the task text.
Run from the repo root:  python3 analysis/claude_1115/fail_errors.py . > analysis/claude_1115/fail_errors_out.txt
Reads data/raw/tasks.jsonl only to test whether a name occurs in the problem statement; prints counts and task ids.
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
API = [r"unexpected keyword argument '(\w+)'", r"has no attribute '(\w+)'", r"cannot import name '(\w+)'",
       r"No module named '([\w.]+)'", r"missing \d+ required positional argument", r"takes \d+ positional arguments? but \d+", r"takes no arguments"]
BROKEN = ("SyntaxError", "IndentationError", "NameError")      # the patched source itself does not import or run
rows = []
for g in sorted(glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl")):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    if b in SKIP: continue
    for line in open(g):
        if not line.strip(): continue
        gr = json.loads(line); task = gr["instance_id"]
        if gr.get("resolved") or task not in tasks or not os.path.exists(f"{ROOT}/data/{exp}_gpu/compare/{b}/traces/trace_{task}.json"): continue
        lf = f"{ROOT}/results/{exp}/v4_grade_{b}.logs/{task}.log"
        log = open(lf, errors="replace").read() if os.path.exists(lf) else ""
        code = gr.get("test_exit_code")
        errs = re.findall(r"^E\s+(\w+(?:Error|Exception|Warning)?)\b:?\s*([^\n]{0,200})", log, flags=re.M)
        kinds = collections.Counter(); names = set()
        if not log or gr.get("patch_chars") in (None, 0): kinds["no patch / not run"] += 1
        elif code in (137, 124, -9): kinds["test run killed or timed out"] += 1
        else:
            for et, msg in errs:
                full = et + ": " + msg
                m = next((re.search(p, full) for p in API if re.search(p, full)), None)
                if et in BROKEN: kinds["patched source is broken (" + et + ")"] += 1
                elif m:
                    kinds["missing API"] += 1
                    if m.groups(): names.add(m.group(1))
                elif et in ("AssertionError", "assert") or "assert" in full[:40].lower(): kinds["wrong value"] += 1
                elif et.endswith("Error") or et.endswith("Exception"): kinds["other error (" + et + ")"] += 1
            if not kinds: kinds["could not parse"] += 1
        brk = [k for k in kinds if k.startswith("patched source is broken")]
        top = brk[0] if brk else ("missing API" if kinds.get("missing API") else kinds.most_common(1)[0][0])
        ps = tasks[task]["problem_statement"]
        rows.append(dict(task=task, top=top, names=sorted(names), named=[n for n in sorted(names) if re.search(r"\b" + re.escape(n.split(".")[-1]) + r"\b", ps)]))
print(f"unresolved graded runs: {len(rows)}")
def short(k): return "other error" if k.startswith("other error") else ("patched source is broken" if k.startswith("patched source is broken") else k)
c = collections.Counter(short(r["top"]) for r in rows)
for k, v in c.most_common(): print(f"  {k:32s} {v:3d} ({v / len(rows):.0%})")
api = [r for r in rows if r["top"] == "missing API"]
print(f"\nruns where a failing test wants an API element that is not there: {len(api)}")
print(f"  with the missing name written in the problem statement: {sum(bool(r['named']) for r in api)}; not written there: {sum(bool(r['names']) and not r['named'] for r in api)}; no name extracted: {sum(not r['names'] for r in api)}")
bt = collections.defaultdict(lambda: collections.Counter())
for r in api: bt[r["task"]]["named in statement" if r["named"] else "not named" if r["names"] else "no name"] += 1
for t in sorted(bt): print(f"    {t:14s} {dict(bt[t])}")
oth = collections.Counter(r["top"] for r in rows if r["top"].startswith("other error"))
print("\nother errors:", dict(oth))
brk = [r for r in rows if r["top"].startswith("patched source is broken")]
print("patched source is broken:", dict(collections.Counter(r["top"] for r in brk)), "| tasks", dict(collections.Counter(r["task"] for r in brk)))
