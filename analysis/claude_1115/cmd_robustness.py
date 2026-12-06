"""How reliably does the model type shell commands?  Looks at every run_command call in the single-agent GPU traces:
whether the call reached the shell at all, whether the shell reported a syntax error, and how that changes with the length
of the command and with constructs such as $(...), for-loops, quotes and backticks.
Run from the repo root:  python3 analysis/claude_1115/cmd_robustness.py . > analysis/claude_1115/cmd_robustness_out.txt
"""
import ast, collections, glob, json, re, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit")       # sub-agent bundles and the bundle that edits through the shell
SYN = re.compile(r"syntax error|unexpected EOF|unexpected end of file|unterminated|unexpected token|unmatched", re.I)
rows = []
for f in sorted(glob.glob(f"{ROOT}/data/compare_*_gpu/compare/*/traces/trace_*.json")):
    b = f.split("/traces/")[0].split("/")[-1]
    if b in SKIP: continue
    for s in json.load(open(f))["steps"]:
        if s["source"] != "agent": continue
        for c in s.get("tool_calls") or []:
            if c["function_name"] != "run_command": continue
            a = c.get("arguments") or {}
            cmd = a.get("command"); cmd = cmd if isinstance(cmd, str) else ""
            o = s.get("observation") or {}; content = o.get("content") if isinstance(o, dict) else ""
            try: d = json.loads(content) if isinstance(content, str) else {}
            except Exception: d = {}
            if not isinstance(d, dict): d = {}
            code = d.get("exit_code"); err = str(d.get("stderr", "")) + " " + str(d.get("error_message", ""))
            if d.get("details"):
                try:
                    dd = ast.literal_eval(d["details"]) if isinstance(d["details"], str) else d["details"]
                    if isinstance(dd, dict): code = dd.get("exit_code", code); err += " " + str(dd.get("stderr", ""))
                except Exception: err += " " + str(d["details"])
            try: code = int(code) if code is not None else None
            except Exception: code = None
            reached = "status" in d and d.get("error_type") not in ("BudgetExceeded",)
            rows.append(dict(cmd=cmd, n=len(cmd), reached=reached, budget=d.get("error_type") == "BudgetExceeded", status=d.get("status"), code=code,
                             syntax=bool(reached and code == 2 and SYN.search(err)) or bool(reached and SYN.search(err) and "bash" in err.lower()),
                             raw=content if isinstance(content, str) else ""))
R = [r for r in rows if not r["budget"]]
print(f"run_command calls in single-agent traces: {len(rows)} (refused for budget: {len(rows) - len(R)})")
rej = [r for r in R if not r["reached"]]
print(f"never reached the shell (the tool call itself was rejected): {len(rej)} of {len(R)} ({len(rej) / len(R):.1%}); of these with an empty or missing command argument: {sum(1 for r in rej if not r['cmd'])}")
ran = [r for r in R if r["reached"]]
syn = [r for r in ran if r["syntax"]]
print(f"reached the shell: {len(ran)}; shell syntax error: {len(syn)} ({len(syn) / len(ran):.1%})")
def line(name, g):
    if not g: print(f"  {name:46s} calls    0"); return
    a = [r for r in g if r["reached"]]
    print(f"  {name:46s} calls {len(g):4d} | rejected before the shell {len(g) - len(a):3d} ({(len(g) - len(a)) / len(g):.1%}) | syntax error {sum(r['syntax'] for r in a):3d} ({(sum(r['syntax'] for r in a) / len(a) if a else 0):.1%}) | exit 0 {sum(r['code'] == 0 for r in a) / max(1, len(a)):.0%}")
print("\nby length of the command")
for lo, hi in [(0, 60), (60, 120), (120, 200), (200, 400), (400, 10 ** 6)]:
    line(f"{lo}-{hi if hi < 10 ** 6 else '...'} characters", [r for r in R if lo <= r["n"] < hi])
print("\nby construct (single-line commands only; here-documents are counted separately)")
one = [r for r in R if "\n" not in r["cmd"]]
line("single line, any", one)
line("contains $( ... )", [r for r in one if "$(" in r["cmd"]])
line("contains for ... do ... done", [r for r in one if re.search(r"\bfor \w+ in .*;\s*do\b", r["cmd"])])
line("contains a single-quoted string", [r for r in one if re.search(r"'[^']*'", r["cmd"])])
line("3 or more pipes", [r for r in one if r["cmd"].count("|") >= 3])
line("contains a backtick", [r for r in one if "`" in r["cmd"]])
line("ends with a backtick", [r for r in one if r["cmd"].rstrip().endswith("`")])
line("odd number of backticks", [r for r in one if r["cmd"].count("`") % 2 == 1])
line("multi-line (here-document or script)", [r for r in R if "\n" in r["cmd"]])
print("\ncommands the prompt spells out (git grep -n ... | head -20)")
gg = [r for r in one if r["cmd"].startswith("git grep -n") and "head" in r["cmd"]]
line("git grep -n ... | head", gg)
print("\nlongest single-line pipelines that ran (length, exit code):", sorted(((r["n"], r["code"]) for r in one if r["reached"] and r["cmd"].count("|") >= 3), reverse=True)[:8])
print("examples of shell syntax errors (first 110 characters of the command):")
for r in syn[:8]: print("   ", repr(r["cmd"][:110]))
print("examples of calls rejected before the shell (first 90 characters of the command argument, tool message):")
for r in rej[:6]: print("   ", repr(r["cmd"][:90]), "|", repr(r["raw"][:90]))
