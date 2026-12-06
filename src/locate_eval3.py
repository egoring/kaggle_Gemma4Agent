"""locate_eval3.py — v7b_locate3 (W_PEN 0.3) checks (CPU only). Reuses src/locate_eval2.py helpers (read-only).

  .venv/bin/python src/locate_eval3.py cache    # recompute Hit@k at (0.3,1.0,0) from results/locate_eval2/features.jsonl + 0.1-vs-0.3 diff list
  .venv/bin/python src/locate_eval3.py verify   # run the real v7b locate.py on 129 tasks, compare with the (0.3,1.0,0) cache
  .venv/bin/python src/locate_eval3.py synth    # synthetic private-style repo (tools/cli_core.py gold), W_PEN 0.1 vs 0.3 (informational)
Outputs: results/locate_eval3/{cache.json,diff.md,verify.jsonl,verify.meta.json,synth.txt}
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import locate_eval2 as e2  # noqa: E402  (loads v7_locate2 locate.py as e2.lm; read-only)

ROOT = e2.ROOT
V7 = ROOT / "submissions/v7_locate2/skills/locate/scripts/locate.py"
V7B = ROOT / "submissions/v7b_locate3/skills/locate/scripts/locate.py"
OUT = ROOT / "results/locate_eval3"
EV2 = ROOT / "results/locate_eval2"
W01, W03 = (0.1, 1.0, 0), (0.3, 1.0, 0)
OUT.mkdir(parents=True, exist_ok=True)


def feats():
    return [json.loads(l) for l in (EV2 / "features.jsonl").read_text().splitlines() if l.strip()]


def load_mod(path, name):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def cmd_cache():
    recs = feats()
    n = len(recs)
    res = {}
    for lab, w in (("0.1", W01), ("0.3", W03)):
        h = e2.evaluate(recs, w)
        res[lab] = {"n": n, "h1": h[1], "h3": h[3], "h5": h[5]}
    grid = json.load(open(EV2 / "grid.json"))
    gt = {tuple(r["w"]): r for r in grid["table"]}
    res["grid_json_0.3"] = {k: gt[W03][k] for k in ("h1", "h3", "h5")}
    res["grid_json_0.1"] = {k: gt[W01][k] for k in ("h1", "h3", "h5")}
    res["match_grid"] = all(res["0.3"][k] == gt[W03][k] for k in ("h1", "h3", "h5"))
    # diff list
    rows = []
    for r in recs:
        a, b = e2.rank(r, *W01), e2.rank(r, *W03)
        if a != b:
            pen = lambda p: bool(r["comp"][p][1]) if p in r["comp"] else e2.lm.penalized(p)
            rows.append({"instance_id": r["instance_id"], "gold": r["gold"], "top5_0.1": a, "top5_0.3": b,
                         "hit5_0.1": bool(set(r["gold"]) & set(a)), "hit5_0.3": bool(set(r["gold"]) & set(b)),
                         "hit1_0.1": bool(set(r["gold"]) & set(a[:1])), "hit1_0.3": bool(set(r["gold"]) & set(b[:1])),
                         "same_set": set(a) == set(b),
                         "gold_penalized": {g: pen(g) for g in r["gold"]},
                         "gold_rank_0.1": {g: (a.index(g) + 1 if g in a else None) for g in r["gold"]},
                         "gold_rank_0.3": {g: (b.index(g) + 1 if g in b else None) for g in r["gold"]}})
    res["n_diff"] = len(rows)
    res["diff"] = rows
    json.dump(res, open(OUT / "cache.json", "w"), indent=1, ensure_ascii=False)
    L = [f"# 0.1 vs 0.3 top5 differences (cache, weights (w,1.0,0)); n_diff={len(rows)}/{n}", ""]
    for x in rows:
        L += [f"## {x['instance_id']}",
              f"- gold: {x['gold']} (penalized path: {x['gold_penalized']})",
              f"- gold rank in top5: 0.1 {x['gold_rank_0.1']} -> 0.3 {x['gold_rank_0.3']}",
              f"- 0.1 top5: {x['top5_0.1']}  hit@1={x['hit1_0.1']} hit@5={x['hit5_0.1']}",
              f"- 0.3 top5: {x['top5_0.3']}  hit@1={x['hit1_0.3']} hit@5={x['hit5_0.3']}",
              f"- same set, order only: {x['same_set']}", ""]
    (OUT / "diff.md").write_text("\n".join(L))
    print(json.dumps({k: v for k, v in res.items() if k != "diff"}, indent=1))
    for x in rows:
        print(x["instance_id"], x["gold"], "pen=", list(x["gold_penalized"].values()), "rank", x["gold_rank_0.1"], "->",
              x["gold_rank_0.3"], "hit5", x["hit5_0.1"], "->", x["hit5_0.3"], "hit1", x["hit1_0.1"], "->", x["hit1_0.3"],
              "set_same" if x["same_set"] else "set_DIFF")


def cmd_verify():
    recs = feats()
    lm = load_mod(V7B, "v7b_locate")
    w = (lm.W_PEN, lm.W_PKG, lm.W_NAME)
    scratch = tempfile.gettempdir()
    tasks = {t["instance_id"]: t for t in e2.load_tasks()}
    rows = []
    for i, r in enumerate(recs, 1):
        t = tasks[r["instance_id"]]
        d = e2.unpack(r["instance_id"], scratch)
        try:
            q = t["problem_statement"][:e2.QUERY_CHARS]
            t0 = time.time()
            p = subprocess.run([sys.executable, str(V7B), "--text", q, "--root", str(d), "--k", "5"], capture_output=True, timeout=120)
            el = time.time() - t0
            out = p.stdout.decode("utf-8", "replace")
            real = re.findall(r"^\d+\. (\S+) score=", out, re.M)
            cache = e2.rank(r, *W03)
            rows.append({"instance_id": r["instance_id"], "repo": r["repo"], "gold": r["gold"], "real_top5": real,
                         "cache_top5": cache, "same": real == cache, "same_set": set(real) == set(cache),
                         "time_s": round(el, 3), "out_len": len(out), "exit": p.returncode, "error_out": out.startswith("locate error")})
            print(f"[{i}/{len(recs)}] {r['instance_id']} same={real == cache} {el:.2f}s", flush=True)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    ts = [r["time_s"] for r in rows]
    meta = {"locate_sha256": hashlib.sha256(V7B.read_bytes()).hexdigest(), "weights": list(w), "n": len(rows),
            "same": sum(r["same"] for r in rows), "same_set": sum(r["same_set"] for r in rows),
            "time_p50": e2.pct(ts, .5), "time_p95": e2.pct(ts, .95), "time_max": max(ts),
            "out_len_max": max(r["out_len"] for r in rows),
            "nonzero_exit": sum(1 for r in rows if r["exit"]), "error_out": sum(r["error_out"] for r in rows),
            "no_candidate": sum(1 for r in rows if not r["real_top5"]),
            "hit5_real": sum(e2.hit(r["gold"], r["real_top5"], 5) for r in rows),
            "hit1_real": sum(e2.hit(r["gold"], r["real_top5"], 1) for r in rows),
            "leftover_dirs": sum(1 for p in Path(scratch).iterdir() if p.is_dir() and re.match(r"(fastapi|rich|requests|httpx)_\d+_", p.name))}
    (OUT / "verify.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (OUT / "verify.meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


def cmd_synth():
    d = Path(tempfile.mkdtemp(prefix="synth_repo_", dir=tempfile.gettempdir()))
    try:
        files = {
            "tools/cli_core.py": "def parse_widget_spec(text):\n    parts = text.split(',')\n    return parts[0]\n",
            "pkg/__init__.py": "VERSION = '1'\n",
            "pkg/other.py": "def helper():\n    return 1\n",
            "tests/test_x.py": "def test_x():\n    assert True\n",
        }
        for k, v in files.items():
            (d / k).parent.mkdir(parents=True, exist_ok=True)
            (d / k).write_text(v)
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}
        for c in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "x"]):
            subprocess.run(c, cwd=d, check=True, capture_output=True, env=env)
        q = "parse_widget_spec crashes on empty input"
        L = []
        for lab, path in (("W_PEN 0.1 (v7_locate2)", V7), ("W_PEN 0.3 (v7b_locate3)", V7B)):
            out = subprocess.run([sys.executable, str(path), "--text", q, "--root", str(d), "--k", "5"], capture_output=True).stdout.decode()
            top = re.findall(r"^\d+\. (\S+) score=", out, re.M)
            L.append(f"== {lab}\n{out}\ntop5={top} gold tools/cli_core.py in top5: {'tools/cli_core.py' in top}"
                     f" rank={top.index('tools/cli_core.py') + 1 if 'tools/cli_core.py' in top else None}")
        (OUT / "synth.txt").write_text("\n".join(L) + "\n")
        print("\n".join(L))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        print("synthetic repo removed:", not d.exists())


if __name__ == "__main__":
    {"cache": cmd_cache, "verify": cmd_verify, "synth": cmd_synth}[sys.argv[1]]()
