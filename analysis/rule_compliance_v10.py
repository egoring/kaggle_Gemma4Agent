#!/usr/bin/env python3
"""rule_compliance_v10.py [--traces GLOB ...] [--grades GLOB ...] [--out FILE]

Counts, per trace set: runs, tool calls, resolved, broken-argument calls (count, time %, per tool),
7 prompt-rule violations (counted in runs), and backtick/backslash rates (broken-class vs normal).
Default: v10 GPU traces and their v4 grade files (t_21223e29). Other bundles: pass --traces/--grades.

Definitions (fixed; do not tune to match another number):
 - tool call index k = order among ALL tool calls of the run (1-based), steps flattened in order.
 - broken arguments: json.dumps(arguments) contains a backtick, 'start_line:' or ', end_line'.
 - missing-arg: the step has one call and its observation contains 'mandatory input parameters are not present'
   (+ the missing parameter name listed in that message). Applied to edit_file / write_file.
 - call time: step extra.elapsed_s minus the previous step's extra.elapsed_s (first agent step: minus the
   task_prompt step's), attached to that step's FIRST tool call. Time % = broken-call time / sum of all call time.
 - bare pytest: run_command whose command runs pytest / unittest discover with no file/dir/-k target.
 - outside /workspace: run_command/read_file argument mentions /usr/, /opt/, /wheels, /lib/, site-packages, /home/, /root/, /etc/.
 - graph tool: get_code_neighbors / search_similar_code / get_code_subgraph.
 - no edit by call 12: no edit_file/write_file call among the first 12 calls.
 - explore after call 20: a read-only call (read_file, or run_command starting grep/rg/git grep/find/ls/cat/head/tail/sed -n/tree/wc)
   with index > 20.
 - calls after submit: any tool call after the first submit_patch. No submit: run with zero submit_patch calls.
"""
import argparse, glob, json, os, re, sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEF_TRACES = "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json"
DEF_GRADES = "results/compare_*/v4_grade_v10_temp10.jsonl"
MANDATORY = re.compile(r"mandatory input parameters are not present:?\s*(?:\\n|\n)*\s*([A-Za-z_]+)")
GRAPH = {"get_code_neighbors", "search_similar_code", "get_code_subgraph"}
EDIT = {"edit_file", "write_file"}
OUTSIDE = re.compile(r"(?:^|[\s'\"=:(])(/usr/|/opt/|/wheels|/lib/|/home/|/root/|/etc/)|site-packages")
READ_CMD = re.compile(r"^\s*(?:cd\s+\S+\s*&&\s*)?(grep|rg|git\s+grep|find|ls|cat|head|tail|sed\s+-n|tree|wc)\b")


def broken_args(a):
    s = json.dumps(a, ensure_ascii=False)
    return ("`" in s) or ("start_line:" in s) or (", end_line" in s)


def is_bare_pytest(cmd):
    for part in re.split(r"&&|;|\|\|", cmd):
        p = part.strip()
        m = re.match(r"^(?:python3?\s+-m\s+)?(pytest|py\.test)\b(.*)$", p)
        if m:
            rest = m.group(2).split("|")[0].strip()
            toks = [t for t in rest.split() if not t.startswith("-") or t in ("-k",)]
            has_target = any(re.search(r"\.py|/|::", t) for t in rest.split()) or "-k" in rest.split()
            if not has_target:
                return True
        if re.match(r"^python3?\s+-m\s+unittest\s+discover\b", p):
            return True
    return False


def is_explore(name, a):
    if name == "read_file":
        return True
    if name == "run_command":
        return bool(READ_CMD.match((a or {}).get("command", "") or ""))
    return False


