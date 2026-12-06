#!/usr/bin/env python3
"""trace_to_sft.py — harness agent traces -> SFT conversations (CPU only, no training).

Input : one or more `swegemma eval --results-dir` folders (HARNESS_README 9.2):
          <results>/task_results.jsonl   one line per task (instance_id, resolved, ...)
          <results>/traces/trace_<instance_id>.json   SessionTrace saved with trace.save()
        Trace schema = adk_eval_core.tracing.trace.SessionTrace.to_dict("atif") (ATIF-v1.7)
        (legacy "entries" dicts are accepted too). Read from
        .venv/lib/python3.12/site-packages/adk_eval_core/tracing/{trace,atif_converter}.py
        (adk-eval-core 0.1.0 shipped with swegemma 0.2.7). This file parses plain JSON, so it
        does not import adk_eval_core.
Output: out.jsonl (one trajectory per line: {"instance_id", "messages", "tools", "meta"})
        + manifest.json (counts, exclusion reasons, sha256 of output / script / template).

Message order = what the harness sent to the model (harness/agent_runner.py ~L446-470):
  system (trace entry `system_instruction`) -> user (`task_prompt`) -> assistant
  (thinking/text/tool_call) -> tool (`tool_response`) ... -> assistant calling submit_patch.

Rendering / tool-call format
  The messages are OpenAI-style (assistant.tool_calls[].function.arguments = dict; tool messages
  carry the tool-result string). The Gemma 4 chat template that turns them into
  `<|tool_call>call:NAME{k:<|"|>v<|"|>}<tool_call|><|tool_response>response:NAME{...}<tool_response|>`
  is vendored at src/sft/gemma4_chat_template.jinja, copied from
  https://huggingface.co/google/gemma-4-31B-it/raw/main/chat_template.jinja
  ("Google Gemma 4 Canonical Chat Template", published 2026-07-09, Apache-2.0, fetched 2026-10-05,
  sha256 ae53464b...c6d4). The model-output side is parsed with the parser regexes shipped in
  transformers (`transformers/cli/serving/utils.py::_RESPONSE_TEMPLATE_FALLBACKS[("gemma4",)]`,
  the same declarative format vLLM's `tool_call_parser=gemma4` / `reasoning_parser=gemma4` read).
  The real vLLM parser is not installed locally, so the round trip uses the transformers one.

Known approximations (see docs/sft_pipeline.md "한계"):
  * The trace only records the ROOT agent's instruction and the first prompt. Sub-agents
    (explore / coder in v5) have their own instruction; their steps are flattened into one chat.
  * Context compaction (`compaction` entries) is not replayed; such traces are flagged in meta.
  * Tool results are the trace's `tool_result` string (unwrapped JSON), not byte-identical to what
    ADK/LiteLLM sent. Tool declarations are not in the trace: pass --tools-json to include them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parents[2]
TEMPLATE_PATH = SCRIPT_PATH.with_name("gemma4_chat_template.jinja")
DEFAULT_VALSET = PROJECT_ROOT / "data" / "valset" / "valset_v2.txt"
EXPECTED_V2_N = 47  # AGENTS §1: V2 is exactly 47 instances; any other count means the list was altered
DEFAULT_TASKS = PROJECT_ROOT / "data" / "raw" / "tasks.jsonl"
DEFAULT_MAX_TOKENS = 32768
CHARS_PER_TOKEN = 3.5  # code/English heuristic; used only as a floor for the length estimate

EXCLUSION_REASONS = (
    "duplicate_instance",
    "v2_overlap",
    "unresolved",
    "missing_trace",
    "malformed_trace",
    "too_long",
    "roundtrip_mismatch",
)


class ContaminationError(RuntimeError):
    """V2 overlap survived filtering (or the V2 list could not be loaded)."""


# --------------------------------------------------------------------------- sha / io
def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


# --------------------------------------------------------------------------- contamination
_REF_RES = (
    re.compile(r"(?:issues|pull)/(\d+)"),
    re.compile(r"(?<![\w/&])#(\d+)\b"),
)


def split_instance_id(instance_id: str) -> tuple[str, str | None]:
    """'rich_3063' -> ('rich', '3063'). Non-numeric suffix -> (id, None)."""
    head, sep, tail = instance_id.rpartition("_")
    if sep and tail.isdigit():
        return head.lower(), tail
    return instance_id.lower(), None


def extract_refs(text: str) -> set[str]:
    out: set[str] = set()
    for rx in _REF_RES:
        out.update(rx.findall(text or ""))
    return out


def _read_ids(path: Path) -> set[str]:
    return {ln.strip() for ln in Path(path).read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def load_v2(extra_valsets: list[Path] | None, tasks_path: Path | None) -> dict[str, Any]:
    """Return {"ids": set, "keys": set[(repo, num)], "refs_source": str}.

    keys = (repo prefix, number) for each V2 instance's own number and every #N / issues/N /
    pull/N reference in its problem_statement (tasks.jsonl, mandatory: missing -> ContaminationError).
    """
    # The default V2 list is ALWAYS read (cannot be replaced); extra lists are only unioned in.
    valset_path = Path(DEFAULT_VALSET)
    if not valset_path.is_file():
        raise ContaminationError(f"V2 list not found: {valset_path} (contamination check cannot be skipped)")
    v2_ids = _read_ids(valset_path)
    if len(v2_ids) != EXPECTED_V2_N:
        raise ContaminationError(f"V2 list has {len(v2_ids)} ids, expected exactly {EXPECTED_V2_N}: {valset_path}")
    ids = set(v2_ids)
    for extra in extra_valsets or []:
        if not Path(extra).is_file():
            raise ContaminationError(f"extra valset not found: {extra}")
        ids |= _read_ids(extra)
    keys: set[tuple[str, str]] = set()
    for i in ids:
        repo, num = split_instance_id(i)
        if num:
            keys.add((repo, num))
    # Fail closed: V2 problem statements are the only source of the (repo, #N) refs, so
    # tasks.jsonl is mandatory (no id-only fallback) and must contain every default V2 id.
    if not tasks_path or not Path(tasks_path).is_file():
        raise ContaminationError(f"tasks.jsonl not found: {tasks_path} (V2 PR/issue ref check cannot be skipped)")
    found: set[str] = set()
    try:
        tasks_bytes = Path(tasks_path).read_bytes()
        for line in tasks_bytes.decode("utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            iid = row.get("instance_id")
            if iid in ids:
                if iid in v2_ids:
                    found.add(iid)
                repo, _ = split_instance_id(iid)
                for n in extract_refs(row.get("problem_statement", "")):
                    keys.add((repo, n))
    except (OSError, ValueError, AttributeError) as e:  # bad json/utf-8 are ValueError; non-dict row AttributeError
        raise ContaminationError(f"cannot read tasks.jsonl {tasks_path}: {e}") from e
    if found != v2_ids:
        missing = sorted(v2_ids - found)
        raise ContaminationError(f"tasks.jsonl {tasks_path} lacks {len(missing)} of {len(v2_ids)} V2 ids "
                                 f"(wrong file?): {missing[:5]}")
    refs_source = str(tasks_path)
    return {"ids": ids, "keys": keys, "refs_source": refs_source, "valset": str(valset_path),
            "tasks_sha256": sha256_bytes(tasks_bytes), "n_v2_found_in_tasks": len(found),
            "valset_sha256": sha256_file(valset_path), "n_default_ids": len(v2_ids),
            "extra_valsets": [str(e) for e in extra_valsets or []]}


def v2_overlap_reason(instance_id: str, prompt_text: str, v2: dict[str, Any]) -> str | None:
    """Reason string if this candidate overlaps V2 (same id / same repo+number / shared ref)."""
    if instance_id in v2["ids"]:
        return f"id:{instance_id}"
    repo, num = split_instance_id(instance_id)
    if num and (repo, num) in v2["keys"]:
        return f"same_repo_number:{repo}#{num}"
    for n in sorted(extract_refs(prompt_text)):
        if (repo, n) in v2["keys"]:
            return f"shared_ref:{repo}#{n}"
    return None


def assert_no_overlap(items: list[dict[str, Any]], v2: dict[str, Any]) -> None:
    """Final guard on what is about to be written. Independent of the filter above."""
    bad = []
    for it in items:
        r = v2_overlap_reason(it["instance_id"], it.get("prompt_text", ""), v2)
        if r:
            bad.append((it["instance_id"], r))
    if bad:
        raise ContaminationError(f"V2 overlap remains in output: {bad}")


# --------------------------------------------------------------------------- trace parsing
def flatten_atif(data: dict[str, Any]) -> list[dict[str, Any]]:
    """ATIF-v1.7 dict (or legacy {"entries": [...]}) -> flat entry list.

    Mirrors SessionTrace.from_dict (adk_eval_core/tracing/trace.py) so a cross-check test can
    compare both. Entry keys: type, content, tool, args, result.
    """
    entries: list[dict[str, Any]] = []
    if str(data.get("schema_version", "")).startswith("ATIF"):
        for step in data.get("steps", []):
            source = step.get("source", "agent")
            msg = step.get("message")
            extra = step.get("extra", {}) or {}
            et = extra.get("event_type")
            if msg is not None or (et is not None and not step.get("tool_calls")
                                   and not step.get("observation") and et != "usage"):
                if not et:
                    et = {"system": "system_instruction", "user": "task_prompt"}.get(source, "text")
                entries.append({"type": et, "content": "" if msg is None else str(msg)})
            for tc in step.get("tool_calls", []) or []:
                entries.append({"type": "tool_call", "tool": tc.get("function_name", ""),
                                "args": tc.get("arguments", {}) or {}})
            obs = step.get("observation")
            if obs:
                oe = obs.get("extra", {}) or {}
                entries.append({"type": "tool_response", "tool": oe.get("tool_name", ""),
                                "result": str(obs.get("content", ""))})
        return entries
    for e in data.get("entries", []):
        t = e.get("type") if e.get("type") is not None else "custom"
        entries.append({"type": t, "content": e.get("content") or "", "tool": e.get("tool") or "",
                        "args": e.get("args"), "result": e.get("result") or ""})
    return entries


class MalformedTrace(ValueError):
    pass


def entries_to_messages(entries: list[dict[str, Any]], keep_thoughts: bool) -> dict[str, Any]:
    """Flat entries -> {"messages", "prompt_text", "n_tool_calls", "n_compactions"}."""
    messages: list[dict[str, Any]] = []
    prompt_text = ""
    cur: dict[str, Any] | None = None   # assistant message being built
    cur_answered = False                 # a tool response already followed `cur`
    pending: list[dict[str, Any]] = []   # tool calls waiting for a response (FIFO)
    n_calls = n_comp = 0
    seen_user = False

    def new_assistant() -> dict[str, Any]:
        m: dict[str, Any] = {"role": "assistant", "content": ""}
        messages.append(m)
        return m

    for e in entries:
        t = e["type"]
        if t == "system_instruction":
            if messages:
                raise MalformedTrace("system_instruction after other messages")
            messages.append({"role": "system", "content": e["content"]})
        elif t == "task_prompt":
            if seen_user:
                raise MalformedTrace("second task_prompt")
            seen_user = True
            prompt_text = e["content"]
            messages.append({"role": "user", "content": e["content"]})
        elif t in ("thinking", "text", "final", "tool_call"):
            if not seen_user:
                raise MalformedTrace(f"{t} before task_prompt")
            if cur is None or cur_answered:
                cur, cur_answered = new_assistant(), False
            if t == "thinking":
                if keep_thoughts and e["content"]:
                    cur["reasoning"] = (cur["reasoning"] + "\n" if cur.get("reasoning") else "") + e["content"]
            elif t in ("text", "final"):
                cur["content"] = (cur["content"] + "\n" if cur["content"] else "") + e["content"]
            else:
                call = {"id": f"call_{n_calls}", "type": "function",
                        "function": {"name": e["tool"], "arguments": e.get("args") or {}}}
                n_calls += 1
                cur.setdefault("tool_calls", []).append(call)
                pending.append(call)
        elif t == "tool_response":
            if not pending:
                raise MalformedTrace(f"tool_response without tool_call ({e.get('tool')})")
            idx = next((i for i, c in enumerate(pending) if c["function"]["name"] == e.get("tool")), 0)
            call = pending.pop(idx)
            messages.append({"role": "tool", "tool_call_id": call["id"], "name": call["function"]["name"],
                             "content": e.get("result", "")})
            cur_answered = True
        elif t == "compaction":
            n_comp += 1
        # usage / error / custom: no message
    if not seen_user:
        raise MalformedTrace("no task_prompt")
    if not n_calls:
        raise MalformedTrace("no tool calls")
    if not any(c["function"]["name"] == "submit_patch" for m in messages for c in m.get("tool_calls", [])):
        raise MalformedTrace("no submit_patch call")
    return {"messages": messages, "prompt_text": prompt_text, "n_tool_calls": n_calls, "n_compactions": n_comp}


def usage_token_floor(data: dict[str, Any]) -> int:
    """Largest (prompt+completion) tokens the trace itself reports for one model call (0 if none)."""
    best = 0
    def consider(u: Any) -> None:
        nonlocal best
        if isinstance(u, dict):
            p, c = int(u.get("prompt_tokens", 0) or 0), int(u.get("completion_tokens", 0) or 0)
            best = max(best, p + c, int(u.get("total_tokens", 0) or 0))
    for s in data.get("steps", []) or []:
        consider(s.get("metrics"))
        for tc in s.get("tool_calls", []) or []:
            consider((tc.get("extra") or {}).get("usage"))
    for e in data.get("entries", []) or []:
        consider(e.get("usage"))
    return best


# --------------------------------------------------------------------------- rendering + round trip
_ENV = None


def _env():
    global _ENV
    if _ENV is None:
        import jinja2
        import jinja2.ext
        from jinja2.sandbox import ImmutableSandboxedEnvironment

        def raise_exception(msg: str) -> None:
            raise jinja2.exceptions.TemplateError(msg)

        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                            extensions=[jinja2.ext.loopcontrols])
        env.globals["raise_exception"] = raise_exception
        _ENV = env.from_string(TEMPLATE_PATH.read_text(encoding="utf-8"))
    return _ENV


def render_chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
                enable_thinking: bool = False, add_generation_prompt: bool = False) -> str:
    return _env().render(messages=messages, tools=tools, bos_token="<bos>", enable_thinking=enable_thinking,
                         add_generation_prompt=add_generation_prompt)


def _gemma4_template() -> dict[str, Any]:
    from transformers.cli.serving.utils import _RESPONSE_TEMPLATE_FALLBACKS
    return _RESPONSE_TEMPLATE_FALLBACKS[("gemma4",)]


def roundtrip_check(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Render -> re-parse. Returns {"ok", "calls_expected", "calls_matched", "responses_expected",
    "responses_found", "detail"}. ok iff the tool-call block count, names and arguments all match."""
    from transformers.utils.chat_parsing.response_parser import parse_response

    expected = [(c["function"]["name"], json.loads(json.dumps(c["function"]["arguments"])))
                for m in messages for c in m.get("tool_calls", [])]
    n_resp_expected = sum(1 for m in messages if m["role"] == "tool")
    rendered = render_chat(messages, tools)
    res: dict[str, Any] = {"calls_expected": len(expected), "responses_expected": n_resp_expected,
                           "calls_matched": 0, "responses_found": rendered.count("<|tool_response>response:"),
                           "ok": False, "detail": ""}
    got: list[tuple[str, Any]] = []
    for seg in re.findall(r"<\|turn>model\n(.*?)<turn\|>", rendered, flags=re.S):
        parsed = parse_response(seg, _gemma4_template(), prefix="<|turn>model\n")
        for tc in parsed.get("tool_calls") or []:
            fn = tc["function"]
            args = fn["arguments"]
            if isinstance(args, str):
                args = json.loads(args)
            got.append((fn["name"], args))
    res["calls_matched"] = sum(1 for a, b in zip(expected, got) if a == b)
    if len(got) != len(expected):
        res["detail"] = f"call count {len(got)} != {len(expected)}"
    elif res["calls_matched"] != len(expected):
        i = next(i for i, (a, b) in enumerate(zip(expected, got)) if a != b)
        res["detail"] = f"call #{i} differs: expected {expected[i]!r:.200} got {got[i]!r:.200}"
    elif res["responses_found"] != n_resp_expected:
        res["detail"] = f"tool_response blocks {res['responses_found']} != {n_resp_expected}"
    else:
        res["ok"] = True
    return res


