#!/usr/bin/env python3
"""Mutation check for tests/lora_v6/test_kit_build.py (kanban t_48660de7): each mutant changes ONE thing in a copy of src/lora_v6/kit_build.py; the test file must then FAIL.
A green run of the real tests only means something if every mutant here is caught.   Usage: .venv_h0211/bin/python tests/lora_v6/mutants.py [name ...]
The first 14 are the v5 mutants (v5's `teacher_budget_28` is replaced by `teacher_budget_40`: the baseline moved); `v6:` mutants are the new ones for the v6 rules: the selection rule "나"
(only edit_file on a file the final patch MODIFIES that is neither a test path nor a top-level file; write_file and submit_patch are never trained), explore loss back on, budget line 40, ...
Needs the same data as the tests; every mutant takes ~30-60 s (all tests except the restore tests; the 2-small-builds test only for the mutants that need it)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "src" / "lora_v6" / "kit_build.py").read_text(encoding="utf-8")
FAST = "not test_restore and not two_small_builds"
ALL = "not test_restore"
ANCHOR = '    if tool == TRAIN_TOOL:\n        fp = args.get("filepath")\n'        # first lines of step_selected's edit_file branch (occurs once)
MUTANTS = [
    # name, old text (must occur exactly once), new text, -k filter
    # ---- carried over from v5
    ("error_steps_trained", "err_steps = {k // 2 for k in error_turns(msgs)}", "err_steps = set()", FAST),
    ("cjk_not_detected", 'info: dict[str, Any] = {"raw_chars": len(raw), "cjk": bool(CJK_RE.search(raw))}', 'info: dict[str, Any] = {"raw_chars": len(raw), "cjk": False}', FAST),
    ("cjk_text_kept_in_history", "cat, hist = CAT_CJK, \"\"", "cat, hist = CAT_CJK, info[\"text\"]", FAST),
    ("wrapper_not_removed", 'u = RT.unwrap(fn["arguments"].get("command", ""))', "u = None", FAST),
    ("heading_not_removed", 'info["heading_lines"] = len(PHASE_LINE_RE.findall(t))', 'info["heading_lines"] = 0', FAST),
    ("path_not_replaced", 't = t.replace(root, "/workspace")', "t = t", FAST),
    ("sanitize_skipped", "t, delta = scanner_cls().clean(t)", "delta = {}", FAST),
    ("emptied_not_excluded", 'elif info["emptied"]:', "elif False:", FAST),
    ("thought_not_trained_v3_style", "ts.pieces = [(th, 1), (call, 1), (STOP, 1)] if flag else [(seg, 0)]", "ts.pieces = [(th, 0), (call, 1), (STOP, 0)] if flag else [(seg, 0)]", FAST),
    ("stop_token_not_trained", "ts.pieces = [(th, 1), (call, 1), (STOP, 1)] if flag else [(seg, 0)]", "ts.pieces = [(th, 1), (call, 1), (STOP, 0)] if flag else [(seg, 0)]", FAST),
    ("context_units_retrained", "on = 1 if u >= s and segs[t][1] else 0", "on = 1 if segs[t][1] else 0", FAST),
    ("error_flag_forced", "flags = [1 if cat == CAT_TRAINED else 0 for cat in cats]", "flags = [1 if cat in (CAT_TRAINED, CAT_ERROR) else 0 for cat in cats]", FAST),
    ("native_once", "NATIVE_REPEAT = 2 ", "NATIVE_REPEAT = 1 ", "two_small_builds"),
    ("thought_scan_skipped_for_contamination", "hits = text_hits(conv_text({**c, \"msgs\": cm}), *valset) if valset else []", "hits = text_hits(conv_text({**c, \"msgs\": msgs}), *valset) if valset else []", FAST),
    # ---- v6: budget line, loss on exploration, zero-loss windows
    ("v6:explore_loss_back_on", "        elif not selected[u]:\n", "        elif False:\n", ALL),
    ("v6:teacher_budget_40", "TEACHER_CALLS = 28 ", "TEACHER_CALLS = 40 ", ALL),
    ("v6:zero_loss_windows_kept", "        if trained:\n            res.append((w, trained, (start, s, e)))", "        if True:\n            res.append((w, trained, (start, s, e)))", FAST),
    ("v6:empty_patch_episode_is_an_error", "    if not wins and any(flags):", "    if not wins:", FAST),
    ("v6:allowance_not_counted", 'out["allowance_28_windows"] += allow == ["28"]', 'out["allowance_28_windows"] += True', FAST),
    # ---- v6: the three the user decision names (submit, write_file, top-level files turned back on) + every other way to widen the rule
    ("v6:submit_trained", ANCHOR, "    if tool == SUBMIT_TOOL:\n        return True\n" + ANCHOR, FAST),
    ("v6:write_file_trained", ANCHOR, "    if tool == \"write_file\":\n        return True\n" + ANCHOR, FAST),
    ("v6:top_level_modified_trained", 'return path_kind(q) == "other_nested"', 'return path_kind(q) != "test_path"', FAST),
    ("v6:test_path_trained", 'return path_kind(q) == "other_nested"', 'return path_kind(q) != "top_level_file"', FAST),
    ("v6:write_file_on_patch_file_trained", "    if tool == TRAIN_TOOL:\n", "    if tool in (TRAIN_TOOL, \"write_file\"):\n", FAST),
    ("v6:read_file_of_patch_file_selected", ANCHOR, "    if tool == \"read_file\":\n        return norm_path(args.get(\"filepath\") or \"\", root) in files\n" + ANCHOR, FAST),
    ("v6:new_file_edit_trained", '        if files.get(q) != "modified":\n', "        if q not in files:\n", FAST),
    ("v6:renamed_or_deleted_file_trained", 'if files.get(q) != "modified":', 'if files.get(q) not in ("modified", "renamed", "deleted"):', FAST),
    ("v6:edit_of_unpatched_file_trained", '        if files.get(q) != "modified":\n', "        if False:\n", FAST),
    # ---- v6: path rule, patch reading, D1' share
    ("v6:call_path_not_normalized", "        q = norm_path(fp, root)\n        if files.get(q)", "        q = fp\n        if files.get(q)", FAST),
    ("v6:patch_file_list_ignored", 'selected = [step_selected(fn["name"], fn["arguments"], pinfo["files"], root) for fn in calls]', 'selected = [step_selected(fn["name"], fn["arguments"], {}, root) for fn in calls]', FAST),
    ("v6:patch_header_a_side_only_read", 'ab = (m[1], m[2]) if m else None', 'ab = (m[1], m[1]) if m else None', FAST),
    ("v6:loss_share_native_not_repeated", "tot = teacher_loss_tokens + native_loss_tokens_per_copy * repeat", "tot = teacher_loss_tokens + native_loss_tokens_per_copy", FAST),
]


def main(names):
    tmp = Path(tempfile.mkdtemp(prefix="kb6_mut_", dir=os.environ.get("TMPDIR") or None))
    rows = []
    for name, old, new, kexpr in MUTANTS:
        if names and name not in names:
            continue
        assert SRC.count(old) == 1, (name, SRC.count(old))
        src = SRC.replace(old, new)
        src = src.replace("ROOT = Path(__file__).resolve().parents[2]", f"ROOT = Path({str(ROOT)!r})", 1)
        src = src.replace("sys.path.insert(0, str(Path(__file__).resolve().parent))", f"sys.path.insert(0, {str(ROOT / 'src' / 'lora_v6')!r})", 1)
        path = tmp / f"kit_build_{name.replace(':', '_')}.py"
        path.write_text(src, encoding="utf-8")
        env = {**os.environ, "KIT_BUILD_V6": str(path)}
        r = subprocess.run(["bash", str(ROOT / "tests" / "lora_v6" / "run_tests.sh"), "-q", "-k", kexpr, "--tb=no"], env=env, capture_output=True, text=True, cwd=ROOT)
        failed = sorted({ln.split("::")[-1].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED") or ln.startswith("ERROR")})
        rows.append((name, r.returncode != 0, failed))
        print(f"{name:42s} {'CAUGHT' if r.returncode != 0 else 'SURVIVED'}  failing tests: {', '.join(failed) or '-'}", flush=True)
    survived = [n for n, caught, _ in rows if not caught]
    print(f"\n{len(rows) - len(survived)}/{len(rows)} mutants caught; survived: {survived or 'none'}")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
