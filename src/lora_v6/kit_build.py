#!/usr/bin/env python3
"""kit_build.py — LoRA v6 data build: the teacher's "fixing steps" only (kanban t_48660de7). CPU only.

Derived from src/lora_v5/kit_build.py (copied here; the v3, v4 and v5 code stay untouched) with exactly the three changes of the v6 design
(reviewer-bot outbox gemma4_lora_v6/design.md, "파일별 계획"); every other rule is the v5 rule (cleaning, wrapper removal, windows2 8,192, R10 loss shape, native = the v4 windows twice, v4 validation file):
  change 1  trained teacher steps = ONLY `edit_file` steps (rule "나", user decision 2026-11-24 00:06, replacing design.md's rule and the r2 rule 1'): the target path q (normalized by the same
            /workspace rule as the calls) is a file of the trajectory's final `model_patch` whose status is `modified` (diff headers `diff --git a/X b/X` of the source parquet row;
            new / renamed / deleted files are not trained) and `path_kind(q) == "other_nested"` (no test path, no file in the repository root). `write_file` and `submit_patch` are NOT trained
            (91.6% of the old submit steps came after the 28th call, which contradicts the 28 budget).
            v5's own conditions still apply on top (a thought must survive cleaning; a call that ended in an error observation is not trained; CJK / emptied / no text -> not trained).
            Every other teacher step (run_command, read_file, write_file, submit_patch, edits of other files, ...) has loss 0 and stays in the history exactly as v5 renders it (its cleaned thought is shown).
  change 2  the teacher windows' first user line "Tool calls allowance" says 28 (v5: 40) = the deployed prompt = the native windows.
  change 3  a teacher window without a loss-1 token is not written (an episode without any trained step yields no window and is reported, it is not a failure).
Output: data/lora_v6_build/render_8192/{train,valid}.jsonl (+ .log) -> vendored examples/tpu/prep_data.py (src/lora_v6/make_tpu_dataset.sh) -> data/lora_v6_ds/ (not uploaded).
Run (needs swegemma 0.2.11): .venv_h0211/bin/python src/lora_v6/kit_build.py all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v5"))        # restore_thoughts.py (unchanged v5 file; v6 does not copy it)
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "src"))

import build_lora_train as BLT  # noqa: E402
import restore_thoughts as RT  # noqa: E402  (step 0: restored.jsonl, wrapper helpers, Scanner loader)
from gemma4_swe_kit import chat as KChat  # noqa: E402
from gemma4_swe_kit.distill import curate as KC  # noqa: E402
from gemma4_swe_kit.distill import render as KR  # noqa: E402

KIT = ROOT / "data" / "lora_v3_kit"
RESTORED = RT.OUT
BUILD = ROOT / "data" / "lora_v6_build"
DS_DIR = ROOT / "data" / "lora_v6_ds"
ANALYSIS = ROOT / "analysis" / "lora_v6"
V3_ASSETS_DIR = ROOT / "data" / "lora_v3"
V4_RENDER = ROOT / "data" / "lora_v4_build" / "render_8192"
TOK_PATH = ROOT / "data" / "lora_p1" / "tok" / "train_q4_0_unq" / "tokenizer.json"   # same bytes as serve_w4a16_ct/tokenizer.json (checked by sha)
EXPECTED_TOK_SHA = "cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f"
EXPECTED_RESTORED_SHA = "eb313b16c8c53f12df81d198db8151b10cd25b91142e0f253cb723e5ce1f6539"
EXPECTED_V4_TRAIN_SHA = "3b14da9e44b8818cd375172fe3142789f56b2d35bb1387f15da29440e04388c5"
EXPECTED_V4_VALID_SHA = "043f1632d81873f9c5cf400d9c44ceeb31bca8aacaffd7693cd6ad6c87b06a37"
EXPECTED_SRC_SHA = "14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1"      # data/lora_v5_src/trajectories.parquet (analysis/lora_v5/src_sha256.txt); `model_patch` is read from it
MAX_LEN = 8192
TEACHER_CALLS = 28            # first user "Tool calls allowance" of teacher windows (v6 design change 2; v5: 40) = the native windows = the deployed prompt
NATIVE_REPEAT = 2             # native windows are the v4 windows (first user says 28)
STOP = "<|tool_response>"
MODEL_HEAD = KR.MODEL_HEAD
# D1' criteria (card t_48660de7; set by the user decision of 2026-11-24 00:06 before the numbers of this build were seen) and the TPU time model (v5 card t_5400271f)
TRAINED_STEPS_RANGE = (665, 679)      # D1'-n: 672 +-1% (the reviewer's scratch build of the same rule); outside -> the implementation does not match the rule -> stop
MIN_TEACHER_LOSS_SHARE = 0.30         # D1'-s: teacher loss-1 tokens / (teacher + native x NATIVE_REPEAT loss-1 tokens)
MAX_TPU_HOURS = 6.5
SELECT_TOOLS = ("edit_file", "write_file")      # edit/write calls: their file paths are matched against the patch (report); only edit_file is ever trained
TRAIN_TOOL = "edit_file"                        # the only trained tool (rule "나")
SUBMIT_TOOL = "submit_patch"                    # NOT trained (rule "나"); the name is used by the report of what the first v6 rule selected
ALLOWED_TRAINED_TOOLS = (TRAIN_TOOL,)
SEC_PER_STEP = 2.80           # v3 (median 2.801 s/step, 4,514 steps) and v4 (2.80 s/step, 1,368 steps) measurements, 2 windows per step, bucket 8192
OVERHEAD_H_CONSERVATIVE = 0.75    # docs/lora_v4_prep.md C12 rule
OVERHEAD_H_DESIGN = 0.5           # design 3-1
OVERHEAD_H_MEASURED_V4 = round((4932 - 1368 * 2.80) / 3600, 3)    # v4 launcher 4,932 s incl. 98 s install, minus 1,368 steps x 2.80 s
EPOCHS, BATCH = 2, 2

CONTEST_TAILS = {"fastapi", "rich", "requests", "httpx"}
CONTEST_REPOS = {"tiangolo/fastapi", "fastapi/fastapi", "textualize/rich", "willmcgugan/rich", "psf/requests", "kennethreitz/requests", "encode/httpx"}
REPO_PATH = {"fastapi": ("tiangolo", "fastapi"), "rich": ("Textualize", "rich"), "requests": ("psf", "requests"), "httpx": ("encode", "httpx")}
OLD_OWNERS = {"fastapi": ["fastapi"], "rich": ["willmcgugan"], "requests": ["kennethreitz"], "httpx": ["encode", "projectdiscovery"]}
PRUNED_TOP = ("docs", "docs_src", "tests", "test_data", "examples", "benchmarks", "assets", "imgs", "questions", "site", "g3doc", "google3")
CJK_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")     # same ranges as src/lora_v4/build_native_rft.py
PHASE_LINE_RE = re.compile(r"^#+[ \t]*Phase[ \t]+\d+[^\n]*(?:\n|$)", re.M)       # a line that starts with '#' and continues with `Phase <digits>`
OPENHANDS_TOOL_RE = re.compile(r"\b(?:execute_bash|str_replace_editor|task_tracker)\b")
ALLOW_RE = re.compile(r"- Tool calls allowance: (\d+) calls")
LEFTOVER_ROOT_RE = re.compile(r"/workspace/[\w.-]+__[\w.-]+__[\w.-]+")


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
    """Tool calls that count against the harness budget = all calls minus submit_patch/get_status. Equals the kit's own `tool_calls` field."""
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


def unwrap_commands(msgs: list[dict]) -> dict[str, int]:
    """Rule 5: strip the kit's `__public_sft_output` shell wrapper from every run_command, in place; the inner command stays. Returns counts."""
    n_wrapped = n_other_cwd = 0
    for m in msgs:
        if m["role"] != "assistant":
            continue
        for tc in m.get("tool_calls") or []:
            fn = tc["function"]
            if fn["name"] != "run_command":
                continue
            u = RT.unwrap(fn["arguments"].get("command", ""))
            if u is None:
                continue
            cwd, inner = u
            fn["arguments"]["command"] = inner
            n_wrapped += 1
            n_other_cwd += cwd != "/workspace"
    return {"wrapped": n_wrapped, "wrapped_with_cwd_other_than_workspace": n_other_cwd}


