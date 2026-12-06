#!/usr/bin/env python3
"""Where the extra time of an adapter arm went: the three LoRA GPU checks (v3, v4, v5), base against adapter.
(2026-11-23; question: "lora는 왜 실패했을까")

Run from the repository root:
  python3 -I analysis/claude_1115/lora_v5_time_split_1123.py . > analysis/claude_1115/lora_v5_time_split_1123_out.txt

Read-only.  Inputs per check: results/<check>/raw/harness_records.jsonl and raw/harness/{base,lora}/traces/trace_*.json.
Counts, tokens, seconds and task ids only; no patch text, no problem text.

In a trace every agent step carries the time its model answer arrived and the token counts of that call; its observation
carries the time the tool result arrived.  So for each step
   model seconds = answer time - previous tool result time (for the first step: - time of the user message)
   tool seconds  = tool result time - answer time
A call whose prompt is shorter than the previous prompt plus the previous answer comes right after the harness compacted the
history (a summarising model call that the trace does not list, then the whole new prompt is read without the cache).
Those calls are kept apart: their seconds are measured, not fitted.

Per check
 1  seconds per task split into model, tools and the rest, both arms
 2  the model seconds split into number of calls, tokens per call and seconds per token
 3  seconds of an ordinary call fitted on its completion tokens and its new prompt tokens, per arm
    (the ratio of the per-token figures is what the adapter costs inside the harness)
 4  where the calls went: up to the first source edit, after it; calls by kind
 5  the extra seconds taken apart: the arm did more / the same work was slower
At the end one line per check.
"""
import collections
import json
import os
import re
import statistics as st
import sys

import numpy as np

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
CHECKS = (("lora_v3_verify", "v3: teacher 605 + native 103, teacher steps without thoughts"),
          ("lora_v4_verify", "v4: native 103 only"),
          ("lora_v5_verify", "v5: teacher 593 with restored thoughts + native 103 twice"))
ARMS = ("base", "lora")


def is_test_path(fp):
    return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))


def scan(path):
    steps = json.load(open(path))["steps"]
    user_ts = [(s.get("extra") or {}).get("timestamp") for s in steps if s.get("source") == "user"]
    prev_end = user_ts[0] if user_ts and user_ts[0] is not None else None
    calls = []            # (model seconds, tool seconds, prompt tokens, completion tokens, tool names, source edit made in this step)
    for s in steps:
        if s.get("source") != "agent":
            continue
        e, m = s.get("extra") or {}, s.get("metrics") or {}
        ts = e.get("timestamp")
        if ts is None or m.get("completion_tokens") is None:
            continue
        o = s.get("observation")
        oe = (o.get("extra") or {}) if isinstance(o, dict) else {}
        end = oe.get("timestamp")
        names, src = [], False
        try:
            res = json.loads(o.get("content")) if isinstance(o, dict) and isinstance(o.get("content"), str) else {}
        except Exception:
            res = {}
        if not isinstance(res, dict):
            res = {}
        for c in s.get("tool_calls") or []:
            names.append(c["function_name"])
            fp = str((c.get("arguments") or {}).get("filepath", ""))
            if (c["function_name"] in ("edit_file", "write_file") and res.get("status") == "ok" and "/" in fp and not is_test_path(fp)
                    and not re.search(r"(repro|reproduce|test_|_test|debug|check|verify|demo)[^/]*\.py$", fp.lower())):
                src = True
        model_s = ts - prev_end if prev_end is not None else None
        tool_s = end - ts if end is not None else 0.0
        calls.append((model_s, tool_s, m.get("prompt_tokens") or 0, m["completion_tokens"], names, src))
        prev_end = end if end is not None else ts
    return calls


def mean(xs):
    xs = list(xs)
    return st.fmean(xs) if xs else float("nan")


def new_prompt(c, i):
    return c[i][2] - c[i - 1][2] - c[i - 1][3]


SUMMARY = []


