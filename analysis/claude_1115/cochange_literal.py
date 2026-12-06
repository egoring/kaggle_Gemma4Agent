"""Same question as cochange.py, measured with the exact one-line command the bundle would carry:

  git log --first-parent -m --full-diff -n 30 --name-only --format= -- PATH | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -N

For a seed file PATH the script runs that line (through bash, as the harness does) inside the task's own snapshot history and
reads the lines the agent would see.  It then asks whether the other reference files are among those lines.  The line is run
once with head -20 and the answer is given for N = 8, 10 and 12 (head -N only cuts the same sorted output shorter).
Run from the repo root:  python3 analysis/claude_1115/cochange_literal.py . ~/scratch > analysis/claude_1115/cochange_literal_out.txt
Each snapshot's .git is unpacked into the scratch folder, used and removed; results are cached in <scratch>/cochange_literal_cache.json.
Reads data/raw/tasks.jsonl for file names only; prints counts and task ids, no file names.
"""
import collections, glob, json, os, re, shlex, shutil, subprocess, sys, time
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SCR = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else "~/scratch")
BUDGET_S = float(sys.argv[3]) if len(sys.argv) > 3 else 150.0
CMD = "git log --first-parent -m --full-diff -n 30 --name-only --format= -- {path} | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -{n}"
NS = (8, 10, 12)
CACHE = f"{SCR}/cochange_literal20_cache.json"; T0 = time.time()
def is_test(p): return bool(re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$", p))
def src_files(patch): return sorted({f for f in re.findall(r"^(?:\+\+\+ b|--- a)/(\S+)", patch or "", flags=re.M) if not is_test(f)})
def listed(repo, seed):
    r = subprocess.run(["/bin/bash", "-c", CMD.format(path=shlex.quote(seed), n=20)], cwd=repo, capture_output=True, text=True)
    lines = [l for l in r.stdout.split("\n") if l.strip()]
    files = [m.group(1) for m in (re.match(r"^\s*\d+\s+(\S+)$", l) for l in lines) if m]
    return dict(code=r.returncode, n_lines=len(lines), files=files, chars=[len("\n".join(lines[:n])) for n in NS])
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
need = collections.defaultdict(set)
multi = sorted(t for t, d in tasks.items() if len(src_files(d["patch"])) >= 2)
for t in multi: need[t] |= set(src_files(tasks[t]["patch"])[:8])
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
graded = []
for g in sorted(glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl")):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    if b in SKIP: continue
    for line in open(g):
        if not line.strip(): continue
        task = json.loads(line)["instance_id"]
        pf = f"{ROOT}/data/{exp}_gpu/compare/{b}/patches/{task}.patch"
        if task not in tasks or not os.path.exists(f"{ROOT}/data/{exp}_gpu/compare/{b}/traces/trace_{task}.json"): continue
        ref = set(src_files(tasks[task]["patch"]))
        mine = {f for f in src_files(open(pf, errors="replace").read() if os.path.exists(pf) else "") if f.endswith(".py") and "/" in f}
        if mine and ref - mine:
            graded.append((task, sorted(mine), sorted(ref - mine), bool(ref & mine))); need[task] |= mine
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
for t in [t for t in sorted(need) if t not in cache]:
    if time.time() - T0 > BUDGET_S: break
    d = f"{SCR}/snap_{t}"; os.makedirs(d, exist_ok=True)
    subprocess.run(["tar", "-xzf", f"{ROOT}/data/raw/snapshots/{t}.tgz", "-C", d, "./.git"], capture_output=True)
    cache[t] = {s: listed(d, s) for s in sorted(need[t])}
    shutil.rmtree(d, ignore_errors=True); json.dump(cache, open(CACHE, "w"))
left = [t for t in sorted(need) if t not in cache]
if left:
    print(f"not finished: {len(left)} of {len(need)} snapshots still to unpack; run the script again"); sys.exit(0)
print("command:", CMD.format(path="PATH", n="N"), f"({len(CMD.format(path='PATH', n=10))} characters with N=10)")
allr = [r for t in cache for r in cache[t].values()]
print(f"runs of the command: {len(allr)}; exit code 0: {sum(r['code'] == 0 for r in allr)}; empty output: {sum(r['n_lines'] == 0 for r in allr)}; "
      f"output lines that are not '<count> <path>': {sum(r['n_lines'] - len(r['files']) for r in allr)}")
print(f"\npublic tasks whose reference fix touches 2 or more non-test source files: {len(multi)} of {len(tasks)}")
for i, N in enumerate(NS):
    any_hit = 0; frac = 0.0; seeds = 0; empty = 0
    for t in multi:
        ref = src_files(tasks[t]["patch"]); fr = []; hit = False
        for sd in ref[:8]:
            r = cache[t][sd]; seeds += 1; empty += (r["n_lines"] == 0)
            shown = [f for f in r["files"][:N] if f != sd]
            others = [o for o in ref if o != sd]
            got = sum(o in shown for o in others); fr.append(got / len(others)); hit |= got > 0
        any_hit += hit; frac += sum(fr) / len(fr)
    res = collections.defaultdict(collections.Counter)
    for task, mine, missed, some in graded:
        kind = "partial" if some else "other files only"
        named = any(o in cache[task][sd]["files"][:N] for sd in mine for o in missed)
        res[kind]["runs"] += 1; res[kind]["named"] += named; res[(kind, task)]["runs"] += 1; res[(kind, task)]["named"] += named
    print(f"head -{N}: tasks where some seed's output names another reference file {any_hit}/{len(multi)}; mean share of the other reference files named {frac / len(multi):.0%}; "
          f"longest output {max(r['chars'][i] for r in allr)} characters")
    print(f"   graded runs that missed a reference file: named for {res['partial']['named']} of {res['partial']['runs']} partial runs and {res['other files only']['named']} of {res['other files only']['runs']} other-file runs; per task "
          + ", ".join(f"{k[1]} {v['named']}/{v['runs']}" for k, v in sorted((k, v) for k, v in res.items() if isinstance(k, tuple))))
print(f"seed files tried: {seeds}; seeds for which the command prints nothing (new file, or a path the filters drop): {empty}")
