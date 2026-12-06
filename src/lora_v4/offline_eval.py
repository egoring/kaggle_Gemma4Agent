"""LoRA v4 offline checks (v3 offline_eval.py + two changes, kanban t_cce6e649). Pure python; embedded verbatim in the kernel.
Changes vs v3: (1) has_thinking = len(reasoning.strip()) > 0 (v3: think_tokens > 0, i.e. whitespace-only counted); (2) every score carries `non_english` (text-only response with CJK/kana/hangul/cyrillic/arabic).
The v4 verdict (G1, G2/G5 per kind, G6, time, behaviour) lives in verify_summary.py; the compare() below is the v3 pooled version, kept for reference only.

Original v3 header:

Evaluation records (data/lora_v3/eval_prompts.jsonl, one per line):
  {"id", "kind": "initial"|"preedit"|"mid", "prompt_messages": [...OpenAI messages incl. system...], "gold_file"?: path}
  initial : first-state prompt (system + user) of an eval pair                      -> G1, G2  (design input (i))
  mid     : mid-state prompt cut from a real v10 GPU trace (public task, eval only)  -> G1, G2  (design input (ii))
  preedit : eval pair state right before the gold first edit_file                    -> G3 only (reference metric)
Sampling = the v10 request (temperature 1.0, top_p 0.95, thinking_token_budget 4096, enable_thinking True), base and lora on the SAME server.

Pre-registered rules (fixed before any result; design_stage1.md):
  G1  tool-call parse success on initial+mid     : lora >= base - 2 pp
  G2  responses that contain a thinking channel   : lora >= base - 5 pp ; median thinking tokens ratio lora/base in [0.7, 1.3]
  G3  (preedit) first edit target file == gold file : reference only (lora - base)
  G4  decode seconds per output token ratio lora/base : reference only (expected ~1.12)
  G5  median completion tokens per response (initial+mid), lora / base : <= 1.15   (reviewer addition 3, 2026-11-06, before results)
  stage 1 PASS iff G1, G2 and G5 pass, otherwise FAIL.
"""
from __future__ import annotations

import json
import re
import statistics
from typing import Any

KNOWN_TOOLS = {"run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch",
               "get_code_neighbors", "search_similar_code", "get_code_subgraph"}
G1_MARGIN_PP = 2.0
G2_RATE_MARGIN_PP = 5.0
G2_RATIO_RANGE = (0.7, 1.3)
G5_MAX_RATIO = 1.15
NON_EN_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f\u0400-\u04ff\u0600-\u06ff]")


