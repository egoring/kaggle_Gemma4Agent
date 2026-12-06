"""Request analysis used by probe_run.py (while recording) and judge.py (while judging); unit-tested in tests/lora_v6b/.
Works on the OpenAI-style `messages` list the fake server recorded verbatim (as sent by LiteLLM)."""
from __future__ import annotations

import json
import re
from collections import Counter

FOR_CONTEXT = "For context:"


def msg_text(m: dict) -> str:
    c = m.get("content")
    if isinstance(c, list):
        c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c or ""


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def analyze(messages: list[dict], problem: str | None = None, explore_final: str | None = None) -> dict:
    """Counts for one request.
    n_assistant_tool_calls : tool_calls entries inside assistant messages (native function-calling format)
    n_tool_msgs            : role=tool messages (native tool results)
    n_for_context          : occurrences of 'For context:' in non-system messages (ADK's re-writing of another agent's events into user text)
    n_for_context_system   : same string inside the system message(s) (should be 0)
    """
    roles = Counter(m.get("role") for m in messages)
    non_sys = [m for m in messages if m.get("role") != "system"]
    sys_txt = "\n".join(msg_text(m) for m in messages if m.get("role") == "system")
    body_txt = "\n".join(msg_text(m) for m in non_sys)
    all_txt = sys_txt + "\n" + body_txt
    calls = [tc for m in messages if m.get("role") == "assistant" for tc in (m.get("tool_calls") or [])]
    names = [(tc.get("function") or {}).get("name") for tc in calls]
    out = {
        "n_messages": len(messages),
        "roles": dict(roles),
        "n_assistant_tool_calls": len(calls),
        "tool_call_names": dict(Counter(names)),
        "n_tool_msgs": roles.get("tool", 0),
        "n_for_context": body_txt.count(FOR_CONTEXT),
        "n_for_context_system": sys_txt.count(FOR_CONTEXT),
        "n_user_msgs": roles.get("user", 0),
        "system_len": len(sys_txt),
        "n_budget_exceeded_in_tool_msgs": sum(1 for m in messages if m.get("role") == "tool" and "BudgetExceeded" in msg_text(m)),
        "n_error_tool_msgs": sum(1 for m in messages if m.get("role") == "tool" and _is_error(msg_text(m))),
    }
    if problem is not None:
        out["has_problem_full"] = problem in all_txt
        out["has_problem_norm"] = norm(problem) in norm(all_txt)
        out["has_problem_in_system"] = norm(problem) in norm(sys_txt)
        out["has_problem_in_messages"] = norm(problem) in norm(body_txt)
    if explore_final is not None:
        out["has_explore_final"] = explore_final in all_txt
        out["has_explore_final_in_system"] = explore_final in sys_txt
        out["has_explore_final_in_messages"] = explore_final in body_txt
    return out


def _is_error(t: str) -> bool:
    try:
        d = json.loads(t)
    except Exception:  # noqa: BLE001
        return False
    return isinstance(d, dict) and (d.get("status") == "error" or "error_type" in d or "error" in d)
