"""Trace checks for the 2026-11-15 note (N1 nudge/reasoning, W1 argument order, backticks, G1 stop strings).

Read-only over data/*_gpu/**/traces/trace_*.json (ATIF-v1.7, Kaggle L4x4 runs).
Run from the repo root:  python3 analysis/claude_1115/trace_checks.py > analysis/claude_1115/trace_checks_out.txt
"""
import collections
import glob
import json
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
FILES = sorted(glob.glob(f"{ROOT}/data/*_gpu/**/traces/trace_*.json", recursive=True))
MULTI = ("v28_reviewtool", "v58_coldedit")          # bundles with sub-agents
SKILL = ("v16_navskill", "v17_navskill2")           # bundles with skills
STOPS = ["old_string:[", "new_string:[", "content:[", "command:[",
         "old_string:{", "new_string:{", "content:{", "command:{"]
COMPACT_AT = 14336


def tag(path):
    exp = path.split("/data/")[1].split("/")[0]
    bundle = path.split("/traces/")[0].split("/")[-1]
    task = path.split("/trace_")[1][:-5]
    kind = "multi" if bundle in MULTI else ("skill" if bundle in SKILL else "single")
    return exp, bundle, task, kind


def obs_status(step):
    o = step.get("observation")
    if not isinstance(o, dict):
        return None, ""
    c = o.get("content")
    try:
        d = json.loads(c) if isinstance(c, str) else c
    except Exception:
        return "unparseable", str(c)[:200]
    if isinstance(d, dict):
        if "status" in d:
            return d.get("status"), str(d.get("error_type") or "") + ":" + str(d.get("error_message") or "")[:120]
        return "noparse_status", json.dumps(d, ensure_ascii=False)[:200]
    return "other", str(d)[:200]


runs = []
for f in FILES:
    t = json.load(open(f))
    runs.append((tag(f), t["steps"]))

print(f"traces: {len(runs)}  by kind: {dict(collections.Counter(r[0][3] for r in runs))}")
print(f"experiments: {dict(collections.Counter(r[0][0] for r in runs))}")

# ---------------------------------------------------------------- N1
print("\n" + "=" * 30 + " N1: nudges and the prompt size after them " + "=" * 30)
nudge_rows, runs_with_nudge = [], collections.Counter()
runs_total = collections.Counter(r[0][3] for r in runs)
ctrl = collections.Counter()
for (exp, bundle, task, kind), st in runs:
    had = False
    agent_idx = [i for i, s in enumerate(st) if s["source"] == "agent" and s.get("metrics")]
    nudge_idx = [i for i, s in enumerate(st) if (s.get("extra") or {}).get("event_type") == "continuation_nudge"]
    for a, b in zip(agent_idx, agent_idx[1:]):
        between_nudge = any(a < n < b for n in nudge_idx)
        pa, ca = st[a]["metrics"]["prompt_tokens"], st[a]["metrics"]["completion_tokens"]
        pb = st[b]["metrics"]["prompt_tokens"]
        delta = pb - (pa + ca)          # >= 0 expected (tool result is appended) unless something was removed
        if between_nudge:
            had = True
            prior = [st[j] for j in range(0, a + 1) if st[j]["source"] == "agent" and st[j].get("tool_calls")]
            think_chars = sum(len(s.get("message") or "") for s in prior)
            txt = (st[a].get("message") or "")
            fin = " ".join((st[j].get("message") or "") for j in range(a + 1, b) if st[j]["source"] == "agent")
            both = txt + " " + fin
            if re.match(r"\s*call[:,]", txt) or re.search(r"<\|tool_call>call[^:]|call:\w+:\w+\{|<\|tool_call>call\{", both):
                cause = "malformed call header"
            elif both.lstrip().startswith("}{") or '\\"status\\"' in both[:80]:
                cause = "hallucinated tool result"
            else:
                cause = "text only"
            if re.match(r"\s*call[:,]", txt):
                cause = "call body inside the thought channel (no <|tool_call>)"
            nudge_rows.append((kind, exp, bundle, task, pa, ca, pb, delta, think_chars, len(prior), cause))
        elif kind == "single":
            if pa + ca >= COMPACT_AT or pb >= COMPACT_AT or pa >= COMPACT_AT:
                ctrl["near_compaction"] += 1
                ctrl["near_compaction_negative"] += delta < 0
            else:
                ctrl["plain"] += 1
                ctrl["plain_negative"] += delta < 0
    runs_with_nudge[kind] += had