# --------------------------------------------------------------------------- pipeline
def read_results_dir(d: Path) -> list[dict[str, Any]]:
    jl = Path(d) / "task_results.jsonl"
    if not jl.is_file():
        raise FileNotFoundError(f"{jl} not found")
    rows = []
    for line in jl.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            r["_results_dir"] = str(d)
            rows.append(r)
    return rows


def trace_path(results_dir: str, instance_id: str) -> Path:
    return Path(results_dir) / "traces" / f"trace_{instance_id.replace('/', '__')}.json"


def convert(results_dirs: list[Path], *, keep_thoughts: bool, include_unresolved: bool, max_tokens: int,
            v2: dict[str, Any], tools: list[dict[str, Any]] | None,
            overlap_filter=None) -> dict[str, Any]:
    """Run filters; returns {"items", "excluded": {reason: [ids]}, "total", "resolved", ...}.

    `overlap_filter` exists so the guard test can swap the V2 filter out; it is never exposed on the CLI.
    """
    overlap_filter = overlap_filter or v2_overlap_reason
    rows: list[dict[str, Any]] = []
    for d in results_dirs:
        rows += read_results_dir(d)
    excluded: dict[str, list[str]] = {r: [] for r in EXCLUSION_REASONS}
    overlap_detail: dict[str, str] = {}
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    n_resolved = 0
    for r in rows:
        iid = r["instance_id"]
        if iid in seen:
            excluded["duplicate_instance"].append(iid)
            continue
        seen.add(iid)
        resolved = bool(r.get("resolved"))
        n_resolved += resolved
        tp = trace_path(r["_results_dir"], iid)
        data: dict[str, Any] | None = None
        prompt_text = ""
        if tp.is_file():
            try:
                data = json.loads(tp.read_text(encoding="utf-8"))
                prompt_text = next((e["content"] for e in flatten_atif(data) if e["type"] == "task_prompt"), "")
            except Exception:
                data = None
        # 1) contamination first, on every task (resolved or not)
        why = overlap_filter(iid, prompt_text, v2)
        if why:
            excluded["v2_overlap"].append(iid)
            overlap_detail[iid] = why
            continue
        if not resolved and not include_unresolved:
            excluded["unresolved"].append(iid)
            continue
        if not tp.is_file():
            excluded["missing_trace"].append(iid)
            continue
        try:
            if data is None:
                raise MalformedTrace("trace json unreadable")
            conv = entries_to_messages(flatten_atif(data), keep_thoughts)
        except MalformedTrace:
            excluded["malformed_trace"].append(iid)
            continue
        rendered = render_chat(conv["messages"], tools, enable_thinking=keep_thoughts)
        est = max(usage_token_floor(data), math.ceil(len(rendered) / CHARS_PER_TOKEN))
        if est > max_tokens:
            excluded["too_long"].append(iid)
            continue
        rt = roundtrip_check(conv["messages"], tools)
        if not rt["ok"]:
            excluded["roundtrip_mismatch"].append(iid)
            continue
        items.append({
            "instance_id": iid, "prompt_text": prompt_text, "messages": conv["messages"], "tools": tools,
            "meta": {"resolved": resolved, "source_results_dir": r["_results_dir"], "est_tokens": est,
                     "n_tool_calls": conv["n_tool_calls"], "n_compactions": conv["n_compactions"],
                     "keep_thoughts": keep_thoughts, "roundtrip": {k: rt[k] for k in
                     ("calls_expected", "calls_matched", "responses_expected", "responses_found")}},
        })
    return {"items": items, "excluded": excluded, "overlap_detail": overlap_detail,
            "total": len(seen) + len(excluded["duplicate_instance"]), "unique": len(seen), "resolved": n_resolved}


