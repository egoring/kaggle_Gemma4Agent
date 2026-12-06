"""If we collected our own training runs ("on-policy": run the agent several times per task, keep the tasks it solves only
sometimes), how many useful examples would a given number of runs give, and how long would the runs take on slower hardware?
Uses the same 173 graded single-agent runs as late_calls.py.  The decode speeds for a 16 GB card are figures reported on the
web (sources in the project doc claude/gemma4-dev-agent-lora-retry-1116.md), NOT our measurements.
Run from the repo root:  python3 analysis/claude_1115/onpolicy_yield.py . > analysis/claude_1115/onpolicy_yield_out.txt
"""
import collections, glob, json, os, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
grades = {}
for g in glob.glob(f"{ROOT}/results/compare_*/v4_grade_*.jsonl"):
    exp = g.split("/results/")[1].split("/")[0]; b = os.path.basename(g)[len("v4_grade_"):-6]
    for line in open(g):
        if line.strip():
            d = json.loads(line); grades[(exp, b, d["instance_id"])] = bool(d.get("resolved"))
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34")
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0].replace("_gpu", ""); b = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
    if b in SKIP or (exp, b, task) not in grades: continue
    steps = json.load(open(f))["steps"]; agent = [s for s in steps if s["source"] == "agent"]
    t0 = steps[1]["extra"]["elapsed_s"]; t_end = agent[-1]["extra"]["elapsed_s"] - t0
    m = [(s.get("metrics") or {}) for s in agent]
    ct = [x["completion_tokens"] for x in m if x.get("completion_tokens") is not None]
    pt = [x["prompt_tokens"] for x in m if x.get("prompt_tokens") is not None]
    rows.append(dict(task=task, res=grades[(exp, b, task)], t=t_end, ct=sum(ct), turns=len(ct), pt_max=max(pt) if pt else 0, pt_sum=sum(pt)))
n = len(rows)
print(f"graded single-agent runs (28 calls / 8 minutes): {n}, resolved {sum(r['res'] for r in rows)}")

# A) what one run costs in tokens and time on the scoring hardware (Kaggle L4x4, vLLM)
T = [r["t"] for r in rows]; C = [r["ct"] for r in rows]
print("\nA) one run on Kaggle L4x4")
print(f"   agent time: mean {st.mean(T):.0f}s, median {st.median(T):.0f}s")
print(f"   completion tokens per run: mean {st.mean(C):.0f}, median {st.median(C):.0f}, p90 {sorted(C)[int(.9 * n)]}; model turns per run: mean {st.mean(r['turns'] for r in rows):.1f}")
print(f"   largest prompt in a run: median {st.median(r['pt_max'] for r in rows):.0f} tokens, max {max(r['pt_max'] for r in rows)}")
print(f"   pooled: {sum(C) / sum(T):.1f} completion tokens per second of agent time (prompt reading and tool time included)")

# B) how often a run is a 'hard-won' success
bt = collections.defaultdict(list)
for r in rows: bt[r["task"]].append(r["res"])
kind = {t: ("always" if all(v) else "never" if not any(v) else "sometimes") for t, v in bt.items()}
kc = collections.Counter(kind.values()); nt = len(bt)
some_runs = [r for r in rows if kind[r["task"]] == "sometimes"]; wins = sum(r["res"] for r in some_runs)
print("\nB) tasks by outcome over repeated runs")
for k in ("always", "sometimes", "never"):
    g = [r for r in rows if kind[r["task"]] == k]
    print(f"   {k:9s}: {kc[k]:2d} of {nt} tasks ({kc[k] / nt:.0%}), runs {len(g)}, resolved {sum(r['res'] for r in g)}; runs per task {len(g) / kc[k]:.1f}")
print(f"   wins on sometimes-solved tasks: {wins} of {len(some_runs)} runs ({wins / len(some_runs):.0%}); that is {wins} of all {n} runs ({wins / n:.1%})")
print("   per sometimes-solved task (resolved/runs): " + ", ".join(f"{t} {sum(bt[t])}/{len(bt[t])}" for t in sorted(bt) if kind[t] == "sometimes"))
print("   note: these 26 tasks were picked for bundle comparisons (hard cases plus controls), not sampled at random,")
print("         and a task with few runs can be mislabelled always/never.")