for k in runs_total:
    print(f"runs[{k}] = {runs_total[k]}, with >=1 nudge = {runs_with_nudge[k]}")
print("control (single-agent, consecutive LLM calls without a nudge between them):")
print(f"  far from the compaction threshold: {ctrl['plain']} pairs, prompt shrank in {ctrl['plain_negative']}")
print(f"  near/over the threshold ({COMPACT_AT}): {ctrl['near_compaction']} pairs, prompt shrank in {ctrl['near_compaction_negative']}")
print("nudges (delta = next prompt - (previous prompt + previous completion); the nudge text itself is ~25 tokens):")
print(f"  {'kind':6s} {'bundle':16s} {'task':14s} {'prevPT':>6s} {'prevCT':>6s} {'nextPT':>6s} {'delta':>6s} {'thinkChars':>10s} steps  cause")
for r in nudge_rows:
    print(f"  {r[0]:6s} {r[2][:16]:16s} {r[3]:14s} {r[4]:6d} {r[5]:6d} {r[6]:6d} {r[7]:6d} {r[8]:10d} {r[9]:5d}  {r[10]}")
single = [r for r in nudge_rows if r[0] == "single"]
print(f"single-agent nudges: {len(single)}; prompt shrank after the nudge in {sum(r[7] < 0 for r in single)}")
if single:
    ratios = [r[8] / max(1, -r[7]) for r in single if r[7] < 0]
    print("  prior-thinking chars per removed token: " + ", ".join(f"{x:.1f}" for x in ratios))
print("causes (single):", dict(collections.Counter(r[10] for r in single)))
print("causes (multi): ", dict(collections.Counter(r[10] for r in nudge_rows if r[0] != "single")))

# ---------------------------------------------------------------- W1 + backticks
print("\n" + "=" * 30 + " W1: argument order and which argument is lost " + "=" * 30)
calls = []          # (kind, tool, keys(tuple in output order), status, err, args)
for (exp, bundle, task, kind), st in runs:
    for s in st:
        tcs = s.get("tool_calls") or []
        if len(tcs) != 1:
            continue
        c = tcs[0]
        status, err = obs_status(s)
        calls.append((kind, bundle, c["function_name"], tuple((c.get("arguments") or {}).keys()), status, err, c.get("arguments") or {}))


def missing_arg(status, err):
    return status == "noparse_status" or "mandatory input param" in err


for tool, req in (("write_file", ("filepath", "content")), ("edit_file", ("filepath", "old_string", "new_string"))):
    cs = [c for c in calls if c[2] == tool]
    n = len(cs)
    miss = [c for c in cs if not all(k in c[3] for k in req)]
    print(f"\n{tool}: {n} calls; complete argument set in {n - len(miss)}, incomplete in {len(miss)} ({len(miss) / max(1, n):.1%})")
    print("  which required argument is absent (incomplete calls):", dict(collections.Counter(tuple(k for k in req if k not in c[3]) for c in miss)))
    print("  status of incomplete calls:", dict(collections.Counter(c[4] for c in miss)))
    order = collections.Counter(tuple(k for k in c[3] if k in req) for c in cs if all(k in c[3] for k in req))
    print("  order of the required arguments in complete calls (as written by the model):")
    for k, v in order.most_common():
        print(f"    {v:4d}  {' -> '.join(k)}")
    first = collections.Counter(c[3][0] if c[3] else None for c in miss)
    print("  first key of incomplete calls:", dict(first.most_common(6)))
    # what the surviving long string ends with
    tails = collections.Counter()
    closer = collections.Counter()
    for c in miss:
        longkey = "content" if tool == "write_file" else "new_string"
        v = c[6].get(longkey)
        if not isinstance(v, str):
            tails["(long string itself absent)"] += 1
            continue
        m = re.search(r"(.)\s*,\s*(filepath|old_string|new_string|content)\s*:\s*$", v, re.S)
        if m:
            tails[f"ends with ',{m.group(2)}:'"] += 1
            ch = m.group(1)
            closer["backtick" if ch == "`" else ('double quote' if ch == '"' else ("single quote" if ch == "'" else ("newline" if ch == "\n" else repr(ch))))] += 1
        else:
            tails["other ending"] += 1
    print(f"  ending of the surviving {'content' if tool == 'write_file' else 'new_string'} in incomplete calls:", dict(tails))
    print("  character right before the absorbed ',<next key>:' (what the model used to close the string):", dict(closer.most_common()))

