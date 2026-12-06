#!/usr/bin/env python3
"""Mutation check for tests/lora_v7/test_kit_build.py (kanban t_1a5485f5): each mutant changes ONE thing in a copy of src/lora_v7/kit_build.py; the test file must then FAIL.
A green run of the real tests only means something if every mutant here is caught.   Usage: .venv_h0211/bin/python tests/lora_v7/mutants.py [name ...]
D1^7-8 names three: `v7:a_thought_loss_on` (loss switched on for the thought), `v7:b_tool_name_loss_on` (loss on the tool name), `v7:c_teacher_x1` (teacher windows once instead of three times).
The other `v7:` mutants move or widen the loss region one piece at a time (closing token, turn end, the closing brace left out, the opening brace taken in, no loss at all, the v6 shape), remove the
token-id check of the split, change the repeats / the share formula / the criteria constants / the checkpoint rule. The unprefixed ones and the `v6:` ones are carried over (cleaning rules of v5, the
selection rule "나" of v6 and the v6 budget / zero-loss-window rules): the same code is in v7 and the tests for it were ported, so they have to keep catching their mutants.
Needs the same data as the tests; every mutant takes ~30-60 s (all tests except the restore tests; the 2-small-builds test only for the mutants that need it)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "src" / "lora_v7" / "kit_build.py").read_text(encoding="utf-8")
FAST = "not test_restore and not two_small_builds"
ALL = "not test_restore"
ANCHOR = '    if tool == TRAIN_TOOL:\n        fp = args.get("filepath")\n'        # first lines of step_selected's edit_file branch (occurs once)
PIECES = "ts.pieces = [(th, 0), (CALL_HEAD, 0), (args, 1), (CALL_TAIL, 0), (STOP, 0)]"        # the v7 loss shape of a trained call (occurs once)
MUTANTS = [
    # name, old text (must occur exactly once), new text, -k filter
    # ---- carried over from v5 (cleaning, wrapper, windows)
    ("error_steps_trained", "err_steps = {k // 2 for k in error_turns(msgs)}", "err_steps = set()", FAST),
    ("cjk_not_detected", 'info: dict[str, Any] = {"raw_chars": len(raw), "cjk": bool(CJK_RE.search(raw))}', 'info: dict[str, Any] = {"raw_chars": len(raw), "cjk": False}', FAST),
    ("cjk_text_kept_in_history", "cat, hist = CAT_CJK, \"\"", "cat, hist = CAT_CJK, info[\"text\"]", FAST),
    ("wrapper_not_removed", 'u = RT.unwrap(fn["arguments"].get("command", ""))', "u = None", FAST),
    ("heading_not_removed", 'info["heading_lines"] = len(PHASE_LINE_RE.findall(t))', 'info["heading_lines"] = 0', FAST),
    ("path_not_replaced", 't = t.replace(root, "/workspace")', "t = t", FAST),
    ("sanitize_skipped", "t, delta = scanner_cls().clean(t)", "delta = {}", FAST),
    ("emptied_not_excluded", 'elif info["emptied"]:', "elif False:", FAST),
    ("context_units_retrained", "on = 1 if u >= s and segs[t][1] else 0", "on = 1 if segs[t][1] else 0", FAST),
    ("error_flag_forced", "flags = [1 if cat == CAT_TRAINED else 0 for cat in cats]", "flags = [1 if cat in (CAT_TRAINED, CAT_ERROR) else 0 for cat in cats]", FAST),
    ("thought_scan_skipped_for_contamination", "hits = text_hits(conv_text({**c, \"msgs\": cm}), *valset) if valset else []", "hits = text_hits(conv_text({**c, \"msgs\": msgs}), *valset) if valset else []", FAST),
    # ---- v7 change 1: where the loss sits. (a), (b), (c) are the three of the card; the others move / widen the region one piece at a time
    ("v7:a_thought_loss_on", PIECES, "ts.pieces = [(th, 1), (CALL_HEAD, 0), (args, 1), (CALL_TAIL, 0), (STOP, 0)]", FAST),
    ("v7:b_tool_name_loss_on", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 1), (args, 1), (CALL_TAIL, 0), (STOP, 0)]", FAST),
    ("v7:c_teacher_x1", "TEACHER_REPEAT = 3 ", "TEACHER_REPEAT = 1 ", "two_small_builds"),
    ("v7:closing_token_loss_on", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 0), (args, 1), (CALL_TAIL, 1), (STOP, 0)]", FAST),
    ("v7:turn_end_loss_on", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 0), (args, 1), (CALL_TAIL, 0), (STOP, 1)]", FAST),
    ("v7:head_args_tail_stop_loss_thought_not", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 1), (args, 1), (CALL_TAIL, 1), (STOP, 1)]", FAST),
    ("v7:v6_shape_thought_call_stop_loss", PIECES, "ts.pieces = [(th, 1), (CALL_HEAD, 1), (args, 1), (CALL_TAIL, 1), (STOP, 1)]", FAST),
    ("v7:closing_brace_not_trained", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 0), (args[:-1], 1), (\"}\" + CALL_TAIL, 0), (STOP, 0)]", FAST),
    ("v7:open_brace_trained", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD[:-1], 0), (\"{\" + args, 1), (CALL_TAIL, 0), (STOP, 0)]", FAST),
    ("v7:no_loss_at_all_on_trained_steps", PIECES, "ts.pieces = [(th, 0), (CALL_HEAD, 0), (args, 0), (CALL_TAIL, 0), (STOP, 0)]", FAST),
    ("v7:split_token_check_removed", "            if enc(_head) + enc(_args) + enc(_tail) != enc(_head + _args + _tail):\n", "            if False:\n", FAST),
    # ---- v7 change 2: repeats, train file layout, share formula
    ("v7:teacher_x2", "TEACHER_REPEAT = 3 ", "TEACHER_REPEAT = 2 ", "two_small_builds"),
    ("v7:native_x2", "NATIVE_REPEAT = 1 ", "NATIVE_REPEAT = 2 ", "two_small_builds"),
    ("v7:train_file_teacher_block_not_repeated", "        for _ in range(TEACHER_REPEAT):\n            f.write(teacher_raw)\n", "        f.write(teacher_raw)\n", "two_small_builds"),
    ("v7:share_teacher_not_repeated", "    t = teacher_loss_tokens_per_copy * teacher_repeat\n", "    t = teacher_loss_tokens_per_copy\n", FAST),
    ("v7:share_native_repeat_ignored", "    tot = t + native_loss_tokens_per_copy * native_repeat\n", "    tot = t + native_loss_tokens_per_copy\n", FAST),
    # ---- v7 criteria constants and change 3 (checkpoint rule)
    ("v7:min_share_changed_to_30", "MIN_TEACHER_LOSS_SHARE = 0.25 ", "MIN_TEACHER_LOSS_SHARE = 0.30 ", "constants"),
    ("v7:steps_range_loosened", "TRAINED_STEPS_RANGE = (672, 672) ", "TRAINED_STEPS_RANGE = (665, 679) ", "constants"),
    ("v7:checkpoint_rule_is_the_v4_v6_rule", '"rule": "final_first",', '"rule": "min_unless_final_within_1.05",', "checkpoint_rule"),
    ("v7:checkpoint_limit_changed", "T1_VALID_LOSS_LIMIT = 0.2398 ", "T1_VALID_LOSS_LIMIT = 0.2498 ", "checkpoint_rule"),
    # ---- carried over from v6: budget line, loss on exploration, zero-loss windows
    ("v6:explore_loss_back_on", "        elif not selected[u]:\n", "        elif False:\n", ALL),
    ("v6:teacher_budget_40", "TEACHER_CALLS = 28 ", "TEACHER_CALLS = 40 ", ALL),
    ("v6:zero_loss_windows_kept", "        if trained:\n            res.append((w, trained, (start, s, e)))", "        if True:\n            res.append((w, trained, (start, s, e)))", FAST),
    ("v6:empty_patch_episode_is_an_error", "    if not wins and any(flags):", "    if not wins:", FAST),
    ("v6:allowance_not_counted", 'out["allowance_28_windows"] += allow == ["28"]', 'out["allowance_28_windows"] += True', FAST),
    # ---- carried over from v6: the selection rule "나" (submit, write_file, top-level files turned back on) + every other way to widen it
    ("v6:submit_trained", ANCHOR, "    if tool == SUBMIT_TOOL:\n        return True\n" + ANCHOR, FAST),
    ("v6:write_file_trained", ANCHOR, "    if tool == \"write_file\":\n        return True\n" + ANCHOR, FAST),
    ("v6:top_level_modified_trained", 'return path_kind(q) == "other_nested"', 'return path_kind(q) != "test_path"', FAST),
    ("v6:test_path_trained", 'return path_kind(q) == "other_nested"', 'return path_kind(q) != "top_level_file"', FAST),
    ("v6:write_file_on_patch_file_trained", "    if tool == TRAIN_TOOL:\n", "    if tool in (TRAIN_TOOL, \"write_file\"):\n", FAST),
    ("v6:read_file_of_patch_file_selected", ANCHOR, "    if tool == \"read_file\":\n        return norm_path(args.get(\"filepath\") or \"\", root) in files\n" + ANCHOR, FAST),
    ("v6:new_file_edit_trained", '        if files.get(q) != "modified":\n', "        if q not in files:\n", FAST),
    ("v6:renamed_or_deleted_file_trained", 'if files.get(q) != "modified":', 'if files.get(q) not in ("modified", "renamed", "deleted"):', FAST),
    ("v6:edit_of_unpatched_file_trained", '        if files.get(q) != "modified":\n', "        if False:\n", FAST),
    # ---- carried over from v6: path rule, patch reading
    ("v6:call_path_not_normalized", "        q = norm_path(fp, root)\n        if files.get(q)", "        q = fp\n        if files.get(q)", FAST),
    ("v6:patch_file_list_ignored", 'selected = [step_selected(fn["name"], fn["arguments"], pinfo["files"], root) for fn in calls]', 'selected = [step_selected(fn["name"], fn["arguments"], {}, root) for fn in calls]', FAST),
    ("v6:patch_header_a_side_only_read", 'ab = (m[1], m[2]) if m else None', 'ab = (m[1], m[1]) if m else None', FAST),
]


def main(names):
    tmp = Path(tempfile.mkdtemp(prefix="kb7_mut_", dir=os.environ.get("TMPDIR") or None))
    rows = []
    for name, old, new, kexpr in MUTANTS:
        if names and name not in names:
            continue
        assert SRC.count(old) == 1, (name, SRC.count(old))
        src = SRC.replace(old, new)
        src = src.replace("ROOT = Path(__file__).resolve().parents[2]", f"ROOT = Path({str(ROOT)!r})", 1)
        src = src.replace("sys.path.insert(0, str(Path(__file__).resolve().parent))", f"sys.path.insert(0, {str(ROOT / 'src' / 'lora_v7')!r})", 1)
        path = tmp / f"kit_build_{name.replace(':', '_')}.py"
        path.write_text(src, encoding="utf-8")
        env = {**os.environ, "KIT_BUILD_V7": str(path)}
        r = subprocess.run(["bash", str(ROOT / "tests" / "lora_v7" / "run_tests.sh"), "-q", "-k", kexpr, "--tb=no"], env=env, capture_output=True, text=True, cwd=ROOT)
        failed = sorted({ln.split("::")[-1].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED") or ln.startswith("ERROR")})
        rows.append((name, r.returncode != 0, failed))
        print(f"{name:46s} {'CAUGHT' if r.returncode != 0 else 'SURVIVED'}  failing tests: {', '.join(failed) or '-'}", flush=True)
    survived = [n for n, caught, _ in rows if not caught]
    print(f"\n{len(rows) - len(survived)}/{len(rows)} mutants caught; survived: {survived or 'none'}")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
