"""Fresh (non-retry) write/edit calls per GPU session and bundle: how often does the first slip happen, and does any prompt change it?
Run from the repo root:  python3 analysis/claude_1115/fresh_by_bundle.py . > analysis/claude_1115/fresh_by_bundle_out.txt
"""
import collections, glob, json, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
REQ = {"write_file": ("filepath", "content"), "edit_file": ("filepath", "old_string", "new_string")}
MULTI = ("v28_reviewtool", "v58_coldedit"); SKILL = ("v16_navskill", "v17_navskill2")
tab = collections.defaultdict(lambda: [0, 0, 0, 0])      # fresh calls, fresh rejected, runs, runs with a fresh rejection
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("/data/")[1].split("/")[0].replace("_gpu", ""); bundle = f.split("/traces/")[0].split("/")[-1]
    if bundle in MULTI or bundle in SKILL: continue
    prev = False; any_rej = False; t = tab[(exp, bundle)]; t[2] += 1
    for s in json.load(open(f))["steps"]:
        if s["source"] != "agent": continue
        tcs = s.get("tool_calls") or []
        if len(tcs) != 1 or tcs[0]["function_name"] not in REQ: continue
        c = tcs[0]; lost = not all(k in (c.get("arguments") or {}) for k in REQ[c["function_name"]])
        if not prev:
            t[0] += 1; t[1] += lost; any_rej |= lost
        prev = lost
    t[3] += any_rej
print(f"{'session':18s} {'bundle':16s} fresh calls  rejected  rate   runs  runs with a fresh rejection")
for (e, b), (n, k, r, rr) in sorted(tab.items()):
    print(f"{e:18s} {b:16s} {n:11d} {k:9d} {k / max(1, n):6.1%} {r:6d} {rr:6d}")
def pool(pred):
    n = sum(v[0] for k, v in tab.items() if pred(k)); k = sum(v[1] for kk, v in tab.items() if pred(kk)); return k, n
k10, n10 = pool(lambda k: k[1] == "v10_temp10"); ko, no = pool(lambda k: k[1] != "v10_temp10")
print(f"\nv10_temp10 pooled over sessions: {k10}/{n10} = {k10 / n10:.1%}; range across its sessions: " + ", ".join(f"{v[1]}/{v[0]}" for (e, b), v in sorted(tab.items()) if b == "v10_temp10"))
print(f"all other single-agent bundles pooled: {ko}/{no} = {ko / no:.1%}")
