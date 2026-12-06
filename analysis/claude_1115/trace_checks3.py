"""Run-level view: do nudges or rejected-call chains coincide with lost tasks?  (graded with the V4 local grader)
Run from the repo root:  python3 analysis/claude_1115/trace_checks3.py . > analysis/claude_1115/trace_checks3_out.txt
"""
import collections, glob, json, os, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
REQ = {"write_file": ("filepath", "content"), "edit_file": ("filepath", "old_string", "new_string")}
MULTI = ("v28_reviewtool", "v58_coldedit"); SKILL = ("v16_navskill", "v17_navskill2")

def lost(c):
    req = REQ.get(c["function_name"]); a = c.get("arguments") or {}
    return bool(req) and not all(k in a for k in req)

grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]            # compare_v22
    bundle = os.path.basename(g)[len("v4_grade_"):-len(".jsonl")]
    for line in open(g):
        line = line.strip()
        if not line: continue
        d = json.loads(line)
        grades[(exp, bundle, d["instance_id"])] = bool(d.get("resolved"))

runs = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("/data/")[1].split("/")[0].replace("_gpu", "")
    bundle = f.split("/traces/")[0].split("/")[-1]
    task = f.split("/trace_")[1][:-5]
    st = json.load(open(f))["steps"]
    seq = []; nudges = 0
    for s in st:
        if (s.get("extra") or {}).get("event_type") == "continuation_nudge":
            nudges += 1
        if s["source"] != "agent": continue
        tcs = s.get("tool_calls") or []
        if len(tcs) == 1:
            seq.append((tcs[0]["function_name"], lost(tcs[0])))
        else:
            seq.append(None)
    chains = []; i = 0
    while i < len(seq):
        if seq[i] and seq[i][1]:
            j = i
            while j < len(seq) and seq[j] and seq[j][1]: j += 1
            chains.append(j - i); i = j
        else: i += 1
    runs.append(dict(exp=exp, bundle=bundle, task=task, kind="multi" if bundle in MULTI else "single", nudges=nudges,
                     rejected=sum(chains), max_chain=max(chains) if chains else 0, seq=seq,
                     resolved=grades.get((exp, bundle, task))))

S = [r for r in runs if r["kind"] == "single"]
print(f"single-agent compare runs: {len(S)}; graded: {sum(r['resolved'] is not None for r in S)}; resolved: {sum(bool(r['resolved']) for r in S)}")
ungraded = collections.Counter((r['exp'], r['bundle']) for r in S if r['resolved'] is None)
if ungraded: print("  ungraded:", dict(ungraded))

# per-task resolution rate over all single-agent runs
by_task = collections.defaultdict(list)
for r in S:
    if r["resolved"] is not None: by_task[r["task"]].append(r)

def others_rate(r, pred):
    o = [x for x in by_task[r["task"]] if x is not r and pred(x)]
    return (sum(x["resolved"] for x in o), len(o))

print("\n== runs with a nudge (single-agent) ==")
print(f"  {'exp':18s} {'bundle':16s} {'task':14s} resolved | same task, other runs without a nudge: resolved/total")
tot_k = tot_n = 0; res = 0; cnt = 0
for r in S:
    if r["nudges"]:
        k, n = others_rate(r, lambda x: x["nudges"] == 0)
        print(f"  {r['exp']:18s} {r['bundle']:16s} {r['task']:14s} {str(r['resolved']):8s} | {k}/{n}")
        if r["resolved"] is not None:
            cnt += 1; res += r["resolved"]; tot_k += k / n if n else 0
print(f"  nudged runs resolved {res}/{cnt}; expected from the same tasks' other runs: {tot_k:.2f}")

print("\n== runs with rejected write/edit calls (single-agent) ==")
for name, pred in (("no rejected call", lambda r: r["rejected"] == 0), ("1-2 rejected", lambda r: 1 <= r["rejected"] <= 2 and r["max_chain"] <= 2),
                   ("a chain of >=3", lambda r: r["max_chain"] >= 3)):
    g = [r for r in S if pred(r) and r["resolved"] is not None]
    exp_res = 0.0
    for r in g:
        k, n = others_rate(r, lambda x: x["max_chain"] < 3)
        exp_res += (k / n) if n else 0
    print(f"  {name:18s}: runs {len(g):3d}, resolved {sum(r['resolved'] for r in g):3d} ({sum(r['resolved'] for r in g) / max(1, len(g)):.0%}); expected from the same tasks' other runs (no chain>=3): {exp_res:.1f}")
print("  runs with a chain of >=3:")
for r in S:
    if r["max_chain"] >= 3:
        k, n = others_rate(r, lambda x: x["max_chain"] < 3)
        print(f"    {r['exp']:18s} {r['bundle']:16s} {r['task']:14s} rejected={r['rejected']:2d} max_chain={r['max_chain']:2d} resolved={r['resolved']} | other runs {k}/{n}")

print("\n== is a rejection self-reinforcing? P(rejected | previous write/edit call of the run) ==")
tab = collections.Counter()
for r in S:
    prev = None
    for x in r["seq"]:
        if x and x[0] in REQ:
            if prev is not None:
                tab[(prev, x[1])] += 1
            else:
                tab[("first", x[1])] += 1
            prev = x[1]
for p in ("first", False, True):
    n = tab[(p, True)] + tab[(p, False)]
    label = {"first": "first write/edit of the run", False: "previous one accepted", True: "previous one rejected"}[p]
    print(f"  {label:28s}: {tab[(p, True)]}/{n} rejected ({tab[(p, True)] / max(1, n):.1%})")

print("\n== per bundle (single-agent): runs, runs with >=1 rejected call, with a chain >=3, resolved ==")
bb = collections.defaultdict(list)
for r in S: bb[(r["exp"], r["bundle"])].append(r)
for (e, b), g in sorted(bb.items()):
    print(f"  {e:18s} {b:16s} runs {len(g):2d}  >=1 rejected {sum(r['rejected'] > 0 for r in g):2d}  chain>=3 {sum(r['max_chain'] >= 3 for r in g):2d}  rejected calls {sum(r['rejected'] for r in g):3d}  resolved {sum(bool(r['resolved']) for r in g)}")
