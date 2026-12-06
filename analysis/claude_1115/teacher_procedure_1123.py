#!/usr/bin/env python3
"""Could the teacher runs be used without teaching the teacher's procedure?  (2026-11-23; question: "교사의 절차 배우지못하도록 하는방법 없나?")

Run from the repository root:
  python3 -I analysis/claude_1115/teacher_procedure_1123.py . > analysis/claude_1115/teacher_procedure_1123_out.txt

Read-only, counts only (no teacher text, no commands, no file names).  The kit files are downloaded data, hence -I.
Inputs
  data/lora_v5_src/restored.jsonl            the 593 teacher runs LoRA v5 used (steps with their tool and position)
  data/lora_v3_kit/lora_native_resolved.jsonl the kit's 103 resolved runs of the base model itself
  analysis/claude_1115/lora_v5_time_split_1123_out.txt   our own base arm in the v5 GPU check
  analysis/claude_1115/lora_sft_design_1121_out.txt      wall minutes per run in our GPU kernels, quota

 1  where a run makes its first edit: teacher, the base model's own resolved runs, our base arm
 2  way A, keep only teacher runs that are short: what is left and what those runs look like
 3  way B, train on the edit steps only: how many, and how much the teacher had already done before each of them
 4  way C, the base model's own exploration with the reference edit at the end: what it would take
 5  the bar any of them has to clear
"""
import collections
import json
import os
import re
import statistics as st
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.join(ROOT, "analysis", "claude_1115")


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(f * len(xs)))] if xs else None


def text_len(s):
    return len("\n".join((pt.get("text") or "") for pt in s["parts"]).strip())


def must(pattern, name):
    m = re.search(pattern, open(os.path.join(HERE, name), encoding="utf-8").read(), re.M)
    if not m:
        sys.exit(f"source changed: {name} has no match for {pattern!r}")
    return m


# ---- teacher runs: list of tools in call order
T = []
for line in open(os.path.join(ROOT, "data", "lora_v5_src", "restored.jsonl"), "rb"):
    r = json.loads(line)
    steps = sorted(r["steps"], key=lambda s: s["k"])
    T.append(dict(tools=[s["tool"] for s in steps], calls=r["budget_calls"], text=[text_len(s) for s in steps]))
assert len(T) == 593

# ---- the base model's own resolved runs in the kit
N = []
for line in open(os.path.join(ROOT, "data", "lora_v3_kit", "lora_native_resolved.jsonl"), "rb"):
    d = json.loads(line)
    seq = []
    for t in sorted(d["sft_examples"], key=lambda t: t.get("turn") or 0):
        tc = (t.get("response_message") or {}).get("tool_calls") or []
        if tc:
            seq.append(tc[0]["function"]["name"])
    N.append(dict(tools=seq))
assert len(N) == 103


def first(tools, names):
    return next((i + 1 for i, t in enumerate(tools) if t in names), None)


def describe(label, runs):
    fe = [first(r["tools"], ("edit_file",)) for r in runs]
    fw = [first(r["tools"], ("edit_file", "write_file")) for r in runs]
    has = [x for x in fe if x]
    after = [len(r["tools"]) - x for r, x in zip(runs, fe) if x]
    n = len(runs)
    print(f"   {label}: runs {n}; calls per run p10 {q([len(r['tools']) for r in runs], .1)}, median {q([len(r['tools']) for r in runs], .5)}, p90 {q([len(r['tools']) for r in runs], .9)}")
    print(f"      first edit_file at call: min {min(has)}, p10 {q(has, .1)}, median {q(has, .5)}, p90 {q(has, .9)} (runs with one {len(has)}); "
          + ", ".join(f"by call {k}: {sum(x <= k for x in has)} = {100 * sum(x <= k for x in has) / n:.1f}%" for k in (8, 10, 12, 14)))
    print(f"      first edit_file or write_file at call: p10 {q([x for x in fw if x], .1)}, median {q([x for x in fw if x], .5)}; calls after the first edit_file: median {q(after, .5)}, p90 {q(after, .9)}")
    return has


print("1) where a run makes its first edit")
fe_T = describe("teacher (the 593 runs of LoRA v5)", T)
fe_N = describe("the base model's own resolved runs in the kit", N)
b = must(r"lora_v5_verify[\s\S]*?base : runs with a source edit (\d+) of (\d+): model calls up to the first source edit mean ([\d.]+), median (\d+); after it mean ([\d.]+)", "lora_v5_time_split_1123_out.txt")
print(f"   our base arm in the v5 GPU check: runs {b.group(2)}, with a source edit {b.group(1)}; model calls up to the first source edit mean {b.group(3)}, median {b.group(4)}; after it mean {b.group(5)}")
before = collections.Counter()
for r in T:
    x = first(r["tools"], ("edit_file",))
    if x:
        before.update(r["tools"][:x - 1])
