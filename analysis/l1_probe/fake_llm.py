"""Scripted OpenAI-compatible chat server (stdlib only). Behaviour check only, no real model.

Each request is attributed to an agent through a "[AGENT:<name>]" marker in the system
message; requests with no marker (e.g. the ADK compaction summarizer) are answered with
a fixed summary. Script steps are consumed per agent in order:
  ("text", s) | ("tool", name, args_dict) | ("empty",)
Optional 4th element of a step: prompt_tokens override (usage reported to ADK).
"""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MARK = re.compile(r"\[AGENT:(\w+)\]")


def _msg_text(m):
    c = m.get("content")
    if isinstance(c, list):
        c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c or ""


def summarize_msg(m):
    role = m.get("role")
    if m.get("tool_calls"):
        names = ",".join(t["function"]["name"] for t in m["tool_calls"])
        return f"{role}:tool_calls[{names}]"
    if role == "tool":
        return f"tool:{_msg_text(m)[:90]}"
    return f"{role}:{_msg_text(m)[:90]}"


class FakeLLM:
    def __init__(self, script: dict[str, list], detect: dict[str, str] | None = None, raw: bool = False):
        self.detect = detect
        self.raw = raw
        self.script = {k: list(v) for k, v in script.items()}
        self.cursor: dict[str, int] = {}
        self.log: list[dict] = []
        self.lock = threading.Lock()
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                resp = outer.respond(body)
                code = 200
                if isinstance(resp, tuple):
                    code, resp = resp
                data = json.dumps(resp).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return f"http://127.0.0.1:{self.port}/v1"

    def stop(self):
        self.httpd.shutdown()

    def respond(self, body):
        msgs = body.get("messages", [])
        sys_txt = "\n".join(_msg_text(m) for m in msgs if m.get("role") == "system")
        mk = MARK.search(sys_txt)
        agent = mk.group(1) if mk else "_other"
        if not mk and self.detect:  # v28 probes: real prompts carry no marker -> attribute by a phrase in the system text
            for name, phrase in self.detect.items():
                if phrase in sys_txt:
                    agent = name
                    break
        tools = [t["function"]["name"] for t in body.get("tools", []) or []]
        with self.lock:
            idx = self.cursor.get(agent, 0)
            self.cursor[agent] = idx + 1
            steps = self.script.get(agent, [])
            step = steps[idx] if idx < len(steps) else ("text", f"(default end for {agent})")
            if agent == "_other":
                step = ("text", "SUMMARY-OF-EVENTS")
            self.log.append({
                "n": len(self.log), "agent": agent, "agent_call_idx": idx,
                "system_first500": sys_txt[:500], "system_len": len(sys_txt), "system_last300": sys_txt[-300:], "system_full": sys_txt,
                "tools_offered": tools,
                "first_user_has_submit_instr": "Call submit_patch only after" in " ".join(_msg_text(m) for m in msgs if m.get("role") == "user")[:20000],
                "first_user_has_budget_section": "## Task Budget" in " ".join(_msg_text(m) for m in msgs if m.get("role") == "user")[:20000],
                "messages": [summarize_msg(m) for m in msgs if m.get("role") != "system"],
                "msg_lens": [len(_msg_text(m)) for m in msgs if m.get("role") != "system"],
                "step": [str(x) for x in step[:3]],
            })
            if self.detect:  # only for v28 probes (keeps older scenario fingerprints unchanged)
                self.log[-1]["tool_msgs_full"] = [_msg_text(m) for m in msgs if m.get("role") == "tool"]
                self.log[-1]["tool_calls_in_history"] = sum(len(m.get("tool_calls") or []) for m in msgs)
        if self.raw:   # actbatch probes only: keep the request JSON (messages as sent by the harness/LiteLLM) verbatim
            self.log[-1]["raw_messages"] = msgs
            self.log[-1]["raw_tools"] = body.get("tools")
        if step[0] == "http400":
            return 400, {"error": {"message": "This model's maximum context length is 32768 tokens. However, you requested 40000 tokens (EMULATED vLLM-style 400)", "type": "BadRequestError", "param": None, "code": 400}}
        ptoks = step[3] if len(step) > 3 else 100
        message = {"role": "assistant", "content": None}
        finish = "stop"
        if step[0] == "text":
            message["content"] = step[1]
        elif step[0] == "empty":
            message["content"] = ""
        elif step[0] == "tools":   # actbatch probes: several tool calls in ONE response; step[1] = [(name, args), ...]
            message["tool_calls"] = [{
                "id": f"call_{len(self.log)}_{i}", "type": "function",
                "function": {"name": nm, "arguments": json.dumps(ar)},
            } for i, (nm, ar) in enumerate(step[1])]
            finish = "tool_calls"
        elif step[0] == "tool":
            message["tool_calls"] = [{
                "id": f"call_{len(self.log)}", "type": "function",
                "function": {"name": step[1], "arguments": json.dumps(step[2])},
            }]
            finish = "tool_calls"
        return {
            "id": "fake", "object": "chat.completion", "created": 0, "model": "fake",
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": ptoks, "completion_tokens": 5, "total_tokens": ptoks + 5},
        }
