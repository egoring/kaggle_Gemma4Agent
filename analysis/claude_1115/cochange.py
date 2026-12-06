"""Model-free check: when a reference fix touches two or more source files, does the repository's own history name the other
file?  For a seed file, take the last N main-line commits (first parent) that touch it, count which other source files
changed in the same commits, and see whether the other reference files are in the top K.

The history used is the one inside each task's own snapshot (data/raw/snapshots/<task>.tgz), i.e. exactly what the agent can
query in the sandbox: it stops at the base commit and does not contain the fix.  (A first version filtered the latest
snapshot by the task's created_at date; that date is the merge time plus one second, so the fix commit leaked in.  Do not
do that.)

Each snapshot's .git is unpacked into a scratch folder outside the repo, used, and removed again; per-task results are cached
in <scratch>/cochange_cache.json so the script can be re-run until every task is done (one call may not finish them all).
Run from the repo root:  python3 analysis/claude_1115/cochange.py . ~/scratch > analysis/claude_1115/cochange_out.txt
Reads data/raw/tasks.jsonl for file names only; prints counts, no file names and no patch text.
"""
import collections, glob, json, os, re, shutil, subprocess, sys, time
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SCR = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else "~/scratch")
BUDGET_S = float(sys.argv[3]) if len(sys.argv) > 3 else 150.0      # stop unpacking new snapshots after this many seconds
N_COMMITS = 30
CACHE = f"{SCR}/cochange_cache.json"
T0 = time.time()
def is_test(p): return bool(re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$", p))
def src_files(patch): return sorted({f for f in re.findall(r"^(?:\+\+\+ b|--- a)/(\S+)", patch or "", flags=re.M) if not is_test(f)})
def git(repo, *a): return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True).stdout
def files_of_commit(repo, h, memo):
    if h not in memo:
        out = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", h + "^1", h)
        memo[h] = [f for f in out.split("\n") if f.endswith(".py") and not is_test(f)]
    return memo[h]
def cochange(repo, seed, memo, n=N_COMMITS):
    hs = git(repo, "log", "--first-parent", "--format=%H", "-n", str(n), "--", seed).split()
    cnt = collections.Counter(); first = {}
    for i, h in enumerate(hs):
        for f in files_of_commit(repo, h, memo):
            if f != seed:
                cnt[f] += 1; first.setdefault(f, i)
    return [f for f, _ in sorted(cnt.items(), key=lambda x: (-x[1], first[x[0]], x[0]))], len(hs)
def popular(repo, memo, n=300):
    cnt = collections.Counter()
    for h in git(repo, "log", "--first-parent", "--format=%H", "-n", str(n)).split(): cnt.update(files_of_commit(repo, h, memo))
    return [f for f, _ in cnt.most_common()]
tasks = {}
for line in open(f"{ROOT}/data/raw/tasks.jsonl"):
    d = json.loads(line); tasks[d["instance_id"]] = d
# which seed files do we need rankings for?  (a) every reference file of a multi-file task, (b) files our graded runs edited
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
        gr = json.loads(line); task = gr["instance_id"]
        pf = f"{ROOT}/data/{exp}_gpu/compare/{b}/patches/{task}.patch"
        if task not in tasks or not os.path.exists(f"{ROOT}/data/{exp}_gpu/compare/{b}/traces/trace_{task}.json"): continue
        ref = set(src_files(tasks[task]["patch"]))
        mine = {f for f in src_files(open(pf, errors="replace").read() if os.path.exists(pf) else "") if f.endswith(".py") and "/" in f}
        if mine and ref - mine:
            graded.append((task, sorted(mine), sorted(ref - mine), bool(ref & mine))); need[task] |= mine
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
todo = [t for t in sorted(need) if t not in cache]
for t in todo:
    if time.time() - T0 > BUDGET_S: break
    snap = f"{ROOT}/data/raw/snapshots/{t}.tgz"; d = f"{SCR}/snap_{t}"
    os.makedirs(d, exist_ok=True)
    subprocess.run(["tar", "-xzf", snap, "-C", d, "./.git"], capture_output=True)
    memo = {}
    head = git(d, "log", "-1", "--format=%cI %s").strip()
    cache[t] = dict(head=head[:25], n_commits=len(git(d, "log", "--first-parent", "--format=%h").split()), popular=popular(d, memo)[:12],
                    seeds={s: dict(zip(("ranked", "n"), (lambda r: (r[0][:12], r[1]))(cochange(d, s, memo)))) for s in sorted(need[t])})
    shutil.rmtree(d, ignore_errors=True)
    json.dump(cache, open(CACHE, "w"))
