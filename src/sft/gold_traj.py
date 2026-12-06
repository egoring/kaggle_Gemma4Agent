#!/usr/bin/env python3
"""gold_traj.py — gold-patch based synthetic trajectories (CPU / local Docker, no model, no training).

Given tasks (tasks.jsonl rows: instance_id, repo, base_commit, problem_statement, patch [, hints_text,
snapshot]) the generator knows the gold patch and replays a SHORT trajectory through the REAL swegemma
harness tools (`swegemma.tools.create_tools`) inside the same sandbox image the V2 controls used:

    full variant      : run_command(git grep -n <identifier>) [1-2x] -> read_file (per hunk window)
                        -> edit_file (per hunk) / write_file (new file) -> submit_patch
    coder_only variant: (localization is an INPUT: gold hunks + 0-2 decoy functions of the same file, fixed
                        seed) read_file (every listed location) -> edit_file -> submit_patch

There is NO test-run step and no model: tool outputs are the real harness outputs; the assistant text is empty
except one fixed final sentence; no thoughts. Correctness rule: the diff returned by the harness `submit_patch`
must equal (byte-for-byte `git diff --binary`) the diff obtained by applying the gold patch to a fresh snapshot,
and every kept trajectory is re-executed on a NEW sandbox and must give the same diff again.

Structure
  policy(state) -> Action        pure function of (messages, tool results, workdir, gold patch); can resume from
                                 any intermediate state (see tests/sft/test_gold_traj.py)
  run_task(...)                  drives policy through the real tools, then replays + verifies
  main()                         CLI (Docker). Output = swegemma results-folder format (traces/ + task_results.jsonl)

Input rule: V2 ids (data/valset/valset_v2.txt) are removed before anything runs; trace_to_sft.py still re-checks.
"""
from __future__ import annotations

import argparse
import ast
import builtins
import hashlib
import json
import keyword
import random
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parents[2]
sys.path.insert(0, str(SCRIPT_PATH.parent))
import trace_to_sft as t2s  # noqa: E402  (flatten_atif, DEFAULT_VALSET)

VENV_SP = PROJECT_ROOT / ".venv" / "lib" / "python3.12" / "site-packages"
V5_CODER_PROMPT = PROJECT_ROOT / "submissions" / "v5_hsiaosuan013" / "prompts" / "system.md"

MAX_TOOL_CALLS = 12          # completion criterion 2
READ_CONTEXT = 20            # +-20 lines around each hunk (task spec step 2)
MAX_CONTEXT_EXPAND = 60      # unique-ification of old_string never needs more than this
GREP_TEMPLATE = "git grep -n {ident}"
FINAL_TEXT = "The fix is applied and submitted."
SYSTEM_GENERIC = (
    "You are a software engineering agent working in /workspace. Locate the code to change, edit it, "
    "call submit_patch, then reply with one short sentence."
)
GEN_VERSION = "gold_traj/1"
# tool settings shown to the model = the v5 baseline bundle's eval_config (submissions/v5_hsiaosuan013/eval_config.yaml)
V5_BUDGET = {"time_minutes": 5, "tool_calls": 60, "turns": 100}
V5_HARNESS = {"command_timeout_seconds": 60}
# single_v10: the budget/limits of the v10 bundle (submissions/v10_temp10/eval_config.yaml), as the 0.2.11 harness prints them
V10_BUNDLE = PROJECT_ROOT / "submissions" / "v10_temp10"
V10_BUDGET = {"time_minutes": 8.0, "tool_calls": 28, "turns": 80}
V10_HARNESS = {"command_timeout_seconds": 240}
V10_MAX_CALLS = 9            # single_v10 plan: grep(1-2) + read + edit + check(1-2) + submit  <= 9

FAILURE_REASONS = (
    "sandbox_error",          # container/snapshot/setup problem
    "gold_patch_unsupported",  # deletion / rename / mode change / binary / no-newline marker / empty-file edit
    "gold_patch_mismatch",    # gold hunk does not match the snapshot file (cannot build exact edits)
    "no_identifier",          # nothing to grep for (e.g. patch only creates new files)
    "edit_nonunique",         # old_string cannot be made unique inside the hunk's free bounds
    "edit_match_failed",      # harness edit_file refused (exact/flexible match failed)
    "tool_error",             # another real tool returned status=error
    "too_many_tool_calls",    # plan needs > MAX_TOOL_CALLS calls
    "diff_mismatch",          # submit_patch diff != gold diff
    "replay_mismatch",        # replay on a new sandbox != gold diff
)


