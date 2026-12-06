"""actbatch_p4.py : render the P2/P3 request histories (parallel pair + 2 responses) with the Kaggle model's real chat template
(data/lora_p1/tok/serve_w4a16_ct/chat_template.jinja, via transformers AutoTokenizer) and, for contrast, the same calls issued one per turn.
Needs logs/actbatch_p2_parallel.run1.json, actbatch_p3_one_error.run1.json (run actbatch_probe.py all first).
usage (.venv_h0211/bin/python): analysis/l1_probe/actbatch_p4.py   -> prints; also writes logs/actbatch_p4_render.txt
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

from transformers import AutoTokenizer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TOK = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct"
tok = AutoTokenizer.from_pretrained(str(TOK))
tpl = (TOK / "chat_template.jinja").read_text(encoding="utf-8")
out = [f"template: {TOK / 'chat_template.jinja'} sha256 {hashlib.sha256(tpl.encode()).hexdigest()}", f"transformers AutoTokenizer, enable_thinking=True, add_generation_prompt=True", ""]


def render(msgs, tools):
    ms = copy.deepcopy(msgs)
    for m in ms:
        for tc in m.get("tool_calls") or []:
            tc["function"]["arguments"] = json.loads(tc["function"]["arguments"])
    return tok.apply_chat_template(ms, tools=tools, tokenize=False, add_generation_prompt=True, chat_template=tpl, enable_thinking=True)


def tail_after_user(txt):
    i = txt.find("<|turn>user")   # first user turn
    j = txt.find("<turn|>", i)
    return txt[j:] if j > 0 else txt


def sequential(msgs):
    """same calls, one per assistant turn (what v10 would send)"""
    res, i = [], 0
    while i < len(msgs):
        m = msgs[i]
        if m["role"] == "assistant" and len(m.get("tool_calls") or []) > 1:
            n = len(m["tool_calls"])
            for k, tc in enumerate(m["tool_calls"]):
                res.append({**m, "tool_calls": [tc]})
                res.append(msgs[i + 1 + k])
            i += 1 + n
        else:
            res.append(m)
            i += 1
    return res


for name in ("p2_parallel", "p3_one_error"):
    d = json.loads((HERE / "logs" / f"actbatch_{name}.run1.json").read_text())
    req = d["requests"][1]   # history right after the multi-call turn
    msgs = [m for m in req["raw_messages"] if m["role"] != "system"]
    sysm = [m for m in req["raw_messages"] if m["role"] == "system"]
    for label, ms in (("PARALLEL (2 calls in one assistant message, 2 tool messages)", msgs), ("SEQUENTIAL (same calls, one per assistant turn)", sequential(msgs))):
        txt = render(sysm + ms, req["raw_tools"])
        n_tok = len(tok(txt, add_special_tokens=False)["input_ids"])
        out += [f"===== {name} / {label}: {len(txt)} chars, {n_tok} tokens (system+tools prefix elided; shown from the end of the first user turn)", tail_after_user(txt), ""]
        if label.startswith("PARALLEL"):
            ids = tok(txt, add_special_tokens=False)["input_ids"]
            out += [f"----- {name} PARALLEL: tool_call openers in text = {txt.count('<|tool_call>')}, tool_response blocks = {txt.count('<|tool_response>')}, ends with: {txt[-60:]!r}", ""]
text = "\n".join(out)
(HERE / "logs" / "actbatch_p4_render.txt").write_text(text, encoding="utf-8")
print(text)
