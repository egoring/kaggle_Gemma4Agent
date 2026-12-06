"""view.py: print code regions with line numbers. Read-only, stdlib only.

Usage (argv): view.py FILE:LINE | FILE:START-END  [... up to 4]
  FILE:LINE shows 30 lines before and after. Each region <= 80 lines, whole output <= 200 lines.
  Dict-style harness args (--key value) are accepted too; values may hold several targets separated by spaces.
"""
import os
import re
import sys

CTX, MAX_REGION, MAX_TOTAL, MAX_TARGETS, MAX_COL = 30, 80, 200, 4, 220


def root_dir():
    if os.path.isdir("/workspace"):
        return "/workspace"
    for p in os.environ.get("PYTHONPATH", "").split(os.pathsep):
        if p and os.path.isdir(os.path.join(p, ".git")):
            return p
    return "/workspace"


ROOT = root_dir()


def parse_args(argv):
    out, i = [], 0
    while i < len(argv):
        t = argv[i]
        if t == "--":
            i += 1
        elif t.startswith("--") and len(t) > 2 and i + 1 < len(argv):
            out.extend(argv[i + 1].replace(",", " ").split())
            i += 2
        else:
            out.extend(t.replace(",", " ").split())
            i += 1
    return out


def region(target, budget):
    m = re.match(r"^(.*?):(\d+)(?:-(\d+))?$", target)
    if m:
        path, a, b = m.group(1), int(m.group(2)), m.group(3)
    else:
        path, a, b = target, 1, "60"  # no line given: first 60 lines
    path = path.strip()
    if path.startswith("/workspace/"):
        path = path[len("/workspace/"):]
    while path.startswith("./"):
        path = path[2:]
    full = os.path.realpath(os.path.join(ROOT, path))
    if not full.startswith(os.path.realpath(ROOT) + os.sep) or not os.path.isfile(full):
        return ["error: file not found: " + path]
    try:
        with open(full, encoding="utf-8", errors="replace") as f:
            src = f.read().splitlines()
    except Exception as e:
        return ["error: cannot read %s: %s" % (path, type(e).__name__)]
    n = len(src)
    if a < 1 or a > n:
        return ["error: %s has %d lines; line %d out of range" % (path, n, a)]
    if b is None:
        s, e = max(1, a - CTX), min(n, a + CTX)
    else:
        s, e = a, min(n, int(b))
        if e < s:
            return ["error: bad range " + target]
    e = min(e, s + MAX_REGION - 1, s + max(budget - 2, 1) - 1)
    out = ["== %s:%d-%d (of %d lines)" % (path, s, e, n)]
    for i in range(s, e + 1):
        t = src[i - 1]
        out.append("%5d| %s" % (i, t if len(t) <= MAX_COL else t[: MAX_COL - 3] + "..."))
    return out


def main():
    targets = parse_args(sys.argv[1:])
    if not targets:
        print("usage: view.py FILE:LINE | FILE:START-END  (1-4 targets)")
        return
    out = []
    for t in targets[:MAX_TARGETS]:
        left = MAX_TOTAL - len(out)
        if left < 3:
            out.append("(output limit %d lines reached; skipped %s)" % (MAX_TOTAL, t))
            continue
        out += region(t, left)
    if len(targets) > MAX_TARGETS:
        out.append("(ignored %d extra target(s); max %d per call)" % (len(targets) - MAX_TARGETS, MAX_TARGETS))
    print("\n".join(out[: MAX_TOTAL + 1]))


main()
