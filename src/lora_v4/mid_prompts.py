#!/usr/bin/env python3
"""mid_prompts.py — LoRA v4 mid-state eval prompts, fable 🔴1 fix (kanban t_cce6e649). CPU only.

v3 `restore_messages` put the trace's agent `message` into assistant `content`. In the v10 trace the model's thinking lives in `message`
(extra.event_type == 'thinking'), so the v3 prompts carried no `<|channel>thought` blocks (a 3 % token tolerance did not notice). Here:
  event_type == 'thinking'  -> reasoning_content = reasoning = message, content = ""   (the serve template draws it as <|channel>thought\\n..\\n<channel|> before the call)
  event_type 'final'/'text' -> content = message (final answer / raw text), no reasoning
  event_type None           -> content = "" (these steps have no message)
Same seed (20261106), same candidate rule as BLT.build_mid_prompts (steps before the first compaction, local render within 3 % of recorded prompt_tokens).
Eval set of v4 = the 50 `initial` prompts of v3 (data/lora_v3_kit_build/eval_prompts.jsonl) + these 30 mid prompts.

Run: .venv_h0211/bin/python src/lora_v4/mid_prompts.py     -> data/lora_v4_build/eval_prompts.jsonl, analysis/lora_v4/mid_report.json
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v3"))
import kit_build as KB  # noqa: E402

BLT = KB.BLT
TOK_PATH = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"
V3_EVAL = ROOT / "data" / "lora_v3_kit_build" / "eval_prompts.jsonl"
OUT = ROOT / "data" / "lora_v4_build" / "eval_prompts.jsonl"
REPORT = ROOT / "analysis" / "lora_v4" / "mid_report.json"
HEADK = "<|channel>thought\n"


def restore_messages_v4(trace_path, step_index):
    """replay_plan.restore_messages with the thinking text in reasoning_content/reasoning (content "") — see module docstring."""
    steps = json.load(open(trace_path, encoding="utf-8"))["steps"]
    msgs = []
    for s in steps[:step_index]:
        src = s.get("source")
        if src == "system":
            msgs.append({"role": "system", "content": s["message"]})
        elif src == "user":
            msgs.append({"role": "user", "content": s["message"]})
        elif src == "agent":
            tcs = s.get("tool_calls") or []
            et = (s.get("extra") or {}).get("event_type")
            text = s.get("message") or ""
            m = {"role": "assistant", "content": text}
            if et == "thinking":
                m = {"role": "assistant", "content": "", "reasoning_content": text, "reasoning": text}
            if tcs:
                m["tool_calls"] = [{"id": tc["tool_call_id"], "type": "function",
                                    "function": {"name": tc["function_name"], "arguments": json.dumps(tc.get("arguments") or {}, ensure_ascii=False)}} for tc in tcs]
            msgs.append(m)
            content = (s.get("observation") or {}).get("content")
            if tcs:
                content = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str)
                for j, tc in enumerate(tcs):
                    msgs.append({"role": "tool", "tool_call_id": tc["tool_call_id"], "content": content if j == 0 else ""})
    return msgs


def to_old_format(msgs: list[dict]) -> list[dict]:
    """The v3 shape of the same messages: thinking text back in `content`, no reasoning keys."""
    out = []
    for m in json.loads(json.dumps(msgs)):
        if m["role"] == "assistant" and m.get("reasoning_content") is not None:
            m["content"] = m.pop("reasoning_content")
            m.pop("reasoning", None)
        out.append(m)
    return out


def exact_render(msgs: list[dict], tools: list[dict], with_served_head: bool = False) -> str:
    """vLLM-faithful render (kit chat renderer, serve template, thinking on, generation prompt). The v10 harness prompt has NO `<|channel>thought\\n` head after a tool response
    (recorded prompt_tokens match the render without it: median delta 0); the kit's native served prefix does (with_served_head=True, reference only)."""
    text = KB.renderer().render(msgs, tools, add_generation_prompt=True, chat_template_kwargs={"enable_thinking": True})
    return text + (HEADK if with_served_head and msgs[-1]["role"] == "tool" else "")


def expected_channels(msgs: list[dict]) -> int:
    """Thinking-bearing assistant turns with a tool call after the last user message (what the serve template draws)."""
    last_user = max(i for i, m in enumerate(msgs) if m["role"] == "user")
    return sum(1 for i, m in enumerate(msgs) if i > last_user and m["role"] == "assistant" and m.get("tool_calls") and (m.get("reasoning") or m.get("reasoning_content")))