print("\n" + "=" * 30 + " Backticks and edit failures " + "=" * 30)
for tool in ("edit_file", "write_file"):
    req = ("filepath", "old_string", "new_string") if tool == "edit_file" else ("filepath", "content")
    tab = collections.Counter()
    for c in calls:
        if c[2] != tool:
            continue
        incomplete = not all(k in c[3] for k in req)
        vals = []
        for k, v in c[6].items():
            if isinstance(v, str):
                # drop the absorbed closer + ",next_key:" tail so that only intended text is inspected
                v2 = re.sub(r".\s*,\s*(filepath|old_string|new_string|content)\s*:\s*$", "", v, flags=re.S)
                vals.append(v2)
            vals.append(k if k not in req else "")
        intended_bt = any("`" in v for v in vals)
        tab[(intended_bt, incomplete)] += 1
    for bt in (True, False):
        tot = tab[(bt, True)] + tab[(bt, False)]
        print(f"{tool}: intended text {'has' if bt else 'has no'} backtick: {tot} calls, argument-loss failures {tab[(bt, True)]} ({tab[(bt, True)] / max(1, tot):.1%})")

# ---------------------------------------------------------------- G1
print("\n" + "=" * 30 + " G1: would the 8 stop strings ever cut a legitimate output? " + "=" * 30)
hits_think = collections.Counter(); hits_args = collections.Counter(); n_msgs = 0; n_vals = 0
examples = []
for (exp, bundle, task, kind), st in runs:
    for s in st:
        if s["source"] != "agent":
            continue
        msg = s.get("message") or ""
        n_msgs += 1
        for stp in STOPS:
            k = msg.count(stp)
            if k:
                hits_think[stp] += k
                i = msg.find(stp)
                examples.append((bundle, task, s["step_id"], "message", msg[max(0, i - 60): i + 40]))
        for c in s.get("tool_calls") or []:
            for key, v in (c.get("arguments") or {}).items():
                if isinstance(v, str):
                    n_vals += 1
                    for stp in STOPS:
                        k = v.count(stp)
                        if k:
                            hits_args[stp] += k
                            i = v.find(stp)
                            examples.append((bundle, task, s["step_id"], f"{c['function_name']}.{key[:20]}", v[max(0, i - 60): i + 40]))
print(f"agent messages scanned: {n_msgs}; string argument values scanned: {n_vals}")
print("occurrences in thinking/text:", dict(hits_think) or 0)
print("occurrences inside string arguments:", dict(hits_args) or 0)
for e in examples[:12]:
    print("  example:", e[:4], repr(e[4]))
bare = collections.Counter(); bracket_start = collections.Counter()
for c in calls:
    for key, v in c[6].items():
        if key in ("command", "content", "old_string", "new_string"):
            if not isinstance(v, str):
                bare[(c[2], key, type(v).__name__)] += 1
            elif v.lstrip()[:1] in ("[", "{"):
                bracket_start[(c[2], key, v.lstrip()[:1])] += 1
print("string-typed arguments that arrived as a non-string (model wrote a bare value):", dict(bare) or 0)
print("string arguments whose text starts with [ or { (quoted correctly, so no hang):", dict(bracket_start) or 0)