left = [t for t in sorted(need) if t not in cache]
if left:
    print(f"not finished: {len(left)} of {len(need)} snapshots still to unpack; run the script again"); sys.exit(0)
print(f"public tasks whose reference fix touches 2 or more non-test source files: {len(multi)} of {len(tasks)} ({len(multi) / len(tasks):.0%})")
print(f"history used: each task's own snapshot (stops at the base commit); seeds: up to 8 reference files per task; last {N_COMMITS} main-line commits per seed")
agg = collections.defaultdict(float); per_repo = collections.defaultdict(lambda: collections.defaultdict(float)); seeds_total = 0; no_hist = 0
for t in multi:
    ref = src_files(tasks[t]["patch"]); c = cache[t]; hit = {5: False, 8: False}; fr = {5: [], 8: []}; base = {5: [], 8: []}
    for s in ref[:8]:
        ranked = c["seeds"][s]["ranked"]; seeds_total += 1; no_hist += (c["seeds"][s]["n"] == 0)
        others = [o for o in ref if o != s]
        for K in (5, 8):
            got = sum(o in ranked[:K] for o in others); fr[K].append(got / len(others)); hit[K] |= got > 0
            base[K].append(sum(o in [p for p in c["popular"] if p != s][:K] for o in others) / len(others))
    repo = tasks[t]["repo"]; per_repo[repo]["n"] += 1
    for K in (5, 8):
        agg[("any", K)] += hit[K]; agg[("frac", K)] += sum(fr[K]) / len(fr[K]); agg[("base", K)] += sum(base[K]) / len(base[K])
        per_repo[repo][("any", K)] += hit[K]; per_repo[repo][("frac", K)] += sum(fr[K]) / len(fr[K])
n = len(multi)
print(f"seed files tried: {seeds_total}; seeds with no earlier main-line commit (file is new or untouched): {no_hist}")
for K in (5, 8):
    print(f"top {K}: tasks where some seed's list names another reference file {agg[('any', K)]:.0f}/{n} ({agg[('any', K)] / n:.0%}); mean share of the other reference files named {agg[('frac', K)] / n:.0%}; "
          f"same with the repository's {K} most-changed source files instead (no seed) {agg[('base', K)] / n:.0%}")
for repo, d in sorted(per_repo.items()):
    print(f"  {repo}: {d['n']:.0f} tasks; " + "; ".join(f"top {K}: {d[('any', K)]:.0f} tasks, mean share {d[('frac', K)] / d['n']:.0%}" for K in (5, 8)))
print("\ngraded runs (28-call bundles) that missed a reference file: would the history of the file(s) the agent DID edit have named a missed one?")
res = collections.defaultdict(collections.Counter); per_task = collections.defaultdict(collections.Counter)
for task, mine, missed, some in graded:
    kind = "edited some reference files, not all" if some else "edited only other source files"
    n5 = n8 = False
    for s in mine:
        ranked = cache[task]["seeds"][s]["ranked"]
        n5 |= any(o in ranked[:5] for o in missed); n8 |= any(o in ranked[:8] for o in missed)
    for key in (kind, (kind, task)):
        tgt = res if isinstance(key, str) else per_task
        tgt[key]["runs"] += 1; tgt[key]["top5"] += n5; tgt[key]["top8"] += n8
for kind, c in sorted(res.items()):
    print(f"  {kind}: runs {c['runs']}; a missed reference file is in the top 5 for {c['top5']}, in the top 8 for {c['top8']}")
    for (k2, task), c2 in sorted(per_task.items()):
        if k2 == kind: print(f"      {task:14s} runs {c2['runs']:2d}  top5 {c2['top5']:2d}  top8 {c2['top8']:2d}")