def to_openai_messages(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        m = json.loads(json.dumps(m))
        for c in m.get("tool_calls", []) or []:
            if not isinstance(c["function"]["arguments"], str):
                c["function"]["arguments"] = json.dumps(c["function"]["arguments"], ensure_ascii=False)
        if m["role"] == "assistant" and m.get("content") is None:
            m["content"] = ""
        out.append(m)
    return out


def build_payload(model: str, rec: dict, tools: list[dict], sampling: dict) -> dict:
    """Chat request identical to the v10 request (data/lora_v3/v10_request.json) except messages/model."""
    p = {k: v for k, v in sampling.items()}
    p.update({"model": model, "messages": to_openai_messages(rec["prompt_messages"]), "tools": tools, "tool_choice": "auto"})
    return p


def parse_choice(choice: dict) -> dict[str, Any]:
    msg = choice.get("message") or {}
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    calls, bad = [], []
    for c in msg.get("tool_calls") or []:
        fn = c.get("function") or {}
        name, a = fn.get("name"), fn.get("arguments")
        try:
            args = json.loads(a) if isinstance(a, str) else a
        except Exception:
            args = None
        ok = name in KNOWN_TOOLS and isinstance(args, dict)
        calls.append({"name": name, "args": args if isinstance(args, dict) else None, "ok": ok})
        if not ok:
            bad.append(name)
    reason = None
    if not calls:
        reason = "no_tool_call"
    elif bad:
        reason = f"bad_call:{bad[:2]}"
    elif "<|tool_call>" in content:
        reason = "unparsed_tool_call_text"
    return {"calls": calls, "content": content, "reasoning": reasoning, "finish": choice.get("finish_reason"),
            "parse_ok": reason is None, "reason": reason}


def first_edit_file(parsed: dict) -> str | None:
    for c in parsed["calls"]:
        if c["ok"] and c["name"] in ("edit_file", "write_file") and c["args"]:
            return c["args"].get("filepath")
    return None


def score(rec: dict, parsed: dict, think_tokens: int, completion_tokens: int = 0) -> dict[str, Any]:
    out = {"id": rec["id"], "kind": rec["kind"], "parse_ok": parsed["parse_ok"], "reason": parsed["reason"], "finish": parsed["finish"],
           "has_thinking": len((parsed.get("reasoning") or "").strip()) > 0,
           "non_english": (not parsed["calls"]) and bool(NON_EN_RE.search(parsed.get("content") or "")), "think_tokens": think_tokens, "completion_tokens": completion_tokens, "n_calls": len(parsed["calls"]),
           "first_call": parsed["calls"][0]["name"] if parsed["calls"] else None}
    if rec["kind"] == "preedit":
        fp = first_edit_file(parsed)
        out["edit_file"] = fp
        out["edit_matches_gold"] = bool(fp and fp == rec.get("gold_file"))
    return out


def _pct(xs: list[bool]) -> float | None:
    return round(100 * sum(xs) / len(xs), 2) if xs else None


def _count(xs):
    out: dict[str, int] = {}
    for x in xs:
        out[str(x)] = out.get(str(x), 0) + 1
    return out


def aggregate_arm(scores: list[dict]) -> dict[str, Any]:
    g12 = [s for s in scores if s["kind"] in ("initial", "mid")]
    pre = [s for s in scores if s["kind"] == "preedit"]
    think = [s["think_tokens"] for s in g12 if s["has_thinking"]]
    return {"n_g12": len(g12), "g1_parse_ok_pct": _pct([s["parse_ok"] for s in g12]),
            "g2_has_thinking_pct": _pct([s["has_thinking"] for s in g12]),
            "g2_think_tokens_median": statistics.median(think) if think else None,
            "g5_completion_tokens_median": statistics.median([s["completion_tokens"] for s in g12]) if g12 else None,
            "n_preedit": len(pre), "g3_edit_matches_gold_pct": _pct([s["edit_matches_gold"] for s in pre]),
            "g3_first_edit_is_edit_pct": _pct([bool(s.get("edit_file")) for s in pre]),
            "finish_counts": _count([s["finish"] for s in scores]), "parse_fail_reasons": _count([s["reason"] for s in scores if s["reason"]])}


def compare(base: dict, lora: dict, decode_ratio: float | None = None) -> dict[str, Any]:
    d1 = None if base["g1_parse_ok_pct"] is None else round(lora["g1_parse_ok_pct"] - base["g1_parse_ok_pct"], 2)
    g1 = d1 is not None and d1 >= -G1_MARGIN_PP
    d2 = None if base["g2_has_thinking_pct"] is None else round(lora["g2_has_thinking_pct"] - base["g2_has_thinking_pct"], 2)
    bm, lm = base["g2_think_tokens_median"], lora["g2_think_tokens_median"]
    ratio = None if not bm or lm is None else round(lm / bm, 3)
    g2_rate = d2 is not None and d2 >= -G2_RATE_MARGIN_PP
    g2_ratio = ratio is not None and G2_RATIO_RANGE[0] <= ratio <= G2_RATIO_RANGE[1]
    g3 = None
    if base["g3_edit_matches_gold_pct"] is not None and lora["g3_edit_matches_gold_pct"] is not None:
        g3 = round(lora["g3_edit_matches_gold_pct"] - base["g3_edit_matches_gold_pct"], 2)
    g2 = g2_rate and g2_ratio
    cb, cl = base.get("g5_completion_tokens_median"), lora.get("g5_completion_tokens_median")
    g5r = None if not cb or cl is None else round(cl / cb, 3)
    g5 = g5r is not None and g5r <= G5_MAX_RATIO
    return {"G1": {"diff_pp": d1, "rule": f">= -{G1_MARGIN_PP}pp", "pass": bool(g1)},
            "G2": {"has_thinking_diff_pp": d2, "think_median_ratio": ratio, "rate_pass": bool(g2_rate), "ratio_pass": bool(g2_ratio), "pass": bool(g2),
                   "rule": f"rate >= -{G2_RATE_MARGIN_PP}pp and ratio in {list(G2_RATIO_RANGE)}"},
            "G3_reference": {"lora_minus_base_pp": g3}, "G4_reference": {"decode_s_per_token_ratio": decode_ratio, "expected": 1.12},
            "G5": {"completion_median_ratio": g5r, "rule": f"<= {G5_MAX_RATIO}", "pass": bool(g5)},
            "stage1": "PASS -> design stage 2" if (g1 and g2 and g5) else "FAIL -> LoRA v3 ends"}