def load_run(path):
    steps = json.load(open(path, encoding="utf-8")).get("steps", [])
    calls = []  # dict(name,args,obs,time)
    prev = None
    for s in steps:
        el = (s.get("extra") or {}).get("elapsed_s")
        tcs = s.get("tool_calls") or []
        if s.get("source") == "user" and el is not None:
            prev = el
            continue
        if el is None:
            continue
        dt = max(0.0, el - prev) if prev is not None else 0.0
        prev = el
        obs = (s.get("observation") or {}).get("content")
        o = obs if isinstance(obs, str) else json.dumps(obs, default=str)
        for j, tc in enumerate(tcs):
            calls.append(dict(
                name=tc.get("function_name"), args=tc.get("arguments") or {},
                obs=o if len(tcs) == 1 else "", time=dt if j == 0 else 0.0))
    return calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--traces", nargs="*", default=[DEF_TRACES])
    ap.add_argument("--grades", nargs="*", default=[DEF_GRADES])
    ap.add_argument("--out")
    ap.add_argument("--label", default="v10 GPU traces")
    a = ap.parse_args()
    base = lambda g: g if os.path.isabs(g) else os.path.join(ROOT, g)
    tfiles = sorted({p for g in a.traces for p in glob.glob(base(g))})
    gfiles = sorted({p for g in a.grades for p in glob.glob(base(g))})
    # grade files are keyed by their folder name (results/compare_X/...), traces by data/compare_X_gpu/...
    # because the same task id occurs in several compare sets.
    resolved = {}
    for g in gfiles:
        key = os.path.basename(os.path.dirname(g))
        for line in open(g):
            if line.strip():
                r = json.loads(line)
                resolved[(key, r["instance_id"])] = bool(r.get("resolved"))
    gkeys = {k for k, _ in resolved}

    def rkey(path):
        m = re.search(r"(compare_[A-Za-z0-9]+)_gpu", path)
        k = m.group(1) if m else None
        if k in gkeys:
            return k
        return next(iter(gkeys)) if len(gkeys) == 1 else None

    runs = {}
    for p in tfiles:
        runs[p] = load_run(p)
    n_runs = len(runs)
    n_calls = sum(len(c) for c in runs.values())
    run_keys = [(rkey(p), re.sub(r"^trace_|\.json$", "", os.path.basename(p))) for p in runs]
    n_res = sum(resolved.get(k, False) for k in run_keys)
    n_graded = sum(k in resolved for k in run_keys)

    tot_time = sum(c["time"] for cs in runs.values() for c in cs)
    brk_n = 0; brk_t = 0.0; brk_tool = Counter(); brk_tool_t = defaultdict(float)
    tool_tot = Counter()
    # missing-arg stats
    miss = {"edit_file": [], "write_file": []}   # (missing_name, has_bt, has_bs)
    normal = {"edit_file": [], "write_file": []}
    viol = Counter(); vlist = defaultdict(list)
    for p, cs in runs.items():
        rid = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
        for c in cs:
            tool_tot[c["name"]] += 1
            if broken_args(c["args"]):
                brk_n += 1; brk_t += c["time"]; brk_tool[c["name"]] += 1; brk_tool_t[c["name"]] += c["time"]
            if c["name"] in EDIT:
                # real string values (json.dumps would count every newline escape as a backslash)
                vals = [v if isinstance(v, str) else json.dumps(v) for v in c["args"].values()]
                feats = (any("`" in v for v in vals), any("\\" in v for v in vals))
                m = MANDATORY.search(c["obs"] or "")
                (miss if m else normal)[c["name"]].append((m.group(1) if m else None, feats[0], feats[1]))
        names = [c["name"] for c in cs]
        flags = {
            "bare_pytest": any(c["name"] == "run_command" and is_bare_pytest(c["args"].get("command", "") or "") for c in cs),
            "outside_workspace": any(c["name"] in ("run_command", "read_file") and OUTSIDE.search(json.dumps(c["args"])) for c in cs),
            "graph_tool": any(n in GRAPH for n in names),
            "no_edit_by_12": not any(c["name"] in EDIT for c in cs[:12]),
            "explore_after_20": any(is_explore(c["name"], c["args"]) for c in cs[20:]),
            "calls_after_submit": ("submit_patch" in names and names.index("submit_patch") < len(names) - 1),
            "no_submit": "submit_patch" not in names,
        }
        for k, v in flags.items():
            if v:
                viol[k] += 1; vlist[k].append(rid)

    pct = lambda a_, b_: f"{100.0*a_/b_:.1f}%" if b_ else "n/a"
    out = []
    P = out.append
    P(f"# rule compliance: {a.label}")
    P(f"traces: {a.traces}  ({len(tfiles)} files)")
    P(f"runs {n_runs} | tool calls {n_calls} | resolved {n_res}/{n_graded} graded (grade files: {len(gfiles)})")
    P(f"total call time {tot_time:.1f}s (sum of step elapsed deltas)")
    P("")
    P("## broken-argument calls (backtick or 'start_line:' or ', end_line' in arguments JSON)")
    P(f"calls {brk_n} / {n_calls} ({pct(brk_n, n_calls)}) | time {brk_t:.1f}s = {pct(brk_t, tot_time)} of agent time")
    for t, n in brk_tool.most_common():
        P(f"  {t}: {n} calls (of {tool_tot[t]} {t} calls), {brk_tool_t[t]:.1f}s = {pct(brk_tool_t[t], tot_time)}")
    P("")
    P("## missing-required-argument rejections ('mandatory input parameters are not present')")
    for t in ("edit_file", "write_file"):
        ms, ns = miss[t], normal[t]
        P(f"{t}: rejected {len(ms)} | normal {len(ns)} | total {len(ms)+len(ns)}")
        if t == "write_file":
            fp = [x for x in ms if x[0] == "filepath"]
            P(f"  rejected with missing filepath: {len(fp)}")
            sel = fp
        else:
            sel = ms
            nm = Counter(x[0] for x in ms)
            P(f"  missing param breakdown: {dict(nm)}")
        P(f"  backtick in args: rejected {sum(x[1] for x in sel)}/{len(sel)} ({pct(sum(x[1] for x in sel), len(sel))})"
          f" | normal {sum(x[1] for x in ns)}/{len(ns)} ({pct(sum(x[1] for x in ns), len(ns))})")
        P(f"  backslash in args: rejected {sum(x[2] for x in sel)}/{len(sel)} ({pct(sum(x[2] for x in sel), len(sel))})"
          f" | normal {sum(x[2] for x in ns)}/{len(ns)} ({pct(sum(x[2] for x in ns), len(ns))})")
    P("")
    P(f"## rule violations (runs, of {n_runs})")
    labels = [("bare_pytest", "bare pytest / full sweep"), ("outside_workspace", "search outside /workspace"),
              ("graph_tool", "graph tool used"), ("no_edit_by_12", "no edit within first 12 calls"),
              ("explore_after_20", "exploring after call 20"), ("calls_after_submit", "tool calls after submit_patch"),
              ("no_submit", "ended without submit_patch")]
    for k, lab in labels:
        P(f"  {lab}: {viol[k]}/{n_runs}")
    P("")
    P("## tool call counts: " + json.dumps(dict(tool_tot.most_common())))
    text = "\n".join(out)
    print(text)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, "w").write(text + "\n")


if __name__ == "__main__":
    main()
