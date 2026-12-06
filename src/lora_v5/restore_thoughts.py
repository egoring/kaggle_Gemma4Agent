#!/usr/bin/env python3
"""restore_thoughts.py — LoRA v5 step 0 (kanban t_5b7289de): put the teacher's thoughts back on the kit's external-B calls. CPU only, read-only on the kit.

Design: ~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v5/design_user_1121.md section 3-1 ("0단계").
Inputs
  kit rows      data/lora_v3_kit/lora_external_B.part00{0..3}.jsonl  (Nebius OpenHands trajectories converted by the kit author; thoughts removed)
  source rows   data/lora_v5_src/trajectories.parquet  (nebius/SWE-rebench-openhands-trajectories @ 35455389..., sha256 in analysis/lora_v5/src_sha256.txt)
  candidates    analysis/lora_v3_kit/instances_train.txt rows of tier B (v3's 612 teacher rows) minus the repositories of the v4 native validation split (6 repos, 19 rows)
Row matching   kit `id` == source `trajectory_id` (kit builder lora_build_external_B.py line 135: record id = row['trajectory_id']); also instance_id and repo must be equal,
               and sha256(js(row)) is compared with the kit's `source_row_sha256` (js = json.dumps(ensure_ascii=False, separators=(',',':')), 7 columns in the kit's order).
Call alignment (the kit's own conversion, data/lora_v5_src/kit_extra/lora_build_external_B.py + _A.py, read-only):
  * source calls `think` and `task_tracker` are skipped (their tool results too); every other assistant message has exactly one call;
  * remaining calls must map one to one onto the kit's assistant calls: same count, same tool, same command string / file path / edit strings
      execute_bash          -> run_command  command = wrapper(cd <cwd>, norm(command)); cwd follows the `[Current working directory: ...]` trailer of each shell result
      str_replace_editor    -> view dir: run_command `find ... -maxdepth N`; view file: read_file filepath; create: write_file filepath+content; str_replace: edit_file filepath+old+new
      finish                -> submit_patch {}
    norm() = replace the workspace root announced in the user message by /workspace; the kit then ran its Scanner (lora_sanitize.py) over everything, so the expected strings go through it too.
  * any mismatch drops the trajectory (reason recorded).
Thought of call k = every visible assistant text since the previous kept call, in order: the `content` of each message and the `thought` of each `think` call, then the `content` of the message that issued call k.
Output   data/lora_v5_src/restored.jsonl (git-excluded), analysis/lora_v5/d0_report.json, analysis/lora_v5/d0_align_fail.tsv
Run      .venv_h0211/bin/python src/lora_v5/restore_thoughts.py
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shlex
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "data" / "lora_v3_kit"
SRC = ROOT / "data" / "lora_v5_src" / "trajectories.parquet"
OUT = ROOT / "data" / "lora_v5_src" / "restored.jsonl"
ANALYSIS = ROOT / "analysis" / "lora_v5"
B_FILES = [f"lora_external_B.part{i:03d}.jsonl" for i in range(4)]
SRC_COLS = ["trajectory_id", "instance_id", "repo", "trajectory", "model_patch", "resolved", "exit_status"]   # the kit's column order (js(row) hashing)
PLANNING = ("think", "task_tracker")
UNBUDGETED = ("submit_patch", "get_status")
D0_MIN_ALIGNED = 534            # 90% of 593
D0_MIN_THOUGHT_SHARE = 0.80
PROSE_TOL = 0.05


def js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def load_scanner_class():
    spec = importlib.util.spec_from_file_location("lora_sanitize", KIT / "lora_sanitize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Scanner


# ------------------------------------------------------------------------------------------------ candidates
def read_list(path: Path) -> list[list[str]]:
    return [ln.rstrip("\n").split("\t") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def candidate_ids() -> tuple[list[str], dict]:
    """v3's tier-B rows (instances_train.txt) minus the repositories of the v4 native validation split."""
    v3 = read_list(ROOT / "analysis" / "lora_v3_kit" / "instances_train.txt")      # uid, tier, repo, n_calls, tree_quality
    b_rows = [r for r in v3 if r[1] == "B"]
    val_repos = sorted({r[1].lower() for r in read_list(ROOT / "analysis" / "lora_v4" / "instances_valid.txt")})   # uid, repo, steps, turns
    in_val = [r[0] for r in b_rows if r[2].lower() in val_repos]
    keep = [r[0] for r in b_rows if r[2].lower() not in val_repos]
    info = {"v3_teacher_rows": len(b_rows), "native_validation_repos": val_repos, "removed_in_native_validation_repos": len(in_val),
            "removed_instances": sorted(in_val), "candidates": len(keep)}
    return keep, info


