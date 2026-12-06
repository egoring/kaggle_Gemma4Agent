"""Follow-ups to trace_checks.py: cost of argument-loss failures, retries, where the closing backtick comes from.
Run from the repo root:  python3 analysis/claude_1115/trace_checks2.py . > analysis/claude_1115/trace_checks2_out.txt
"""
import collections, glob, json, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
FILES = sorted(glob.glob(f"{ROOT}/data/*_gpu/**/traces/trace_*.json", recursive=True))
MULTI = ("v28_reviewtool", "v58_coldedit"); SKILL = ("v16_navskill", "v17_navskill2")
REQ = {"write_file": ("filepath", "content"), "edit_file": ("filepath", "old_string", "new_string")}
TAIL = re.compile(r"(.)\s*,\s*(filepath|old_string|new_string|content)\s*:\s*$", re.S)

def obs(step):
    o = step.get("observation")
    c = o.get("content") if isinstance(o, dict) else None
    try:
        return json.loads(c) if isinstance(c, str) else (c or {})
    except Exception:
        return {"raw": str(c)}

def lost(call):
    req = REQ.get(call["function_name"])
    return bool(req) and not all(k in (call.get("arguments") or {}) for k in req)

rows = []           # per failing/succeeding edit step
budget_checks = []  # (calls counted incl. rejected, calls counted excl. rejected, used reported)
per_run = []
for f in FILES:
    bundle = f.split("/traces/")[0].split("/")[-1]
    if bundle in MULTI or bundle in SKILL:
        continue
    st = json.load(open(f))["steps"]
    agent = [s for s in st if s["source"] == "agent"]
    t_prev = None; n_all = 0; n_ok = 0; lost_time = 0.0; lost_n = 0; lost_ct = 0; total_ct = 0
    start = st[1]["extra"]["elapsed_s"] if len(st) > 1 else 0.0
    t_prev = start
    seq = []
    for s in agent:
        el = (s.get("extra") or {}).get("elapsed_s")
        dur = (el - t_prev) if (el is not None and t_prev is not None) else 0.0
        if el is not None:
            t_prev = el
        ct = (s.get("metrics") or {}).get("completion_tokens") or 0
        total_ct += ct
        tcs = s.get("tool_calls") or []
        if len(tcs) != 1:
            seq.append(None); continue
        c = tcs[0]; name = c["function_name"]
        is_lost = lost(c)
        n_all += 1; n_ok += (not is_lost)
        o = obs(s)
        bw = o.get("budget_warning") if isinstance(o, dict) else None
        if bw:
            m = re.search(r"\((\d+)/(\d+) used\)", bw)
            if m:
                budget_checks.append((n_all, n_ok, int(m.group(1))))
        if name in REQ:
            args = c.get("arguments") or {}
            long_key = "content" if name == "write_file" else "new_string"
            v = args.get(long_key) if isinstance(args.get(long_key), str) else ""
            m = TAIL.search(v) if is_lost else None
            closer = m.group(1) if m else None
            intended = TAIL.sub("", v) if is_lost else v
            think = s.get("message") or ""
            tail15 = intended.rstrip()[-15:]
            in_think_bt = bool(tail15) and (tail15 + "`" in think or tail15 + "\n`" in think or tail15 + "\n```" in think)
            in_think = bool(tail15) and tail15 in think
            rows.append(dict(tool=name, lost=is_lost, closer=closer, dur=dur, ct=ct, fence="```" in think,
                             think_len=len(think), tail_in_think=in_think, tail_bt_in_think=in_think_bt,
                             n_lines=intended.count("\n") + 1, chars=len(intended), bundle=bundle))
            seq.append((name, is_lost))
            if is_lost:
                lost_time += dur; lost_n += 1; lost_ct += ct
        else:
            seq.append((name, False))
    total = (agent[-1]["extra"]["elapsed_s"] - start) if agent else 0.0
    per_run.append(dict(total=total, lost_time=lost_time, lost_n=lost_n, lost_ct=lost_ct, total_ct=total_ct, seq=seq))

print(f"single-agent runs: {len(per_run)}")
print("\n== does a rejected (argument-loss) call consume the tool budget? ==")
agree_all = sum(a == u for a, o, u in budget_checks); agree_ok = sum(o == u for a, o, u in budget_checks)
both = sum(a == o for a, o, u in budget_checks)
print(f"budget warnings checked: {len(budget_checks)}; 'used' equals calls incl. rejected: {agree_all}; equals calls excl. rejected: {agree_ok}; (runs where the two counts coincide: {both})")
disc = [(a, o, u) for a, o, u in budget_checks if a != o]
print(f"warnings where the two counts differ: {len(disc)}; of these used==incl: {sum(a == u for a, o, u in disc)}, used==excl: {sum(o == u for a, o, u in disc)}")

