#!/usr/bin/env python3
"""Mutation check for tests/lora_v5/test_kit_build.py (kanban t_5400271f): each mutant changes ONE thing in a copy of src/lora_v5/kit_build.py; the test file must then FAIL.
A green run of the real tests only means something if every mutant here is caught.   Usage: .venv_h0211/bin/python tests/lora_v5/mutants.py [name ...]
Needs the same data as the tests; every mutant takes ~25 s (all tests except the restore tests; the 2-small-builds test only for the mutant that needs it)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "src" / "lora_v5" / "kit_build.py").read_text(encoding="utf-8")
FAST = "not test_restore and not two_small_builds"
MUTANTS = [
    # name, old text (must occur exactly once), new text, -k filter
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
    ("teacher_budget_28", "TEACHER_CALLS = 40 ", "TEACHER_CALLS = 28 ", FAST),
    ("native_once", "NATIVE_REPEAT = 2 ", "NATIVE_REPEAT = 1 ", "two_small_builds"),
    ("thought_scan_skipped_for_contamination", "hits = text_hits(conv_text({**c, \"msgs\": cm}), *valset) if valset else []", "hits = text_hits(conv_text({**c, \"msgs\": msgs}), *valset) if valset else []", FAST),
]


def main(names):
    tmp = Path(tempfile.mkdtemp(prefix="kb5_mut_", dir=os.environ.get("TMPDIR") or None))
    rows = []
    for name, old, new, kexpr in MUTANTS:
        if names and name not in names:
            continue
        assert SRC.count(old) == 1, (name, SRC.count(old))
        src = SRC.replace(old, new)
        src = src.replace("ROOT = Path(__file__).resolve().parents[2]", f"ROOT = Path({str(ROOT)!r})", 1)
        src = src.replace("sys.path.insert(0, str(Path(__file__).resolve().parent))", f"sys.path.insert(0, {str(ROOT / 'src' / 'lora_v5')!r})", 1)
        path = tmp / f"kit_build_{name}.py"
        path.write_text(src, encoding="utf-8")
        env = {**os.environ, "KIT_BUILD_V5": str(path)}
        r = subprocess.run(["bash", str(ROOT / "tests" / "lora_v5" / "run_tests.sh"), "-q", "-k", kexpr, "--tb=no"], env=env, capture_output=True, text=True, cwd=ROOT)
        failed = sorted({ln.split("::")[-1].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")})
        rows.append((name, r.returncode != 0, failed))
        print(f"{name:42s} {'CAUGHT' if r.returncode != 0 else 'SURVIVED'}  failing tests: {', '.join(failed) or '-'}", flush=True)
    survived = [n for n, caught, _ in rows if not caught]
    print(f"\n{len(rows) - len(survived)}/{len(rows)} mutants caught; survived: {survived or 'none'}")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