# =============================================================================== patch parsing
class PlanError(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    section: str
    lines: list[tuple[str, str]]  # (tag ' '|'+'|'-', text without newline)


@dataclass
class FilePatch:
    path: str
    is_new: bool
    hunks: list[Hunk] = field(default_factory=list)


_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


def parse_patch(text: str) -> list[FilePatch]:
    """Unified diff (`--- a/x` / `+++ b/x` / `@@`) -> FilePatch list. Unsupported shapes raise PlanError."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    out: list[FilePatch] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith(("new file mode", "deleted file mode", "rename ", "similarity ", "old mode", "new mode",
                          "Binary files", "GIT binary patch")):
            raise PlanError("gold_patch_unsupported", ln[:60])
        if ln.startswith("--- "):
            old_p = ln[4:].split("\t")[0].strip()
            if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
                raise PlanError("gold_patch_unsupported", "missing +++ header")
            new_p = lines[i + 1][4:].split("\t")[0].strip()
            if new_p == "/dev/null":
                raise PlanError("gold_patch_unsupported", f"file deletion: {old_p}")
            path = new_p[2:] if new_p.startswith("b/") else new_p
            i += 2
            fp = FilePatch(path=path, is_new=(old_p == "/dev/null"))
            while i < len(lines) and lines[i].startswith("@@"):
                m = _HUNK_RE.match(lines[i])
                if not m:
                    raise PlanError("gold_patch_unsupported", f"bad hunk header {lines[i][:60]}")
                os_, ol, ns_, nl = int(m[1]), int(m[2] if m[2] is not None else 1), int(m[3]), int(m[4] if m[4] is not None else 1)
                i += 1
                body: list[tuple[str, str]] = []
                seen_o = seen_n = 0
                while seen_o < ol or seen_n < nl:
                    if i >= len(lines):
                        raise PlanError("gold_patch_unsupported", "truncated hunk")
                    b = lines[i]
                    tag, txt = (" ", "") if b == "" else (b[0], b[1:])
                    if tag == " ":
                        seen_o += 1
                        seen_n += 1
                    elif tag == "-":
                        seen_o += 1
                    elif tag == "+":
                        seen_n += 1
                    else:
                        raise PlanError("gold_patch_unsupported", f"unexpected hunk line {b[:40]!r}")
                    body.append((tag, txt))
                    i += 1
                if i < len(lines) and lines[i].startswith("\\"):
                    raise PlanError("gold_patch_unsupported", "no-newline-at-EOF marker")
                if ol == 0 and os_ == 0 and fp.hunks == [] and nl >= 0:
                    fp.is_new = True
                fp.hunks.append(Hunk(os_, ol, ns_, nl, m[5].strip(), body))
            if fp.hunks:
                out.append(fp)
            continue
        i += 1
    if not out:
        raise PlanError("gold_patch_unsupported", "no file patches found")
    return out


def split_keepends(text: str) -> list[str]:
    """Split on '\\n' only (str.splitlines also splits on \\x0c, \\u2028 ... which occur inside source lines)."""
    parts = text.split("\n")
    out = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        out.append(parts[-1])
    return out


# =============================================================================== plan (pure)
@dataclass
class HunkPlan:
    path: str
    index: int            # hunk index inside its file
    a: int                # 0-based first old line of the changed span (insertion point when b == a)
    b: int                # exclusive end in old coordinates
    old_lines: list[str]  # changed span, old (with '\n')
    new_lines: list[str]  # changed span, new (with '\n')
    section: str
    free_lo: int          # context may not extend below this old index (previous hunk's end)
    free_hi: int          # ... or above this one (next hunk's start)


@dataclass
class FilePlan:
    path: str
    is_new: bool
    new_content: str
    pristine: list[str]
    hunks: list[HunkPlan]


@dataclass
class Plan:
    files: list[FilePlan]


def read_pristine(workdir: Path, path: str) -> list[str] | None:
    p = Path(workdir) / path
    if not p.is_file():
        return None
    with open(p, encoding="utf-8", errors="replace", newline="") as f:  # same read as the harness edit_file
        return split_keepends(f.read())


def build_plan(gold_patch: str, workdir: Path) -> Plan:
    files: list[FilePlan] = []
    for fp in parse_patch(gold_patch):
        if fp.is_new:
            if len(fp.hunks) != 1:
                raise PlanError("gold_patch_unsupported", f"new file with {len(fp.hunks)} hunks: {fp.path}")
            content = "".join(t + "\n" for tag, t in fp.hunks[0].lines if tag == "+")
            files.append(FilePlan(fp.path, True, content, [], []))
            continue
        pristine = read_pristine(workdir, fp.path)
        if pristine is None:
            raise PlanError("gold_patch_mismatch", f"file not in snapshot: {fp.path}")
        if not pristine:
            raise PlanError("gold_patch_unsupported", f"edit of empty file: {fp.path}")
        spans: list[tuple[int, int, list[str], list[str], str]] = []
        for h in fp.hunks:
            pos = h.old_start if h.old_len == 0 else h.old_start - 1
            before: list[int] = []
            for tag, txt in h.lines:
                before.append(pos)
                if tag != "+":
                    # the gold hunk must match the snapshot byte-for-byte (compare without terminators)
                    if pos >= len(pristine) or pristine[pos].rstrip("\n") != txt:
                        raise PlanError("gold_patch_mismatch", f"{fp.path} line {pos + 1} differs from gold hunk")
                    pos += 1
            idx = [k for k, (tag, _) in enumerate(h.lines) if tag != " "]
            if not idx:
                continue
            first, last = idx[0], idx[-1]
            a = before[first]
            b = before[last] + (0 if h.lines[last][0] == "+" else 1)
            old_l = [t + "\n" for tag, t in h.lines[first:last + 1] if tag in " -"]
            new_l = [t + "\n" for tag, t in h.lines[first:last + 1] if tag in " +"]
            # keep the file's own terminator style for the last line when the span reaches an un-terminated EOF
            if b == len(pristine) and not pristine[-1].endswith("\n"):
                if old_l:
                    old_l[-1] = old_l[-1][:-1]
                if new_l:
                    new_l[-1] = new_l[-1][:-1]
            spans.append((a, b, old_l, new_l, h.section))
        hps: list[HunkPlan] = []
        for n, (a, b, old_l, new_l, sec) in enumerate(spans):
            lo = spans[n - 1][1] if n else 0
            hi = spans[n + 1][0] if n + 1 < len(spans) else len(pristine)
            hps.append(HunkPlan(fp.path, n, a, b, old_l, new_l, sec, lo, hi))
        files.append(FilePlan(fp.path, False, "", pristine, hps))
    return Plan(files)


def apply_edit_sim(content: str, old: str, new: str) -> str:
    """What the harness does for a unique exact match (anything else leaves the text untouched)."""
    return content.replace(old, new) if content.count(old) == 1 else content


def choose_edit(fp: FilePlan, hp: HunkPlan, current: str) -> tuple[str, str]:
    """(old_string, new_string) for one hunk: changed span + the fewest context lines that make old_string
    unique in `current` (the file as it is NOW) without touching other hunks' spans."""
    tried: set[tuple[int, int]] = set()
    for n in range(0, MAX_CONTEXT_EXPAND + 1):
        c1, c2 = min(n, hp.a - hp.free_lo), min(n, hp.free_hi - hp.b)
        if (c1, c2) in tried:
            continue
        tried.add((c1, c2))
        old = "".join(fp.pristine[hp.a - c1:hp.a] + hp.old_lines + fp.pristine[hp.b:hp.b + c2])
        if not old.strip():
            continue
        if current.count(old) == 1:
            new = "".join(fp.pristine[hp.a - c1:hp.a] + hp.new_lines + fp.pristine[hp.b:hp.b + c2])
            return old, new
    raise PlanError("edit_nonunique", f"{fp.path} hunk {hp.index}: cannot make old_string unique")


# ------------------------------------------------------------------ read windows
def make_windows(spans: list[tuple[int, int]], lines: list[str], ctx: int = READ_CONTEXT,
                 max_lines: int = 150, max_chars: int = 10000) -> list[tuple[int, int]]:
    """1-based inclusive spans -> merged read windows (each within the harness read limits when possible)."""
    total = len(lines)
    exp = sorted((max(1, s - ctx), min(total, max(e, s) + ctx)) for s, e in spans)
    out: list[list[int]] = []
    for s, e in exp:
        if out:
            cs, ce = out[-1]
            fits = (e - cs + 1) <= max_lines and sum(len(x) for x in lines[cs - 1:e]) <= max_chars
            if s <= ce + 1 and fits:
                out[-1][1] = max(ce, e)
                continue
        out.append([s, e])
    res = []
    for s, e in out:
        e = min(e, s + max_lines - 1)
        while e > s and sum(len(x) for x in lines[s - 1:e]) > max_chars:
            e -= 1
        res.append((s, e))
    return res


def gold_spans(fp: FilePlan) -> list[tuple[int, int]]:
    return [(h.a + 1, max(h.b, h.a + 1)) for h in fp.hunks]


# ------------------------------------------------------------------ locations (coder_only input)
def enclosing_symbol(source: str, line: int) -> str | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    best: list[str] = []

    def walk(node: ast.AST, stack: list[str]) -> None:
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if ch.lineno <= line <= (ch.end_lineno or ch.lineno):
                    best[:] = stack + [ch.name]
                    walk(ch, stack + [ch.name])
            else:
                walk(ch, stack)

    walk(tree, [])
    return ".".join(best) or None


def build_locations(plan: Plan, seed: int, instance_id: str) -> list[dict[str, Any]]:
    """Gold hunk locations + 0-2 decoy functions from the same file(s), shuffled with a fixed seed."""
    rng = random.Random(f"{GEN_VERSION}:{seed}:{instance_id}")
    locs: list[dict[str, Any]] = []
    decoy_pool: list[dict[str, Any]] = []
    for fp in plan.files:
        if fp.is_new:
            continue
        src = "".join(fp.pristine)
        hs = [(h.a + 1 - 5, max(h.b, h.a + 1) + 5) for h in fp.hunks]
        for h in fp.hunks:
            locs.append({"path": fp.path, "start": h.a + 1, "end": max(h.b, h.a + 1),
                         "symbol": enclosing_symbol(src, h.a + 1), "kind": "gold"})
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                s, e = node.lineno, node.end_lineno or node.lineno
                if any(not (e < hs_ or s > he_) for hs_, he_ in hs):
                    continue
                decoy_pool.append({"path": fp.path, "start": s, "end": min(e, s + 39),
                                   "symbol": enclosing_symbol(src, s), "kind": "decoy"})
    decoy_pool.sort(key=lambda d: (d["path"], d["start"]))
    k = rng.randint(0, 2)
    locs += rng.sample(decoy_pool, min(k, len(decoy_pool)))
    rng.shuffle(locs)
    return locs


def format_locations(locs: list[dict[str, Any]]) -> str:
    rows = []
    for n, l in enumerate(locs, 1):
        sym = f" (in `{l['symbol']}`)" if l.get("symbol") else ""
        rows.append(f"{n}. {l['path']}:{l['start']}-{l['end']}{sym}")
    return "Candidate locations from the read-only stage (inspect each, edit only what the issue needs):\n" + "\n".join(rows)


def windows_for(plan: Plan, locations: list[dict[str, Any]] | None) -> list[tuple[str, int, int]]:
    """Ordered read windows (path, start, end). full: one set per gold file; coder_only: from the location list."""
    by_path = {fp.path: fp for fp in plan.files if not fp.is_new}
    out: list[tuple[str, int, int]] = []
    if locations is None:
        for fp in plan.files:
            if fp.is_new:
                continue
            out += [(fp.path, s, e) for s, e in make_windows(gold_spans(fp), fp.pristine)]
        return out
    order: list[str] = []
    spans: dict[str, list[tuple[int, int]]] = {}
    for l in locations:
        if l["path"] in by_path:
            if l["path"] not in spans:
                order.append(l["path"])
            spans.setdefault(l["path"], []).append((l["start"], l["end"]))
    for p in order:
        out += [(p, s, e) for s, e in make_windows(spans[p], by_path[p].pristine)]
    return out


# ------------------------------------------------------------------ identifier ranking (locate step)
_ENGLISH = set("""
a about above after again all also an and any are as at be because been before being below between both but by can
could did do does doing down during each few for from further had has have having he her here hers him his how i if
in into is it its just me more most my no nor not now of off on once only or other our out over own same she should
so some such than that the their them then there these they this those through to too under until up very was we
were what when where which while who whom why will with would you your fix fixes fixed issue bug type changes change
new feature test tests code file files error errors problem description checklist pull request please add added
update updated support instead using used use make makes want need needs run runs set sets get gets value values
name names result results input output case cases example examples work works working expected actual after
""".split())
_STOP = set(keyword.kwlist) | set(dir(builtins)) | _ENGLISH
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _code_like(t: str) -> bool:
    return "_" in t.strip("_") or bool(re.search(r"[a-z][A-Z]", t)) or (t[:1].isupper() and bool(re.search(r"[a-z]", t)) and bool(re.search(r"[A-Z]", t[1:])))


def rank_identifiers(problem: str, plan: Plan) -> list[dict[str, Any]]:
    """Identifiers that occur in the issue text AND in a file the gold patch changes (best first)."""
    toks: dict[str, dict[str, Any]] = {}
    for m in _WORD.finditer(problem or ""):
        t = m.group(0)
        if len(t) < 3 or t in _STOP or t.lower() in _ENGLISH:
            continue
        d = toks.setdefault(t, {"first": m.start(), "n": 0, "call": False, "tick": False})
        d["n"] += 1
        after = problem[m.end():m.end() + 1]
        before = problem[max(0, m.start() - 1):m.start()]
        d["call"] |= after == "("
        d["tick"] |= before == "`" or after == "`"
    cands: list[dict[str, Any]] = []
    for fp in plan.files:
        if fp.is_new:
            continue
        text = "".join(fp.pristine)
        region = "\n".join("".join(h.old_lines) + h.section + "".join(fp.pristine[max(0, h.a - 3):h.a]) +
                           "".join(fp.pristine[h.b:h.b + 3]) for h in fp.hunks)
        region_toks = set(_WORD.findall(region))
        for t, d in toks.items():
            occ = len(re.findall(r"\b" + re.escape(t) + r"\b", text))
            if not occ:
                continue
            in_region, code = t in region_toks, _code_like(t)
            if not (in_region or code or d["tick"] or d["call"]):
                continue
            score = (4 if in_region else 0) + (3 if code else 0) + (1 if (d["tick"] or d["call"]) else 0) \
                + 0.5 * min(d["n"], 3) + (1 if len(t) >= 6 else 0) - 0.05 * min(occ, 30)
            flags = [f for f, ok in (("in_hunk_region", in_region), ("code_like", code),
                                     ("quoted_or_call", d["tick"] or d["call"])) if ok]
            cands.append({"ident": t, "path": fp.path, "score": round(score, 3), "first": d["first"],
                          "rule": f"issue_identifier:{'+'.join(flags)}"})
    cands.sort(key=lambda c: (-c["score"], c["first"], c["ident"], c["path"]))
    return cands


def fallback_identifier(plan: Plan) -> dict[str, Any] | None:
    """No issue-text identifier: use the function/class name of the first hunk header, else the enclosing symbol."""
    for fp in plan.files:
        if fp.is_new:
            continue
        for h in fp.hunks:
            m = re.search(r"(?:def|class)\s+([A-Za-z_]\w*)", h.section)
            if m and m.group(1) not in _STOP:
                return {"ident": m.group(1), "path": fp.path, "rule": "hunk_header_symbol", "score": 0, "first": 0}
    for fp in plan.files:
        if fp.is_new:
            continue
        src = "".join(fp.pristine)
        for h in fp.hunks:
            sym = enclosing_symbol(src, h.a + 1)
            if sym and sym.split(".")[-1] not in _STOP:
                return {"ident": sym.split(".")[-1], "path": fp.path, "rule": "enclosing_symbol", "score": 0, "first": 0}
    return None


# ------------------------------------------------------------------ single_v10 verification step
FULL_LIKE = ("full", "single_v10")   # variants that start with `git grep` (localisation is NOT an input)
_VERIFY_TEST_RE = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_tests?\.py$|(^|/)conftest\.py$")


def _is_verify_cmd(cmd: str) -> bool:
    return cmd.startswith('python -c "import ') or cmd.startswith("python -m py_compile ")


def verify_target(plan: Plan) -> str | None:
    """First changed non-test .py file of the gold patch (the file the single check refers to)."""
    for fp in plan.files:
        if fp.path.endswith(".py") and not _VERIFY_TEST_RE.search(fp.path):
            return fp.path
    return None


def module_of(path: str) -> str:
    parts = path[:-3].split("/")
    if len(parts) > 1 and parts[0] in ("src", "lib"):
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def verify_import_cmd(path: str) -> str:
    return f'python -c "import {module_of(path)}"'


def verify_compile_cmd(path: str) -> str:
    return f"python -m py_compile {path}"


# =============================================================================== policy
@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Final:
    text: str = FINAL_TEXT


@dataclass
class Abort:
    reason: str
    detail: str = ""


@dataclass
class State:
    problem_statement: str
    gold_patch: str
    workdir: Path                       # copy of the pristine gold files (mirrors /workspace)
    messages: list[dict[str, Any]]      # OpenAI-style: assistant{tool_calls} / tool{tool_call_id,name,content}
    variant: str = "full"               # "full" | "coder_only"
    locations: list[dict[str, Any]] | None = None
    max_tool_calls: int = MAX_TOOL_CALLS


@dataclass
class Step:
    name: str
    args: dict[str, Any]
    result: dict[str, Any] | None


def history(messages: list[dict[str, Any]]) -> list[Step]:
    results: dict[str, dict[str, Any]] = {}
    for m in messages:
        if m.get("role") == "tool":
            c = m.get("content")
            try:
                r = json.loads(c) if isinstance(c, str) else dict(c)
            except Exception:
                r = {"status": "ok", "result": c}
            results[m.get("tool_call_id")] = r if isinstance(r, dict) else {"status": "ok", "result": r}
    steps: list[Step] = []
    for m in messages:
        for tc in m.get("tool_calls", []) or []:
            fn = tc["function"]
            args = fn["arguments"]
            if isinstance(args, str):
                args = json.loads(args)
            steps.append(Step(fn["name"], args or {}, results.get(tc["id"])))
    return steps


def _ok(s: Step) -> bool:
    return s.result is not None and s.result.get("status") == "ok"


def _grep_out(s: Step) -> str:
    r = s.result or {}
    return str(r.get("stdout") or (r.get("details") or {}).get("stdout") or "")


def policy(state: State) -> ToolCall | Final | Abort:
    """Next action for ANY partial state (resumes mid-way; gold edits are idempotent w.r.t. what was already done)."""
    try:
        plan = build_plan(state.gold_patch, state.workdir)
    except PlanError as e:
        return Abort(e.reason, e.detail)
    steps = history(state.messages)

    for s in steps:  # a failing real tool ends the attempt (no improvisation)
        if s.result is not None and s.result.get("status") == "error" and s.name != "run_command":
            reason = "edit_match_failed" if s.name == "edit_file" else "tool_error"
            return Abort(reason, f"{s.name}: {str(s.result.get('error_message'))[:200]}")
    if any(s.name == "submit_patch" and _ok(s) for s in steps):
        return Final()

    # ---- progress bookkeeping
    greps = [s for s in steps if s.name == "run_command" and str(s.args.get("command", "")).startswith("git grep")]
    windows = windows_for(plan, state.locations if state.variant == "coder_only" else None)
    reads = [s for s in steps if s.name == "read_file"]

    def covered(w: tuple[str, int, int]) -> bool:
        p, ws, we = w
        for s in reads:
            if s.args.get("filepath") != p:
                continue
            if (s.args.get("start_line"), s.args.get("end_line")) == (ws, we):
                return True
            r = s.result or {}
            if _ok(s) and r.get("start_line", 10 ** 9) <= ws and r.get("end_line", -1) >= we:
                return True
        return False

    pending_reads = [w for w in windows if not covered(w)]

    # edits: attribute successful edit/write calls to hunks; simulate the file as it is now
    current = {fp.path: "".join(fp.pristine) for fp in plan.files if not fp.is_new}
    done: set[tuple[str, int]] = set()
    for s in steps:
        if s.name == "edit_file" and _ok(s):
            p, old, new = s.args.get("filepath"), s.args.get("old_string", ""), s.args.get("new_string", "")
            fp = next((f for f in plan.files if f.path == p and not f.is_new), None)
            if fp is None:
                continue
            for hp in fp.hunks:
                if (p, hp.index) not in done and "".join(hp.old_lines) in old and "".join(hp.new_lines) in new:
                    done.add((p, hp.index))
                    break
            current[p] = apply_edit_sim(current[p], old, new)
        elif s.name == "write_file" and _ok(s):
            done.add((s.args.get("filepath"), -1))
    todo: list[tuple[FilePlan, HunkPlan | None]] = []
    for fp in plan.files:
        if fp.is_new:
            if (fp.path, -1) not in done:
                todo.append((fp, None))
        else:
            todo += [(fp, hp) for hp in fp.hunks if (fp.path, hp.index) not in done]

    need_grep = state.variant in FULL_LIKE and not greps
    verifies = [s for s in steps if s.name == "run_command" and _is_verify_cmd(str(s.args.get("command", "")))]
    need_verify = state.variant == "single_v10" and not verifies
    retry_verify = (state.variant == "single_v10" and len(verifies) == 1 and not _ok(verifies[0])
                    and str(verifies[0].args.get("command", "")).startswith("python -c"))
    needed = int(need_grep) + len(pending_reads) + len(todo) + 1 + int(need_verify) + int(retry_verify)
    if len(steps) + needed > state.max_tool_calls:
        return Abort("too_many_tool_calls", f"{len(steps)} done + {needed} needed > {state.max_tool_calls}")

    # ---- 1) locate (full-like variants only)
    if state.variant in FULL_LIKE:
        if not greps:
            cands = rank_identifiers(state.problem_statement, plan)
            c = cands[0] if cands else fallback_identifier(plan)
            if c is None:
                return Abort("no_identifier", "no issue identifier in a changed file and no hunk symbol")
            return ToolCall("run_command", {"command": GREP_TEMPLATE.format(ident=c["ident"])},
                            {"rule": c["rule"], "ident": c["ident"], "grep_n": 1})
        first_file = next((fp.path for fp in plan.files if not fp.is_new), None)
        if len(greps) == 1 and first_file and first_file + ":" not in _grep_out(greps[0]):
            used = {re.sub(r"^git grep -n ", "", str(g.args["command"])) for g in greps}
            alt = next((c for c in rank_identifiers(state.problem_statement, plan)
                        if c["path"] == first_file and c["ident"] not in used), None)
            if alt and len(steps) + needed + 1 <= state.max_tool_calls:
                return ToolCall("run_command", {"command": GREP_TEMPLATE.format(ident=alt["ident"])},
                                {"rule": "second_grep_file_not_in_first_output:" + alt["rule"], "ident": alt["ident"],
                                 "grep_n": 2})

    # ---- 2) read
    if pending_reads:
        p, ws, we = pending_reads[0]
        return ToolCall("read_file", {"filepath": p, "start_line": ws, "end_line": we})

    # ---- 3) edit
    if todo:
        fp, hp = todo[0]
        if hp is None:
            return ToolCall("write_file", {"filepath": fp.path, "content": fp.new_content})
        try:
            old, new = choose_edit(fp, hp, current[fp.path])
        except PlanError as e:
            return Abort(e.reason, e.detail)
        return ToolCall("edit_file", {"filepath": fp.path, "old_string": old, "new_string": new})

    # ---- 3b) single_v10 only: ONE check after the edits (python -c "import <module>"; if that import fails in the
    #          sandbox, one py_compile of the same file), then submit
    if state.variant == "single_v10":
        path = verify_target(plan)
        if path is None:
            return Abort("no_identifier", "no non-test .py file to verify")
        if not verifies:
            return ToolCall("run_command", {"command": verify_import_cmd(path)}, {"rule": "verify_import"})
        if len(verifies) == 1 and not _ok(verifies[0]) and verifies[0].args.get("command", "").startswith("python -c"):
            return ToolCall("run_command", {"command": verify_compile_cmd(path)}, {"rule": "verify_py_compile"})

    # ---- 4) submit
    return ToolCall("submit_patch", {})


# =============================================================================== driver (real tools)
def _adk() -> None:
    try:
        import adk_eval_core  # noqa: F401
    except ImportError:
        sys.path.append(str(VENV_SP))


def _norm_result(res: Any) -> dict[str, Any]:
    """Same unwrapping SessionTrace uses for the stored tool_result."""
    _adk()
    from adk_eval_core.utils.utils import unwrap_tool_response
    out = unwrap_tool_response(SimpleNamespace(response=res))
    return out if out is not None else {}


def _make_ctx(docker: Any, cid: str, task: SimpleNamespace, variant: str = "full") -> Any:
    _adk()
    from swegemma.budget import EvaluationBudget, HarnessLimits
    from swegemma.context import SwegemmaContext
    budget, harness = (V10_BUDGET, V10_HARNESS) if variant == "single_v10" else (V5_BUDGET, V5_HARNESS)
    return SwegemmaContext(
        docker_manager=docker, container_id=cid, problem_statement=task.problem_statement,
        hints_text=getattr(task, "hints_text", "") or "", task=task, repo=task.repo,
        budget=EvaluationBudget(**budget), harness=HarnessLimits(**harness))


def build_user_prompt(task: SimpleNamespace, workspace_tree: str, variant: str = "full") -> str:
    _adk()
    from swegemma.budget import EvaluationBudget, HarnessLimits
    from swegemma.harness.agent_runner import build_agent_prompt
    if variant != "single_v10":
        cfg = SimpleNamespace(budget=EvaluationBudget(**V5_BUDGET), harness=HarnessLimits(**V5_HARNESS),
                              graph_dir=None, embeddings_dir=None, enable_sandbox_testing=True)
        return build_agent_prompt(task=task, config=cfg, workspace_tree=workspace_tree, enable_sandbox_testing=True)
    # single_v10: the real 0.2.11 build_agent_prompt with the v10 budget; the "Code Intelligence Tools" section is
    # switched on exactly the way the harness switches it (graph + embeddings file exist for the repo) with 2 dummy files.
    import inspect
    assert "declared_tools" in inspect.signature(build_agent_prompt).parameters, "single_v10 needs swegemma >= 0.2.11"
    with tempfile.TemporaryDirectory() as td:
        slug = (task.repo or "").replace("/", "_")
        (Path(td) / f"{slug}.json").write_text("{" + " " * 200 + "}")
        (Path(td) / f"{slug}.npz").write_bytes(b"\0" * 200)
        cfg = SimpleNamespace(budget=EvaluationBudget(**V10_BUDGET), harness=HarnessLimits(**V10_HARNESS),
                              graph_dir=td, embeddings_dir=td, enable_sandbox_testing=True)
        return build_agent_prompt(task=task, config=cfg, workspace_tree=workspace_tree, enable_sandbox_testing=True,
                                  declared_tools=V10_TOOLS)


V10_TOOLS = ("run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch",
             "get_code_neighbors", "search_similar_code", "get_code_subgraph")
_V10_CACHE: dict[str, str] = {}


def v10_instruction() -> str:
    """The v10 bundle's instruction, produced by the harness compile (adk_submission.compile_submission), as the
    `system_instruction` trace event records it."""
    if "i" not in _V10_CACHE:
        _adk()
        from adk_submission import compile_submission
        from adk_submission.discovery import discover_adapters
        from swegemma.cli import _build_cli_model_registry
        from swegemma.config import build_submission_limits
        from swegemma.tools import create_tools
        limits, gen = build_submission_limits()
        manifest = discover_adapters(V10_BUNDLE, limits.adapter_extensions)
        agent = compile_submission(
            submission_dir=V10_BUNDLE, tool_registry=create_tools(SimpleNamespace()),
            model_registry=_build_cli_model_registry(submission_dir=V10_BUNDLE),
            limits=limits, generation_constraints=gen, adapter_manifest=manifest)
        ins = agent.instruction
        assert isinstance(ins, str), type(ins)
        # the harness' `system_instruction` trace event stores the instruction stripped (verified byte-wise against real v10 traces)
        _V10_CACHE["i"] = ins.strip()
    return _V10_CACHE["i"]


def collate_key(line: str) -> tuple[str, str]:
    """Collation of the Kaggle sandbox' `sort` (en_US-like: punctuation ignored, case-insensitive), reverse-engineered from
    26 real v10 traces (analysis/lora_v3/compare_first_two.json reproduces every tree). The local Docker image only has the C locale."""
    return (re.sub(r"[^0-9A-Za-z]", "", line).lower(), line)


def collated_tree(find_lines: list[str], max_lines: int = 200) -> str:
    """Python re-implementation of the tail of swegemma's build_workspace_tree_command
    (`| awk -F/ '{print NF, $0}' | sort -n -k1,1 -k2 | head -N | cut -d' ' -f2- | sort`) with collate_key()."""
    lines = [l for l in find_lines if l.strip()]
    by_depth = sorted(lines, key=lambda l: (l.count("/") + 1, collate_key(l)))[:max_lines]
    return "\n".join(sorted(by_depth, key=collate_key)).strip()


def model_registry() -> Any:
    """0.2.7: swegemma.models.setup_gemma_model_registry; 0.2.11 removed it -> the CLI registry (same one the v10 bundle compiles with)."""
    _adk()
    try:
        from swegemma.models import setup_gemma_model_registry
        return setup_gemma_model_registry()
    except ImportError:
        from swegemma.cli import _build_cli_model_registry
        return _build_cli_model_registry(submission_dir=V10_BUNDLE)


def build_system(variant: str, problem: str, locations: list[dict[str, Any]] | None) -> tuple[str, str]:
    """(text, template id). coder_only = the v5 coder system.md filled the way v5's SequentialAgent does."""
    if variant == "single_v10":
        ins = v10_instruction()
        return ins, "v10_temp10_compiled@" + hashlib.sha256(ins.encode()).hexdigest()[:12]
    if variant == "coder_only" and V5_CODER_PROMPT.is_file():
        tpl = V5_CODER_PROMPT.read_text(encoding="utf-8")
        text = tpl.replace("{problem_description}", problem).replace("{repair_plan?}", format_locations(locations or []))
        return text, "v5_coder_system.md@" + hashlib.sha256(tpl.encode()).hexdigest()[:12]
    return SYSTEM_GENERIC, "generic_v1"


@dataclass
class Gen:
    ok: bool
    reason: str = ""
    detail: str = ""
    calls: list[tuple[str, dict[str, Any], str]] = field(default_factory=list)  # (tool, args, result json str)
    rules: list[str] = field(default_factory=list)
    submitted_patch: str = ""
    system: str = ""
    system_id: str = ""
    user: str = ""
    locations: list[dict[str, Any]] | None = None


def mirror_pristine(env: Any, gold_patch: str, workdir: Path) -> None:
    """Copy the gold files out of the sandbox so the policy sees exactly what read_file/edit_file will see."""
    for fp in parse_patch(gold_patch):
        if fp.is_new:
            continue
        dst = Path(workdir) / fp.path
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            env.docker.copy_from(env.container_id, f"/workspace/{fp.path}", dst)
        except Exception as e:  # missing file etc.
            raise PlanError("gold_patch_mismatch", f"cannot copy {fp.path} from sandbox: {e}") from e


def generate(task: SimpleNamespace, env: Any, variant: str, seed: int, max_calls: int = MAX_TOOL_CALLS) -> Gen:
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        tree = env.prepare()
        try:
            mirror_pristine(env, task.patch, workdir)
            plan = build_plan(task.patch, workdir)
        except PlanError as e:
            return Gen(False, e.reason, e.detail)
        locations = build_locations(plan, seed, task.instance_id) if variant == "coder_only" else None
        system, system_id = build_system(variant, task.problem_statement, locations)
        user = build_user_prompt(task, tree, variant)
        ctx = _make_ctx(env.docker, env.container_id, task, variant)
        tools = ctx.create_tools()
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        state = State(task.problem_statement, task.patch, workdir, messages, variant, locations, max_calls)
        g = Gen(False, system=system, system_id=system_id, user=user, locations=locations)
        for _ in range(max_calls + 8):
            act = policy(state)
            if isinstance(act, Abort):
                g.reason, g.detail = act.reason, act.detail
                return g
            if isinstance(act, Final):
                g.ok = True
                g.submitted_patch = ctx.submitted_patch or ""
                return g
            cid = f"call_{len(g.calls)}"
            messages.append({"role": "assistant", "content": "", "tool_calls": [
                {"id": cid, "type": "function", "function": {"name": act.name, "arguments": act.args}}]})
            try:
                res = _norm_result(tools[act.name](**act.args))
            except Exception as e:
                g.reason, g.detail = "sandbox_error", f"{act.name}: {type(e).__name__}: {e}"
                return g
            rs = json.dumps(res, default=str)
            messages.append({"role": "tool", "tool_call_id": cid, "name": act.name, "content": rs})
            g.calls.append((act.name, act.args, rs))
            if act.meta.get("rule"):
                g.rules.append(act.meta["rule"])
        g.reason, g.detail = "tool_error", "policy did not terminate"
        return g


def replay(calls: list[tuple[str, dict[str, Any], str]], env: Any, task: SimpleNamespace,
           variant: str = "full") -> tuple[str, int]:
    """Re-execute recorded tool calls on a fresh sandbox. Returns (submitted diff, #tool results identical)."""
    env.prepare()
    ctx = _make_ctx(env.docker, env.container_id, task, variant)
    tools = ctx.create_tools()
    same = 0
    for name, args, recorded in calls:
        res = json.dumps(_norm_result(tools[name](**args)), default=str)
        same += res == recorded
    return ctx.submitted_patch or "", same


def calls_from_trace(trace: dict[str, Any]) -> list[tuple[str, dict[str, Any], str]]:
    out: list[tuple[str, dict[str, Any], str]] = []
    pend: list[tuple[str, dict[str, Any]]] = []
    for e in t2s.flatten_atif(trace):
        if e["type"] == "tool_call":
            pend.append((e["tool"], e.get("args") or {}))
        elif e["type"] == "tool_response" and pend:
            n, a = pend.pop(0)
            out.append((n, a, e.get("result", "")))
    return out


def gold_diff(env: Any, patch: str) -> str:
    """Fresh sandbox + gold patch applied exactly like verify_task does -> same `git diff` command as submit_patch."""
    env.prepare()
    env.apply_gold(patch)
    env.docker.exec(env.container_id, "cd /workspace && git add -N .")
    r = env.docker.exec(env.container_id, "cd /workspace && (git diff --binary _swegemma_baseline 2>/dev/null || git diff --binary HEAD)")
    if r.exit_code != 0:
        raise RuntimeError(f"git diff failed: {r.stderr}")
    return r.stdout


# =============================================================================== trace output
def build_trace(task: SimpleNamespace, g: Gen, variant: str, seed: int, extra: dict[str, Any]) -> dict[str, Any]:
    _adk()
    from adk_eval_core.tracing.trace import SessionTrace, TraceEntry
    t = SessionTrace()
    t.start()
    base = 1_800_000_000.0
    t._entries.clear()

    def add(i: int, typ: str, **kw: Any) -> None:
        t._add(TraceEntry(timestamp=base + i, elapsed=float(i), event_type=typ, author=kw.pop("author", "gold_traj"), **kw))

    i = 0
    add(i, "system_instruction", content=g.system, author="harness"); i += 1
    add(i, "task_prompt", content=g.user, author="harness"); i += 1
    for name, args, res in g.calls:
        add(i, "tool_call", tool_name=name, tool_args=args); i += 1
        add(i, "tool_response", tool_name=name, tool_result=res); i += 1
    add(i, "final", content=FINAL_TEXT)
    d = t.to_dict("atif")
    d["extra"] = extra
    return d


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def run_task(task: SimpleNamespace, env_factory: Any, *, variant: str, seed: int, out_repo_dir: Path,
             max_calls: int = MAX_TOOL_CALLS) -> dict[str, Any]:
    """Generate -> (new sandbox) replay -> (new sandbox) gold diff -> compare -> write trace on success."""
    t0 = time.perf_counter()
    rec: dict[str, Any] = {"instance_id": task.instance_id, "repo": task.repo, "variant": variant, "resolved": False,
                           "failure_reason": None, "failure_detail": "", "synthetic": "gold_patch"}

    def fail(reason: str, detail: str = "") -> dict[str, Any]:
        rec.update(failure_reason=reason, failure_detail=detail[:300], duration_seconds=round(time.perf_counter() - t0, 2),
                   error=f"{reason}: {detail[:200]}", test_exit_code=-1, agent_patch_size=0, tool_calls=0,
                   total_llm_calls=0)
        return rec

    env = env_factory()
    try:
        try:
            g = generate(task, env, variant, seed, max_calls)
        except Exception as e:
            return fail("sandbox_error", f"generate: {type(e).__name__}: {e}")
    finally:
        env.close()
    if not g.ok:
        return fail(g.reason, g.detail)
    rec["n_tool_calls"] = len(g.calls)

    env2 = env_factory()
    try:
        try:
            gold = gold_diff(env2, task.patch)
        except Exception as e:
            return fail("sandbox_error", f"gold apply: {type(e).__name__}: {e}")
    finally:
        env2.close()
    if g.submitted_patch != gold or not gold.strip():
        return fail("diff_mismatch", f"submit {len(g.submitted_patch)}B vs gold {len(gold)}B")

    env3 = env_factory()
    try:
        try:
            rdiff, same = replay(g.calls, env3, task, variant)
        except Exception as e:
            return fail("sandbox_error", f"replay: {type(e).__name__}: {e}")
    finally:
        env3.close()
    if rdiff != gold:
        return fail("replay_mismatch", f"replay {len(rdiff)}B vs gold {len(gold)}B")

    names = [c[0] for c in g.calls]
    extra = {"synthetic": "gold_patch", "variant": variant, "generator": GEN_VERSION,
             "generator_sha256": hashlib.sha256(SCRIPT_PATH.read_bytes()).hexdigest(), "seed": seed,
             "instance_id": task.instance_id, "repo": task.repo, "locate_rules": g.rules, "n_tool_calls": len(names),
             "tool_call_counts": {n: names.count(n) for n in sorted(set(names))},
             "assistant_text": "empty on tool-call turns; final turn = fixed template", "final_template": FINAL_TEXT,
             "thoughts": "none", "system_template": g.system_id, "locations": g.locations,
             "gold_patch_sha256": sha256_text(task.patch), "diff_sha256": sha256_text(gold),
             "verify": {"compare": "git diff --binary _swegemma_baseline, byte-exact (no whitespace normalisation)",
                        "submit_equals_gold": True, "replay_new_sandbox_equals_gold": True,
                        "replay_tool_outputs_identical": f"{same}/{len(g.calls)}"}}
    trace = build_trace(task, g, variant, seed, extra)
    tdir = out_repo_dir / "traces"
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / f"trace_{task.instance_id.replace('/', '__')}.json").write_text(json.dumps(trace, indent=2, default=str))
    rec.update(resolved=True, test_exit_code=0, agent_patch_size=len(gold), tool_calls=len(names),
               total_llm_calls=len(names) + 1, error=None, replay_outputs_identical=f"{same}/{len(g.calls)}",
               duration_seconds=round(time.perf_counter() - t0, 2), tool_names=names, locate_rules=g.rules)
    return rec


