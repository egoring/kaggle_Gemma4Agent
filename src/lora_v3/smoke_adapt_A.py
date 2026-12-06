#!/usr/bin/env python3
"""Smoke-only adapter: lora_external_A.jsonl (OpenAI-style messages) -> g4kit-convert-openhands output format
({instance_id, repo, issue, n_turns, messages}) for g4kit-render-distill. Smoke use only (card t_e2d1680d).
Assistant: content, reasoning (from reasoning_content), tool_calls with dict arguments; tool: tool_call_id, name, content."""
import json, re, sys
src, out = sys.argv[1], sys.argv[2]
n = 0
with open(src) as f, open(out, "w") as o:
    for line in f:
        r = json.loads(line)
        ms = r["messages"]
        user = next(m for m in ms if m["role"] == "user")["content"]
        m = re.search(r"Problem Statement:\n(.*?)\n\n## Task Budget", user, re.S)
        issue = m.group(1) if m else user
        names = {}
        conv = []
        for m in ms:
            if m["role"] in ("system", "user"):
                continue
            if m["role"] == "assistant":
                tcs = []
                for tc in m.get("tool_calls") or []:
                    fn = tc["function"]
                    args = fn["arguments"]
                    args = json.loads(args) if isinstance(args, str) else args
                    names[tc["id"]] = fn["name"]
                    tcs.append({"id": tc["id"], "type": "function", "function": {"name": fn["name"], "arguments": args}})
                d = {"role": "assistant", "content": m.get("content") or "", "tool_calls": tcs}
                if m.get("reasoning_content"):
                    d["reasoning"] = m["reasoning_content"]
                conv.append(d)
            elif m["role"] == "tool":
                conv.append({"role": "tool", "tool_call_id": m["tool_call_id"], "name": names.get(m["tool_call_id"], ""),
                             "content": m["content"]})
        o.write(json.dumps({"instance_id": r["instance"], "repo": r["repo"], "issue": issue,
                            "n_turns": sum(1 for c in conv if c["role"] == "assistant"), "messages": conv},
                           ensure_ascii=False) + "\n")
        n += 1
print("converted", n)
