#!/usr/bin/env python3
"""LoRA v7 after the GPU check of 11/25-26: can the serving cost be removed or paid for?  Written 2026-11-26.

Question (user, 11/26 09:11, with the reviewer's note 'LoRA v7 GPU check FAIL: causes'): is there a way out?
This script only collects the numbers behind the answer.  It reads team files and writes nothing.

Run from the repository root (standard library only):
  python3 -I analysis/claude_1115/lora_v7_cost_check_1126.py . > analysis/claude_1115/lora_v7_cost_check_1126_out.txt

Read:
  results/lora_v7_verify_run2/raw/harness_records.jsonl   the 12 tasks x 2 arms of the check (kernel version 2)
  results/scoring_time.jsonl                              submit-to-score times of our leaderboard runs
  data/lorabench_gpu/lorabench_summary.json               the zero-weight adapter benchmark of October
Typed in (with the place they come from):
  A  the scorer runs the hidden tasks one after another and the whole run has 12 hours, sandbox setup included,
     patch validation excluded (docs/submission_mechanics.md, staff answer and Overview)
  B  staff notice of November: scoring takes 2 to 2.5 hours after the wait (outbox final summary of 11/21)
  C  how the server is started for a bundle with adapters: adk_submission 0.2.13, server.py, VllmServer.build_cmd
     (--max-loras = number of adapters, --max-lora-rank = the adapter's rank rounded up to 1/8/16/32/64/128, no module filter)
     and vLLM 0.19.1, vllm/lora/layers/base_linear.py + punica_wrapper/punica_gpu.py + config/lora.py: every LoRA-capable
     layer is wrapped, its buffers have max_lora_rank rows, and the LoRA kernels run on each wrapped layer whenever a
     token of the batch uses an adapter (read 2026-11-26; tag v0.19.1, commit b1388b1f)
  D  total-time ratios of larger budgets from budget_relief_model.py as used in timeout_risk.py: 10 minutes 1.049 to 1.059
  E  our family on the leaderboard: mean 9.56 of 58, SD 0.73; a pick submitted now needs +0.84 / +0.94 task to be no
     worse than v12, and a five-draw sum of 55 for the swap to be supported (v9_pick_check_1125.py sections 8)
"""
import json
import math
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------------------------------------------------------------- 1
rec = [json.loads(l) for l in open(os.path.join(ROOT, "results/lora_v7_verify_run2/raw/harness_records.jsonl")) if l.strip()]
arm = {"base": {}, "lora": {}}
for r in rec:
    arm[r["bundle"]][r["instance_id"]] = r
tasks = [t for t in arm["base"]]
assert len(tasks) == 12 and set(tasks) == set(arm["lora"])
SAFE = ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"]
HARD = [t for t in tasks if t not in SAFE]
assert all(arm["base"][t]["resolved"] for t in SAFE) and len(HARD) == 5
print("1) the check of 11/25-26: agent seconds per task, base -> adapter (8-minute limit = 480 s)")
print("   task             base s  calls llm solved limit | adapter s  calls llm solved limit | ratio")
for t in tasks:
    b, a = arm["base"][t], arm["lora"][t]
    print(f"   {t:15s} {b['agent_wall_s']:6.1f}  {b['tool_calls']:4d} {b['total_llm_calls']:4d}   {int(bool(b['resolved']))}    {b['budget_hit']:5s} |"
          f"   {a['agent_wall_s']:6.1f}  {a['tool_calls']:4d} {a['total_llm_calls']:4d}   {int(bool(a['resolved']))}    {a['budget_hit']:5s} | {a['agent_wall_s'] / b['agent_wall_s']:5.2f}")


def tot(which, ts):
    return sum(arm[which][t]["agent_wall_s"] for t in ts)


for name, ts in (("all 12", tasks), ("the 7 the base always solves", SAFE), ("the other 5", HARD),
                 ("10 tasks: without the two the adapter arm lost to the clock (rich_3480, rich_3521)", [t for t in tasks if t not in ("rich_3480", "rich_3521")])):
    b, a = tot("base", ts), tot("lora", ts)
    print(f"   {name:86s} base {b / len(ts):6.1f} s  adapter {a / len(ts):6.1f} s  ratio {a / b:5.3f}")