# =============================================================================== docker environment
class DockerEnv:
    """One real swegemma sandbox container prepared exactly like agent_runner / verify_task do."""

    def __init__(self, ev: Any, config: Any, task: SimpleNamespace, snap: Any, tree_cmd: str | None = None) -> None:
        self.ev, self.config, self.task, self.snap = ev, config, task, snap
        self.tree_cmd = tree_cmd   # None = the 0.2.7-style inline command below (existing variants, unchanged)
        self.docker = ev.docker
        self.container_id = ""

    def _start(self) -> None:
        if not self.container_id:
            self.container_id = self.docker.start()

    def prepare(self) -> str:
        from swegemma.harness import container_setup as cs
        self._start()
        d, cid = self.docker, self.container_id
        snapshot, base_snap, patch_path = self.snap
        if not Path(snapshot).exists():
            raise FileNotFoundError(f"snapshot not found: {snapshot}")
        cs.setup_container_wheels(d, cid, self.config)
        cs.extract_snapshot(d, cid, snapshot, patch_path=patch_path, base_snapshot_path=base_snap)
        cs.setup_git_exclude(d, cid)
        cs.install_editable_package(d, cid)
        cs.install_test_dependencies(d, cid, self.task.repo, config=self.config)
        cs.setup_workspace_test_config(d, cid, repo=self.task.repo)
        cs.setup_baseline_commit(d, cid, "baseline")
        cmd = self.tree_cmd or ('cd /workspace && find . -maxdepth 3 -not -path "./.git/*" -not -name "*.pyc" '
                                '-not -name "__pycache__" | sort | head -150')
        if self.tree_cmd == "collated":   # single_v10: the 0.2.11 command, ordering done with the sandbox collation
            from swegemma.harness.agent_runner import build_workspace_tree_command
            r = d.exec(cid, build_workspace_tree_command().split(" | awk")[0])
            return collated_tree(r.stdout.splitlines()) if r.exit_code == 0 else ""
        r = d.exec(cid, cmd)
        return r.stdout.strip() if r.exit_code == 0 else ""

    def apply_gold(self, patch: str) -> None:
        from swegemma.harness import container_setup as cs
        with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False) as f:
            f.write(patch if patch.endswith("\n") else patch + "\n")
            host = Path(f.name)
        try:
            self.docker.copy_to(self.container_id, host, "/tmp/")
            code, out, err = cs.apply_patch_in_container(self.docker, self.container_id, f"/tmp/{host.name}")
        finally:
            host.unlink(missing_ok=True)
        if code != 0:
            raise RuntimeError(f"gold patch did not apply: {(err or out)[:200]}")

    def close(self) -> None:
        if self.container_id:
            try:
                self.docker.stop(self.container_id)
            finally:
                self.container_id = ""


