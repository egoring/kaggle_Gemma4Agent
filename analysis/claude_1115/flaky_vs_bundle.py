"""Is a different bundle a more independent draw than a re-run of the same bundle?  (V4 local grades of the GPU compare runs)
Run from the repo root:  python3 analysis/claude_1115/flaky_vs_bundle.py . > analysis/claude_1115/flaky_vs_bundle_out.txt
"""
import collections, glob, itertools, json, os, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
MULTI = ("v28_reviewtool", "v58_coldedit")
G = collections.defaultdict(dict)        # (exp, bundle) -> {task: resolved}
for g in sorted(glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl")):
    exp = g.split("/results/")[1].split("/")[0]
    bundle = os.path.basename(g)[len("v4_grade_"):-len(".jsonl")]
    for line in open(g):
        if line.strip():
            d = json.loads(line); G[(exp, bundle)][d["instance_id"]] = bool(d.get("resolved"))
print("graded sets:"); [print(f"  {e:18s} {b:16s} n={len(v):2d} resolved={sum(v.values())}") for (e, b), v in sorted(G.items())]

# 1) same bundle (v10_temp10), different GPU sessions
base = {e: v for (e, b), v in G.items() if b == "v10_temp10"}
by_task = collections.defaultdict(list)
for e, v in base.items():
    for t, r in v.items(): by_task[t].append(r)
print("\n== v10_temp10 re-runs of the same task across GPU sessions ==")
print("  task            resolved/runs")
disc_pairs = tot_pairs = 0; var_sum = 0.0; n_t = 0
for t, rs in sorted(by_task.items()):
    k, n = sum(rs), len(rs)
    mark = "" if k in (0, n) else "   <- flaky"
    print(f"  {t:15s} {k}/{n}{mark}")
    if n >= 2:
        disc_pairs += k * (n - k); tot_pairs += n * (n - 1) // 2
        p = k / n; var_sum += p * (1 - p) * n / (n - 1); n_t += 1     # unbiased per-run variance
print(f"  tasks with >=2 runs: {n_t}; always solved {sum(1 for rs in by_task.values() if len(rs) >= 2 and all(rs))}, never {sum(1 for rs in by_task.values() if len(rs) >= 2 and not any(rs))}, flaky {sum(1 for rs in by_task.values() if len(rs) >= 2 and 0 < sum(rs) < len(rs))}")
print(f"  same-bundle discordance (pairs of runs of one task that disagree): {disc_pairs}/{tot_pairs} = {disc_pairs / tot_pairs:.3f}")
print(f"  mean per-task run variance {var_sum / n_t:.4f}")

# 2) different bundles, same GPU session
print("\n== different bundles in the same GPU session (single-agent variants vs v10_temp10 / v36) ==")
d_sum = n_sum = 0
for exp in sorted({e for e, b in G}):
    bundles = [b for (e, b) in G if e == exp]
    ref = "v10_temp10" if "v10_temp10" in bundles else ("v36_nograph" if "v36_nograph" in bundles else None)
    if not ref: continue
    for b in bundles:
        if b == ref: continue
        common = sorted(set(G[(exp, ref)]) & set(G[(exp, b)]))
        d = sum(G[(exp, ref)][t] != G[(exp, b)][t] for t in common)
        only_ref = sum(G[(exp, ref)][t] and not G[(exp, b)][t] for t in common); only_b = d - only_ref
        tag = " (sub-agent bundle)" if b in MULTI else ""
        print(f"  {exp:18s} {ref} vs {b:16s}: tasks {len(common):2d}, disagree {d} (only ref {only_ref}, only variant {only_b}){tag}")
        if b not in MULTI:
            d_sum += d; n_sum += len(common)
print(f"  single-agent variants pooled: disagree {d_sum}/{n_sum} = {d_sum / n_sum:.3f}")

# 3) same comparison but v10 vs v10 across sessions restricted to the same task lists (apples to apples)
print("\n== v10_temp10 vs v10_temp10 across two sessions (same tasks) ==")
d2 = n2 = 0
for (e1, v1), (e2, v2) in itertools.combinations(sorted(base.items()), 2):
    common = set(v1) & set(v2)
    if len(common) >= 5:
        d = sum(v1[t] != v2[t] for t in common); d2 += d; n2 += len(common)
        print(f"  {e1:18s} vs {e2:18s}: tasks {len(common):2d}, disagree {d}")
print(f"  pooled: disagree {d2}/{n2} = {d2 / n2:.3f}")
