"""find.py: compact code locator (git grep -F). Read-only, stdlib + git only.

Usage (argv): find.py SYMBOL_OR_STRING [... up to 5]
  Dict-style harness args (--key value) are accepted too; each value is one query
  (values made only of identifier characters and spaces are split on whitespace).
Output per query: definitions (<=5), uses (<=8, tests/docs excluded), test files (<=3, paths only).
Total output <= 80 lines, each line <= 160 chars.
"""
import os
import re
import subprocess
import sys

MAX_ARGS, MAX_DEF, MAX_USE, MAX_TEST, MAX_LINES, MAX_COL, PER_FILE = 5, 5, 8, 3, 80, 160, 3
EXCL = ["tests", "test", "docs", "docs_src", "examples", "benchmarks"]


def root_dir():
    if os.path.isdir("/workspace/.git"):
        return "/workspace"
    for p in os.environ.get("PYTHONPATH", "").split(os.pathsep):
        if p and os.path.isdir(os.path.join(p, ".git")):
            return p
    return "/workspace"


ROOT = root_dir()


def grep(term, extra):
    cmd = ["git", "-c", "safe.directory=*", "grep", "-I", "-F", "-n", "-e", term, "--", "*.py"] + extra
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=20, errors="replace")
    except Exception:
        return []
    return r.stdout.splitlines()


def clip(s):
    s = s.strip()
    return s if len(s) <= MAX_COL else s[: MAX_COL - 3] + "..."


NOTES = []


def parse_args(argv):
    out, i = [], 0
    while i < len(argv):
        t = argv[i]
        if t == "--":
            i += 1
        elif t.startswith("--") and len(t) > 2 and i + 1 < len(argv):
            v = argv[i + 1]
            NOTES.append("note: '%s' read as an option name; searched only '%s'" % (t, v[:40]))
            out.extend(v.split() if re.fullmatch(r"[\w. ,]+", v) else [v])
            i += 2
        else:
            out.append(t)
            i += 1
    return [a for a in (x.strip() for x in out) if a]


def is_test_path(p):
    parts = p.split("/")
    b = parts[-1]
    return "tests" in parts[:-1] or "test" in parts[:-1] or b.startswith("test_") or b.endswith("_test.py")


def in_excluded(p):
    return p.split("/")[0] in EXCL or is_test_path(p)


def one(arg):
    term = arg
    ident = re.fullmatch(r"[A-Za-z_][\w.]*", arg) is not None
    if ident and "." in arg:
        term = arg.split(".")[-1]  # Class.method -> method
    lines = []
    hits = []  # (path, lineno, text)
    for ln in grep(term, []):
        m = re.match(r"([^:]+):(\d+):(.*)$", ln)
        if m:
            hits.append((m.group(1), int(m.group(2)), m.group(3)))
    if not hits:
        return ["no match: " + arg]
    defs, uses, tests, other = [], [], {}, []
    d_re = a_re = None
    if ident:
        n = re.escape(term)
        d_re = re.compile(r"^\s*(?:async\s+def|def|class)\s+" + n + r"\b")
        a_re = re.compile(r"^\s*(?:self\.|cls\.)?" + n + r"\s*(?::[^=]+)?=(?!=)")
    for p, n_, t in hits:
        if is_test_path(p):
            tests[p] = tests.get(p, 0) + 1
        elif in_excluded(p):
            other.append((p, n_, t))
        elif d_re and (d_re.match(t) or (a_re.match(t) and not t.rstrip().endswith(","))):
            defs.append((p, n_, t))
        else:
            uses.append((p, n_, t))
    def_files = {p for p, _, _ in defs}
    # stable sort: files that define the symbol first; imports/comments last
    uses.sort(key=lambda h: (h[0] not in def_files, bool(re.match(r"\s*(#|from\s|import\s)", h[2]))))
    per, picked = {}, []
    for h in uses:
        if per.get(h[0], 0) < PER_FILE and len(picked) < MAX_USE:
            per[h[0]] = per.get(h[0], 0) + 1
            picked.append(h)
    suffix = "" if term == arg else "  (searched '%s')" % term
    lines.append("== %s%s" % (arg, suffix))
    if defs:
        lines.append("def:")
        lines += ["  %s:%d: %s" % (p, n_, clip(t)) for p, n_, t in defs[:MAX_DEF]]
    if picked:
        lines.append("use:" + ("" if len(uses) <= len(picked) else " (%d of %d)" % (len(picked), len(uses))))
        lines += ["  %s:%d: %s" % (p, n_, clip(t)) for p, n_, t in picked]
    if not defs and not picked and other:
        lines.append("docs_src/examples/docs only:")
        lines += ["  %s:%d: %s" % (p, n_, clip(t)) for p, n_, t in other[:3]]
    if tests:
        best = sorted(tests, key=lambda p: (-tests[p], p))[:MAX_TEST]
        lines.append("tests: " + " ".join(best))
    if len(lines) == 1:
        return ["no match: " + arg]
    return lines


def main():
    args = parse_args(sys.argv[1:])
    if not args:
        print("usage: find.py SYMBOL [SYMBOL ...]  (1-5 exact symbols or strings)")
        return
    out = list(NOTES)
    for a in args[:MAX_ARGS]:
        out += one(a)
    if len(args) > MAX_ARGS:
        out.append("(ignored %d extra arg(s); max %d per call)" % (len(args) - MAX_ARGS, MAX_ARGS))
    out = [l if len(l) <= MAX_COL else l[: MAX_COL - 3] + "..." for l in out]  # whole line <= 160 chars
    if len(out) > MAX_LINES:
        out = out[: MAX_LINES - 1] + ["... (output cut at %d lines)" % MAX_LINES]
    print("\n".join(out))


main()
