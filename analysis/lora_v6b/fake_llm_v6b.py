"""Scripted OpenAI-compatible server for the LoRA v6-B probe (card t_8f650b51). Thin subclass of analysis/l1_probe/fake_llm.py
(that file is not modified): keeps the request JSON verbatim (raw=True) and additionally records the `model` field of every request.
Requests are attributed to `explore` / `patch` by a phrase in the system text (the real prompts carry no marker); `explore` is tested first
because the explore instruction also contains the patch/v10 opening sentence."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "l1_probe"))
from fake_llm import FakeLLM  # noqa: E402

DETECT = {
    "explore": "In this stage you only investigate",                 # only the explore instruction has this paragraph
    "patch": "You are an expert autonomous software engineer",       # v10 system.md opening sentence (patch instruction; also inside explore, hence 2nd)
}


class FakeLLMV6b(FakeLLM):
    def __init__(self, script):
        super().__init__(script, detect=DETECT, raw=True)

    def respond(self, body):
        resp = super().respond(body)
        # requests arrive one at a time (single task, sequential agents): log[-1] is the request just answered
        self.log[-1]["model"] = body.get("model")
        return resp