def conv_from_b(rec: dict) -> dict:
    """v3 conversion of a kit external-B row into messages (kit user parsed, calls with parsed args, tool results as stored)."""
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
    """Rebuild the 3-level workspace tree the harness prints from the trajectory's own `find /workspace -maxdepth k` listings (v3 rule, unchanged).
    Called BEFORE the shell wrapper is removed, exactly as in v3."""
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


# ------------------------------------------------------------------------------------------------ v6 change 1: file list of the final patch, step selection
def norm_path(p: str, root: str | None = None) -> str:
    """The calls' path rule (restore_thoughts.align `path()`): working folder -> /workspace, then relative to /workspace; a leading `./` is dropped.
    Applied to the calls' `filepath` AND to the paths of the patch headers, so both sides are compared in the same form."""
    if root:
        p = p.replace(root, "/workspace")
    if p == "/workspace":
        return ""
    if p.startswith("/workspace/"):
        p = p[len("/workspace/"):]
    while p.startswith("./"):
        p = p[2:]
    return p


def patch_files(patch: str, root: str | None = None) -> dict[str, Any]:
    """Files changed by a unified diff, read from its `diff --git a/X b/Y` header lines only: {files: {normalized path: new|deleted|renamed|modified}, headers, unparsed}.
    `a/P b/P` is split at the one place where both sides are equal (so a path containing ` b/` or a space is read right); a rename (a != b) lists both paths.
    A header that cannot be read (git-quoted name) is counted in `unparsed`, never guessed."""
    files: dict[str, str] = {}
    headers = unparsed = 0
    cur: list[str] = []
    for ln in (patch or "").splitlines():
        if ln.startswith("diff --git "):
            headers += 1
            rest = ln[len("diff --git "):]
            cur = []
            if not rest.startswith("a/"):
                unparsed += 1
                continue
            body = rest[2:]
            n = len(body)
            ab: tuple[str, str] | None = None
            if n >= 4 and (n - 3) % 2 == 0:
                half = body[:(n - 3) // 2]
                if body == f"{half} b/{half}":
                    ab = (half, half)
            if ab is None:
                m = re.match(r"^(.+?) b/(.+)$", body)
                ab = (m[1], m[2]) if m else None
            if ab is None:
                unparsed += 1
                continue
            cur = sorted({norm_path(ab[0], root), norm_path(ab[1], root)})
            for q in cur:
                files.setdefault(q, "modified")
            if ab[0] != ab[1]:
                for q in cur:
                    files[q] = "renamed"
        elif cur and ln.startswith("new file mode"):
            for q in cur:
                files[q] = "new"
        elif cur and ln.startswith("deleted file mode"):
            for q in cur:
                files[q] = "deleted"
    return {"files": files, "headers": headers, "unparsed": unparsed}


def path_kind(q: str) -> str:
    """Kind of file an edit/write targets (part of the SELECTION RULE "나", and reported): `test_path` = a tests/test directory, a `test_*` / `*_test.py` / conftest file;
    `top_level_file` = a file directly in the repository root (where agents drop reproduction scripts); `other_nested` = everything else.
    step_selected trains only `other_nested` files: the grader overwrites test files with the hidden tests, and the top-level files of the final `model_patch` are mostly
    scratch scripts the teacher left in the working folder (the patch is the whole git diff of that folder)."""
    parts = q.split("/")
    b = parts[-1]
    if any(x in ("tests", "test") for x in parts[:-1]) or b.startswith("test_") or b.endswith("_test.py") or b == "conftest.py":
        return "test_path"
    return "top_level_file" if len(parts) == 1 else "other_nested"


def step_selected(tool: str, args: dict, files: dict, root: str | None = None) -> bool:
    """Rule "나" (user decision 2026-11-24 00:06): a teacher step carries loss only if it is an `edit_file` on a file `q` that (a) is in the final `model_patch`
    with the status `modified` (`files` = patch_files()["files"], q -> status; new / renamed / deleted are not trained) and (b) has `path_kind(q) == "other_nested"`
    (no test path, no top-level file). `write_file`, `submit_patch`, `run_command`, `read_file` and everything else are history only (loss 0).
    (Whether the step also keeps a thought / is no error observation is decided by classify_steps, the v5 rules.)"""
    if tool == TRAIN_TOOL:
        fp = args.get("filepath")
        if not isinstance(fp, str):
            return False
        q = norm_path(fp, root)
        if files.get(q) != "modified":
            return False                                              # not a file of the final patch, or a new / renamed / deleted one
        return path_kind(q) == "other_nested"                         # no test path, no top-level file
    return False


def in_final_patch(tool: str, args: dict, files: dict, root: str | None = None) -> bool:
    """REPORT ONLY: the selection rule of the FIRST v6 build (an edit/write whose path is in the final patch, or submit_patch; nothing else). Its train sha 01e0b266... is discarded;
    this is used to count what rule "나" dropped from it."""
    fp = args.get("filepath")
    return tool == SUBMIT_TOOL or (tool in SELECT_TOOLS and isinstance(fp, str) and norm_path(fp, root) in files)


def match_facts(msgs: list[dict], pinfo: dict, root: str | None) -> dict[str, Any]:
    """How the calls' paths met the patch's file list (report only): per tool how many edit/write calls hit / missed the list; misses whose file NAME is in the list (a path-rule
    suspect), calls with a path that is not under /workspace-relative form; patch files that no edit/write call touched (changed some other way, e.g. a shell command)."""
    files = pinfo["files"]
    hit_files: set[str] = set()
    out: Counter = Counter()
    near: list[tuple[str, str]] = []
    base = {q.rsplit("/", 1)[-1] for q in files}
    for m in msgs:
        if m["role"] != "assistant":
            continue
        fn = m["tool_calls"][0]["function"]
        if fn["name"] not in SELECT_TOOLS:
            continue
        fp = fn["arguments"].get("filepath")
        q = norm_path(fp, root) if isinstance(fp, str) else None
        out[f"{fn['name']}_calls"] += 1
        if q is None:
            out[f"{fn['name']}_no_filepath"] += 1
        elif q in files:
            out[f"{fn['name']}_in_patch"] += 1
            hit_files.add(q)
            out[f"{fn['name']}_in_patch_{files[q]}_file"] += 1
        else:
            out[f"{fn['name']}_not_in_patch"] += 1
            if q.startswith("/"):
                out[f"{fn['name']}_absolute_path_outside_workspace"] += 1
            if q.rsplit("/", 1)[-1] in base:
                out[f"{fn['name']}_not_in_patch_but_file_name_in_patch"] += 1
                near.append((fn["name"], q))
    unmatched = sorted(q for q in files if q not in hit_files)
    return {"counts": dict(out), "near_miss": near, "patch_files": len(files), "patch_files_hit_by_an_edit_or_write_call": len(hit_files), "patch_files_without_such_call": unmatched,
            "patch_headers": pinfo["headers"], "patch_headers_unparsed": pinfo["unparsed"], "patch_file_status": dict(Counter(files.values()))}


# ------------------------------------------------------------------------------------------------ contamination helpers (v3, unchanged)
def contest_repo_hit(repo: str) -> bool:
    r = repo.lower()
    return r in CONTEST_REPOS or r.split("/")[-1] in CONTEST_TAILS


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


# ------------------------------------------------------------------------------------------------ thoughts: cleaning (rule 4)
def clean_step_text(parts: list[dict], root: str, scanner_cls) -> dict[str, Any]:
    """Raw restored text of one step (chronological parts joined with a blank line) -> cleaned text and what each rule did.
    Order: path -> Scanner -> heading lines -> strip. `cjk` is judged on the raw text (a text with CJK characters makes the step untrainable)."""
    raw = "\n\n".join(p["text"].strip() for p in parts if p["text"].strip())
    info: dict[str, Any] = {"raw_chars": len(raw), "cjk": bool(CJK_RE.search(raw))}
    t = raw
    info["path_repl"] = t.count(root)
    t = t.replace(root, "/workspace")
    t, delta = scanner_cls().clean(t)
    info["sanitize"] = delta
    info["heading_lines"] = len(PHASE_LINE_RE.findall(t))
    if info["heading_lines"]:
        t = PHASE_LINE_RE.sub("", t)
        t = re.sub(r"\n{3,}", "\n\n", t)
    t2 = t.strip()
    info["strip_changed"] = t2 != t
    info["text"] = t2
    info["emptied"] = bool(raw) and not t2
    info["openhands_tool_names"] = len(OPENHANDS_TOOL_RE.findall(t2))
    info["leftover_root_like"] = len(LEFTOVER_ROOT_RE.findall(t2))
    info["redacted_marker"] = t2.count("[REDACTED_")
    return info


def error_turns(msgs: list[dict]) -> set[int]:
    """Indices (in msgs) of assistant turns whose tool call produced an error observation of the kit's `tool` kind (SWE-Lego rule; v3 function)."""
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


CAT_TRAINED, CAT_NO_TEXT, CAT_CJK, CAT_EMPTIED, CAT_ERROR = "trained", "no_text", "cjk", "emptied_by_cleaning", "error_observation"
CAT_CONTEXT = "not_selected"          # v6: the thought survives cleaning and the call is no error, but the step is not a fixing step -> history only (loss 0, thought shown as in v5)


def classify_steps(msgs: list[dict], restored_steps: list[dict], root: str, scanner_cls, selected: list[bool]) -> tuple[list[dict], list[str], list[str]]:
    """Per step (assistant message order): cleaned text info, category, and the thought shown in the history. `msgs` must already have the shell wrapper removed,
    so that the error rule sees the real command (with the wrapper, the kit's `main_program` reads `cd /workspace ...` as the program `workspace`, not the program that ran)."""
    n_asst = sum(1 for m in msgs if m["role"] == "assistant")
    if n_asst != len(restored_steps) or n_asst != len(selected):
        raise ConvError(f"step_count {n_asst} != {len(restored_steps)} / {len(selected)}")
    err_steps = {k // 2 for k in error_turns(msgs)}
    infos, cats, shown = [], [], []
    for u, s in enumerate(restored_steps):
        info = clean_step_text(s["parts"], root, scanner_cls)
        if info["raw_chars"] == 0:
            cat, hist = CAT_NO_TEXT, ""
        elif info["cjk"]:
            cat, hist = CAT_CJK, ""                     # CJK text is neither trained nor shown
        elif info["emptied"]:
            cat, hist = CAT_EMPTIED, ""
        elif u in err_steps:
            cat, hist = CAT_ERROR, info["text"]         # real text, call ended in an error observation: history only (loss 0, as v3/v4)
        elif not selected[u]:
            cat, hist = CAT_CONTEXT, info["text"]       # v6 change 1: not a fixing step -> history only, loss 0
        else:
            cat, hist = CAT_TRAINED, info["text"]
        info["error_step"] = u in err_steps
        info["selected"] = bool(selected[u])
        infos.append(info)
        cats.append(cat)
        shown.append(hist)
    return infos, cats, shown


def apply_thoughts(msgs: list[dict], shown: list[str]) -> list[dict]:
    out = json.loads(json.dumps(msgs))
    u = 0
    for m in out:
        if m["role"] == "assistant":
            m["reasoning_content"] = shown[u]
            m["reasoning"] = shown[u]       # the kit/vLLM preprocessing only keeps `reasoning` (copied to reasoning_content)
            u += 1
    return out


# ------------------------------------------------------------------------------------------------ re-render
class TStr(str):
    """Target segment text that remembers its (text, loss) pieces; the window code hands the same str object back."""
    pieces: list


def build_first_messages(c: dict, assets: dict, tool_calls: int = TEACHER_CALLS) -> list[dict]:
    """v10 system + single_v10 first user; only the `Tool calls allowance` value is changed (the harness prompt builder reads GT.V10_BUDGET, patched for the call)."""
    import gold_traj as GT
    task = SimpleNamespace(repo=c["repo"], problem_statement=c["problem"], hints_text=c["hints"], instance_id=c["instance"])
    old = GT.V10_BUDGET
    GT.V10_BUDGET = {**old, "tool_calls": tool_calls}
    try:
        user = GT.build_user_prompt(task, c["tree"], "single_v10")
    finally:
        GT.V10_BUDGET = old
    assert f"- Tool calls allowance: {tool_calls} calls" in user, "budget line not found"
    return [{"role": "system", "content": assets["system_request"]}, {"role": "user", "content": user}]


_RENDERER: list = []


def renderer() -> KChat.ChatRenderer:
    if not _RENDERER:
        _RENDERER.append(KChat.ChatRenderer.from_file(str(BLT.SERVE_TEMPLATE)))
    return _RENDERER[0]


def make_segs(first: list[dict], conv_msgs: list[dict], tools: list[dict], flags: list[int]) -> list[tuple[str, int]]:
    """[(text, train)] alternating context / target like kit `spans`. `conv_msgs` already carry the thoughts to show (`reasoning` / `reasoning_content`).
    A step with flag 1 is a TStr with pieces (thought head + thought + `\\n<channel|>`, 1) (call, 1) (stop, 1); every other step is one loss-0 piece.
    A step without a thought is rendered by the serving template exactly as served: no channel at all, the call follows directly."""
    msgs = first + conv_msgs
    cache: dict[int, str] = {}

    def R(n: int) -> str:
        if n not in cache:
            # vLLM-faithful render: content passed as parts (system text gets the template's trailing space), `reasoning` kept, tools normalized
            cache[n] = renderer().render(msgs[:n], tools, add_generation_prompt=False, chat_template_kwargs={"enable_thinking": True})
        return cache[n]

    if msgs[-1]["role"] == "assistant" and not msgs[-1].get("tool_calls"):
        raise ConvError("final_text_message_not_expected")
    full = R(len(msgs))
    out: list[tuple[str, int]] = []
    pos = 0
    u = 0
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
        thought = m["reasoning_content"]
        flag = flags[u]
        if thought.strip():
            th = f"<|channel>thought\n{thought}\n<channel|>"
            if not seg.startswith(th) or not seg.endswith(STOP):
                raise ConvError("segment_shape")
            call = seg[len(th):-len(STOP)]
        else:
            if flag:
                raise ConvError("flag_without_thought")
            if seg.startswith("<|channel>") or not seg.endswith(STOP):
                raise ConvError("segment_shape_empty_thought")
            th, call = "", seg[:-len(STOP)]
        if not (call.startswith("<|tool_call>") and call.endswith("<tool_call|>") and call.count("<|tool_call>") == 1):
            raise ConvError("call_shape")
        ts = TStr(seg)
        ts.pieces = [(th, 1), (call, 1), (STOP, 1)] if flag else [(seg, 0)]
        out.append((ts, flag))
        pos = b
        u += 1
    if pos < len(full):
        out.append((full[pos:], 0))
    return out


def windows2(segs: list[tuple[str, int]], encode, max_len: int, ctx_turns: int = 2) -> tuple[list[tuple[list[list], int, tuple[int, int, int]]], list[int]]:
    """v3 `windows2` (kit `render.windows` amended: last unit of a window counted by its target tokens only, context 2->1->0 units, a unit that cannot fit even alone
    is skipped and returned, never `break`). Unit u = (target segment 1+2u, the context segment after it). Each window also reports (first unit shown, first unit trained, end)."""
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

    res: list[tuple[list[list], int, tuple[int, int, int]]] = []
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
            res.append((w, trained, (start, s, e)))
        s = e
    return res, skipped


def unit_tool_name(text: str) -> str:
    m = re.search(r"<\|tool_call>call:(\w+)", str(text))
    return m.group(1) if m else "?"


def expand_window(w: list[list]) -> list[list]:
    res = []
    for text, on in w:
        if on and isinstance(text, TStr):
            res.extend([t, int(f)] for t, f in text.pieces if t)
        else:
            res.append([str(text), 0])
    return res


# ------------------------------------------------------------------------------------------------ worker
_W: dict[str, Any] = {}


def _init_worker() -> None:
    from tokenizers import Tokenizer
    _W["tok"] = Tokenizer.from_file(str(TOK_PATH))
    _W["assets"] = BLT.load_v10_assets(V3_ASSETS_DIR)
    _W["Scanner"] = RT.load_scanner_class()
    _W["valset"] = valset_keys()


def render_episode(c: dict, restored_steps: list[dict], root: str, tok=None, assets=None, scanner_cls=None, valset=None, tool_calls: int = TEACHER_CALLS) -> dict:
    """Episode (kit conv + restored steps) -> windows and every per-step fact the report needs. Raises ConvError for an episode that cannot be rendered."""
    tok = tok or _W["tok"]
    assets = assets or _W["assets"]
    scanner_cls = scanner_cls or _W["Scanner"]
    valset = valset or _W.get("valset")
    msgs = c["msgs"]
    if not isinstance(c.get("model_patch"), str):
        raise ConvError("no_model_patch")
    err_wrapped = sorted(k // 2 for k in error_turns(msgs))       # what the v3 rule says on the wrapped commands (step 0 counted 256 this way), for the report only
    wrap = unwrap_commands(msgs)
    pinfo = patch_files(c["model_patch"], root)
    calls = [m["tool_calls"][0]["function"] for m in msgs if m["role"] == "assistant"]
    selected = [step_selected(fn["name"], fn["arguments"], pinfo["files"], root) for fn in calls]
    match = match_facts(msgs, pinfo, root)
    infos, cats, shown = classify_steps(msgs, restored_steps, root, scanner_cls, selected)
    cm = apply_thoughts(msgs, shown)
    flags = [1 if cat == CAT_TRAINED else 0 for cat in cats]
    first = build_first_messages(c, assets, tool_calls)
    segs = make_segs(first, cm, assets["tools"], flags)
    enc = lambda t: tok.encode(t, add_special_tokens=False).ids   # noqa: E731
    wins, skipped = windows2(segs, enc, MAX_LEN)
    if not wins and any(flags):
        raise ConvError("no_window")          # a trainable step exists but no window could hold it; an episode with no trained step at all is fine in v6 (no window, reported)
    n_units = len(flags)
    on_windows = [0] * n_units
    loss_tokens = [0] * n_units
    unit_loss_len: dict[int, int] = {}
    for w, _nt, (start, s, e) in wins:
        for u in range(s, e):
            if segs[1 + 2 * u][1]:
                on_windows[u] += 1
                if u not in unit_loss_len:
                    unit_loss_len[u] = sum(len(enc(t)) for t, f in segs[1 + 2 * u][0].pieces if f)
                loss_tokens[u] += unit_loss_len[u]
    steps = []
    for u in range(n_units):
        th_tok = len(enc(shown[u])) if cats[u] == CAT_TRAINED else 0
        steps.append({"k": u, "tool": msgs[2 * u]["tool_calls"][0]["function"]["name"], "selected": selected[u], "in_final_patch": in_final_patch(calls[u]["name"], calls[u]["arguments"], pinfo["files"], root), "patch_status": (pinfo["files"].get(norm_path(calls[u]["arguments"].get("filepath") or "", root)) if calls[u]["name"] in SELECT_TOOLS else None),
                      "path_kind": (path_kind(norm_path(calls[u]["arguments"].get("filepath") or "", root)) if calls[u]["name"] in SELECT_TOOLS else None), "cat": cats[u], "chars": len(infos[u]["text"]) if cats[u] == CAT_TRAINED else 0,
                      "thought_tokens": th_tok, "on_windows": on_windows[u], "loss_tokens": loss_tokens[u],
                      "path_repl": infos[u]["path_repl"], "sanitize": infos[u]["sanitize"], "heading_lines": infos[u]["heading_lines"], "cjk": infos[u]["cjk"],
                      "emptied": infos[u]["emptied"], "raw_chars": infos[u]["raw_chars"], "strip_changed": infos[u]["strip_changed"], "error_step": infos[u]["error_step"],
                      "openhands_tool_names": infos[u]["openhands_tool_names"], "leftover_root_like": infos[u]["leftover_root_like"], "redacted_marker": infos[u]["redacted_marker"]})
    skipped_steps = [{"k": u, "cat": cats[u], "tool": steps[u]["tool"]} for u in skipped if segs[1 + 2 * u][1]]
    lines = [{"segments": expand_window(w), "instance_id": c["uid"], "steps": [s, e]} for w, _nt, (start, s, e) in wins]
    hits = text_hits(conv_text({**c, "msgs": cm}), *valset) if valset else []
    return {"uid": c["uid"], "repo": c["repo"], "lines": lines, "steps": steps, "skipped_trainable": skipped_steps, "wrap": wrap, "hits": hits,
            "header_tokens": len(enc(segs[0][0])), "tree_quality": c["tree_quality"], "n_calls": c["n_calls"], "n_skipped_units": len(skipped), "match": match,
            "error_steps_wrapped_rule": err_wrapped, "error_steps_unwrapped_rule": sorted(s["k"] for s in steps if s["error_step"])}


def load_model_patches(ids: set[str]) -> dict[str, str]:
    """`model_patch` of the source parquet rows (kit `id` == `trajectory_id`); only the two small columns are read (the file's sha is checked in main)."""
    import pyarrow.parquet as pq
    out: dict[str, str] = {}
    for b in pq.ParquetFile(RT.SRC).iter_batches(batch_size=256, columns=["trajectory_id", "model_patch"]):
        for tid, mp in zip(b.column(0).to_pylist(), b.column(1).to_pylist()):
            if tid in ids:
                out[tid] = mp or ""
    return out


def _med(xs):
    xs = list(xs)
    return st.median(xs) if xs else None


def _mean(xs):
    xs = list(xs)
    return round(st.mean(xs), 1) if xs else None


def _render_job(job: tuple[dict, list[dict], str]) -> dict:
    c, steps, root = job
    try:
        return render_episode(c, steps, root)
    except ConvError as e:
        return {"uid": c["uid"], "error": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"uid": c["uid"], "error": f"{type(e).__name__}: {str(e)[:160]}"}


# ------------------------------------------------------------------------------------------------ checks on rendered windows
def window_stats(lines: list[dict], tok) -> dict[str, Any]:
    """Token-level facts of rendered TEACHER windows: sizes, loss-1 tokens, and the mask invariant that every loss-1 run is exactly one model turn:
    `<|channel>` .. one `<channel|>` .. one tool call .. `<|tool_response>`."""
    ids_ch, ids_che = tok.token_to_id("<|channel>"), tok.token_to_id("<channel|>")
    ids_tc, ids_tce = tok.token_to_id("<|tool_call>"), tok.token_to_id("<tool_call|>")
    ids_stop, ids_trr = tok.token_to_id("<|tool_response>"), tok.token_to_id("<tool_response|>")
    n_tok = n_loss = runs = bad_runs = no_loss_windows = 0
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
        no_loss_windows += sum(mask[1:]) == 0          # v6 change 3: a teacher window without a loss-1 token must not exist
        i = 1
        while i < len(toks):
            if mask[i] and not mask[i - 1]:
                j = i
                while j < len(toks) and mask[j]:
                    j += 1
                runs += 1
                run = toks[i:j]
                ok = (run[0] == ids_ch and run[-1] == ids_stop and run.count(ids_ch) == 1 and run.count(ids_che) == 1 and run.count(ids_tc) == 1 and run.count(ids_tce) == 1
                      and run.index(ids_ch) < run.index(ids_che) < run.index(ids_tc) < run.index(ids_tce) and run.count(ids_stop) == 1 and run.count(ids_trr) == 0)
                bad_runs += not ok
                i = j
            else:
                i += 1
    return {"windows": len(lines), "tokens": n_tok, "loss1_tokens": n_loss, "max_len": max(lens) if lens else 0, "p50_len": sorted(lens)[len(lens) // 2] if lens else 0,
            "over_max_len": sum(x > MAX_LEN for x in lens), "loss1_runs": runs, "loss1_runs_not_exactly_one_thought_call_turn": bad_runs,
            "windows_without_loss_tokens": no_loss_windows}


def mask_invariants(steps_by_episode: list[list[dict]]) -> dict[str, Any]:
    """The D1 mask invariant counted from the per-step audit of the render: steps without a thought (no text / CJK / emptied by cleaning) and steps whose call ended in an
    error observation have 0 loss tokens and 0 trained windows; every trained step is trained at most once, and a trained step has loss tokens."""
    zero_violations = one_violations = 0
    per_cat = Counter()
    zero_loss_by_cat: Counter = Counter()
    for steps in steps_by_episode:
        for s in steps:
            per_cat[s["cat"]] += 1
            if s["cat"] != CAT_TRAINED:
                zero_loss_by_cat[s["cat"]] += s["loss_tokens"]
                if s["loss_tokens"] != 0 or s["on_windows"] != 0:
                    zero_violations += 1
            elif s["on_windows"] > 1 or (s["on_windows"] == 1 and s["loss_tokens"] <= 0):
                one_violations += 1
    return {"steps_by_category": dict(per_cat), "loss_tokens_in_untrained_categories": dict(zero_loss_by_cat), "untrained_steps_with_loss": zero_violations,
            "trained_steps_more_than_once_or_without_loss": one_violations}


def check_window_lines(lines: list[dict], root_dirs: list[str] | None = None) -> dict[str, Any]:
    """File-level checks of the written teacher windows, independent of the build's bookkeeping: `__public_sft` anywhere, every loss-1 thought non-empty and free of CJK /
    `Phase <n>` heading lines / OpenHands tool names / the original working folders, always followed by one call piece and the stop piece, no loss-1 piece outside such a turn."""
    out: Counter = Counter()
    head = "<|channel>thought\n"
    for ln in lines:
        segs = ln["segments"]
        out["windows"] += 1
        out["public_sft_windows"] += "__public_sft" in "".join(t for t, _ in segs)
        allow = ALLOW_RE.findall(segs[0][0])           # the first user message sits in the window's first (header) segment
        out["allowance_28_windows"] += allow == ["28"]
        out["allowance_other_windows"] += allow != ["28"]
        i = 0
        while i < len(segs):
            t, f = segs[i]
            if f and t.startswith(head):
                th = t[len(head):]
                out["trained_turns"] += 1
                body = th[:-len("\n<channel|>")] if th.endswith("\n<channel|>") else None
                ok_shape = body is not None and i + 2 < len(segs) and segs[i + 1][1] == 1 and segs[i + 1][0].startswith("<|tool_call>") and list(segs[i + 2]) == [STOP, 1]
                out["bad_shape"] += not ok_shape
                if i + 1 < len(segs):
                    out["trained_tool_" + unit_tool_name(segs[i + 1][0])] += 1
                if body is not None:
                    out["empty_thought"] += not body.strip()
                    out["thought_cjk"] += bool(CJK_RE.search(body))
                    out["thought_phase_heading"] += bool(PHASE_LINE_RE.search(body))
                    out["thought_openhands_name"] += bool(OPENHANDS_TOOL_RE.search(body))
                    out["thought_leftover_root_like"] += bool(LEFTOVER_ROOT_RE.search(body))
                    out["thought_redacted"] += "[REDACTED_" in body
                    for r in root_dirs or []:
                        out["thought_has_original_root"] += r in body
                i += 3
            else:
                if f:
                    out["loss1_piece_outside_a_turn"] += 1
                i += 1
    return dict(out)


def coverage(results: list[dict]) -> dict[str, Any]:
    """Trainable (flag 1) steps, how many were really trained (on in exactly one window), skipped = could not fit even alone; per tool."""
    tr, td = Counter(), Counter()
    skipped = 0
    for r in results:
        for s in r["steps"]:
            if s["cat"] == CAT_TRAINED:
                tr[s["tool"]] += 1
                td[s["tool"]] += s["on_windows"] == 1
        skipped += len(r["skipped_trainable"])
    a, b = sum(tr.values()), sum(td.values())
    return {"trainable_units": a, "trained_units": b, "skipped_units": skipped, "trained_ratio": round(b / a, 6) if a else None,
            "per_tool": {k: {"trainable": tr[k], "trained": td[k]} for k in sorted(tr)}}


def pct(a: float, b: float) -> float | None:
    return round(100.0 * a / b, 2) if b else None


def teacher_loss_share(teacher_loss_tokens: int, native_loss_tokens_per_copy: int, repeat: int = NATIVE_REPEAT) -> float | None:
    """D1'-s: the teacher's share of all loss-1 tokens in one training epoch = teacher / (teacher + native x repeat) (the native windows are in the train file `repeat` times)."""
    tot = teacher_loss_tokens + native_loss_tokens_per_copy * repeat
    return teacher_loss_tokens / tot if tot else None


def tpu_estimate(windows_per_epoch: int) -> dict[str, Any]:
    """Steps = EPOCHS x ceil(windows per epoch / BATCH): the trainer draws 2 windows per step from a fresh permutation each epoch (v3: 4,513 windows -> 2,257 steps per epoch,
    4,514 in total; v4: 1,368 windows -> 684 per epoch, 1,368 in total). 2.80 s/step measured."""
    steps = EPOCHS * -(-windows_per_epoch // BATCH)
    train_h = steps * SEC_PER_STEP / 3600
    return {"windows_per_epoch": windows_per_epoch, "steps": steps, "train_hours": round(train_h, 3),
            "total_hours_conservative_0.75": round(train_h + OVERHEAD_H_CONSERVATIVE, 3), "total_hours_design_0.5": round(train_h + OVERHEAD_H_DESIGN, 3),
            "total_hours_measured_v4_overhead": round(train_h + OVERHEAD_H_MEASURED_V4, 3), "overhead_measured_v4_hours": OVERHEAD_H_MEASURED_V4,
            "basis": "v3 median 2.801 s/step (4,513 windows -> 4,514 steps, docs 작업총정리 'LoRA v3 TPU 학습 완료'); v4 2.80 s/step (1,368 windows -> 1,368 steps); "
                     "every window is padded to the 8,192 bucket, so a step costs the same whatever the thought length"}


# ------------------------------------------------------------------------------------------------ main pipeline
def native_contamination(ids: set[str], nums: dict[str, set[str]]) -> dict[str, Any]:
    """The v4 native windows are copied, not rebuilt: re-check them here (instances, repos, text) so that the whole train file is covered."""
    tr_rows = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_train.txt").read_text().splitlines() if ln.strip()]       # uid, repo, steps, windows
    va_rows = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_valid.txt").read_text().splitlines() if ln.strip()]
    tr_inst = {r[0].split("#")[0] for r in tr_rows}
    va_inst = {r[0].split("#")[0] for r in va_rows}
    tr_repos, va_repos = {r[1].lower() for r in tr_rows}, {r[1].lower() for r in va_rows}
    text_n = 0
    hits: list = []
    for name in ("train.jsonl", "valid.jsonl"):
        for ln in open(V4_RENDER / name, encoding="utf-8"):
            text_n += 1
            d = json.loads(ln)
            h = text_hits("".join(t for t, _ in d["segments"]), ids, nums)
            if h:
                hits.append((name, d["instance_id"], h[:3]))
    return {"native_train_instances": len(tr_inst), "native_valid_instances": len(va_inst), "native_train_repos": len(tr_repos), "native_valid_repos": len(va_repos),
            "contest_repo_or_fork_hits": sorted(r for r in tr_repos | va_repos if contest_repo_hit(r)),
            "instances_in_valset_ids": sorted((tr_inst | va_inst) & ids), "train_valid_repo_overlap": sorted(tr_repos & va_repos), "train_valid_instance_overlap": sorted(tr_inst & va_inst),
            "windows_text_checked": text_n, "windows_with_id_or_pr_text_hits": hits}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stage", choices=["all"], nargs="?", default="all")
    ap.add_argument("--limit", type=int, default=0, help="(test) first N teacher episodes only")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--build-dir", type=Path, default=BUILD)
    ap.add_argument("--analysis-dir", type=Path, default=ANALYSIS)
    a = ap.parse_args(argv)
    from tokenizers import Tokenizer
    # ---- inputs and their hashes
    tok_sha = sha256_file(TOK_PATH)
    assert tok_sha == EXPECTED_TOK_SHA, tok_sha
    tok = Tokenizer.from_file(str(TOK_PATH))
    restored_sha = sha256_file(RESTORED)
    assert restored_sha == EXPECTED_RESTORED_SHA, restored_sha
    v4_train_sha, v4_valid_sha = sha256_file(V4_RENDER / "train.jsonl"), sha256_file(V4_RENDER / "valid.jsonl")
    assert (v4_train_sha, v4_valid_sha) == (EXPECTED_V4_TRAIN_SHA, EXPECTED_V4_VALID_SHA), (v4_train_sha, v4_valid_sha)
    src_sha = sha256_file(RT.SRC)
    assert src_sha == EXPECTED_SRC_SHA, src_sha
    a.build_dir.mkdir(parents=True, exist_ok=True)
    a.analysis_dir.mkdir(parents=True, exist_ok=True)
    rd = a.build_dir / "render_8192"
    rd.mkdir(parents=True, exist_ok=True)
    recs = {r["instance"]: r for r in map(json.loads, open(RESTORED, encoding="utf-8"))}
    cands, cinfo = RT.candidate_ids()
    assert len(cands) == 593 and set(cands) == set(recs), (len(cands), len(recs))        # rule 1: all 593
    cands = sorted(cands)
    if a.limit:
        cands = cands[:a.limit]
    kit_rows = RT.load_kit_rows(set(cands))
    assert set(kit_rows) == set(cands)
    patches = load_model_patches({recs[i]["id"] for i in cands})
    jobs, conv_fail = [], []
    for inst in cands:
        kit = kit_rows[inst]
        r = recs[inst]
        assert kit["id"] == r["id"]
        try:
            c = conv_from_b(kit)
            if r["id"] not in patches:
                raise ConvError("no_source_row_for_model_patch")
            c["model_patch"] = patches[r["id"]]
        except ConvError as e:
            conv_fail.append((inst, str(e)))
            continue
        jobs.append((c, r["steps"], r["root"]))
    del kit_rows
    # ---- render
    with ProcessPoolExecutor(max_workers=a.workers, initializer=_init_worker) as ex:
        results = list(ex.map(_render_job, jobs, chunksize=2))
    render_fail = [(r["uid"], r["error"]) for r in results if "error" in r]
    if render_fail:
        print(f"RENDER FAILURES {len(render_fail)}: {render_fail[:5]}", file=sys.stderr)
    ok = sorted((r for r in results if "error" not in r), key=lambda r: r["uid"])
    teacher_lines = [ln for r in ok for ln in r["lines"]]
    # ---- compose: teacher windows + native (v4) windows x2; validation = the v4 file, byte for byte
    native_raw = (V4_RENDER / "train.jsonl").read_text(encoding="utf-8")
    native_lines = [json.loads(l) for l in native_raw.splitlines()]
    with open(rd / "train.jsonl", "w", encoding="utf-8") as f:
        for ln in teacher_lines:
            f.write(json.dumps(ln, ensure_ascii=False) + "\n")
        for _ in range(NATIVE_REPEAT):
            f.write(native_raw)
    shutil.copyfile(V4_RENDER / "valid.jsonl", rd / "valid.jsonl")
    assert sha256_file(rd / "valid.jsonl") == EXPECTED_V4_VALID_SHA
    n_valid = sum(1 for _ in open(rd / "valid.jsonl", encoding="utf-8"))
    w_epoch = len(teacher_lines) + NATIVE_REPEAT * len(native_lines)
    est = tpu_estimate(w_epoch)
    # ---- statistics
    all_steps = [s for r in ok for s in r["steps"]]
    trained = [s for s in all_steps if s["cat"] == CAT_TRAINED]                  # trainable: a fixing step whose thought survives
    in_win = [s for s in trained if s["on_windows"] == 1]                         # trained: really in a window (1 trainable step may not fit a window even alone)
    cov = coverage(ok)
    by_tool = Counter(s["tool"] for s in in_win)
    chars = [s["chars"] for s in in_win]
    toks = [s["thought_tokens"] for s in in_win]
    tools_trained = sorted(by_tool)
    first = [s for s in in_win if s["k"] == 0]
    later = [s for s in in_win if s["k"] > 0]
    trained_per_ep = [sum(1 for s in r["steps"] if s["on_windows"] == 1) for r in ok]
    san: Counter = Counter()
    n_san_texts = 0
    for s in all_steps:
        for k, v in s["sanitize"].items():
            san[k] += v
        n_san_texts += bool(s["sanitize"])
    cat_n = Counter(s["cat"] for s in all_steps)
    err_set = sum(len(r["error_steps_unwrapped_rule"]) for r in ok)
    err_set_wrapped = sum(len(r["error_steps_wrapped_rule"]) for r in ok)
    err_both = sum(len(set(r["error_steps_unwrapped_rule"]) & set(r["error_steps_wrapped_rule"])) for r in ok)
    clean = {
        "steps_total": len(all_steps), "steps_with_restored_text": sum(1 for s in all_steps if s["raw_chars"] > 0),
        "rule_path_to_workspace": {"texts_changed": sum(1 for s in all_steps if s["path_repl"]), "replacements": sum(s["path_repl"] for s in all_steps)},
        "rule_lora_sanitize": {"texts_changed": n_san_texts, "matches_by_kind": dict(san)},
        "rule_phase_heading_line_removed": {"texts": sum(1 for s in all_steps if s["heading_lines"]), "lines": sum(s["heading_lines"] for s in all_steps)},
        "whitespace_strip_changed_texts": sum(1 for s in all_steps if s["strip_changed"]),
        "rule_cjk_step_not_trained": {"steps": sum(1 for s in all_steps if s["cjk"])},
        "rule_openhands_tool_name_sentence_removal": {"not_applied": True, "texts_that_would_match_after_cleaning": sum(1 for s in all_steps if s["openhands_tool_names"])},
        "rule_emptied_by_cleaning_not_trained": {"steps": cat_n[CAT_EMPTIED]},
        "leftover_original_root_like_paths_after_cleaning": sum(s["leftover_root_like"] for s in all_steps),
        "redacted_markers_in_thoughts": sum(s["redacted_marker"] for s in all_steps),
        "step_categories": dict(cat_n),
        "error_observation_steps": {"unwrapped_command_rule_(used)": err_set, "wrapped_command_rule_(step_0_basis)": err_set_wrapped, "in_both": err_both,
                                    "with_surviving_text(history_only)": cat_n[CAT_ERROR]},
    }
    funnel = {"steps_total": len(all_steps), "no_text": cat_n[CAT_NO_TEXT], "cjk": cat_n[CAT_CJK], "emptied_by_cleaning": cat_n[CAT_EMPTIED], "text_survives": len(trained) + cat_n[CAT_ERROR] + cat_n[CAT_CONTEXT],
              "of_which_error_observation": cat_n[CAT_ERROR], "of_which_not_selected_history_only": cat_n[CAT_CONTEXT], "selected_by_path_rule_before_text_and_error_filters": sum(1 for s in all_steps if s["selected"]),
              "trainable": len(trained), "trained_in_windows": cov["trained_units"], "skipped_could_not_fit": cov["skipped_units"]}
    wrap_tot: Counter = Counter()
    for r in ok:
        wrap_tot.update(r["wrap"])
    ids, nums = valset_keys()
    t_repos = sorted({r["repo"].lower() for r in ok})
    ev_repos = {ln.split("\t")[2].lower() for ln in (ROOT / "analysis/lora_v3_kit/instances_eval.txt").read_text().splitlines() if ln.strip()}
    nat_val_repos = {ln.split("\t")[1].lower() for ln in (ROOT / "analysis/lora_v4/instances_valid.txt").read_text().splitlines() if ln.strip()}
    teacher_window_hits = []
    for ln in teacher_lines:
        h = text_hits("".join(t for t, _ in ln["segments"]), ids, nums)
        if h:
            teacher_window_hits.append((ln["instance_id"], h[:3]))
    contam = {
        "valset_ids_V4_V2_V3b": len(ids), "teacher_episodes": len(ok), "teacher_repos": len(t_repos),
        "teacher_contest_repo_or_fork_hits": sorted(r for r in t_repos if contest_repo_hit(r)),
        "teacher_repo_names_containing_a_contest_name_info_only": sorted(r for r in t_repos if any(n in r.split("/")[-1] for n in CONTEST_TAILS)),
        "teacher_instances_in_valset_ids": sorted(r["uid"] for r in ok if r["uid"] in ids),
        "teacher_episode_text_id_or_pr_hits_incl_thoughts": sorted(r["uid"] for r in ok if r["hits"]),
        "teacher_window_text_id_or_pr_hits": teacher_window_hits,
        "teacher_repos_cap_eval50_repos": sorted(set(t_repos) & ev_repos), "eval50_repos": len(ev_repos),
        "teacher_repos_cap_native_validation_repos": sorted(set(t_repos) & nat_val_repos), "native_validation_repos": len(nat_val_repos),
        "native": native_contamination(ids, nums),
    }
    nat = contam["native"]
    info_repos = set(contam["teacher_repo_names_containing_a_contest_name_info_only"])
    contam["info_only_episodes_of_those_repos"] = dict(sorted(Counter(r["repo"].lower() for r in ok if r["repo"].lower() in info_repos).items()))
    contam["total_overlaps"] = (len(contam["teacher_contest_repo_or_fork_hits"]) + len(contam["teacher_instances_in_valset_ids"]) + len(contam["teacher_episode_text_id_or_pr_hits_incl_thoughts"])
                                + len(teacher_window_hits) + len(contam["teacher_repos_cap_eval50_repos"]) + len(contam["teacher_repos_cap_native_validation_repos"])
                                + len(nat["contest_repo_or_fork_hits"]) + len(nat["instances_in_valset_ids"]) + len(nat["train_valid_repo_overlap"])
                                + len(nat["train_valid_instance_overlap"]) + len(nat["windows_with_id_or_pr_text_hits"]))
    mt: Counter = Counter()
    for r in ok:
        mt.update(r["match"]["counts"])
    sel_cat = Counter((s["tool"], s["cat"]) for r in ok for s in r["steps"] if s["selected"])
    dropped = Counter((s["tool"], s["patch_status"], s["path_kind"], s["cat"]) for s in all_steps if s["in_final_patch"] and not s["selected"])      # first-rule steps that rule "나" no longer selects (report only)
    selection_rep = {
        "rule": "rule \"나\": step trained iff tool == edit_file and q = norm_path(filepath) is a file of the final model_patch with patch status == modified and path_kind(q) == other_nested "
                "(no new / renamed / deleted file, no test path, no top-level file); write_file, submit_patch, run_command, read_file and the rest are never trained; "
                "AND the v5 conditions (a thought survives cleaning, no error observation); "
                "norm_path = working folder -> /workspace, then relative to /workspace, leading ./ dropped (same rule for call paths and patch header paths); files(patch) = every path of a `diff --git a/X b/Y` header (both X and Y), exact string match",
        "dropped_vs_first_v6_rule_by_tool_status_kind_and_category": {f"{t}|{ps}|{k}|{c}": n for (t, ps, k, c), n in sorted(dropped.items(), key=str)},
        "dropped_vs_first_v6_rule_trainable_total": sum(n for (t, ps, k, c), n in dropped.items() if c == CAT_CONTEXT),
        "first_v6_rule_selected_steps": sum(1 for s in all_steps if s["in_final_patch"]), "selected_steps": sum(1 for s in all_steps if s["selected"]),
        "model_patch_source": "data/lora_v5_src/trajectories.parquet column model_patch of the row with trajectory_id == kit id (file sha256 checked)",
        "patch_headers": sum(r["match"]["patch_headers"] for r in ok), "patch_headers_unparsed": sum(r["match"]["patch_headers_unparsed"] for r in ok),
        "patch_files": sum(r["match"]["patch_files"] for r in ok), "patch_files_hit_by_an_edit_or_write_call": sum(r["match"]["patch_files_hit_by_an_edit_or_write_call"] for r in ok),
        "patch_files_without_an_edit_or_write_call": sum(len(r["match"]["patch_files_without_such_call"]) for r in ok),
        "episodes_with_such_a_patch_file": sum(1 for r in ok if r["match"]["patch_files_without_such_call"]),
        "patch_file_status": dict(sum((Counter(r["match"]["patch_file_status"]) for r in ok), Counter())),
        "episodes_with_empty_model_patch": sum(1 for r in ok if r["match"]["patch_headers"] == 0),
        "calls": dict(sorted(mt.items())),
        "near_miss_calls_not_in_patch_but_file_name_in_patch": [(r["uid"], t, q) for r in ok for t, q in r["match"]["near_miss"]],
        "selected_steps_by_tool_and_category": {f"{t}|{c}": n for (t, c), n in sorted(sel_cat.items())},
        "episodes_with_zero_trained_steps": sum(1 for n in trained_per_ep if n == 0),
    }
    root_dirs = sorted({recs[r["uid"]]["root"] for r in ok})
    file_checks = check_window_lines(teacher_lines, root_dirs)
    train_text = (rd / "train.jsonl").read_text(encoding="utf-8")
    valid_text = (rd / "valid.jsonl").read_text(encoding="utf-8")
    file_checks_all = {"train_file_public_sft_substring": train_text.count("__public_sft"), "valid_file_public_sft_substring": valid_text.count("__public_sft")}
    stats_teacher = window_stats(teacher_lines, tok)
    stats_native = window_stats(native_lines, tok)                      # one copy of the v4 native windows (the same counting function as the teacher's)
    loss_share = teacher_loss_share(stats_teacher["loss1_tokens"], stats_native["loss1_tokens"])
    inv = mask_invariants([r["steps"] for r in ok])
    ratio = cov["trained_ratio"]
    sel_err = sum(1 for s in all_steps if s["cat"] == CAT_ERROR and s["selected"])
    ratio_incl_error_steps = round(cov["trained_units"] / (cov["trainable_units"] + sel_err), 6) if cov["trainable_units"] else None      # selected steps that ended in an error observation counted too
    sys_prompt = BLT.load_v10_assets(V3_ASSETS_DIR)["system_request"]
    m_sys = re.search(r"## Budget: (\d+) tool calls", sys_prompt)
    native_allow = Counter(tuple(ALLOW_RE.findall(json.loads(l)["segments"][0][0])) for l in native_raw.splitlines())
    budget_note = {"teacher_first_user_tool_calls_allowance": TEACHER_CALLS, "native_first_user_tool_calls_allowance": 28, "native_windows_allowance_values": {",".join(k): v for k, v in native_allow.items()},
                   "teacher_windows_allowance_28_exactly_once": file_checks.get("allowance_28_windows", 0), "teacher_windows_allowance_other": file_checks.get("allowance_other_windows", 0),
                   "v10_system_prompt_budget_line_tool_calls": int(m_sys.group(1)) if m_sys else None,
                   "note": "v6 design change 2: the user's `Tool calls allowance` line is 28 in every teacher window (v5: 40) and the v10 system prompt says '## Budget: 28 tool calls', as in the native windows"}
    n_trained = cov["trained_units"]
    stop = {"trained_teacher_steps": n_trained, "expected_range": list(TRAINED_STEPS_RANGE), "stop_steps": not (TRAINED_STEPS_RANGE[0] <= n_trained <= TRAINED_STEPS_RANGE[1]),
            "teacher_loss_share": loss_share, "min_teacher_loss_share": MIN_TEACHER_LOSS_SHARE, "stop_share": bool(loss_share is None or loss_share < MIN_TEACHER_LOSS_SHARE),
            "episodes_without_trained_step_report_only": sum(1 for n in trained_per_ep if n == 0), "episodes_without_trained_step_ids": [r["uid"] for r, n in zip(ok, trained_per_ep) if n == 0],
            "tpu_hours_conservative": est["total_hours_conservative_0.75"], "max_tpu_hours": MAX_TPU_HOURS, "stop_tpu": est["total_hours_conservative_0.75"] > MAX_TPU_HOURS}
    stop["any_stop"] = bool(stop["stop_steps"] or stop["stop_share"] or stop["stop_tpu"])
    tools_in_file = {k[len("trained_tool_"):]: v for k, v in file_checks.items() if k.startswith("trained_tool_")}      # loss-1 turns counted from the written windows, by the tool of the call
    d1 = {"trained_teacher_steps_in_range_D1n": TRAINED_STEPS_RANGE[0] <= n_trained <= TRAINED_STEPS_RANGE[1],
          "teacher_loss_share_ge_30pct_D1s": bool(loss_share is not None and loss_share >= MIN_TEACHER_LOSS_SHARE),
          "no_write_file_submit_patch_trained": bool(by_tool.get("write_file", 0) == 0 and by_tool.get("submit_patch", 0) == 0 and tools_in_file.get("write_file", 0) == 0 and tools_in_file.get("submit_patch", 0) == 0),
          "no_test_path_or_top_level_trained": bool(all(s["tool"] == TRAIN_TOOL and s["patch_status"] == "modified" and s["path_kind"] == "other_nested" for s in in_win)),
          "no_run_command_read_file_trained": bool(by_tool.get("run_command", 0) == 0 and by_tool.get("read_file", 0) == 0 and tools_in_file.get("run_command", 0) == 0 and tools_in_file.get("read_file", 0) == 0
                                                   and set(by_tool) <= set(ALLOWED_TRAINED_TOOLS) and set(tools_in_file) <= set(ALLOWED_TRAINED_TOOLS) and tools_in_file == dict(by_tool)),
          "teacher_windows_allowance_28_all": bool(len(teacher_lines) > 0 and file_checks.get("allowance_28_windows", 0) == len(teacher_lines) and file_checks.get("allowance_other_windows", 0) == 0),
          "mask_invariant_ok": bool(inv["untrained_steps_with_loss"] == 0 and inv["trained_steps_more_than_once_or_without_loss"] == 0
                                    and stats_teacher["loss1_runs_not_exactly_one_thought_call_turn"] == 0 and file_checks.get("bad_shape", 0) == 0
                                    and file_checks.get("empty_thought", 0) == 0 and file_checks.get("loss1_piece_outside_a_turn", 0) == 0
                                    and stats_teacher["windows_without_loss_tokens"] == 0 and file_checks.get("trained_turns", 0) == cov["trained_units"] == stats_teacher["loss1_runs"]),
          "contamination_zero": contam["total_overlaps"] == 0,
          "public_sft_zero": bool(file_checks.get("public_sft_windows", 0) == 0 and file_checks_all["train_file_public_sft_substring"] == 0 and file_checks_all["valid_file_public_sft_substring"] == 0),
          "trained_ratio_ge_99": bool(ratio is not None and ratio >= 0.99), "tpu_le_6_5h": est["total_hours_conservative_0.75"] <= MAX_TPU_HOURS}
    rep: dict[str, Any] = {
        "inputs": {"tokenizer_sha256": tok_sha, "restored_jsonl_sha256": restored_sha, "source_parquet_sha256": src_sha, "v4_train_sha256": v4_train_sha, "v4_valid_sha256": v4_valid_sha, "candidates": cinfo["candidates"],
                   "kit_files": {n: sha256_file(KIT / n) for n in ["lora_manifest.json", "lora_sanitize.py", *RT.B_FILES]},
                   "v10_request_sha256": sha256_file(V3_ASSETS_DIR / "v10_request.json"), "serve_template_sha256": sha256_file(BLT.SERVE_TEMPLATE), "kit_build_py_sha256": sha256_file(Path(__file__))},
        "episodes": {"candidates": len(cands), "converted": len(jobs), "conversion_failures": conv_fail, "rendered": len(ok), "render_failures": render_fail, "dropped_for_empty_share": 0},
        "windows": {"teacher": len(teacher_lines), "native_unique": len(native_lines), "native_repeat": NATIVE_REPEAT, "per_epoch": w_epoch, "valid": n_valid,
                    "teacher_stats": stats_teacher, "native_stats_one_copy": stats_native, "loss1_tokens_teacher": stats_teacher["loss1_tokens"], "loss1_tokens_native_x_repeat": stats_native["loss1_tokens"] * NATIVE_REPEAT,
                    "teacher_loss_share": loss_share, "teacher_header_tokens_p50": sorted(r["header_tokens"] for r in ok)[len(ok) // 2], "teacher_header_tokens_max": max(r["header_tokens"] for r in ok)},
        "cleaning": clean, "funnel": funnel, "coverage": {**cov, "skipped_trainable_steps": [(r["uid"], s["k"], s["tool"]) for r in ok for s in r["skipped_trainable"]]},
        "trained_ratio_incl_error_observation_steps_in_denominator": ratio_incl_error_steps, "budget_note": budget_note,
        "trained_teacher_steps": {"total": len(in_win), "trainable_before_window_fit": len(trained), "by_tool": dict(sorted(by_tool.items())),
                                  "thought_chars": {"median": _med(chars), "mean": _mean(chars), "p10": sorted(chars)[len(chars) // 10] if chars else None, "p90": sorted(chars)[len(chars) * 9 // 10] if chars else None, "total": sum(chars)},
                                  "thought_tokens": {"median": _med(toks), "mean": _mean(toks), "total": sum(toks)},
                                  "first_step": {"n": len(first), "chars_median": _med(s["chars"] for s in first), "chars_mean": _mean(s["chars"] for s in first), "tokens_median": _med(s["thought_tokens"] for s in first)},
                                  "later_steps": {"n": len(later), "chars_median": _med(s["chars"] for s in later), "chars_mean": _mean(s["chars"] for s in later), "tokens_median": _med(s["thought_tokens"] for s in later)},
                                  "per_episode_min": min(trained_per_ep, default=None), "per_episode_median": _med(trained_per_ep), "per_episode_max": max(trained_per_ep, default=None),
                                  "per_episode_by_tool": {t: {"episodes_with_any": sum(1 for r in ok if any(s["on_windows"] == 1 and s["tool"] == t for s in r["steps"])),
                                                              "min": min((sum(1 for s in r["steps"] if s["on_windows"] == 1 and s["tool"] == t) for r in ok), default=None),
                                                              "median": _med(sum(1 for s in r["steps"] if s["on_windows"] == 1 and s["tool"] == t) for r in ok),
                                                              "max": max((sum(1 for s in r["steps"] if s["on_windows"] == 1 and s["tool"] == t) for r in ok), default=None)} for t in tools_trained},
                                  "by_tool_and_patch_file_status": {f"{t}|{ps}": n for (t, ps), n in sorted(Counter((s["tool"], s["patch_status"]) for s in in_win).items(), key=str)},
                                  "by_tool_patch_status_and_path_kind": {f"{t}|{ps}|{k}": n for (t, ps, k), n in sorted(Counter((s["tool"], s["patch_status"], s["path_kind"]) for s in in_win).items(), key=str)}},
        "selection": selection_rep,
        "wrapper_removal": dict(wrap_tot), "mask_invariants": inv, "file_checks_teacher_windows": file_checks, "file_checks_all": file_checks_all,
        "contamination": contam, "tpu_estimate": est, "stop_criteria": stop, "d1": d1,
    }
    rep["outputs"] = {"train_sha256": sha256_file(rd / "train.jsonl"), "valid_sha256": sha256_file(rd / "valid.jsonl"), "train_lines": w_epoch, "valid_lines": n_valid}
    summary = (f"{len(ok)} teacher trajectories -> {len(teacher_lines)} windows + native {len(native_lines)} x {NATIVE_REPEAT} = {w_epoch} train windows per epoch, {n_valid} valid (v4 file); "
               f"{len(in_win)} teacher steps trained of {len(all_steps)} (fixing steps only: edit_file on a modified, nested non-test file of the final patch; thought + call + stop token, loss 1), max_len {MAX_LEN}")
    (a.build_dir / "render_8192.log").write_text(summary + "\n", encoding="utf-8")
    (a.analysis_dir / "instances_train.txt").write_text("".join(
        f"{r['uid']}\tB\t{r['repo']}\t{r['n_calls']}\t{r['tree_quality']}\t{sum(1 for s in r['steps'] if s['cat'] == CAT_TRAINED)}\t{len(r['lines'])}\n" for r in ok), encoding="utf-8")
    (a.analysis_dir / "build_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str, sort_keys=True) + "\n", encoding="utf-8")
    print(summary)
    print(json.dumps({k: rep[k] for k in ("episodes", "cleaning", "funnel", "trained_teacher_steps", "tpu_estimate", "stop_criteria", "d1")}, indent=1, ensure_ascii=False, default=str)[:9000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