def run(check, label):
    raw = os.path.join(ROOT, "results", check, "raw")
    recs = collections.defaultdict(dict)
    for line in open(os.path.join(raw, "harness_records.jsonl")):
        if line.strip():
            d = json.loads(line)
            recs[d["bundle"]][d["instance_id"]] = d
    assert sorted(recs) == ["base", "lora"], sorted(recs)
    tasks = sorted(set(recs["base"]) & set(recs["lora"]))
    T = {a: {} for a in ARMS}
    for a in ARMS:
        for t in tasks:
            p = os.path.join(raw, "harness", a, "traces", f"trace_{t}.json")
            if os.path.exists(p):
                T[a][t] = scan(p)
    both = [t for t in tasks if t in T["base"] and t in T["lora"]]
    n = len(both)

    def per_task(a, f):
        return [f(T[a][t]) for t in both]

    print("=" * 110)
    print(f"{check}  ({label})")
    print(f"tasks run in both arms {len(tasks)}; with a trace in both arms {n} (no trace in one arm: {[t for t in tasks if t not in both]})")
    print("solved: " + ", ".join(f"{a} {sum(bool(recs[a][t]['resolved']) for t in tasks)}/{len(tasks)}" for a in ARMS)
          + "; stopped by the 8-minute limit (time cut at 480 s): " + ", ".join(f"{a} {[t for t in both if recs[a][t]['budget_hit'] == 'time']}" for a in ARMS)
          + "; stopped by the tool-call limit: " + ", ".join(f"{a} {sum(recs[a][t]['budget_hit'] == 'tool' for t in both)}" for a in ARMS))

    print("\n1) seconds per task (mean over the tasks with both traces)")
    S = {}
    for a in ARMS:
        wall = mean(recs[a][t]["agent_wall_s"] for t in both)
        model = mean(per_task(a, lambda c: sum(x[0] for x in c if x[0] is not None)))
        tool = mean(per_task(a, lambda c: sum(x[1] for x in c)))
        S[a] = dict(wall=wall, model=model, tool=tool, rest=wall - model - tool)
    print("   arm     agent seconds   model seconds   tool seconds   the rest")
    for a in ARMS:
        s = S[a]
        print(f"   {a:5s}   {s['wall']:>10.1f}      {s['model']:>10.1f}     {s['tool']:>10.1f}     {s['rest']:>8.1f}")
    tot_d = S["lora"]["wall"] - S["base"]["wall"]
    ratios = sorted(recs["lora"][t]["agent_wall_s"] / recs["base"][t]["agent_wall_s"] for t in both)
    print(f"   adapter - base: {tot_d:+.1f} s; ratio of the means {S['lora']['wall'] / S['base']['wall']:.3f}; per-task ratios min {ratios[0]:.2f}, median {st.median(ratios):.3f}, max {ratios[-1]:.2f};"
          f" tasks where the adapter arm was faster {sum(x < 1 for x in ratios)} of {n}")

    for a in ARMS:
        long_ = [(t, round(x[1])) for t in both for x in T[a][t] if x[1] >= 60]
        allt = sorted(x[1] for t in both for x in T[a][t] if x[4] and x[4][0] == "run_command")
        print(f"   {a:5s} run_command: {len(allt)} calls, median {st.median(allt):.2f} s, total {sum(allt):.0f} s; tool results that took 60 s or more: {long_ if long_ else 'none'}")

    print("\n2) the model seconds, taken apart (ratio of sums for the per-call and per-token figures)")
    Q = {}
    for a in ARMS:
        nc = sum(len(T[a][t]) for t in both)
        ct = sum(x[3] for t in both for x in T[a][t])
        pt = sum(x[2] for t in both for x in T[a][t])
        ms = sum(x[0] for t in both for x in T[a][t] if x[0] is not None)
        Q[a] = dict(calls=nc / n, ctok=ct / n, ctok_call=ct / nc, s_tok=ms / ct, s_call=ms / nc, ptok_call=pt / nc)
    print("   arm     model calls per task   completion tokens per task   tokens per call   model seconds per call   prompt tokens per call")
    for a in ARMS:
        q = Q[a]
        print(f"   {a:5s}   {q['calls']:>12.2f}           {q['ctok']:>12.1f}                {q['ctok_call']:>8.1f}          {q['s_call']:>8.2f}                 {q['ptok_call']:>8.0f}")
    r = {k: Q["lora"][k] / Q["base"][k] for k in Q["base"]}
    print(f"   ratios: calls {r['calls']:.3f} x tokens per call {r['ctok_call']:.3f} x seconds per token {r['s_tok']:.3f} = {r['calls'] * r['ctok_call'] * r['s_tok']:.3f} (model seconds ratio {S['lora']['model'] / S['base']['model']:.3f})")

    print("\n3) seconds of an ordinary call after the first = fixed part + completion tokens + new prompt tokens")
    G, comp = {}, {}
    for a in ARMS:
        rows, slow = [], []
        for t in both:
            c = T[a][t]
            for i in range(1, len(c)):
                if c[i][0] is None:
                    continue
                if new_prompt(c, i) < 0:
                    slow.append(c[i][0])
                elif 0 < c[i][0] < 400:
                    rows.append((c[i][0], c[i][3], new_prompt(c, i)))
        y = np.array([q[0] for q in rows])
        X = np.c_[np.ones(len(rows)), np.array([q[1] for q in rows], dtype=float), np.array([q[2] for q in rows], dtype=float)]
        c_, *_ = np.linalg.lstsq(X, y, rcond=None)
        r2 = 1 - ((y - X @ c_) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        G[a] = c_
        comp[a] = dict(n=len(slow), per_call=mean(slow), per_task=sum(slow) / n)
        print(f"   {a:5s}: n {len(rows)}; seconds = {c_[0]:.2f} + {1000 * c_[1]:.1f} ms x completion tokens + {1000 * c_[2]:.2f} ms x new prompt tokens (R2 {r2:.2f});"
              f" completion tokens per call median {np.median(X[:, 1]):.0f}; new prompt tokens per call median {np.median(X[:, 2]):.0f}, mean {X[:, 2].mean():.0f}")
    k_tok, k_new = G["lora"][1] / G["base"][1], G["lora"][2] / G["base"][2]
    print(f"   adapter / base: per completion token {k_tok:.3f}, per new prompt token {k_new:.3f}")
    print("   calls right after a compaction of the history: " + "; ".join(
        f"{a} {comp[a]['n']} calls" + (f", {comp[a]['per_call']:.1f} s each, {comp[a]['per_task']:.1f} s per task" if comp[a]["n"] else "") for a in ARMS))

    print("\n4) where the model calls went")
    edit = {}
    for a in ARMS:
        before, after, none_calls = [], [], []
        for t in both:
            c = T[a][t]
            idx = next((i for i, x in enumerate(c) if x[5]), None)
            if idx is None:
                none_calls.append(len(c))
            else:
                before.append(idx + 1)
                after.append(len(c) - idx - 1)
        edit[a] = (before, none_calls)
        print(f"   {a:5s}: runs with a source edit {len(before)} of {n}" + (f": model calls up to the first source edit mean {mean(before):.1f}, median {st.median(before):.0f}; after it mean {mean(after):.1f}" if before else "")
              + (f"; runs without a source edit {len(none_calls)}, their model calls {sorted(none_calls)}" if none_calls else ""))
    kinds = {a: collections.Counter(nm for t in both for x in T[a][t] for nm in x[4]) for a in ARMS}
    names = sorted(set(kinds["base"]) | set(kinds["lora"]), key=lambda k: -(kinds["lora"][k] - kinds["base"][k]))
    print("   tool calls per task by kind, base -> adapter: " + ", ".join(f"{k} {kinds['base'][k] / n:.1f} -> {kinds['lora'][k] / n:.1f}" for k in names))

    print("\n5) the extra seconds per task, taken apart")

    def cost(a_calls, fit):
        tot = 0.0
        for t in both:
            c = T[a_calls][t]
            for i in range(1, len(c)):
                if c[i][0] is not None and new_prompt(c, i) >= 0:
                    tot += fit[0] + fit[1] * c[i][3] + fit[2] * new_prompt(c, i)
        return tot / n

    bb, ll, lb = cost("base", G["base"]), cost("lora", G["lora"]), cost("lora", G["base"])
    base_comp = comp["base"]["per_call"] if comp["base"]["n"] else (comp["lora"]["per_call"] if comp["lora"]["n"] else 0.0)
    lora_comp = comp["lora"]["per_call"] if comp["lora"]["n"] else base_comp
    A_more = lb - bb
    B_tool = S["lora"]["tool"] - S["base"]["tool"]
    C_comp = (comp["lora"]["n"] - comp["base"]["n"]) * base_comp / n
    D_slow = ll - lb
    D_comp = comp["lora"]["n"] * (lora_comp - base_comp) / n
    rest = tot_d - A_more - B_tool - C_comp - D_slow - D_comp
    did_more, slower = A_more + B_tool + C_comp, D_slow + D_comp
    print(f"   ordinary calls after the first, model seconds per task: base {bb:.1f}, adapter {ll:.1f}; the adapter arm's calls at the base arm's speed {lb:.1f}")
    print(f"   {tot_d:+.1f} s =")
    print(f"      the arm did more: ordinary model calls at the base speed {A_more:+.1f}, tool time {B_tool:+.1f}, compactions at the base cost {C_comp:+.1f}  -> {did_more:+.1f} s")
    print(f"      the same work was slower with the adapter: ordinary calls {D_slow:+.1f}, calls after a compaction {D_comp:+.1f}  -> {slower:+.1f} s")
    print(f"      not assigned (first call, fit error, time outside calls): {rest:+.1f} s")
    free = (S["base"]["wall"] + did_more) / S["base"]["wall"]
    tax = (S["base"]["wall"] + (k_tok - 1) * bb) / S["base"]["wall"]
    print(f"   with an adapter that cost nothing per token this behaviour would take {free:.2f} x the base time; the base arm's behaviour with only the slower tokens {tax:.2f} x")
    SUMMARY.append((check, n, S["lora"]["wall"] / S["base"]["wall"], r["calls"], r["ctok_call"], k_tok, did_more, slower, rest, free, tax,
                    sum(bool(recs["base"][t]["resolved"]) for t in tasks), sum(bool(recs["lora"][t]["resolved"]) for t in tasks), len(tasks),
                    len(edit["base"][1]), len(edit["lora"][1])))
    print()


for check, label in CHECKS:
    run(check, label)
print("=" * 110)
print("one line per check")
print("check             tasks   time ratio   calls ratio   tokens per call   per-token cost   did more   slower   not assigned   free adapter   tax only   solved base/adapter   runs without a source edit base/adapter")
for (check, n, tr, cr, tc, kt, dm, sl, rest, free, tax, sb, sl_, nt, eb, el) in SUMMARY:
    print(f"{check:16s}  {n:>3d}     {tr:>6.3f}       {cr:>6.3f}        {tc:>6.3f}           {kt:>6.3f}        {dm:>+6.1f} s  {sl:>+6.1f} s   {rest:>+6.1f} s       {free:>5.2f} x       {tax:>5.2f} x      {sb}/{nt} and {sl_}/{nt}            {eb} / {el}")