def event_type_census() -> dict:
    import glob
    c = Counter()
    for f in sorted(glob.glob(str(ROOT / "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json"))):
        for s in json.loads(Path(f).read_text(encoding="utf-8"))["steps"]:
            if s.get("source") == "agent":
                c[f"{(s.get('extra') or {}).get('event_type')}|msg={bool(s.get('message'))}|calls={bool(s.get('tool_calls'))}"] += 1
    return dict(sorted(c.items()))


def dstats(xs: list[int]) -> dict:
    return {"min": min(xs), "median": statistics.median(xs), "max": max(xs), "mean": round(statistics.mean(xs), 2), "n": len(xs)}


def build() -> dict:
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(TOK_PATH))
    assets = BLT.load_v10_assets(KB.V3_ASSETS_DIR)
    tools = assets["tools"]
    mid, info = BLT.build_mid_prompts(tok, assets, restore_fn=restore_messages_v4)
    enc = lambda t: len(tok.encode(t, add_special_tokens=False).ids)  # noqa: E731
    rows = []
    for p in mid:
        msgs = p["prompt_messages"]
        new_txt, old_txt = exact_render(msgs, tools), exact_render(to_old_format(msgs), tools)
        rec = p["recorded_prompt_tokens"]
        rows.append({"id": p["id"], "n_msgs": len(msgs), "channels": new_txt.count("<channel|>"),    # drawn blocks = closers (a trace thought can contain a literal `<|channel>` opener)
                     "channel_openers": new_txt.count("<|channel>"),
                     "expected_channels": expected_channels(msgs), "recorded": rec, "delta_new": enc(new_txt) - rec, "delta_old": enc(old_txt) - rec,
                     "delta_new_with_served_head": enc(exact_render(msgs, tools, True)) - rec, "old_channels": old_txt.count("<|channel>")})
    # old v3 file: does its mid render carry any `<|channel>`?
    old_mid = [json.loads(l) for l in V3_EVAL.read_text().splitlines() if l.strip()]
    old_mid = [r for r in old_mid if r["kind"] == "mid"]
    old_ch = [exact_render(r["prompt_messages"], tools).count("<|channel>") for r in old_mid]
    old_delta = [enc(exact_render(r["prompt_messages"], tools)) - r["recorded_prompt_tokens"] for r in old_mid]
    rep = {"mid_info": info, "n_mid": len(mid), "event_type_census_agent_steps": event_type_census(),
           "channels_equal_expected": sum(r["channels"] == r["expected_channels"] for r in rows), "rows": rows,
           "delta_new": dstats([r["delta_new"] for r in rows]), "delta_old_same_steps": dstats([r["delta_old"] for r in rows]),
           "abs_delta_median_new": statistics.median(abs(r["delta_new"]) for r in rows), "abs_delta_median_old_same_steps": statistics.median(abs(r["delta_old"]) for r in rows),
           "old_format_channels_same_steps": sum(r["old_channels"] for r in rows),
           "v3_file_mid": {"n": len(old_mid), "channel_blocks_total": sum(old_ch), "prompts_with_channel": sum(c > 0 for c in old_ch), "delta_vs_recorded": dstats(old_delta),
                           "abs_delta_median": statistics.median(abs(d) for d in old_delta)},
           "delta_definition": "tokens(exact vLLM-faithful render of the prompt messages + generation prompt) - recorded prompt_tokens of the trace step; no '<|channel>thought' head is added (recorded counts match without it)"}
    rep["delta_new_with_served_head"] = dstats([r["delta_new_with_served_head"] for r in rows])
    rep["prompts_with_literal_channel_opener_in_thought"] = [r["id"] for r in rows if r["channel_openers"] != r["channels"]]
    rep["head_tokens"] = enc(HEADK)
    # eval set: v3 initial 50 + v4 mid 30
    init = [json.loads(l) for l in V3_EVAL.read_text().splitlines() if l.strip()]
    init = [r for r in init if r["kind"] == "initial"]
    prompts = init + [{k: v for k, v in p.items()} for p in mid]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for r in prompts:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    rep["eval_prompts"] = {"path": str(OUT.relative_to(ROOT)), "n_initial": len(init), "n_mid": len(mid), "sha256": KB.sha256_file(OUT)}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = build()
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}, indent=1, ensure_ascii=False)[:5000])
    bad = [x["id"] for x in r["rows"] if x["channels"] != x["expected_channels"]]
    print("channel mismatches:", bad)