def run(argv: list[str] | None = None, *, overlap_filter=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results_dirs", nargs="+", type=Path, help="swegemma eval --results-dir folder(s)")
    ap.add_argument("--out", required=True, type=Path, help="output jsonl path")
    ap.add_argument("--manifest", type=Path, help="default: <out dir>/manifest.json")
    ap.add_argument("--keep-thoughts", action="store_true", help="include thinking as assistant `reasoning` (default off)")
    ap.add_argument("--include-unresolved", action="store_true", help="ANALYSIS ONLY: keep unresolved traces too")
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    ap.add_argument("--valset", type=Path, action="append", default=None, dest="extra_valsets",
                    help="EXTRA ids to exclude (union with the mandatory default V2 list; cannot replace it)")
    ap.add_argument("--tasks-jsonl", type=Path, default=DEFAULT_TASKS, help="REQUIRED: missing/unreadable/lacking any V2 id -> exit 1; source of V2 problem-statement refs")
    ap.add_argument("--tools-json", type=Path, help="OpenAI-style tool declaration list to embed (optional)")
    a = ap.parse_args(argv)
    manifest_path = a.manifest or a.out.with_name("manifest.json")
    try:
        v2 = load_v2(a.extra_valsets, a.tasks_jsonl)
        tools = json.loads(a.tools_json.read_text()) if a.tools_json else None
        res = convert(a.results_dirs, keep_thoughts=a.keep_thoughts, include_unresolved=a.include_unresolved,
                      max_tokens=a.max_tokens, v2=v2, tools=tools, overlap_filter=overlap_filter)
        assert_no_overlap(res["items"], v2)  # nothing is written before this passes
    except ContaminationError as e:
        print(f"CONTAMINATION GUARD FAILED: {e}", file=sys.stderr)
        return 1
    items, excluded = res["items"], res["excluded"]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps({k: it[k] for k in ("instance_id", "messages", "tools", "meta")},
                              ensure_ascii=False) + "\n" for it in items)
    # re-scan the exact bytes we are about to write
    assert_no_overlap([{"instance_id": json.loads(l)["instance_id"], "prompt_text": ""} for l in body.splitlines()], v2)
    with tempfile.NamedTemporaryFile("w", dir=a.out.parent, delete=False, encoding="utf-8") as tf:
        tf.write(body)
    Path(tf.name).replace(a.out)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": [str(p) for p in a.results_dirs],
        "output": str(a.out), "output_sha256": sha256_bytes(body.encode("utf-8")), "output_lines": len(items),
        "script": str(SCRIPT_PATH), "script_sha256": sha256_file(SCRIPT_PATH),
        "template": str(TEMPLATE_PATH), "template_sha256": sha256_file(TEMPLATE_PATH),
        "options": {"keep_thoughts": a.keep_thoughts, "include_unresolved": a.include_unresolved,
                    "max_tokens": a.max_tokens, "tools_json": str(a.tools_json) if a.tools_json else None,
                    "token_estimate": f"max(trace-reported max(prompt+completion), ceil(rendered_chars/{CHARS_PER_TOKEN}))"},
        "counts": {"task_result_rows": res["total"], "unique_instances": res["unique"], "resolved": res["resolved"],
                   "written": len(items), "excluded_total": sum(len(v) for v in excluded.values()),
                   "excluded_by_reason": {k: len(v) for k, v in excluded.items()}},
        "excluded_v2_overlap": len(excluded["v2_overlap"]),
        "excluded_v2_overlap_detail": res["overlap_detail"],
        "v2": {"valset": v2["valset"], "valset_sha256": v2["valset_sha256"], "n_default_ids": v2["n_default_ids"],
               "extra_valsets": v2["extra_valsets"], "n_ids": len(v2["ids"]),
               "n_keys": len(v2["keys"]), "refs_source": v2["refs_source"],
               "tasks_sha256": v2["tasks_sha256"], "n_v2_found_in_tasks": v2["n_v2_found_in_tasks"]},
        "excluded_instances": {k: v for k, v in excluded.items() if v},
        "kept_instances": [it["instance_id"] for it in items],
        "v2_overlap_after_filter": 0,
        "roundtrip": {"checked": len(items) + len(excluded["roundtrip_mismatch"]),
                      "passed": len(items), "parser": "transformers gemma4 response_template"},
        "with_compaction": [it["instance_id"] for it in items if it["meta"]["n_compactions"]],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(items)} line(s) -> {a.out}; excluded {manifest['counts']['excluded_by_reason']}; "
          f"manifest {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(run())
