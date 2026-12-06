#!/usr/bin/env python3
"""Does the output reservation still cost us runs?  Written 2026-11-23 23:00 KST.

Why: the Paper Track write-up "What the Agent Saw" (Kaggle, 2026-10-06) reports one pre-registered change that raised
resolution on 71 public tasks from 23 to 30: the official bundle reserves 16,384 output tokens per request, which leaves a
16,384-token input budget; prompts above it end the run ("overflow", 11.3% of their runs, none resolved).  With 6,144 reserved
(input budget 26,624) the overflow disappeared.  A later reconciliation of eleven studies ("Same Tasks, Different Facts")
names this as the one end-to-end effect that survives every validity filter.
Our bundles have max_output_tokens 8192 since v9 (input budget 24,576).  This script checks on our own GPU traces whether
anything is left of that effect: the largest prompt and the largest completion of every run, and the error texts.

  python3 -I analysis/claude_1115/ctx_budget_1123.py . > analysis/claude_1115/ctx_budget_1123_out.txt

Read-only.  Token counts and error classes only.
"""
import collections
import glob
import json
import statistics as st
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
runs = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    exp = f.split("data/")[1].split("/")[0]
    arm = f.split("/compare/")[1].split("/")[0]
    pt, ct = [], []
    for s in json.load(open(f))["steps"]:
        if s.get("source") != "agent":
            continue
        m = s.get("metrics") or {}
        if m.get("prompt_tokens") is not None:
            pt.append(m["prompt_tokens"])
        if m.get("completion_tokens") is not None:
            ct.append(m["completion_tokens"])
    if pt:
        runs.append((exp, arm, max(pt), max(ct) if ct else 0, sum(1 for a, b in zip(pt, pt[1:]) if a - b > 1000)))
print(f"runs with token counts: {len(runs)} from {len({r[0] for r in runs})} GPU sessions (comparison kernels, bundles with max_output_tokens 8192)")
mp = sorted(r[2] for r in runs)
mc = sorted(r[3] for r in runs)
q = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
print(f"largest prompt of a run, tokens: median {q(mp, .5)}, p90 {q(mp, .9)}, p99 {q(mp, .99)}, max {mp[-1]}")
for thr, what in ((14336, "the harness's compaction threshold"), (16384, "the input budget of the official bundle (32,768 - 16,384)"),
                  (18432, ""), (24576, "our input budget (32,768 - 8,192)"), (26624, "the write-up's larger budget (32,768 - 6,144)")):
    n = sum(1 for x in mp if x > thr)
    print(f"   runs whose largest prompt is above {thr:6d}: {n:3d} of {len(mp)} = {100 * n / len(mp):4.1f}%" + (f"   ({what})" if what else ""))
print(f"largest completion of a run, tokens: median {q(mc, .5)}, p90 {q(mc, .9)}, p99 {q(mc, .99)}, max {mc[-1]}")
for thr in (4096, 6144, 8192):
    print(f"   runs whose largest completion reaches {thr}: {sum(1 for x in mc if x >= thr)} of {len(mc)}")
comp = [r[4] for r in runs]
print(f"runs with at least one compaction (prompt shorter by over 1,000 tokens than the one before): {sum(1 for c in comp if c)} of {len(runs)}; mean {st.fmean(comp):.2f} per run")
errs = collections.Counter()
n_rec = 0
for rf in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/records.jsonl")):
    for line in open(rf):
        if not line.strip():
            continue
        d = json.loads(line)
        n_rec += 1
        e = str(d.get("error") or "")
        if e:
            low = e.lower()
            if any(k in low for k in ("context length", "maximum context", "too long", "max_tokens", "input tokens")):
                errs["context or length error"] += 1
            elif "session timeout" in low:
                errs["session timeout (the per-task time cap)"] += 1
            elif "apply agent patch" in low:
                errs["patch did not apply"] += 1
            else:
                errs["other"] += 1
print(f"run records: {n_rec}; with an error text: {sum(errs.values())}")
for k in ("context or length error", "session timeout (the per-task time cap)", "patch did not apply", "other"):
    print(f"   {k}: {errs.get(k, 0)}")