at480 = {w: [t for t in tasks if arm[w][t]["agent_wall_s"] >= 479.5] for w in arm}
print(f"   tasks that used the whole 8 minutes: base {at480['base']}, adapter {at480['lora']}")
print(f"   solved in the kernel: base {sum(bool(arm['base'][t]['resolved']) for t in tasks)}, adapter {sum(bool(arm['lora'][t]['resolved']) for t in tasks)}; "
      f"only base {[t for t in tasks if arm['base'][t]['resolved'] and not arm['lora'][t]['resolved']]}, only adapter {[t for t in tasks if arm['lora'][t]['resolved'] and not arm['base'][t]['resolved']]}")
print(f"   model calls: base {sum(arm['base'][t]['total_llm_calls'] for t in tasks)}, adapter {sum(arm['lora'][t]['total_llm_calls'] for t in tasks)}")
P_SOLVE = 9.56 / 58
mix = {}
for w in arm:
    mix[w] = P_SOLVE * tot(w, SAFE) / 7 + (1 - P_SOLVE) * tot(w, HARD) / 5
print(f"   weighted like the hidden set ({100 * P_SOLVE:.1f}% solved-type tasks, the rest hard): base {mix['base']:.0f} s, adapter {mix['lora']:.0f} s per task, "
      f"ratio {mix['lora'] / mix['base']:.3f}   (5 hard tasks, one run: a rough figure)")
print(f"   120 tasks at the base figure: {120 * mix['base'] / 3600:.1f} h of agent time")

# ---------------------------------------------------------------- 2
print("\n2) the serving cost itself")
lb = json.load(open(os.path.join(ROOT, "data/lorabench_gpu/lorabench_summary.json")))
ad = lb["meta"]["adapters"]
print(f"   zero-weight adapters, replay of 68 requests (October): rank {ad['attn']['rank']} on {ad['attn']['modules']} modules {lb['R']['A1']:.3f} x, "
      f"rank {ad['attnmlp']['rank']} on {ad['attnmlp']['modules']} modules {lb['R']['A2']:.3f} x; LoRA switched on but no adapter in the request {lb['s1_base_vs_a0']['R']:.3f} x")
print("   -> 78% more adapted modules, the same cost: the cost does not come from the modules the adapter trains")
print("   why (input C): the server wraps every LoRA-capable layer and runs the LoRA kernels on all of them, at the rank it was")
print("   started with, whenever the request uses an adapter; with no adapter in the request the kernels return at once (1.010 x)")
print("   the start-up rank follows the adapter (rank 32 -> 32, 16 -> 16, 8 -> 8); the module filter is a server flag the scorer does not set")
print("   so: fewer modules cannot lower the cost; a lower rank might lower it a little (rank 16 measured 1.12 x by replay, rank 32 about 1.16 x")
print("   per token in the agent runs: two different methods, not a clean comparison); merged weights cannot be shipped (fixed model, 3 GiB)")

# ---------------------------------------------------------------- 3
print("\n3) how long the scorer's run is: hours from submit to score (results/scoring_time.jsonl)")
rows = [json.loads(l) for l in open(os.path.join(ROOT, "results/scoring_time.jsonl")) if l.strip()]
quiet = []
five = []
for r in rows:
    if r.get("status") != "COMPLETE" or not r.get("lower_s"):
        continue
    day = r["submitted"][:10]
    note = str(r.get("note"))
    if "2026-11-05" <= day <= "2026-11-14" and r.get("score") != "0.03":
        quiet.append(r["lower_s"] / 3600)
    if note.startswith("v5_"):
        five.append(r["lower_s"] / 3600)
