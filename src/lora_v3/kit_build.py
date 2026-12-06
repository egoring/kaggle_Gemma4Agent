#!/usr/bin/env python3
"""kit_build.py — LoRA v3: kit trajectories -> v10 format re-render -> TPU trainer input (kanban t_b082510f). CPU only.

Source: Kaggle dataset dmitriigluzdov/gemma-4-serving-and-lora-verification-kit (CC BY 4.0; code Apache-2.0)
  native resolved 103 (Gemma, real reasoning) + external B 729 (Nebius SWE-rebench-openhands, Qwen3-Coder-480B, CC-BY-4.0, no reasoning).
Re-render (design_stage1.md, correction 2 / G5 / revision 2):
  system + first user  = the v10 bundle's (single_v10 render of gold_traj: compiled instruction + 0.2.11 build_agent_prompt);
                         problem statement / repo / hints are the episode's; the workspace tree is the kit's (native: the harness tree in the
                         kit's user message; B: rebuilt from the trajectory's own `find -maxdepth` listings, partial; none if there is no listing)
  assistant calls and tool responses unchanged; thought: native reasoning kept (loss 0), otherwise a one-sentence mechanical placeholder (loss 0)
  loss 1 = `<|tool_call>..<tool_call|>` ONLY (calls that produced an error observation, the stop token `<|tool_response>`, thoughts, summary,
           system, user, tool responses = 0)
Windows: max_len 8192, two context turns (kit `render.windows` split) amended by `windows2` (design_stage1 correction 3: last unit counts target tokens only,
         context 2->1->0 units, a unit that cannot fit alone is skipped and counted, never `break`). Vendored kit code is unchanged.
Calls are counted like the harness: submit_patch / get_status are not budgeted (== the kit's `tool_calls` field).
Output: data/lora_v3_kit_build/render_8192/{train,valid}.jsonl (+ .log) -> vendored examples/tpu/prep_data.py -> data/lora_v3_tpu_ds/.
Run (needs swegemma 0.2.11): .venv_h0211/bin/python src/lora_v3/kit_build.py all
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "src"))

import build_lora_train as BLT  # noqa: E402
from gemma4_swe_kit import chat as KChat  # noqa: E402
from gemma4_swe_kit.distill import curate as KC  # noqa: E402
from gemma4_swe_kit.distill import render as KR  # noqa: E402

KIT = ROOT / "data" / "lora_v3_kit"
BUILD = ROOT / "data" / "lora_v3_kit_build"
DS_DIR = ROOT / "data" / "lora_v3_tpu_ds"
ANALYSIS = ROOT / "analysis" / "lora_v3_kit"
V3_ASSETS_DIR = ROOT / "data" / "lora_v3"
TOK_PATH = ROOT / "data" / "lora_p1" / "tok" / "train_q4_0_unq" / "tokenizer.json"   # Kaggle model gemma-4-31b-it-qat-q4_0-unquantized/2
EXPECTED_TOK_SHA = "cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f"
NATIVE_FILE = "lora_native_resolved.jsonl"
B_FILES = [f"lora_external_B.part{i:03d}.jsonl" for i in range(4)]
SEED = 20261106
MAX_LEN = 8192
N_EVAL = 50
CALL_CAPS = (28, 40)
MIN_TRAIN_B = 300
VALID_FRAC = 0.02
DATASET_ID = "weense/gemma4-lora-v3-data"
VARIANT = "think8k"
MODEL_HEAD = KR.MODEL_HEAD
STOP = "<|tool_response>"

CONTEST_TAILS = {"fastapi", "rich", "requests", "httpx"}
CONTEST_REPOS = {"tiangolo/fastapi", "fastapi/fastapi", "textualize/rich", "willmcgugan/rich", "psf/requests", "kennethreitz/requests", "encode/httpx"}
REPO_PATH = {"fastapi": ("tiangolo", "fastapi"), "rich": ("Textualize", "rich"), "requests": ("psf", "requests"), "httpx": ("encode", "httpx")}
OLD_OWNERS = {"fastapi": ["fastapi"], "rich": ["willmcgugan"], "requests": ["kennethreitz"], "httpx": ["encode", "projectdiscovery"]}
PRUNED_TOP = ("docs", "docs_src", "tests", "test_data", "examples", "benchmarks", "assets", "imgs", "questions", "site", "g3doc", "google3")


class ConvError(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ user message parsing
USER_RE = re.compile(r"^You are evaluating a software engineering task for repository (\S+)\.\n\nProblem Statement:\n(.*?)\n\n(?:## Hints:\n(.*?)\n\n)?## Task Budget", re.S)
TREE_RE = re.compile(r"Here is the directory tree \(up to 3 levels\):\n```\n(.*?)\n```", re.S)


def parse_user(user: str) -> dict[str, Any]:
    m = USER_RE.match(user)
    if not m:
        raise ConvError("user_parse")
    t = TREE_RE.search(user)
    return {"repo": m.group(1), "problem": m.group(2), "hints": m.group(3) or "", "tree": t.group(1) if t else ""}


UNBUDGETED_TOOLS = ("submit_patch", "get_status")    # swegemma 0.2.11 tools/execution.py: @budget_gated(count_tool_call=False)


def budget_calls(msgs: list[dict]) -> int:
    """Tool calls that count against the harness budget (v10: 28) = all calls minus submit_patch/get_status. Equals the kit's own `tool_calls` field for B."""
    return sum(1 for m in msgs if m["role"] == "assistant" and m.get("tool_calls") and m["tool_calls"][0]["function"]["name"] not in UNBUDGETED_TOOLS)


