"""What the public LoRA kit's teacher trajectories look like next to our 28-call budget, and what the kit left out of them.
Reads data/lora_v3_kit/ (the public Kaggle dataset dmitriigluzdov/gemma-4-serving-and-lora-verification-kit; not competition data).
Prints counts only.  Takes about a minute (1.6 GB of jsonl).
Run from the repo root:  python3 analysis/claude_1115/kit_teacher_stats.py . > analysis/claude_1115/kit_teacher_stats_out.txt
"""
import collections, csv, glob, json, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
K = f"{ROOT}/data/lora_v3_kit"
def q(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]

# 1) external B: the teacher (Qwen3-Coder-480B via OpenHands) episodes that LoRA v3 drew its 612 from
rows = []
for fn in sorted(glob.glob(f"{K}/lora_external_B.part*.jsonl")):
    with open(fn) as f:
        for line in f:
            ep = json.loads(line)
            a = [m for m in ep["messages"] if m.get("role") == "assistant"]
            rows.append(dict(repo=ep["repo"], tool_calls=ep["tool_calls"],
                             planning=sum((ep.get("planning_calls_dropped") or {}).values()),
                             prose=ep.get("source_visible_prose_characters_omitted", 0), n_a=len(a),
                             with_text=sum(1 for m in a if (m.get("content") or "").strip()),
                             with_reason=sum(1 for m in a if (m.get("reasoning_content") or m.get("reasoning") or "").strip())))
n = len(rows); tc = [r["tool_calls"] for r in rows]
print(f"external B episodes: {n} (encode/httpx rows: {sum('httpx' in r['repo'] for r in rows)})")
print(f"  budget-counted tool calls per episode: min {min(tc)}, median {st.median(tc):g}, max {max(tc)}")
for cap in (20, 24, 28, 32, 40):
    print(f"    episodes with <= {cap} calls: {sum(t <= cap for t in tc)}")
pl = [r["planning"] for r in rows]; pr = [r["prose"] for r in rows]; na = sum(r["n_a"] for r in rows)
print(f"  planning calls (think / task tracker) removed by the kit: {sum(pl)} in {sum(p > 0 for p in pl)} of {n} episodes, median {st.median(pl):g} per episode")
print(f"  teacher prose removed by the kit: {sum(pr)} characters in {sum(p > 0 for p in pr)} of {n} episodes; per episode median {st.median(pr):g}, p10 {q(pr, .1)}, p90 {q(pr, .9)}")
print(f"  assistant turns: {na}; with any text {sum(r['with_text'] for r in rows)}, with any reasoning {sum(r['with_reason'] for r in rows)}; removed prose per assistant turn {sum(pr) / na:.0f} characters on average")

# 2) the kit's own selection funnel for external B
src = json.load(open(f"{K}/lora_sources_external_B.json"))
c = src["counts"]
print("\nkit selection funnel (lora_sources_external_B.json):")
for k in ("source_rows", "source_resolved", "counted_actions_le60", "counted_actions_le40", "not_in_external_tierA", "counted_actions_le28", "deduplicated_final"):
    print(f"  {k}: {c[k]}")
print(f"  share of resolved source runs with <= 40 counted actions: {c['counted_actions_le40'] / c['source_resolved']:.1%}")
print(f"  planning_calls_dropped: {src['planning_calls_dropped']}")

# 3) native tiers (Gemma 4 31B's own runs): call counts, and tasks that were solved only some of the time
idx = list(csv.DictReader(open(f"{K}/lora_index.csv")))
by = collections.defaultdict(list)
for r in idx: by[r["tier"]].append(r)
for t in ("native", "native_unresolved", "external_B"):
    v = [int(r["tool_calls"]) for r in by[t]]
    print(f"\n{t}: {len(v)} episodes on {len({r['issue'] for r in by[t]})} tasks; tool calls median {st.median(v):g}, p90 {q(v, .9)}, max {max(v)}")
res = collections.Counter(r["issue"] for r in by["native"]); unres = collections.Counter(r["issue"] for r in by["native_unresolved"])
both = set(res) & set(unres); allt = set(res) | set(unres)
print(f"\nnative tasks with any recorded attempt: {len(allt)}; only resolved attempts {len(set(res) - both)}, only unresolved {len(set(unres) - both)}, both (solved some of the time) {len(both)}")
print(f"  on the {len(both)} 'both' tasks: resolved attempts {sum(res[t] for t in both)}, unresolved attempts {sum(unres[t] for t in both)}")
print("  (the kit does not say it kept every attempt, so these shares describe the kit, not the model's true solve rates)")