# C) projection: N runs spread over new tasks at k runs per task, using the shares above
share = kc["sometimes"] / nt; wr = wins / len(some_runs)
print("\nC) expected yield if new tasks behave like these (share of sometimes-solved tasks %.0f%%, win rate on them %.0f%%)" % (100 * share, 100 * wr))
print("   runs  runs/task  tasks  sometimes-tasks  hard-won wins  win/loss pairs (wins x losses within a task)")
for N, k in ((400, 4), (864, 4), (864, 8), (1200, 4), (2400, 8)):
    tasks = N / k; s = tasks * share; w = s * k * wr; pairs = s * (k * wr) * (k * (1 - wr))
    print(f"   {N:4d}  {k:9d}  {tasks:5.0f}  {s:15.0f}  {w:13.0f}  {pairs:5.0f}")

# D) time for one run when only the decode speed changes (lower bound: prompt reading and tool time not added)
mean_ct = st.mean(C)
print(f"\nD) time per run at other decode speeds = {mean_ct:.0f} completion tokens / speed (lower bound)")
print("   scenario                                                  tok/s  min/run  runs/day  days for 864 runs")
for name, sp in (("Kaggle L4x4 single stream (our G-1 fit, 0.02783 s/token)", 1 / 0.02783),
                 ("16 GB card, 31B at 3-bit (IQ3_XXS), 19K context [web]", 29.2),
                 ("16 GB card, 31B at 3-bit (IQ3_XXS), 32K context [web]", 18.4),
                 ("16 GB card, 31B at 4-bit, partial CPU offload [web, high]", 9.3),
                 ("16 GB card, 31B at 4-bit, partial CPU offload [web, mid]", 7.3),
                 ("16 GB card, 31B at 4-bit, partial CPU offload [web, low]", 5.8)):
    sec = mean_ct / sp
    print(f"   {name:57s} {sp:5.1f}  {sec / 60:7.1f}  {86400 / sec:8.0f}  {864 * sec / 86400:8.1f}")
print("   measured mean on Kaggle is %.0fs per run, i.e. %.2fx the decode-only figure in the first row" % (st.mean(T), st.mean(T) / (mean_ct * 0.02783)))
print("   the web figures are for an RTX 4080 16 GB (3-bit rows) and for RTX 5070 Ti reports/calculators at 4K-8K context (4-bit rows);")
print("   our runs need room for prompts of up to %d tokens plus the reply, and the harness stops a task after 480 s of wall time." % max(r["pt_max"] for r in rows))

# E) memory the scoring stack used on Kaggle (vLLM 0.19.1, tensor parallel over 4 L4s), read from our own server log
import re
log = f"{ROOT}/data/lorabench_gpu/vllm_server_S0.log"
if os.path.exists(log):
    txt = open(log, errors="replace").read()
    workers = len(set(re.findall(r"Worker_TP(\d+)", txt)))
    w = float(re.search(r"Model loading took ([\d.]+) GiB", txt).group(1))
    kv = float(re.search(r"Available KV cache memory: ([\d.]+) GiB", txt).group(1))
    toks = int(re.search(r"GPU KV cache size: ([\d,]+) tokens", txt).group(1).replace(",", ""))
    per_tok = workers * kv * 1024 / toks
    print(f"\nE) scoring stack on Kaggle, server without LoRA ({os.path.basename(log)})")
    print(f"   tensor-parallel workers: {workers}; model weights on worker 0: {w} GiB (x{workers} = {workers * w:.1f} GiB if every worker holds an equal share)")
    print(f"   KV cache: {kv} GiB per worker for {toks} tokens -> {per_tok:.3f} MiB per token over all workers; 20,000 tokens of context = {per_tok * 20000 / 1024:.1f} GiB")
    print(f"   weights + 20,000-token KV cache = {workers * w + per_tok * 20000 / 1024:.1f} GiB, against 16 GB on one RTX 5070 Ti")