def _tool_msg(call_id: str, content: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _asst_call(tc: dict, reasoning: str) -> dict:
    fn = tc["function"]
    args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
    if not isinstance(args, dict):
        raise ConvError("call_args_not_dict")
    return {"role": "assistant", "content": "", "reasoning_content": reasoning or "",
            "tool_calls": [{"id": tc["id"], "type": "function", "function": {"name": fn["name"], "arguments": args}}]}


def conv_from_native(rec: dict) -> dict:
    main = [e for e in rec["sft_examples"] if e["request"]["messages"] and e["request"]["messages"][0]["role"] == "system"]
    if not main:
        raise ConvError("native_no_main")
    first = main[0]["request"]["messages"]
    info = parse_user(first[1]["content"])
    msgs: list[dict] = []
    for i, e in enumerate(main):
        resp = e["response_message"]
        reasoning = resp.get("reasoning") or resp.get("reasoning_content") or ""
        tcs = resp.get("tool_calls") or []
        if len(tcs) > 1:
            raise ConvError("parallel_calls")
        if tcs:
            if resp.get("content"):
                raise ConvError("content_with_call")
            if i + 1 >= len(main):
                raise ConvError("native_dangling_call")
            nxt = main[i + 1]["request"]["messages"][-1]
            if nxt["role"] != "tool" or nxt["tool_call_id"] != tcs[0]["id"]:
                raise ConvError("native_tool_link")
            msgs.append(_asst_call(tcs[0], reasoning))
            msgs.append(_tool_msg(tcs[0]["id"], nxt["content"]))
        else:
            if i != len(main) - 1:
                raise ConvError("native_text_mid")
            msgs.append({"role": "assistant", "content": resp.get("content") or "", "reasoning_content": reasoning})
    return {"tier": "native", "uid": f"{rec['task_id']}#{rec['id'][:8]}", "instance": rec["task_id"], "repo": info["repo"], "problem": info["problem"],
            "hints": info["hints"], "tree": info["tree"], "tree_quality": "kit_original" if info["tree"] else "none", "msgs": msgs,
            "n_calls": budget_calls(msgs), "kit_id": rec["id"],
            "kit_system_sha": sha256_bytes(first[0]["content"].encode()), "kit_user": first[1]["content"]}


def conv_from_b(rec: dict) -> dict:
    kmsgs = rec["messages"]
    info = parse_user(kmsgs[1]["content"])
    msgs: list[dict] = []
    for m in kmsgs[2:]:
        if m["role"] == "assistant":
            tcs = m.get("tool_calls") or []
            if len(tcs) != 1:
                raise ConvError("b_calls_per_msg")
            if m.get("content"):
                raise ConvError("content_with_call")
            msgs.append(_asst_call(tcs[0], m.get("reasoning_content") or ""))
        elif m["role"] == "tool":
            msgs.append(_tool_msg(m["tool_call_id"], m["content"]))
        else:
            raise ConvError("b_role_" + m["role"])
    tree, q = tree_from_listings(msgs)
    return {"tier": "B", "uid": rec["instance"], "instance": rec["instance"], "repo": rec["repo"], "problem": info["problem"], "hints": info["hints"],
            "tree": tree, "tree_quality": q, "msgs": msgs, "n_calls": budget_calls(msgs), "kit_id": rec["id"],
            "kit_tool_calls_field": rec["tool_calls"], "kit_user": None}


# ------------------------------------------------------------------------------------------------ workspace tree (B)
LIST_CMD_RE = re.compile(r"find\s+(?:/workspace|\.)/?\s+(?:-mindepth\s+\d+\s+)?-maxdepth\s+(\d+)")
NOT_LISTING_RE = re.compile(r"-name|-iname|-type|-path\s+['\"]?\*/[^.]|grep|xargs|-exec|\bhead\b|-newer|-size")


def tree_from_listings(msgs: list[dict]) -> tuple[str, str]:
    """Rebuild the 3-level workspace tree the harness prints from the trajectory's own `find /workspace -maxdepth k` listings.
    Only k <= 2 exists in the kit (partial tree: no level-3 entries). Returns (tree text, quality)."""
    import gold_traj as GT   # lazy: needs swegemma 0.2.11 (collation helper)
    calls = {}
    for m in msgs:
        if m["role"] == "assistant":
            tc = m["tool_calls"][0]
            calls[tc["id"]] = tc["function"]
    paths: set[str] = set()
    depth = 0
    for m in msgs:
        if m["role"] != "tool":
            continue
        fn = calls.get(m["tool_call_id"])
        if not fn or fn["name"] != "run_command":
            continue
        cmd = fn["arguments"].get("command", "")
        mm = LIST_CMD_RE.search(cmd)
        if not mm or NOT_LISTING_RE.search(cmd.split("| LC_ALL")[0].split("| sort")[0]):
            continue
        try:
            out = json.loads(m["content"]).get("stdout", "")
        except Exception:  # noqa: BLE001
            continue
        got = 0
        for ln in out.splitlines():
            if ln.startswith("/workspace/") and ln != "/workspace/":
                paths.add(ln[len("/workspace/"):].rstrip("/"))
                got += 1
        if got:
            depth = max(depth, int(mm.group(1)))
    lines = []
    for rel in sorted(paths):
        parts = rel.split("/")
        if len(parts) > 3 or any(p.startswith(".") for p in parts) or any(p == "__pycache__" or p.endswith(".pyc") for p in parts) or ".egg-info" in rel:
            continue
        if parts[0] in PRUNED_TOP and len(parts) >= 2:
            continue
        lines.append("./" + rel)
    if not lines:
        return "", "none"
    return GT.collated_tree(lines, 200), f"depth{min(depth, 3)}"


# ------------------------------------------------------------------------------------------------ reading the kit
def iter_native(kit: Path = KIT) -> Iterator[dict]:
    with open(kit / NATIVE_FILE, encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def iter_b(kit: Path = KIT) -> Iterator[dict]:
    for name in B_FILES:
        with open(kit / name, encoding="utf-8") as f:
            for line in f:
                yield json.loads(line)


# ------------------------------------------------------------------------------------------------ selection
def contest_repo_hit(repo: str) -> bool:
    r = repo.lower()
    return r in CONTEST_REPOS or r.split("/")[-1] in CONTEST_TAILS


def httpx_like(repo: str) -> bool:
    return "httpx" in repo.lower()


def valset_keys() -> tuple[set[str], dict[str, set[str]]]:
    ids: set[str] = set()
    nums: dict[str, set[str]] = {k: set() for k in REPO_PATH}
    for f in ("valset_v4.txt", "valset_v2.txt", "valset_v3b.txt"):
        for ln in (ROOT / "data/valset" / f).read_text().splitlines():
            m = re.match(r"^([A-Za-z]+)_(\d+)$", ln.strip())
            if m:
                ids.add(ln.strip())
                nums[m[1].lower()].add(m[2])
    return ids, nums


def text_hits(text: str, ids: set[str], nums: dict[str, set[str]]) -> list[tuple[str, str]]:
    """valset id strings and PR/issue numbers of the 4 contest repos anywhere in `text`."""
    hits = []
    for vid in ids:
        if vid in text and re.search(rf"(?<![A-Za-z0-9]){re.escape(vid)}(?!\d)", text):
            hits.append(("id", vid))
    low = text.lower()
    for short, (owner, repo) in REPO_PATH.items():
        if repo not in low:
            continue
        for o in {owner, *OLD_OWNERS[short]}:
            for m in re.finditer(rf"github\.com/{re.escape(o)}/{re.escape(repo)}/(?:pull|issues)/(\d+)", text, re.I):
                if m[1] in nums[short]:
                    hits.append(("pr_url", f"{o}/{repo}/{m[1]}"))
        for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(repo)}\s*#(\d+)", text, re.I):
            if m[1] in nums[short]:
                hits.append(("repo#N", f"{repo}#{m[1]}"))
    return hits


def conv_text(c: dict) -> str:
    parts = [c["problem"], c["hints"], c["repo"], c["instance"]]
    for m in c["msgs"]:
        if m["role"] == "assistant":
            parts.append(m.get("content") or "")
            parts.append(m.get("reasoning_content") or "")
            for tc in m.get("tool_calls") or []:
                parts.append(json.dumps(tc["function"], ensure_ascii=False))
        else:
            parts.append(m["content"])
    return "\n".join(parts)


def select(native: list[dict], b: list[dict]) -> dict[str, Any]:
    """Pure selection on converted episodes (no rendering). Returns lists + a report with every exclusion count."""
    ids, nums = valset_keys()
    rep: dict[str, Any] = {"seed": SEED, "n_eval_target": N_EVAL}
    rep["b_total"] = len(b)
    rep["native_total"] = len(native)
    contam_native = [c["uid"] for c in native if contest_repo_hit(c["repo"]) or text_hits(conv_text(c), ids, nums)]
    nat = [c for c in native if c["uid"] not in set(contam_native)]
    # B: contest/httpx repos out
    httpx_rows = [c for c in b if httpx_like(c["repo"]) or contest_repo_hit(c["repo"])]
    rep["excluded_httpx"] = {"n": len(httpx_rows), "rows": sorted(f"{c['instance']} ({c['repo']})" for c in httpx_rows),
                             "note": "encode/httpx = contest repo; names containing 'httpx' (Colin-b/httpx_auth) are removed as well (precaution)"}
    hx = {c["uid"] for c in httpx_rows}
    rest = [c for c in b if c["uid"] not in hx]
    contam_b = [c["uid"] for c in rest if text_hits(conv_text(c), ids, nums)]
    rest = [c for c in rest if c["uid"] not in set(contam_b)]
    rep["excluded_valset_text_hits"] = {"native": contam_native, "B": contam_b}
    n28 = sum(c["n_calls"] <= CALL_CAPS[0] for c in rest)
    rep["calls_counting"] = "harness budget count = tool calls minus submit_patch/get_status (swegemma 0.2.11 count_tool_call=False); equals the kit's `tool_calls` field"
    rep["b_after_httpx_le28"] = n28
    cap = CALL_CAPS[0] if n28 >= MIN_TRAIN_B else CALL_CAPS[1]
    rep["call_cap_used"] = cap
    over = [c for c in rest if c["n_calls"] > cap]
    rep["excluded_over_cap"] = {"n": len(over), "cap": cap, "n_over_28_if_cap_were_28": sum(c["n_calls"] > 28 for c in rest)}
    pool = [c for c in rest if c["n_calls"] <= cap]
    # eval: 50 distinct repos that do not appear in native; one episode per repo, seeded shuffle
    nat_repos = {c["repo"].lower() for c in nat}
    cands = sorted((c for c in pool if c["repo"].lower() not in nat_repos), key=lambda c: c["instance"])
    random.Random(SEED).shuffle(cands)
    ev, ev_repos = [], set()
    for c in cands:
        if c["repo"].lower() in ev_repos:
            continue
        ev.append(c)
        ev_repos.add(c["repo"].lower())
        if len(ev) == N_EVAL:
            break
    ev_ids = {c["uid"] for c in ev}
    train_b = [c for c in pool if c["repo"].lower() not in ev_repos]
    rep["excluded_eval_repo_rows"] = {"n": len(pool) - len(train_b) - len(ev), "eval_n": len(ev), "eval_repos": sorted(ev_repos)}
    train_nat = [c for c in nat if c["repo"].lower() not in ev_repos]
    assert len(train_nat) == len(nat)
    rep["train_candidates"] = {"native": len(train_nat), "B": len(train_b)}
    rep["train_repos_n"] = len({c["repo"].lower() for c in train_nat + train_b})
    assert not ({c["repo"].lower() for c in train_nat + train_b} & ev_repos)
    assert not ev_ids & {c["uid"] for c in train_nat + train_b}
    return {"train_native": train_nat, "train_b": train_b, "eval": ev, "report": rep}


# ------------------------------------------------------------------------------------------------ re-render
def placeholder_thought(call: dict) -> str:
    """One mechanical sentence from the action. No task id, issue text or argument identifiers."""
    name = call["function"]["name"]
    args = call["function"]["arguments"]
    cmd = args.get("command", "") if isinstance(args, dict) else ""
    if name == "run_command":
        c = cmd.lstrip()
        if re.search(r"\b(pytest|py\.test|unittest|tox|nox)\b", c):
            return "Run the relevant tests to check the current behavior."
        if re.match(r"(python3?|python3? -c|python3? -m)\b", c):
            return "Run a short script to check the behavior."
        if re.match(r"(git\s+grep|grep|rg|ag|find|ls|cat|head|tail|sed|awk|wc|tree|git\s+(log|status|diff|show))\b", c):
            return "Search the repository to locate the code related to the issue."
        return "Run a command to inspect the repository."
    return {"read_file": "Read the relevant lines of the file before editing.",
            "edit_file": "Apply the fix with a minimal edit.",
            "write_file": "Create the file that the fix needs.",
            "submit_patch": "The change is verified, so submit the patch.",
            "get_status": "Check the remaining budget and status."}.get(name, "Continue with the next step.")


class TStr(str):
    """Target segment text that remembers its (text, loss) pieces; kit `windows()` hands the same str object back."""
    pieces: list


def error_turns(msgs: list[dict]) -> set[int]:
    """Indices (in msgs) of assistant turns whose tool call produced an error observation of the kit's `tool` kind (SWE-Lego rule)."""
    out = set()
    for k, m in enumerate(msgs):
        if m["role"] != "assistant" or not m.get("tool_calls"):
            continue
        fn = m["tool_calls"][0]["function"]
        r = msgs[k + 1] if k + 1 < len(msgs) else None
        if not r or r["role"] != "tool":
            continue
        try:
            res = json.loads(r["content"])
        except Exception:  # noqa: BLE001
            continue
        if isinstance(res, dict) and res.get("status") == "error" and KC.tool_error(fn["name"], fn["arguments"], res):
            out.add(k)
    return out


def final_text_index(msgs: list[dict]) -> int | None:
    return len(msgs) - 1 if msgs and msgs[-1]["role"] == "assistant" and not msgs[-1].get("tool_calls") else None


def build_first_messages(c: dict, assets: dict) -> list[dict]:
    import gold_traj as GT
    task = SimpleNamespace(repo=c["repo"], problem_statement=c["problem"], hints_text=c["hints"], instance_id=c["instance"])
    user = GT.build_user_prompt(task, c["tree"], "single_v10")
    return [{"role": "system", "content": assets["system_request"]}, {"role": "user", "content": user}]


def with_thoughts(msgs: list[dict]) -> list[dict]:
    out = json.loads(json.dumps(msgs))
    for m in out:
        if m["role"] == "assistant" and m.get("tool_calls"):
            if not (m.get("reasoning_content") or "").strip():
                m["reasoning_content"] = placeholder_thought(m["tool_calls"][0])
    fi = final_text_index(out)
    if fi is not None and not (out[fi].get("reasoning_content") or "").strip():
        out[fi]["reasoning_content"] = BLT.FINAL_THOUGHT
    for m in out:
        if m["role"] == "assistant":
            m["reasoning"] = m["reasoning_content"]      # the kit/vLLM preprocessing only keeps `reasoning` (copied to reasoning_content)
    return out


_RENDERER: list = []


def renderer() -> KChat.ChatRenderer:
    if not _RENDERER:
        _RENDERER.append(KChat.ChatRenderer.from_file(str(BLT.SERVE_TEMPLATE)))
    return _RENDERER[0]


def make_segs(first: list[dict], conv_msgs: list[dict], tools: list[dict]) -> tuple[list[tuple[str, int]], dict]:
    """[(text, train)] alternating context / target like kit `spans`; train=1 target segs are TStr with pieces (thought 0, call 1, stop 0)."""
    msgs = first + with_thoughts(conv_msgs)
    masked = {k + 2 for k in error_turns(conv_msgs)}
    cache: dict[int, str] = {}

    def R(n: int) -> str:
        if n not in cache:
            # vLLM-faithful render: content passed as parts (system text gets the template's trailing space), `reasoning` kept, tools normalized
            cache[n] = renderer().render(msgs[:n], tools, add_generation_prompt=False, chat_template_kwargs={"enable_thinking": True})
        return cache[n]

    full = R(len(msgs))
    out: list[tuple[str, int]] = []
    pos, n_masked = 0, 0
    fi = final_text_index(msgs)
    for k, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        a, b = len(R(k)), len(R(k + 1))
        if not full.startswith(R(k + 1)):
            raise ConvError("not_prefix_stable")
        seg = full[a:b]
        head = ""
        if seg.startswith(MODEL_HEAD):
            head, seg = MODEL_HEAD, seg[len(MODEL_HEAD):]
        out.append((full[pos:a] + head, 0))
        if k == fi:                                  # final summary: template draws no thought for a call-less message
            if seg.endswith("<turn|>\n"):
                seg, b = seg[:-1], b - 1
            seg = f"<|channel>thought\n{m['reasoning_content']}\n<channel|>" + seg
            ts = TStr(seg)
            ts.pieces = [(seg, 0)]
            out.append((ts, 0))
        else:
            th = f"<|channel>thought\n{m['reasoning_content']}\n<channel|>"
            if not seg.startswith(th) or not seg.endswith(STOP):
                raise ConvError("segment_shape")
            call = seg[len(th):-len(STOP)]
            if not (call.startswith("<|tool_call>") and call.endswith("<tool_call|>") and call.count("<|tool_call>") == 1):
                raise ConvError("call_shape")
            flag = 0 if k in masked else 1
            n_masked += k in masked
            ts = TStr(seg)
            ts.pieces = [(th, 0), (call, 1), (STOP, 0)]
            out.append((ts, flag))
        pos = b
    if pos < len(full):
        out.append((full[pos:], 0))
    return out, {"n_error_masked": n_masked}


def windows2(segs: list[tuple[str, int]], encode, max_len: int, ctx_turns: int = 2) -> tuple[list[tuple[list[list], int]], list[int]]:
    """Kit `render.windows`, amended (design_stage1 correction 3; the vendored kit code stays untouched):
    (1) the last unit of a window is counted by its target tokens only (its tool response is not written);
    (2) context fallback ctx_turns -> 1 -> 0 units;
    (3) a unit that cannot fit even alone is skipped (no `break`) and returned as a unit index.
    Returns ([(segments, trained_count)], skipped_unit_indices)."""
    toks = [encode(t) for t, _ in segs]
    header, hdr_len = segs[0], len(toks[0])
    units = [(i, i + 1 if i + 1 < len(segs) else None) for i in range(1, len(segs), 2)]
    tlen = [len(toks[t]) for t, _ in units]
    clen = [len(toks[c]) if c is not None else 0 for _, c in units]

    def fill(start: int) -> int:
        n, e = hdr_len, start
        while e < len(units) and n + tlen[e] <= max_len:
            if e + 1 < len(units) and n + tlen[e] + clen[e] + tlen[e + 1] <= max_len:    # e is not last: its response is written and the next target still fits
                n += tlen[e] + clen[e]
                e += 1
                continue
            e += 1            # e is the last unit of the window: target only
            break
        return e

    res: list[tuple[list[list], int]] = []
    skipped: list[int] = []
    s = 0
    while s < len(units):
        e, start = None, 0
        for ctx in ((ctx_turns, 1, 0) if res else (0,)):
            start = max(0, s - ctx)
            ee = fill(start)
            if ee > s:
                e = ee
                break
        if e is None:
            skipped.append(s)
            s += 1
            continue
        w: list[list] = [[header[0], 0]]
        trained = 0
        for u in range(start, e):
            t, c = units[u]
            on = 1 if u >= s and segs[t][1] else 0
            trained += on
            w.append([segs[t][0], on])
            if c is not None and u < e - 1:
                w.append([segs[c][0], 0])
        if trained:
            res.append((w, trained))
        s = e
    return res, skipped


def unit_tool_name(text: str) -> str:
    m = re.search(r"<\|tool_call>call:(\w+)", str(text))
    return m.group(1) if m else "?"


def expand_window(w: list[list]) -> list[list]:
    res = []
    for text, on in w:
        if on and isinstance(text, TStr):
            res.extend([t, int(f)] for t, f in text.pieces)
        else:
            res.append([str(text), 0])
    return res


_W: dict[str, Any] = {}


def _init_worker() -> None:
    from tokenizers import Tokenizer
    _W["tok"] = Tokenizer.from_file(str(TOK_PATH))
    _W["assets"] = BLT.load_v10_assets(V3_ASSETS_DIR)


def render_conv(c: dict) -> dict:
    """Worker: episode -> windows (or an exclusion reason)."""
    tok, assets = _W["tok"], _W["assets"]
    try:
        first = build_first_messages(c, assets)
        segs, st = make_segs(first, c["msgs"], assets["tools"])
        enc = lambda t: tok.encode(t, add_special_tokens=False).ids   # noqa: E731
        wins, skipped = windows2(segs, enc, MAX_LEN)
        if not wins:
            raise ConvError("no_window")
        trainable: dict[str, int] = {}
        for i in range(1, len(segs), 2):
            if segs[i][1]:
                n_ = unit_tool_name(segs[i][0])
                trainable[n_] = trainable.get(n_, 0) + 1
        trained: dict[str, int] = {}
        for w, _nt in wins:
            for text, on in w:
                if on:
                    n_ = unit_tool_name(text)
                    trained[n_] = trained.get(n_, 0) + 1
        skipped_tools = [unit_tool_name(segs[1 + 2 * u][0]) for u in skipped if segs[1 + 2 * u][1]]
    except ConvError as e:
        return {"uid": c["uid"], "error": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"uid": c["uid"], "error": f"{type(e).__name__}: {str(e)[:120]}"}
    lines = []
    for w, nt in wins:
        ex = expand_window(w)
        lines.append({"segments": ex, "instance_id": c["uid"], "turns": nt})
    return {"uid": c["uid"], "lines": lines, "n_error_masked": st["n_error_masked"], "user": first[1]["content"], "trainable": trainable, "trained": trained,
            "skipped_trainable": skipped_tools,
            "header_tokens": len(tok.encode(segs[0][0], add_special_tokens=False).ids)}


def render_eval_prompt(c: dict) -> dict:
    assets = _W["assets"]
    first = build_first_messages(c, assets)
    return {"id": "initial:" + c["uid"], "kind": "initial", "prompt_messages": first, "repo": c["repo"], "tree_quality": c["tree_quality"]}


# ------------------------------------------------------------------------------------------------ window statistics
def window_stats(lines: list[dict], tok) -> dict[str, Any]:
    """Token-level facts of rendered windows: sizes, loss-1 tokens, and the mask invariants."""
    ids_ch = tok.token_to_id("<|channel>")
    ids_tc, ids_tce = tok.token_to_id("<|tool_call>"), tok.token_to_id("<tool_call|>")
    ids_trr, ids_che = tok.token_to_id("<tool_response|>"), tok.token_to_id("<channel|>")
    n_tok = n_loss = bad_after = n_after = thought_loss = runs = bad_runs = 0
    lens = []
    for ln in lines:
        toks, mask = [], []
        for text, f in ln["segments"]:
            ids = tok.encode(text, add_special_tokens=False).ids
            toks += ids
            mask += [int(f)] * len(ids)
        lens.append(len(toks))
        n_tok += len(toks)
        n_loss += sum(mask[1:])
        # first token after every tool response must be <|channel> with loss 0
        for i, t in enumerate(toks):
            if t == ids_trr and i + 1 < len(toks):
                n_after += 1
                if toks[i + 1] != ids_ch or mask[i + 1] != 0:
                    bad_after += 1
        # every loss-1 run is exactly one tool call block, and no loss-1 token lies inside a thought channel
        in_thought = False
        for t_, m_ in zip(toks, mask):
            if t_ == ids_ch:
                in_thought = True
            if in_thought and m_:
                thought_loss += 1
            if t_ == ids_che:
                in_thought = False
        i = 1
        while i < len(toks):
            if mask[i] and not mask[i - 1]:
                j = i
                while j < len(toks) and mask[j]:
                    j += 1
                runs += 1
                if toks[i] != ids_tc or toks[j - 1] != ids_tce or ids_tc in toks[i + 1:j] or ids_ch in toks[i:j]:
                    bad_runs += 1
                i = j
            else:
                i += 1
    return {"windows": len(lines), "tokens": n_tok, "loss1_tokens": n_loss, "max_len": max(lens) if lens else 0,
            "p50_len": sorted(lens)[len(lens) // 2] if lens else 0, "over_max_len": sum(x > MAX_LEN for x in lens),
            "after_response_checked": n_after, "after_response_not_channel_or_loss": bad_after,
            "loss1_tokens_inside_thought": thought_loss, "loss1_runs": runs, "loss1_runs_not_exactly_one_call": bad_runs}


def coverage(ok: list[dict]) -> dict[str, Any]:
    """How many trainable (flag=1) call units were actually trained, per tool; skipped = could not fit even alone."""
    tr: dict[str, int] = {}
    td: dict[str, int] = {}
    sk: dict[str, int] = {}
    for r in ok:
        for k, v in r["trainable"].items():
            tr[k] = tr.get(k, 0) + v
        for k, v in r["trained"].items():
            td[k] = td.get(k, 0) + v
        for k in r["skipped_trainable"]:
            sk[k] = sk.get(k, 0) + 1
    a, b = sum(tr.values()), sum(td.values())
    return {"trainable_units": a, "trained_units": b, "skipped_units": sum(sk.values()), "trained_ratio": round(b / a, 6) if a else None,
            "per_tool": {k: {"trained": td.get(k, 0), "trainable": tr[k], "skipped": sk.get(k, 0)} for k in sorted(tr)}}


# ------------------------------------------------------------------------------------------------ main pipeline
def load_all() -> tuple[list[dict], list[dict], dict]:
    """Convert every native/B episode; render-independent conversion failures are counted, not hidden."""
    fails: dict[str, list] = {"native": [], "B": []}
    nat, b = [], []
    for rec in iter_native():
        try:
            nat.append(conv_from_native(rec))
        except ConvError as e:
            fails["native"].append((rec["task_id"], str(e)))
    for rec in iter_b():
        try:
            b.append(conv_from_b(rec))
        except ConvError as e:
            fails["B"].append((rec["instance"], str(e)))
    return nat, b, fails


def write_lines(path: Path, lines: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for ln in lines:
            f.write(json.dumps(ln, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stage", choices=["all"], nargs="?", default="all")
    ap.add_argument("--limit", type=int, default=0, help="(test) first N train episodes only")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args(argv)
    from tokenizers import Tokenizer
    tok_sha = sha256_file(TOK_PATH)
    assert tok_sha == EXPECTED_TOK_SHA, tok_sha
    tok = Tokenizer.from_file(str(TOK_PATH))
    BUILD.mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    nat, b, conv_fail = load_all()
    sel = select(nat, b)
    rep = sel["report"]
    rep["conversion_failures"] = {k: len(v) for k, v in conv_fail.items()}
    train = sel["train_native"] + sel["train_b"]
    if a.limit:
        train = train[:a.limit]
    # ---- render
    with ProcessPoolExecutor(max_workers=a.workers, initializer=_init_worker) as ex:
        results = list(ex.map(render_conv, train, chunksize=4))
        ev_prompts_in = list(ex.map(render_eval_prompt, sel["eval"], chunksize=4))
    by_uid = {c["uid"]: c for c in train}
    render_fail = [(r["uid"], r["error"]) for r in results if "error" in r]
    ok = [r for r in results if "error" not in r]
    rep["render_failures"] = {"n": len(render_fail), "by_reason": {}, "rows": render_fail}
    for _, why in render_fail:
        rep["render_failures"]["by_reason"][why] = rep["render_failures"]["by_reason"].get(why, 0) + 1
    train_lines, valid_lines = [], []
    for r in ok:
        c = by_uid[r["uid"]]
        dest = valid_lines if KR.is_valid(c["instance"], VALID_FRAC) else train_lines
        dest.extend(r["lines"])
    rd = BUILD / "render_8192"
    rd.mkdir(parents=True, exist_ok=True)
    write_lines(rd / "train.jsonl", train_lines)
    write_lines(rd / "valid.jsonl", valid_lines)
    ok_c = [by_uid[r["uid"]] for r in ok]
    stats_train = window_stats(train_lines, tok)
    stats_valid = window_stats(valid_lines, tok)
    summary = (f"{len(ok)} trajectories -> {len(train_lines) + len(valid_lines)} windows ({len(train_lines)} train, {len(valid_lines)} valid), "
               f"{sum(r['n_error_masked'] for r in ok)} error turns untrained (tool), think, single, max_len {MAX_LEN}; loss only on tool-call blocks")
    (BUILD / "render_8192.log").write_text(summary + "\n", encoding="utf-8")
    rep["train"] = {"native": sum(c["tier"] == "native" for c in ok_c), "B": sum(c["tier"] == "B" for c in ok_c),
                    "trajectories_in_valid_split": sum(KR.is_valid(c["instance"], VALID_FRAC) for c in ok_c),
                    "windows_train": len(train_lines), "windows_valid": len(valid_lines), "stats_train": stats_train, "stats_valid": stats_valid,
                    "error_masked_turns": sum(r["n_error_masked"] for r in ok), "coverage": coverage(ok), "header_tokens_p50": sorted(r["header_tokens"] for r in ok)[len(ok) // 2],
                    "header_tokens_max": max(r["header_tokens"] for r in ok)}
    rep["tree"] = {"native": {q: sum(1 for c in ok_c if c["tier"] == "native" and c["tree_quality"] == q) for q in ("kit_original", "none")},
                   "B": {q: sum(1 for c in ok_c if c["tier"] == "B" and c["tree_quality"] == q) for q in ("depth3", "depth2", "depth1", "none")},
                   "eval": {q: sum(1 for p in ev_prompts_in if p["tree_quality"] == q) for q in ("depth3", "depth2", "depth1", "none")},
                   "note": "No snapshot of the B repositories exists locally, so no tree could be built by running find; B trees come from the "
                           "trajectory's own find listings (max depth 2 in the kit), native trees are the harness trees from the kit's user message."}
    # ---- eval prompts (+ 30 mid states of real v10 GPU traces, eval only)
    mid, mid_info = BLT.build_mid_prompts(tok, BLT.load_v10_assets(V3_ASSETS_DIR))
    prompts = [{k: v for k, v in p.items() if k not in ("repo", "tree_quality")} for p in ev_prompts_in] + mid
    write_lines(BUILD / "eval_prompts.jsonl", prompts)
    rep["eval"] = {"n_initial": len(ev_prompts_in), "n_mid": len(mid), "mid_info": mid_info, "eval_prompts_sha256": sha256_file(BUILD / "eval_prompts.jsonl")}
    # ---- instance lists (git-tracked, small)
    (ANALYSIS / "instances_train.txt").write_text("".join(f"{c['uid']}\t{c['tier']}\t{c['repo']}\t{c['n_calls']}\t{c['tree_quality']}\n" for c in sorted(ok_c, key=lambda c: (c["tier"], c["uid"]))))
    (ANALYSIS / "instances_eval.txt").write_text("".join(f"{c['uid']}\t{c['tier']}\t{c['repo']}\t{c['n_calls']}\t{c['tree_quality']}\n" for c in sorted(sel["eval"], key=lambda c: c["uid"])))
    rep["inputs"] = {"tokenizer_sha256": tok_sha, "tokenizer_source": "Kaggle model google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2 (data/lora_p1/tok/train_q4_0_unq)",
                     "kit_files": {n: sha256_file(KIT / n) for n in [NATIVE_FILE, *B_FILES, "lora_index.csv", "lora_manifest.json", "LICENSE.txt"]},
                     "v10_request_sha256": sha256_file(V3_ASSETS_DIR / "v10_request.json"),
                     "serve_template_sha256": sha256_file(BLT.SERVE_TEMPLATE), "kit_build_py_sha256": sha256_file(Path(__file__)),
                     "render_train_sha256": sha256_file(rd / "train.jsonl"), "render_valid_sha256": sha256_file(rd / "valid.jsonl")}
    rep["conversion_failure_rows"] = {k: v for k, v in conv_fail.items()}
    (ANALYSIS / "build_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("train", "eval", "tree", "excluded_httpx", "excluded_over_cap", "excluded_eval_repo_rows", "render_failures", "conversion_failures", "call_cap_used")},
                     indent=1, ensure_ascii=False, default=str)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
