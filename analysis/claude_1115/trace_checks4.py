"""Backtick comparison restricted to 'fresh' write/edit calls (not a retry right after a rejected call), plus one chain shown step by step.
Run from the repo root:  python3 analysis/claude_1115/trace_checks4.py . > analysis/claude_1115/trace_checks4_out.txt
"""
import collections, glob, json, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
REQ = {"write_file": ("filepath", "content"), "edit_file": ("filepath", "old_string", "new_string")}
MULTI = ("v28_reviewtool", "v58_coldedit"); SKILL = ("v16_navskill", "v17_navskill2")
TAIL = re.compile(r"(.)\s*,\s*(filepath|old_string|new_string|content)\s*:\s*$", re.S)

def lost(c):
    a = c.get("arguments") or {}
    return not all(k in a for k in REQ[c["function_name"]])

def intended_has_backtick(c):
    for k, v in (c.get("arguments") or {}).items():
        if isinstance(v, str) and "`" in TAIL.sub("", v):
            return True
        if k not in REQ[c["function_name"]] and "`" in k:
            return True
    return False

tab = collections.Counter(); shown = False
for f in sorted(glob.glob(f"{ROOT}/data/*_gpu/**/traces/trace_*.json", recursive=True)):
    bundle = f.split("/traces/")[0].split("/")[-1]
    if bundle in MULTI or bundle in SKILL:
        continue
    st = json.load(open(f))["steps"]
    prev_lost = False; chain = []
    for s in st:
        if s["source"] != "agent":
            continue
        tcs = s.get("tool_calls") or []
        if len(tcs) != 1 or tcs[0]["function_name"] not in REQ:
            if len(chain) >= 5 and not shown:
                shown = True
                print(f"example chain: {f.split('/data/')[1]}")
                for sid, tool, tail in chain:
                    print(f"  step {sid:>3s} {tool}: surviving new_string/content ends with {tail!r}")
                print()
            chain = []
            continue
        c = tcs[0]; is_lost = lost(c)
        if not prev_lost:
            tab[(c["function_name"], intended_has_backtick(c), is_lost)] += 1
        if is_lost:
            v = (c.get("arguments") or {}).get("content" if c["function_name"] == "write_file" else "new_string") or ""
            chain.append((str(s["step_id"]), c["function_name"], v[-34:] if isinstance(v, str) else "?"))
        else:
            chain = []
        prev_lost = is_lost
print("fresh write/edit calls only (the previous write/edit call of the run was accepted, or there was none):")
for tool in ("edit_file", "write_file"):
    for bt in (True, False):
        n = tab[(tool, bt, True)] + tab[(tool, bt, False)]
        print(f"  {tool}: intended text {'has' if bt else 'has no'} backtick: {n} calls, rejected {tab[(tool, bt, True)]} ({tab[(tool, bt, True)] / max(1, n):.1%})")
allbt = sum(v for (t, bt, l), v in tab.items() if bt); allbt_l = sum(v for (t, bt, l), v in tab.items() if bt and l)
nobt = sum(v for (t, bt, l), v in tab.items() if not bt); nobt_l = sum(v for (t, bt, l), v in tab.items() if not bt and l)
print(f"  both tools: with backtick {allbt_l}/{allbt} = {allbt_l / max(1, allbt):.1%}; without {nobt_l}/{nobt} = {nobt_l / max(1, nobt):.1%}")
print(f"  share of fresh rejections whose intended text has no backtick: {nobt_l}/{nobt_l + allbt_l}")
