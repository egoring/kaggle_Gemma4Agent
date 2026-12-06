"""Render the serving snapshot's chat template with and without a harness nudge and see which thoughts survive.
Uses data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja (the template vLLM loads; the server log shows no --chat-template override).
Run from the repo root:  python3 analysis/claude_1115/template_nudge_demo.py . > analysis/claude_1115/template_nudge_demo_out.txt
"""
import sys
from jinja2.sandbox import ImmutableSandboxedEnvironment
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
src = open(f"{ROOT}/data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja").read()

def raise_exception(msg):
    raise RuntimeError(msg)

env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
env.globals["raise_exception"] = raise_exception
tpl = env.from_string(src)
tools = [{"type": "function", "function": {"name": "read_file", "description": "Read a file.",
          "parameters": {"type": "object", "properties": {"filepath": {"type": "string"}}, "required": ["filepath"]}}}]

def call(i, path):
    return {"role": "assistant", "content": "", "reasoning_content": f"THOUGHT_{i}: I should look at {path}.",
            "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "read_file", "arguments": {"filepath": path}}}]}

def result(i):
    return {"role": "tool", "tool_call_id": f"c{i}", "name": "read_file", "content": f"RESULT_{i}"}

base = [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "TASK"},
        call(1, "a.py"), result(1), call(2, "b.py"), result(2)]
slip = {"role": "assistant", "content": "", "reasoning_content": "THOUGHT_3: a turn that ended without a tool call"}
nudge = {"role": "user", "content": "Please continue your work using the available tools, or call submit_patch when you have completed and verified your changes."}
after = base + [slip, nudge, call(4, "c.py"), result(4)]

def render(msgs):
    return tpl.render(messages=msgs, tools=tools, add_generation_prompt=True, enable_thinking=True, bos_token="<bos>")

for name, msgs in (("before the nudge", base), ("after the nudge", after)):
    out = render(msgs)
    kept = [f"THOUGHT_{i}" for i in (1, 2, 3, 4) if f"THOUGHT_{i}" in out]
    calls = out.count("<|tool_call>call:read_file")
    print(f"{name}: prompt {len(out)} chars; tool calls rendered {calls}; thoughts present: {kept or 'none'}")
out = render(after)
i = out.find("Please continue")
print("\n--- rendered prompt around the nudge (after case) ---")
print(out[max(0, i - 420): i + 330])
