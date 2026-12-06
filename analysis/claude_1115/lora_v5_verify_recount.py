"""Independent recount of the LoRA v5 GPU check (kernel weense/gemma4-lora-v5-verify v1).  Written 2026-11-23.
Read-only.  Counts, seconds and task ids only.
Inputs: results/lora_v5_verify/raw/harness_records.jsonl (24 runs) and raw/harness/{base,lora}/traces/trace_*.json
  python3 -I analysis/claude_1115/lora_v5_verify_recount.py . > analysis/claude_1115/lora_v5_verify_recount_out.txt

 1  the gate numbers, from the run records
 2  what the adapter arm did differently, from the traces (calls by kind, where the first source edit falls, what the runs ended on)
"""
import collections, json, os, re, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
RAW = os.path.join(ROOT, "results", "lora_v5_verify", "raw")
ALWAYS = ("fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077")
SOMETIMES = ("rich_3063", "rich_3480", "rich_3521", "rich_3772", "rich_3777")
recs = collections.defaultdict(dict)
for line in open(os.path.join(RAW, "harness_records.jsonl")):
    if line.strip():
        d = json.loads(line); recs[d["bundle"]][d["instance_id"]] = d
arms = sorted(recs); assert arms == ["base", "lora"], arms
tasks = [t for t in ALWAYS + SOMETIMES]
print("1) gates, recomputed from harness_records.jsonl")
print(f"   runs: " + ", ".join(f"{a} {len(recs[a])}" for a in arms) + f"; tasks in both arms {len(set(recs['base']) & set(recs['lora']))}")
for a in arms:
    r = recs[a]
    print(f"   {a}: solved {sum(bool(r[t]['resolved']) for t in tasks)}/12 (always-solved 7: {sum(bool(r[t]['resolved']) for t in ALWAYS)}, sometimes-solved 5: {sum(bool(r[t]['resolved']) for t in SOMETIMES)}); "
          f"mean tool calls {st.mean(r[t]['tool_calls'] for t in tasks):.2f}; llm calls {st.mean(r[t]['total_llm_calls'] for t in tasks):.2f}; "
          f"budget hits {dict(collections.Counter(r[t]['budget_hit'] for t in tasks))}; empty patches {sum(1 for t in tasks if not r[t]['agent_patch_chars'])}; errors {[t for t in tasks if r[t].get('error')]}")
b, l = recs["base"], recs["lora"]
print(f"   tool calls ratio {st.mean(l[t]['tool_calls'] for t in tasks) / st.mean(b[t]['tool_calls'] for t in tasks):.3f} (gate <= 1.15); tool-cap runs base {sum(b[t]['budget_hit'] == 'tool' for t in tasks)}, lora {sum(l[t]['budget_hit'] == 'tool' for t in tasks)} (gate <= base + 2)")
def hard(e): return bool(e) and "session timeout" not in e          # the 8-minute session limit is a budget hit, not a harness error
err = [t for t in tasks if hard(l[t].get("error")) or hard(b[t].get("error"))]; ok_t = [t for t in tasks if t not in err]
mb, ml = st.mean(b[t]["agent_wall_s"] for t in ok_t), st.mean(l[t]["agent_wall_s"] for t in ok_t)
print(f"   harness errors (not counting the 8-minute session limit): base {[t for t in tasks if hard(b[t].get('error'))]}, lora {[t for t in tasks if hard(l[t].get('error'))]}; runs that ran into the session limit: base {[t for t in tasks if b[t]['budget_hit'] == 'time']}, lora {[t for t in tasks if l[t]['budget_hit'] == 'time']}")
print(f"   mean agent seconds over the {len(ok_t)} tasks without a harness error: base {mb:.1f}, lora {ml:.1f}, ratio {ml / mb:.3f} (gate <= 1.10); over all 12: base {st.mean(b[t]['agent_wall_s'] for t in tasks):.1f}, lora {st.mean(l[t]['agent_wall_s'] for t in tasks):.1f}")
print(f"   without {err}: tool calls base {st.mean(b[t]['tool_calls'] for t in ok_t):.2f}, lora {st.mean(l[t]['tool_calls'] for t in ok_t):.2f}, ratio {st.mean(l[t]['tool_calls'] for t in ok_t) / st.mean(b[t]['tool_calls'] for t in ok_t):.3f}")
ratios = sorted(l[t]["agent_wall_s"] / b[t]["agent_wall_s"] for t in ok_t)
print(f"   per-task time ratios: min {ratios[0]:.2f}, median {ratios[len(ratios) // 2]:.2f}, max {ratios[-1]:.2f}; tasks where the adapter arm was faster {sum(x < 1 for x in ratios)} of {len(ratios)}")
print("   solved in one arm only: base only " + str([t for t in tasks if b[t]["resolved"] and not l[t]["resolved"]]) + ", lora only " + str([t for t in tasks if l[t]["resolved"] and not b[t]["resolved"]]))
errd = {t: (l[t].get("error") or "")[:90] for t in err}; print(f"   error text (first 90 characters): {errd}; task wall {[l[t].get('task_wall_s') for t in err]}")

