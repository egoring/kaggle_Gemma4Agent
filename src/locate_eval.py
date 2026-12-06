"""locate_eval.py — offline Hit@k evaluation of skills/locate/scripts/locate.py (CPU only).

  .venv/bin/python src/locate_eval.py dev          # 82 dev tasks (129 - V2)
  .venv/bin/python src/locate_eval.py heldout      # V2 47 tasks; ONE run only (refuses to overwrite)
  .venv/bin/python src/locate_eval.py summary      # results/locate_eval/summary.md

Snapshots (.tgz) are unpacked one task at a time into a scratch temp dir and removed right after.
Query = first 1500 chars of problem_statement. Baseline B0 = git grep -c -F of the longest
extracted identifier, ranked by match count desc (ties: path asc).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # never leave __pycache__ inside the bundle (check_bundle rejects .pyc)
LOCATE = ROOT / "submissions/v6_locate/skills/locate/scripts/locate.py"
OUT = ROOT / "results/locate_eval"
QUERY_CHARS = 1500

spec = importlib.util.spec_from_file_location("locate_mod", LOCATE)
locate_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(locate_mod)  # same extraction function as the skill script


def du_bytes(path):
    total = 0
    for dp, _, fns in os.walk(path):
        for f in fns:
            try:
                total += os.lstat(os.path.join(dp, f)).st_size
            except OSError:
                pass
    return total


def gold_files(patch):
    return [m for m in re.findall(r"^--- (?:a/)?(\S+)", patch, re.M) if m != "/dev/null" and m.endswith(".py")]


def b0_top5(text, root):
    tokens, _, _ = locate_mod.extract_identifiers(text)
    if not tokens:
        return [], None
    tok = max(tokens, key=lambda t: (len(t), -tokens.index(t)))
    r = subprocess.run(["git", "-C", str(root), "grep", "-c", "-F", "-I", "--full-name", "-e", tok, "--", "*.py"],
                       capture_output=True, timeout=60)
    cnt = {}
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        p, _, n = line.rpartition(":")
        if n.isdigit():
            cnt[p] = int(n)
    return sorted(cnt, key=lambda p: (-cnt[p], p))[:5], tok


def run_task(t, scratch):
    iid = t["instance_id"]
    d = Path(tempfile.mkdtemp(prefix=iid + "_", dir=scratch))
    peak = 0
    try:
        with tarfile.open(ROOT / "data/raw/snapshots" / f"{iid}.tgz") as tf:
            tf.extractall(d)
        peak = du_bytes(d)
        init = False
        if not (d / ".git").exists():
            subprocess.run(["git", "init", "-q"], cwd=d, check=True)
            subprocess.run(["git", "add", "-A"], cwd=d, check=True, capture_output=True)
            init = True
        q = t["problem_statement"][:QUERY_CHARS]
        t0 = time.time()
        p = subprocess.run([sys.executable, str(LOCATE), "--text", q, "--root", str(d), "--k", "5"],
                           capture_output=True, timeout=120)
        el = time.time() - t0
        out = p.stdout.decode("utf-8", "replace")
        ours = re.findall(r"^\d+\. (\S+) score=", out, re.M)
        b0, tok = b0_top5(q, d)
        return {"instance_id": iid, "repo": t["repo"], "gold": gold_files(t["patch"]), "ours_top5": ours,
                "b0_top5": b0, "b0_token": tok, "time_s": round(el, 3), "out_len": len(out),
                "exit": p.returncode, "git_init_temp": init, "snapshot_bytes": peak,
                "out_head": out[:60]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def hit(rec, key, k):
    g = set(rec["gold"])
    return int(bool(g & set(rec[key][:k])))


def load(name):
    p = OUT / f"{name}.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def run(split):
    tasks = [json.loads(l) for l in open(ROOT / "data/raw/tasks.jsonl")]
    v2 = set((ROOT / "data/valset/valset_v2.txt").read_text().split())
    sel = [t for t in tasks if (t["instance_id"] in v2) == (split == "heldout")]
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{split}.jsonl"
    meta = OUT / f"{split}.meta.json"
    if split == "heldout" and dest.exists():
        sys.exit("heldout.jsonl already exists: held-out is evaluated ONCE. Delete only with user approval.")
    sha = hashlib.sha256(LOCATE.read_bytes()).hexdigest()
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    scratch = os.environ.get("TMPDIR", tempfile.gettempdir())
    recs, peak = [], 0
    for i, t in enumerate(sel, 1):
        r = run_task(t, scratch)
        peak = max(peak, r["snapshot_bytes"])
        recs.append(r)
        print(f"[{i}/{len(sel)}] {r['instance_id']} h5={hit(r, 'ours_top5', 5)} b0={hit(r, 'b0_top5', 5)} {r['time_s']}s", flush=True)
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs))
    meta.write_text(json.dumps({"split": split, "n": len(recs), "locate_sha256": sha, "started": started,
                                "query_chars": QUERY_CHARS, "peak_unpacked_bytes": peak,
                                "leftover_dirs": len(list(Path(scratch).glob("*_*"))) }, indent=1))


def rate(rs, key, k):
    return sum(hit(r, key, k) for r in rs) / len(rs) if rs else float("nan")


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def summary():
    dev, ho = load("dev"), load("heldout")
    L = ["# locate eval summary", "", f"query = first {QUERY_CHARS} chars of problem_statement; gold = .py in `patch`.", ""]
    for name in ("dev", "heldout"):
        m = OUT / f"{name}.meta.json"
        if m.exists():
            L.append(f"- {name} meta: `{m.read_text().replace(chr(10), ' ')}`")
    L += ["", "## split x method (Hit@k)", "", "| split | n | method | Hit@1 | Hit@3 | Hit@5 |", "|---|---|---|---|---|---|"]
    for name, rs in (("dev", dev), ("heldout", ho)):
        for lab, key in (("ours", "ours_top5"), ("B0", "b0_top5")):
            if rs:
                L.append(f"| {name} | {len(rs)} | {lab} | " + " | ".join(f"{rate(rs, key, k):.3f}" for k in (1, 3, 5)) + " |")
    L += ["", "## per repo", "", "| split | repo | n | ours@1 | ours@3 | ours@5 | B0@1 | B0@3 | B0@5 |", "|---|---|---|---|---|---|---|---|---|"]
    for name, rs in (("dev", dev), ("heldout", ho)):
        for repo in sorted({r["repo"] for r in rs}):
            sub = [r for r in rs if r["repo"] == repo]
            L.append(f"| {name} | {repo} | {len(sub)} | " + " | ".join(f"{rate(sub, 'ours_top5', k):.3f}" for k in (1, 3, 5)) + " | "
                     + " | ".join(f"{rate(sub, 'b0_top5', k):.3f}" for k in (1, 3, 5)) + " |")
    allr = dev + ho
    if allr:
        ts = [r["time_s"] for r in allr]
        L += ["", "## runtime / output (local, arm64 mac, all 129)", "",
              f"- time_s p50={pct(ts, .5):.2f} p95={pct(ts, .95):.2f} max={max(ts):.2f}",
              f"- out_len max={max(r['out_len'] for r in allr)}",
              f"- nonzero exits={sum(1 for r in allr if r['exit'])}, error outputs={sum(1 for r in allr if r['out_head'].startswith('locate error'))}, "
              f"no-candidate={sum(1 for r in allr if not r['ours_top5'])}",
              f"- git init needed (no .git in snapshot): {sum(1 for r in allr if r['git_init_temp'])}",
              f"- peak unpacked snapshot bytes={max(r['snapshot_bytes'] for r in allr):,}"]
    if dev and ho:
        L += ["", f"## overfit check: |dev Hit@5 - heldout Hit@5| = {abs(rate(dev, 'ours_top5', 5) - rate(ho, 'ours_top5', 5)):.3f}"]
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"dev": lambda: run("dev"), "heldout": lambda: run("heldout"), "summary": summary}[sys.argv[1]]()