print("   what the teacher does before its first edit_file, per run: " + ", ".join(f"{k} {v / len(fe_T):.1f}" for k, v in before.most_common()))
share = st.fmean((first(r["tools"], ("edit_file",)) - 1) / len(r["tools"]) for r in T if first(r["tools"], ("edit_file",)))
print(f"   share of a teacher run's calls that come before the first edit_file: mean {100 * share:.0f}%")

print("\n2) way A: keep only the short teacher runs")
for cap in (20, 24, 28, 32):
    sel = [r for r in T if r["calls"] <= cap]
    if not sel:
        print(f"   budget-counted calls <= {cap}: 0 runs")
        continue
    fe = [first(r["tools"], ("edit_file",)) for r in sel]
    fe = [x for x in fe if x]
    steps_text = sum(sum(1 for v in r["text"] if v) for r in sel)
    print(f"   budget-counted calls <= {cap}: {len(sel)} runs, steps with text {steps_text}; first edit_file p10 {q(fe, .1)}, median {q(fe, .5)}, p90 {q(fe, .9)}; of them by call 8: {sum(x <= 8 for x in fe)}, by call 12: {sum(x <= 12 for x in fe)}")
for k in (8, 10, 12):
    sel = [r for r in T if (first(r["tools"], ("edit_file",)) or 99) <= k]
    print(f"   teacher runs whose first edit_file comes by call {k}: {len(sel)}" + (f"; their calls per run median {q([len(r['tools']) for r in sel], .5)}" if sel else ""))
print(f"   for scale: LoRA v4 was trained on {len(N)} runs and did not change what the model does (calls ratio 0.950, tokens per call 1.002)")

print("\n3) way B: train on the edit steps only (loss on edit_file calls, everything else is history)")
edits = [(i, r["text"][i]) for r in T for i, t in enumerate(r["tools"]) if t == "edit_file"]
prior = [i for i, _ in edits]
all_steps = sum(len(r["tools"]) for r in T)
print(f"   edit_file steps {len(edits)} of {all_steps} = {100 * len(edits) / all_steps:.1f}%; with text {sum(1 for _, v in edits if v)}; per run mean {len(edits) / len(T):.2f}")
print(f"   calls already made before an edit_file step: min {min(prior)}, p10 {q(prior, .1)}, median {q(prior, .5)}, p90 {q(prior, .9)}")
print("   edit_file steps with at most this many calls before them: " + ", ".join(f"{k}: {sum(x <= k for x in prior)} = {100 * sum(x <= k for x in prior) / len(prior):.1f}%" for k in (7, 9, 11, 13)))
nprior = [i for r in N for i, t in enumerate(r["tools"]) if t == "edit_file"]
print(f"   the base model's own resolved runs: edit_file steps {len(nprior)}; calls before them p10 {q(nprior, .1)}, median {q(nprior, .5)}, p90 {q(nprior, .9)}; with at most 7 before: {100 * sum(x <= 7 for x in nprior) / len(nprior):.1f}%, at most 13: {100 * sum(x <= 13 for x in nprior) / len(nprior):.1f}%")

print("\n4) way C: the base model explores by itself, the reference edit is put at the end (needs our own runs on the teacher's tasks)")
m = must(r"= ([\d.]+) minutes -> 24 runs", "lora_sft_design_1121_out.txt")
mins = float(m.group(1))
qm = must(r"quota: (\d+) h a week; since the 11/21 reset about [\d.]+ \+ [\d.]+ = ([\d.]+) h used", "lora_sft_design_1121_out.txt")
quota, used = float(qm.group(1)), float(qm.group(2))
wall_left = ((quota - used) + quota) / 2
for n in (len(T), 300, 100):
    h = n * mins / 60
    print(f"   one run on each of {n} tasks: {h:.0f} h of wall time = {2 * h:.0f} quota h (at {mins:g} minutes per run); upper bound of wall time left before the deadline {wall_left:g} h")
print("   the tasks would also need their build environments in the kernel; the kit ships runs, not environments")

print("\n5) the bar")
t5 = must(r"lora_v4_verify\s+\d+\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+\S+ s\s+\S+ s\s+\S+ s\s+([\d.]+) x\s+([\d.]+) x", "lora_v5_time_split_1123_out.txt")
print(f"   an adapter that leaves the behaviour as it is: LoRA v4, time ratio {t5.group(1)}, per-token cost {t5.group(4)}, 'tax only' {t5.group(6)} x (gate of the v5 check 1.10)")
print(f"   so the work per task has to shrink by {100 * (1 - 1.10 / float(t5.group(6))):.0f}% to reach the gate and by {100 * (1 - 1 / float(t5.group(6))):.0f}% to cost no time at all")