# =============================================================================== CLI
def load_tasks(path: Path, v2_ids: set[str], ids: list[str] | None) -> list[SimpleNamespace]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["instance_id"] in v2_ids:  # input-stage V2 exclusion (AGENTS 1-5)
            continue
        if ids and r["instance_id"] not in ids:
            continue
        rows.append(SimpleNamespace(instance_id=r["instance_id"], repo=r["repo"], base_commit=r.get("base_commit", ""),
                                    problem_statement=r.get("problem_statement", ""), hints_text=r.get("hints_text", "") or "",
                                    patch=r["patch"], snapshot=r.get("snapshot")))
    return rows


def repo_dirname(repo: str) -> str:
    return repo.split("/")[-1].lower()


def aggregate(out_dir: Path, variant: str, wall: float | None = None) -> dict[str, Any]:
    recs = [json.loads(p.read_text()) for p in sorted((out_dir / "_records").glob("*.json"))]
    by_repo: dict[str, list[dict[str, Any]]] = {}
    for r in recs:
        by_repo.setdefault(repo_dirname(r["repo"]), []).append(r)
    for rd, rows in by_repo.items():
        d = out_dir / rd
        d.mkdir(parents=True, exist_ok=True)
        rows.sort(key=lambda r: r["instance_id"])
        keep = ("instance_id", "repo", "resolved", "agent_patch_size", "test_exit_code", "duration_seconds", "error",
                "tool_calls", "total_llm_calls", "synthetic", "variant", "failure_reason")
        (d / "task_results.jsonl").write_text("".join(json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False) + "\n" for r in rows))
    ok = [r for r in recs if r["resolved"]]
    calls = sorted(r["tool_calls"] for r in ok)
    fails: dict[str, int] = {}
    for r in recs:
        if not r["resolved"]:
            fails[r["failure_reason"]] = fails.get(r["failure_reason"], 0) + 1
    summ = {
        "variant": variant, "n_tasks": len(recs), "n_success": len(ok), "n_fail": len(recs) - len(ok),
        "fail_by_reason": fails,
        "by_repo": {rd: {"tasks": len(rows), "success": sum(r["resolved"] for r in rows)} for rd, rows in sorted(by_repo.items())},
        "tool_calls": ({"min": calls[0], "median": calls[len(calls) // 2] if len(calls) % 2 else (calls[len(calls) // 2 - 1] + calls[len(calls) // 2]) / 2,
                        "max": calls[-1]} if calls else None),
        "task_seconds_sum": round(sum(r.get("duration_seconds", 0) for r in recs), 1),
        "task_seconds_mean": round(sum(r.get("duration_seconds", 0) for r in recs) / len(recs), 1) if recs else None,
        "wall_seconds": wall,
        "failures": [{k: r[k] for k in ("instance_id", "failure_reason", "failure_detail")} for r in recs if not r["resolved"]],
        "replay_outputs_identical": {r["instance_id"]: r.get("replay_outputs_identical") for r in ok},
    }
    (out_dir / "summary.json").write_text(json.dumps(summ, indent=2, ensure_ascii=False) + "\n")
    return summ


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tasks-jsonl", type=Path, default=t2s.DEFAULT_TASKS)
    ap.add_argument("--snapshots-dir", type=Path, default=PROJECT_ROOT / "data/raw/snapshots")
    ap.add_argument("--wheels-dir", type=Path, default=PROJECT_ROOT / "data/raw/wheels_v2")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "results/gold_traj", help="<out>/<variant>/<repo>/...")
    ap.add_argument("--variant", choices=["full", "coder_only", "single_v10"], default="full")
    ap.add_argument("--max-calls", type=int, default=None, help="default: 12 (full/coder_only), 9 (single_v10)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--fresh", action="store_true", help="delete <out>/<variant> first (default: resume finished tasks)")
    ap.add_argument("--image", default="swebench-sandbox:latest")
    ap.add_argument("--tmp-root", type=Path, default=PROJECT_ROOT / ".cache/swegemma_tmp")
    a = ap.parse_args(argv)

    v2_ids = {l.strip() for l in t2s.DEFAULT_VALSET.read_text().splitlines() if l.strip()}
    if len(v2_ids) != t2s.EXPECTED_V2_N:
        print(f"V2 list has {len(v2_ids)} ids (expected {t2s.EXPECTED_V2_N})", file=sys.stderr)
        return 1
    tasks = load_tasks(a.tasks_jsonl, v2_ids, a.ids)
    assert not {t.instance_id for t in tasks} & v2_ids
    if a.limit:
        tasks = tasks[: a.limit]
    vdir = a.out_dir / a.variant
    if a.fresh and vdir.exists():
        shutil.rmtree(vdir)
    (vdir / "_records").mkdir(parents=True, exist_ok=True)

    _adk()
    from swegemma.config import EvalConfig
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.evaluate import Evaluator
    sys.path.insert(0, str(SCRIPT_PATH.parents[1]))
    from control_grade import wheels_key  # same per-wheels tempdir isolation as the V2 controls
    wkey, nw = wheels_key(a.wheels_dir)
    tmp = a.tmp_root / wkey
    tmp.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(tmp)
    config = EvalConfig(tasks_path=a.tasks_jsonl.resolve(), snapshots_dir=a.snapshots_dir.resolve(),
                        results_dir=vdir / "_swegemma_results", submission_dir=PROJECT_ROOT / "data/raw/sample_submission",
                        models=model_registry(), image=a.image, sandbox="docker", wheels_dir=a.wheels_dir.resolve(),
                        concurrency=a.concurrency, display_mode="quiet")
    ev = Evaluator(config)
    print(f"variant={a.variant} tasks={len(tasks)} wheels_key={wkey} wheels={nw} concurrency={a.concurrency}", flush=True)

    todo = [t for t in tasks if not (vdir / "_records" / f"{t.instance_id}.json").exists()]
    max_calls = a.max_calls or (V10_MAX_CALLS if a.variant == "single_v10" else MAX_TOOL_CALLS)
    lock = threading.Lock()
    t_start = time.perf_counter()

    def work(t: SimpleNamespace) -> dict[str, Any]:
        snap = resolve_task_snapshot_paths(config.snapshots_dir, t.instance_id, t.repo)
        tree_cmd = "collated" if a.variant == "single_v10" else None   # see DockerEnv.prepare / collated_tree
        factory = lambda: DockerEnv(ev, config, t, snap, tree_cmd)  # noqa: E731
        rec = run_task(t, factory, variant=a.variant, seed=a.seed, out_repo_dir=vdir / repo_dirname(t.repo),
                       max_calls=max_calls)
        with lock:
            (vdir / "_records" / f"{t.instance_id}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False))
        return rec

    with ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as ex:
        futs = {ex.submit(work, t): t for t in todo}
        for n, f in enumerate(as_completed(futs), 1):
            t = futs[f]
            try:
                r = f.result()
                print(f"[{n}/{len(todo)}] {t.instance_id} resolved={r['resolved']} calls={r.get('tool_calls')} "
                      f"{r.get('duration_seconds')}s {r.get('failure_reason') or ''} {r.get('failure_detail') or ''}"[:220], flush=True)
            except Exception as e:  # never lose the loop to one task
                print(f"[{n}/{len(todo)}] {t.instance_id} CRASH {type(e).__name__}: {e}", flush=True)
    summ = aggregate(vdir, a.variant, wall=round(time.perf_counter() - t_start, 1))
    print(json.dumps({k: summ[k] for k in ("variant", "n_tasks", "n_success", "n_fail", "fail_by_reason", "by_repo", "tool_calls",
                                           "task_seconds_sum", "task_seconds_mean", "wall_seconds")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