print("\n== time and tokens spent on argument-loss failures ==")
T = sum(r["total"] for r in per_run); L = sum(r["lost_time"] for r in per_run)
CT = sum(r["total_ct"] for r in per_run); LCT = sum(r["lost_ct"] for r in per_run)
print(f"agent time total {T:.0f}s, in rejected write/edit steps {L:.0f}s ({L / T:.1%}); completion tokens {CT} total, {LCT} in rejected steps ({LCT / CT:.1%})")
print(f"runs with >=1 rejected call: {sum(r['lost_n'] > 0 for r in per_run)}/{len(per_run)}; rejected calls per run: mean {sum(r['lost_n'] for r in per_run) / len(per_run):.2f}, max {max(r['lost_n'] for r in per_run)}")
ds = sorted(r["dur"] for r in rows if r["lost"]); ok = sorted(r["dur"] for r in rows if not r["lost"])
med = lambda x: x[len(x) // 2] if x else float("nan")
print(f"step duration, rejected: median {med(ds):.1f}s mean {sum(ds) / max(1, len(ds)):.1f}s (n={len(ds)}); accepted write/edit: median {med(ok):.1f}s mean {sum(ok) / max(1, len(ok)):.1f}s (n={len(ok)})")

print("\n== what happens right after a rejected call ==")
nxt = collections.Counter(); chain = collections.Counter()
for r in per_run:
    seq = r["seq"]; i = 0
    while i < len(seq):
        if seq[i] and seq[i][1]:
            j = i
            while j < len(seq) and seq[j] and seq[j][1]:
                j += 1
            chain[j - i] += 1
            after = seq[j] if j < len(seq) else "END"
            if after == "END": nxt["run ended"] += 1
            elif after is None: nxt["no/multi tool call"] += 1
            elif after[0] in REQ: nxt[f"{after[0]} accepted"] += 1
            else: nxt[f"switched to {after[0]}"] += 1
            i = j
        else:
            i += 1
print("length of consecutive rejected-call chains:", dict(sorted(chain.items())))
print("first step after a chain:", dict(nxt.most_common()))

print("\n== where does the closing backtick come from? (rejected calls) ==")
for tool in ("edit_file", "write_file"):
    R = [r for r in rows if r["tool"] == tool]
    lostR = [r for r in R if r["lost"]]; okR = [r for r in R if not r["lost"]]
    print(f"{tool}: rejected {len(lostR)}, accepted {len(okR)}")
    for name, grp in (("rejected", lostR), ("accepted", okR)):
        if not grp: continue
        n = len(grp)
        print(f"  {name}: thought has a ``` fence {sum(r['fence'] for r in grp) / n:.0%}; "
              f"tail of the string appears in the thought {sum(r['tail_in_think'] for r in grp) / n:.0%}; "
              f"...followed by a backtick there {sum(r['tail_bt_in_think'] for r in grp) / n:.0%}; "
              f"median string {med(sorted(r['chars'] for r in grp))} chars / {med(sorted(r['n_lines'] for r in grp))} lines; median thought {med(sorted(r['think_len'] for r in grp))} chars")
    bt = [r for r in lostR if r["closer"] == "`"]
    print(f"  rejected and closed by a backtick: {len(bt)}; of these the same tail+backtick is in the thought: {sum(r['tail_bt_in_think'] for r in bt)}")
    # failure rate by whether the thought drafted the code in a fence
    for fence in (True, False):
        g = [r for r in R if r["fence"] == fence]
        print(f"  thought {'with' if fence else 'without'} a ``` fence: {len(g)} calls, rejected {sum(r['lost'] for r in g)} ({sum(r['lost'] for r in g) / max(1, len(g)):.1%})")
    for lo, hi in ((0, 200), (200, 600), (600, 1500), (1500, 10**9)):
        g = [r for r in R if lo <= r["chars"] < hi]
        print(f"  string length {lo}-{hi if hi < 10**9 else 'inf'} chars: {len(g)} calls, rejected {sum(r['lost'] for r in g)} ({sum(r['lost'] for r in g) / max(1, len(g)):.1%})")
print("\n== rejection rate by bundle (edit_file + write_file) ==")
bb = collections.defaultdict(lambda: [0, 0])
for r in rows:
    bb[r["bundle"]][0] += 1; bb[r["bundle"]][1] += r["lost"]
for b, (n, k) in sorted(bb.items()):
    print(f"  {b:18s} {k:3d}/{n:3d} = {k / n:.1%}")