def load_kit_rows(instances: set[str]) -> dict[str, dict]:
    """Streams the four kit B files; keeps only what alignment needs (rows are ~2 MB each)."""
    out: dict[str, dict] = {}
    for name in B_FILES:
        with open(KIT / name, encoding="utf-8") as f:
            for line in f:
                head = line[:600]
                m = re.search(r'"instance":\s*"([^"]+)"', head)
                if not m or m.group(1) not in instances:
                    continue
                d = json.loads(line)
                out[d["instance"]] = {k: d[k] for k in ("id", "instance", "repo", "tool_calls", "budget", "source", "source_revision", "messages", "source_row_sha256",
                                                        "planning_calls_dropped", "source_visible_prose_characters_omitted", "generating_model", "content_sha256")}
    return out


def load_source_rows(ids: set[str]) -> dict[str, dict]:
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(SRC)
    out: dict[str, dict] = {}
    for batch in pf.iter_batches(batch_size=64, columns=SRC_COLS):
        tid = batch.column(0).to_pylist()
        idx = [i for i, t in enumerate(tid) if t in ids]
        if idx:
            for row in batch.take(idx).to_pylist():
                out[row["trajectory_id"]] = row
    return out


# ------------------------------------------------------------------------------------------------ alignment
class AlignError(Exception):
    pass


def wrapper(cwd: str, cmd: str) -> str:
    """The kit's shell wrapper (lora_build_external_A.py Converter.shell)."""
    return (f'__public_sft_output="$(cd {shlex.quote(cwd)} && (\n{cmd}\n) 2>&1)"\n'
            '__public_sft_exit=$?\nprintf \'%s\' "$__public_sft_output"\nexit "$__public_sft_exit"')


WRAP_RE = re.compile(r'^__public_sft_output="\$\(cd (?P<cwd>.+?) && \(\n(?P<cmd>.*)\n\) 2>&1\)"\n__public_sft_exit=\$\?\nprintf \'%s\' "\$__public_sft_output"\nexit "\$__public_sft_exit"$', re.S)


def unwrap(cmd: str) -> tuple[str, str] | None:
    m = WRAP_RE.match(cmd)
    if not m:
        return None
    try:
        parts = shlex.split(m.group("cwd"))
    except ValueError:
        return None
    return (parts[0] if len(parts) == 1 else m.group("cwd")), m.group("cmd")


