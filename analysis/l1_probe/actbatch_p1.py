"""actbatch_p1.py : P1 grep. Reads logs/actbatch_p1_<bundle>.run1.json (real compiled instruction = system message of request #0, and the harness
first user message) and reports (a) whether the new section is in the instruction verbatim, (b) the diff vs v10 instruction,
(c) lines in system+first-user text with budget/turn numbers or 'one ... per turn'-like wording.
usage: python3 analysis/l1_probe/actbatch_p1.py
"""
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SECTIONS = {"v31_act": "## Run It, Don't Simulate It", "v32_batch": "## Batch Independent Tool Calls"}
PAT = re.compile(r"(per turn|one tool|one call|one command|at a time|one at|single tool|each turn|every turn|only one|exactly one|\bturns?\b|\bbudget\b|tool calls?\b|\b\d+\b)", re.I)


def load(b):
    d = json.loads((HERE / "logs" / f"actbatch_p1_{b}.run1.json").read_text())
    msgs = d["requests"][0]["raw_messages"]
    txt = lambda m: m["content"] if isinstance(m["content"], str) else " ".join(x.get("text", "") for x in m["content"])   # noqa: E731
    system = "\n".join(txt(m) for m in msgs if m["role"] == "system")
    user = "\n".join(txt(m) for m in msgs if m["role"] == "user")
    return system, user


def main():
    base_sys, base_user = load("v10_temp10")
    print(f"v10 instruction: {len(base_sys)} chars, harness first user message: {len(base_user)} chars")
    for b, head in SECTIONS.items():
        s, u = load(b)
        file_sys = (ROOT / "submissions" / b / "prompts" / "system.md").read_text()
        sec = file_sys.split("## Core Objective")[1].split("## Workflow")[0]
        sec = "## Core Objective" + sec.split("\n\n", 1)[1] if False else None
        new_sec = file_sys[file_sys.index(head):file_sys.index("## Workflow")]
        print(f"\n=== {b}: instruction {len(s)} chars (+{len(s) - len(base_sys)} vs v10), first user message identical to v10: {u == base_user}")
        print(f"  new section verbatim in compiled instruction: {new_sec in s}  (section {len(new_sec)} chars, starts at char {s.find(head)})")
        d = [ln for ln in difflib.unified_diff(base_sys.splitlines(), s.splitlines(), lineterm="", n=0) if not ln.startswith(("---", "+++", "@@"))]
        print(f"  diff vs v10 instruction: {len(d)} lines, all additions: {all(x.startswith('+') for x in d)}")
        print("  lines in NEW section matching budget/turn/one-per-turn patterns:")
        for ln in new_sec.splitlines():
            if PAT.search(ln):
                print("    |", ln)
    print("\n=== existing wording (v10 instruction = same in v31/v32) that mentions turns/budget/one-at-a-time:")
    for ln in base_sys.splitlines():
        if re.search(r"(per turn|one tool|one call|at a time|each turn|single tool|\bturns?\b|tool calls?\b|budget)", ln, re.I):
            print("  S|", ln[:200])
    print("\n=== harness first user message (same for all 3 bundles) lines with the same patterns:")
    for ln in base_user.splitlines():
        if re.search(r"(per turn|one tool|one call|at a time|each turn|single tool|\bturns?\b|tool calls?\b|budget|parallel|multiple)", ln, re.I):
            print("  U|", ln[:220])
    print("\n=== harness first user message, last 1500 chars:")
    print(base_user[-1500:])


if __name__ == "__main__":
    main()