print("\n2) what the runs did, from the traces")
def is_test_path(fp): return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))
def scan(path):
    steps = json.load(open(path))["steps"]; k = 0; first_src = None; kinds = collections.Counter(); wf_nonsrc = 0; think = []; submit = False; last = None; n_src = 0
    for s in steps:
        if s.get("source") != "agent": continue
        m = s.get("metrics") or {}
        for c in s.get("tool_calls") or []:
            name = c["function_name"]; a = c.get("arguments") or {}
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            if name == "submit_patch": submit = True; last = name; continue
            if d.get("error_type") == "BudgetExceeded": continue
            k += 1; kinds[name] += 1; last = name
            fp = str(a.get("filepath", ""))
            if name in ("edit_file", "write_file") and d.get("status") == "ok":
                if "/" in fp and not is_test_path(fp) and not re.search(r"(repro|reproduce|test_|_test|debug|check|verify|demo)[^/]*\.py$", fp.lower()):
                    n_src += 1
                    if first_src is None: first_src = k
                elif name == "write_file": wf_nonsrc += 1
    return dict(calls=k, first_src=first_src, kinds=kinds, scripts=wf_nonsrc, submit=submit, last=last, n_src=n_src)
T = {a: {} for a in arms}
for a in arms:
    for t in tasks:
        p = os.path.join(RAW, "harness", a, "traces", f"trace_{t}.json")
        if os.path.exists(p): T[a][t] = scan(p)
print(f"   traces found: base {len(T['base'])}, lora {len(T['lora'])} (missing in lora: {[t for t in tasks if t not in T['lora']]})")
both = [t for t in tasks if t in T["base"] and t in T["lora"]]
for a in arms:
    kk = collections.Counter()
    for t in both: kk.update(T[a][t]["kinds"])
    fs = [T[a][t]["first_src"] for t in both if T[a][t]["first_src"]]
    print(f"   {a} ({len(both)} tasks): calls by kind per task " + ", ".join(f"{k} {v / len(both):.1f}" for k, v in kk.most_common()) + f"; helper scripts written per task {sum(T[a][t]['scripts'] for t in both) / len(both):.1f}; "
          f"first source edit at call median {sorted(fs)[len(fs) // 2] if fs else None} (runs with one {len(fs)}); source edits per task {sum(T[a][t]['n_src'] for t in both) / len(both):.1f}; submit_patch called in {sum(T[a][t]['submit'] for t in both)} runs")
print("   task              base: calls, first source edit, scripts, submit | lora: calls, first source edit, scripts, submit | solved base/lora")
for t in both:
    x, y = T["base"][t], T["lora"][t]
    print(f"   {t:15s}   {x['calls']:3d} {str(x['first_src']):>5s} {x['scripts']:2d} {str(x['submit'])[0]}   |   {y['calls']:3d} {str(y['first_src']):>5s} {y['scripts']:2d} {str(y['submit'])[0]}   |   {int(bool(b[t]['resolved']))}/{int(bool(l[t]['resolved']))}")
later = [t for t in both if T["base"][t]["first_src"] and T["lora"][t]["first_src"]]
print(f"   tasks with a source edit in both arms {len(later)}: the adapter arm's first source edit came later in {sum(T['lora'][t]['first_src'] > T['base'][t]['first_src'] for t in later)}, earlier in {sum(T['lora'][t]['first_src'] < T['base'][t]['first_src'] for t in later)}, same call in {sum(T['lora'][t]['first_src'] == T['base'][t]['first_src'] for t in later)}")

print("\n3) what the submitted patches change (file counts by kind; no file names, no patch text)")
def kind(f):
    if re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$", f): return "test"
    if "/" not in f: return "top-level"
    return "package" if f.endswith(".py") else "other"
import glob
print("   task              base: files (package / top-level / test / other), new files | lora: the same | solved base/lora")
only_new = {a: [] for a in arms}
for t in tasks:
    row = []
    for a in arms:
        ps = glob.glob(os.path.join(RAW, "harness", a, "patches", f"{t}.patch"))
        if not ps: row.append("no patch file"); continue
        txt = open(ps[0], errors="replace").read(); files = re.findall(r"^diff --git a/(\S+) b/", txt, re.M); c = collections.Counter(kind(f) for f in files)
        new_n = len(re.findall(r"^new file mode", txt, re.M))
        if files and c["package"] == 0: only_new[a].append(t)
        row.append(f"{len(files)} ({c['package']} / {c['top-level']} / {c['test']} / {c['other']}), new {new_n}")
    print(f"   {t:15s}   {row[0]:34s} | {row[1]:34s} | {int(bool(b[t]['resolved']))}/{int(bool(l[t]['resolved']))}")
for a in arms: print(f"   {a}: patches that change no package source file: {only_new[a]}")