quiet.sort()
print(f"   8-minute bundles submitted 11/05 to 11/14 (the quiet stretch), {len(quiet)} runs: " + ", ".join(f"{x:.1f}" for x in quiet) + " h")
print(f"   the 5-minute bundle of 10/06: " + ", ".join(f"{x:.1f}" for x in five) + " h")
lo, hi = quiet[0] - 2.5, quiet[0] - 2.0
print(f"   shortest 8-minute run {quiet[0]:.1f} h = wait + agent run + validation; with validation 2 to 2.5 h (input B) and no wait the agent run is {lo:.1f} to {hi:.1f} h; any wait makes it shorter")
print(f"   8 minutes against 5 minutes: {quiet[0] - five[0]:.1f} h more over about 120 tasks = {3600 * (quiet[0] - five[0]) / 120:.0f} s per task: most tasks run close to their limit")

# ---------------------------------------------------------------- 4
print("\n4) chance that one run passes 12 hours, if the 8-minute base run takes B hours and the bundle takes ratio x B (run-to-run SD 0.40 h)")
RATIOS = ((1.049, "10 minutes, no adapter (v69: completed 4 of 4)"), (1.08, "adapter, 8 minutes, low"), (1.10, "adapter, 8 minutes"),
          (1.135, "adapter, 8 minutes, the check's own figure (11 pairs)"), (1.18, "adapter, 8 minutes, hidden-set weighting of section 1"),
          (1.10 * 1.049, "adapter + 10 minutes (1.10 x 1.049)"), (1.135 * 1.059, "adapter + 10 minutes (1.135 x 1.059)"))
BS = (9.8, 10.2, 10.6)
print("   ratio   bundle                                                    " + "   ".join(f"B {b:4.1f} h" for b in BS))
for r, name in RATIOS:
    print(f"   {r:5.3f}   {name:56s}  " + "   ".join(f"{100 * (1 - Phi((12 - r * b) / 0.40)):6.1f}%" for b in BS))
print("   B is not measured.  Section 3 puts it near 10.1 to 10.6 h if the shortest run had no wait; timeout_risk.py used 9.8 to 11.8 h")

# ---------------------------------------------------------------- 5
print("\n5) what a leaderboard series of the adapter bundle could show in the slots that are left (five at most)")
MU, SD = 9.56, 0.73


def pmf(mu, sd):
    s = math.sqrt(sd ** 2 - 1.0 / 12.0)
    return {k: Phi((k + 0.5 - mu) / s) - Phi((k - 0.5 - mu) / s) for k in range(0, 31)}


def series(d, need, n=5):
    p = pmf(MU + d, SD)
    cur = {k: v for k, v in p.items() if k >= 10}
    for _ in range(n - 1):
        nxt = {}
        for a_, pa in cur.items():
            for b_, pb in p.items():
                nxt[a_ + b_] = nxt.get(a_ + b_, 0.0) + pa * pb
        cur = nxt
    return sum(v for k, v in cur.items() if k >= need)


print("   five draws must add to 55 (mean 11.0) for the swap to be supported; a first draw of 9 or less ends the series")
print("   true effect d:   " + "  ".join(f"+{d:.2f}" for d in (0.0, 0.5, 1.0, 1.5)))
print("   reaches 55:      " + "  ".join(f"{100 * series(d, 55):4.1f}%" for d in (0.0, 0.5, 1.0, 1.5)))
DG = [-1.5 + 0.01 * i for i in range(451)]
print("   belief about d                 reaches 55    with a 10% / 20% / 30% chance per run of passing 12 hours (all five must finish)")
for m0, s0, tag in ((0.0, 0.4, "no gain expected, SD 0.4"), (0.1, 0.5, "small gain, wide (SD 0.5)"), (0.3, 0.5, "gain +0.3, wide (SD 0.5)")):
    w = [math.exp(-0.5 * ((d - m0) / s0) ** 2) for d in DG]
    p55 = sum(wi * series(d, 55) for wi, d in zip(w, DG)) / sum(w)
    print(f"   {tag:28s}   {100 * p55:5.2f}%       " + " / ".join(f"{100 * p55 * (1 - q) ** 5:5.2f}%" for q in (0.1, 0.2, 0.3)))
print("   the 12 tasks of the check cannot show a gain of half a task in 58: solved 8 against 9 in the kernel, one run, not the V4 grading")