def align(kit: dict, src: dict, Scanner) -> dict:
    """Returns the restored record, or raises AlignError(reason)."""
    if kit["id"] != src["trajectory_id"]:
        raise AlignError("id_mismatch")
    if kit["instance"] != src["instance_id"]:
        raise AlignError("instance_mismatch")
    if kit["repo"].lower() != src["repo"].lower():
        raise AlignError("repo_mismatch")
    traj = src["trajectory"]
    users = [m["content"] for m in traj if m["role"] == "user"]
    if len(users) != 1:
        raise AlignError("extra_user_messages")
    mroot = re.search(r"<uploaded_files>\s*([^<\n]+)", users[0])
    if not mroot:
        raise AlignError("unknown_workspace_root")
    root = mroot.group(1).strip().rstrip("/")

    def norm(text: str) -> str:
        return text.replace(root, "/workspace")

    def path(p: str) -> str:
        p = norm(p)
        if p == "/workspace":
            return ""
        return p[len("/workspace/"):] if p.startswith("/workspace/") else p

    kit_calls = [m for m in kit["messages"][2:] if m["role"] == "assistant"]
    kit_tool_msgs = [m for m in kit["messages"][2:] if m["role"] == "tool"]
    if len(kit_calls) != len(kit_tool_msgs):
        raise AlignError("kit_call_result_pairing")
    # ---- walk the source
    steps: list[dict] = []
    pending: list[dict] = []          # visible text since the previous kept call: {"src": "content"|"think", "text": ...}
    n_think = n_tracker = 0
    content_chars_all = finish_chars = think_chars = content_chars_planning = content_chars_action = 0
    cwd = "/workspace"
    step_i = 0
    for i, m in enumerate(traj):
        if m["role"] != "assistant":
            continue
        calls = m.get("tool_calls") or []
        if len(calls) != 1:
            raise AlignError("assistant_without_one_action")
        call = calls[0]
        name = call["function"]["name"]
        try:
            a = json.loads(call["function"]["arguments"])
        except Exception:  # noqa: BLE001
            raise AlignError("source_arguments_not_json") from None
        content = m.get("content") or ""
        content_chars_all += len(content)
        planning = name in PLANNING
        if content.strip():
            pending.append({"src": "content", "by": "planning" if planning else "action", "text": content})
            if planning:
                content_chars_planning += len(content)
            else:
                content_chars_action += len(content)
        if name == "think":
            n_think += 1
            th = a.get("thought") or ""
            think_chars += len(th)
            if th.strip():
                pending.append({"src": "think", "by": "planning", "text": th})
            continue
        if name == "task_tracker":
            n_tracker += 1
            continue
        # ---- a kept call: compare with the kit's call number step_i
        if step_i >= len(kit_calls):
            raise AlignError("source_has_more_calls_than_kit")
        kc = kit_calls[step_i]["tool_calls"][0]["function"]
        kname = kc["name"]
        kargs = json.loads(kc["arguments"]) if isinstance(kc["arguments"], str) else kc["arguments"]
        rec = {"k": step_i, "src_tool": name, "tool": kname, "parts": pending, "msg_index": i}
        pending = []
        if name == "finish":
            finish_chars += len(a.get("message") or "")
            exp_name, exp_args = "submit_patch", {}
            if i != len(traj) - 1:
                raise AlignError("source_finish_not_last")
        else:
            if i + 1 >= len(traj):
                raise AlignError("missing_source_observation")
            tool = traj[i + 1]
            if not (tool["role"] == "tool" and tool.get("tool_call_id") == call["id"] and tool.get("name") == name):
                raise AlignError("source_call_pairing")
            obs = norm(tool.get("content") or "")
            if name == "execute_bash":
                command = a.get("command")
                if not isinstance(command, str):
                    raise AlignError("bash_command_not_str")
                exp_name, exp_args = "run_command", {"command": wrapper(cwd, norm(command))}
                rec["cwd"] = cwd
                wd = re.search(r"\[Current working directory: ([^\]\n]+)\]", obs)
                if not wd:
                    raise AlignError("missing_shell_cwd")
                cwd = norm(wd.group(1))
            elif name == "str_replace_editor":
                kind = a.get("command")
                p = path(a.get("path", ""))
                if kind == "view" and obs.startswith("Here's the files and directories up to 2 levels deep in "):
                    depth = 1 if a["path"].rstrip("/") == "/workspace" else 2
                    absolute = "/workspace" + ("/" + p if p else "")
                    exp_name = "run_command"
                    exp_args = {"command": f"find {shlex.quote(absolute)} -maxdepth {depth} -not -path " + shlex.quote("*/.*") + " -print | LC_ALL=C sort"}
                elif kind == "view":
                    exp_name, exp_args = "read_file", {"filepath": p}
                elif kind == "create":
                    exp_name, exp_args = "write_file", {"filepath": p, "content": norm(a.get("file_text", ""))}
                elif kind == "str_replace":
                    exp_name, exp_args = "edit_file", {"filepath": p, "old_string": norm(a.get("old_str", "")), "new_string": norm(a.get("new_str") or "")}
                else:
                    raise AlignError("unsupported_editor_" + str(kind))
            else:
                raise AlignError("unmappable_tool_" + name)
        if exp_name != kname:
            raise AlignError(f"tool_mismatch:{name}->{kname}(expected {exp_name})")
        # the kit ran its Scanner over everything; the expected strings go through the same rules
        cleaned, _delta = Scanner().clean(exp_args)
        if exp_name == "read_file":
            if kargs.get("filepath") != cleaned.get("filepath"):
                raise AlignError("read_file_path_mismatch")
        elif kargs != cleaned:
            raise AlignError(f"args_mismatch:{exp_name}")
        if exp_name == "run_command" and name == "execute_bash":
            u = unwrap(kargs["command"])
            if u is None:
                raise AlignError("kit_command_not_wrapped")
            rec["inner"] = u[1]
            rec["kit_cwd"] = u[0]
        step_i += 1
        steps.append(rec)
    if pending:
        raise AlignError("text_after_last_call")
    if step_i != len(kit_calls):
        raise AlignError(f"call_count_mismatch:{step_i}!={len(kit_calls)}")
    # ---- totals against the kit's own bookkeeping
    kp = kit.get("planning_calls_dropped") or {}
    omitted_src = content_chars_all + finish_chars
    th_eq = (n_think == kp.get("think", 0)) and (n_tracker == kp.get("task_tracker", 0))
    return {"id": kit["id"], "instance": kit["instance"], "repo": kit["repo"], "root": root, "n_steps": len(steps),
            "budget_calls": sum(1 for s in steps if s["tool"] not in UNBUDGETED), "kit_tool_calls": kit["tool_calls"], "steps": steps,
            "src_think": n_think, "src_tracker": n_tracker, "kit_planning": kp, "planning_counts_equal": th_eq,
            "content_chars": content_chars_all, "content_chars_planning_msgs": content_chars_planning, "content_chars_action_msgs": content_chars_action,
            "finish_message_chars": finish_chars, "omitted_src": omitted_src, "omitted_kit": kit["source_visible_prose_characters_omitted"],
            "think_thought_chars": think_chars}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)
    Scanner = load_scanner_class()
    cands, cinfo = candidate_ids()
    if a.limit:
        cands = cands[:a.limit]
    print(f"candidates {len(cands)} ({cinfo['v3_teacher_rows']} v3 teacher rows - {cinfo['removed_in_native_validation_repos']} in {len(cinfo['native_validation_repos'])} native validation repos)", flush=True)
    kit_rows = load_kit_rows(set(cands))
    print(f"kit rows found {len(kit_rows)}", flush=True)
    missing_kit = sorted(set(cands) - set(kit_rows))
    src_rows = load_source_rows({k["id"] for k in kit_rows.values()})
    print(f"source rows found {len(src_rows)}", flush=True)
    results, fails, identity = [], [], Counter()
    for inst in cands:
        kit = kit_rows.get(inst)
        if kit is None:
            fails.append((inst, "", "not_in_kit_files"))
            continue
        src = src_rows.get(kit["id"])
        if src is None:
            fails.append((inst, kit["id"], "no_source_row_for_kit_id"))
            continue
        identity["id_found"] += 1
        row_sha_ok = hashlib.sha256(js({k: src[k] for k in SRC_COLS}).encode()).hexdigest() == kit["source_row_sha256"]
        identity["row_sha_equal" if row_sha_ok else "row_sha_differs"] += 1
        identity["instance_equal"] += src["instance_id"] == kit["instance"]
        identity["revision_equal"] += kit["source_revision"] == "35455389ab51bf5e2306bfd436ef72d0f98bf882"
        try:
            rec = align(kit, src, Scanner)
            rec["row_sha_equal"] = row_sha_ok
            results.append(rec)
        except AlignError as e:
            fails.append((inst, kit["id"], str(e)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(ANALYSIS / "d0_align_fail.tsv", "w", encoding="utf-8") as f:
        f.write("instance\tid\treason\n")
        for t in fails:
            f.write("\t".join(t) + "\n")
    # ---- D0 numbers (alignment part; thought-share and prose reconciliation are in d0_stats.py)
    rep = {"candidates": len(cands), "candidate_info": cinfo, "kit_rows_found": len(kit_rows), "source_rows_found": len(src_rows), "identity": dict(identity),
           "aligned": len(results), "failed": len(fails), "fail_reasons": dict(Counter(re.sub(r"\(.*", "", t[2]) for t in fails)),
           "match_column": "kit `id` == source `trajectory_id` (instance_id and repo also equal)"}
    rep["d0_pending_stats_file"] = str(OUT.relative_to(ROOT))
    (ANALYSIS / "d0_align_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("candidates", "kit_rows_found", "source_rows_found", "identity", "aligned", "failed", "fail_reasons")}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
