"""Three checks behind the 2026-11-23 scan of papers and other communities.  Read-only.
Run from the repo root:
  python3 -I analysis/claude_1115/community_checks_1123.py . > analysis/claude_1115/community_checks_1123_out.txt
Needs numpy and jinja2 (both present in the device VM).

1) Hugging Face discussion 115 on google/gemma-4-31B-it: when an assistant message carries visible text together with a tool call,
   the chat template writes that text after the tool response and opens no new model turn.  Does our serving template do that
   (data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja, the file vLLM loads), and how often does the trigger occur in our GPU traces?
2) Does a call get slower as the prompt grows (is the prefix cache working)?  Seconds per call against prompt and completion tokens.
3) Solving a task several times and picking the right patch: the most it can add.  For independent attempts with a perfect selector,
   two attempts add sum p(1-p) over the tasks, which is the run-to-run variance of the solved count; N attempts add at most (N-1) times that.
"""
import collections, glob, json, math, sys
import numpy as np
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
FILES = sorted(glob.glob(f"{ROOT}/data/*_gpu/**/traces/trace_*.json", recursive=True))
MULTI = ("v28_reviewtool", "v58_coldedit", "v24_2bfit")
def tag(f): return f.split("/data/")[-1].split("/")[0], f.split("/traces/")[0].split("/")[-1], f.split("/trace_")[1][:-5]

print(f"traces: {len(FILES)}")
print("\n1) visible text in the same model reply as a tool call")
n_tc = 0; hits = []
for f in FILES:
    st = [s for s in json.load(open(f))["steps"] if s.get("source") == "agent"]
    for i, s in enumerate(st):
        if s.get("tool_calls"): n_tc += 1
        e = s.get("extra") or {}
        if e.get("event_type") != "text": continue
        ts = e.get("timestamp")
        near = [x for x in (st[i - 1] if i else None, st[i + 1] if i + 1 < len(st) else None) if x and abs(((x.get("extra") or {}).get("timestamp") or 0) - ts) < 1e-6 and x.get("tool_calls")]
        if near: hits.append((tag(f), (s.get("message") or "").lstrip()))
chan = [h for h in hits if h[1].startswith("<|channel>")]
print(f"   agent steps with a tool call: {n_tc}; replies that also carry visible text: {len(hits)} ({100 * len(hits) / n_tc:.2f}%), in {len(set(h[0] for h in hits))} of {len(FILES)} runs")
print(f"   of those, text that starts with the thought-channel marker: {len(chan)}; plain text: {len(hits) - len(chan)}")
from jinja2.sandbox import ImmutableSandboxedEnvironment
env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
tpl = env.from_string(open(f"{ROOT}/data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja").read())
tools = [{"type": "function", "function": {"name": "read_file", "description": "Read a file.", "parameters": {"type": "object", "properties": {"filepath": {"type": "string"}}, "required": ["filepath"]}}}]
def call(i, content): return {"role": "assistant", "content": content, "reasoning_content": f"THOUGHT_{i}", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "read_file", "arguments": {"filepath": f"f{i}.py"}}}]}
def result(i): return {"role": "tool", "tool_call_id": f"c{i}", "name": "read_file", "content": f"RESULT_{i}"}
for label, content in (("no visible text", ""), ("text that starts with the thought-channel marker", "<|channel>thought\nWait, one more idea."), ("plain visible text", "NOTE_BEFORE_CALL")):
    msgs = [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "TASK"}, call(1, content), result(1)]
    out = tpl.render(messages=msgs, tools=tools, add_generation_prompt=True, enable_thinking=True, bos_token="<bos>")
    tail = out[out.index("<|tool_call>"):].replace("\n", "\\n")
    order = "after the tool response" if "NOTE_BEFORE_CALL" in out and out.index("NOTE_BEFORE_CALL") > out.index("<tool_response|>") else ("absent" if "NOTE_BEFORE_CALL" not in out and "one more idea" not in out else "kept")
    print(f"   {label:48s} text in the next prompt: {order if content else 'none':24s} prompt ends with: ...{tail[-46:]}")

print("\n2) seconds per model call against prompt size (single-agent runs)")
rows = []
for f in FILES:
    exp, bundle, task = tag(f)
    if bundle in MULTI or "lorabench" in exp: continue
    prev_end = None
    for s in [x for x in json.load(open(f))["steps"] if x.get("source") == "agent"]:
        e = s.get("extra") or {}; m = s.get("metrics") or {}; ts = e.get("timestamp"); el = e.get("elapsed_s")
        if m.get("prompt_tokens") is not None and ts is not None:
            start = prev_end if prev_end is not None else (ts - el if el is not None else None)
            if start is not None and 0 < ts - start < 400: rows.append((ts - start, m["prompt_tokens"], m.get("completion_tokens") or 0, prev_end is None))
        o = s.get("observation"); oe = (o.get("extra") or {}) if isinstance(o, dict) else {}
        if oe.get("timestamp") is not None: prev_end = oe["timestamp"]
        elif s.get("tool_calls") and (s["tool_calls"][-1].get("extra") or {}).get("timestamp") is not None: prev_end = s["tool_calls"][-1]["extra"]["timestamp"]
A = np.array([r[:3] for r in rows], dtype=float); first = np.array([r[3] for r in rows])
for mask, label in ((~first, "calls after the first"), (first, "first call of a run")):
    y = A[mask, 0]; X = np.c_[np.ones(mask.sum()), A[mask, 1], A[mask, 2]]; c, *_ = np.linalg.lstsq(X, y, rcond=None)
    r2 = 1 - ((y - X @ c) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    print(f"   {label}: n {mask.sum()}; seconds = {c[0]:.2f} + {1000 * c[1]:.2f} ms x prompt tokens + {1000 * c[2]:.1f} ms x completion tokens (R2 {r2:.2f}); median {np.median(y):.1f} s, prompt {np.median(A[mask, 1]):.0f}, completion {np.median(A[mask, 2]):.0f} tokens")
print("   calls after the first with 50 to 150 completion tokens, median seconds by prompt size:")
for lo, hi in ((0, 4000), (4000, 6000), (6000, 8000), (8000, 10000), (10000, 12000), (12000, 14000), (14000, 40000)):
    m = (~first) & (A[:, 1] >= lo) & (A[:, 1] < hi) & (A[:, 2] >= 50) & (A[:, 2] <= 150)
    print(f"      prompt {lo:5d}-{hi:5d} tokens: n {m.sum():4d}, median {np.median(A[m, 0]):.1f} s")
later = A[~first]; print(f"   share of the model time of these calls that the completion tokens explain at 30 ms each: {100 * (0.030 * later[:, 2]).sum() / later[:, 0].sum():.0f}%")

print("\n3) several attempts per task with a perfect selector: the most it can add (tasks out of 58 per leaderboard run)")
for sd, src in ((0.73, "our 8-minute family, 16 leaderboard draws"), (0.94, "the wider family, 23 draws"), (1.5, "an SD another team reports for repeated draws")):
    v = sd * sd; print(f"   SD {sd:.2f} ({src}): variance {v:.2f}; 2 attempts at most +{v:.2f}, 3 attempts at most +{2 * v:.2f}, 5 attempts at most +{4 * v:.2f}")
print("   a forum report for the 4B model (10 identical runs of 114 local tasks): mean 12.90, SD 1.52, 26 solved in at least one of five runs;")
print(f"      variance per task there {1.52 ** 2 / 114:.4f}, ours {0.73 ** 2 / 58:.4f}")
