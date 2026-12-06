"""locate_eval2.py — feature cache + weight grid + leave-one-repo-out (LORO) evaluation of locate.py (CPU only).

  .venv/bin/python src/locate_eval2.py features   # unpack each snapshot once, cache per-file components (resumable)
  .venv/bin/python src/locate_eval2.py grid       # in-sample grid on all 129 -> results/locate_eval2/grid.json
  .venv/bin/python src/locate_eval2.py loro       # LORO folds (cache only) -> results/locate_eval2/loro.json
  .venv/bin/python src/locate_eval2.py verify     # run the real locate.py (constants in file) on 129, compare with cache
  .venv/bin/python src/locate_eval2.py summary    # results/locate_eval2/summary.md

Query = first 1500 chars of problem_statement; gold = .py files in the `--- a/` headers of `patch`.
Snapshots (.tgz) are unpacked one task at a time into scratch (TMPDIR) and removed right after.
Existing src/locate_eval.py and results/locate_eval/ are read-only inputs (v6 results).
"""
import hashlib
import importlib.util
import itertools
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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # never leave __pycache__ inside the bundle
LOCATE = ROOT / "submissions/v7_locate2/skills/locate/scripts/locate.py"
OUT = ROOT / "results/locate_eval2"
V6 = ROOT / "results/locate_eval"
QUERY_CHARS = 1500
GRID = {"w_pen": [0.1, 0.3, 0.5], "w_pkg": [1.0, 1.5, 2.0], "w_name": [0, 1, 2]}
FOLDS = {"A_fastapi": {"fastapi/fastapi"}, "B_rich": {"Textualize/rich"},
         "C_requests_httpx": {"psf/requests", "encode/httpx"}}

spec = importlib.util.spec_from_file_location("locate_mod", LOCATE)
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)


def gold_files(patch):
    return [m for m in re.findall(r"^--- (?:a/)?(\S+)", patch, re.M) if m != "/dev/null" and m.endswith(".py")]


def du_bytes(path):
    total = 0
    for dp, _, fns in os.walk(path):
        for f in fns:
            try:
                total += os.lstat(os.path.join(dp, f)).st_size
            except OSError:
                pass
    return total


def load_tasks():
    return [json.loads(l) for l in open(ROOT / "data/raw/tasks.jsonl")]


def unpack(iid, scratch):
    d = Path(tempfile.mkdtemp(prefix=iid + "_", dir=scratch))
    with tarfile.open(ROOT / "data/raw/snapshots" / f"{iid}.tgz") as tf:
        tf.extractall(d)
    if not (d / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "add", "-A"], cwd=d, check=True, capture_output=True)
    return d


def b1_top5(q, root):
    """B1: 3 longest extracted identifiers, each `git grep -c -F`; rank by (#identifiers matched desc,
    total matches desc, path asc). No identifier -> empty."""
    tokens, _, _ = lm.extract_identifiers(q)
    if not tokens:
        return [], []
    pick = sorted(tokens, key=lambda t: (-len(t), tokens.index(t)))[:3]
    n_id, total = {}, {}
    for tok in pick:
        r = subprocess.run(["git", "-C", str(root), "grep", "-c", "-F", "-I", "--full-name", "-e", tok, "--", "*.py"],
                           capture_output=True, timeout=60)
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            p, _, n = line.rpartition(":")
            if n.isdigit():
                n_id[p] = n_id.get(p, 0) + 1
                total[p] = total.get(p, 0) + int(n)
    return sorted(n_id, key=lambda p: (-n_id[p], -total[p], p))[:5], pick


def feature_one(t, scratch):
    iid = t["instance_id"]
    d = unpack(iid, scratch)
    try:
        peak = du_bytes(d)
        q = t["problem_statement"][:QUERY_CHARS]
        toks, _, _ = lm.extract_identifiers(q)
        t0 = time.time()
        comp, _, _, tokens = lm.components(q, str(d), with_name=True)
        el = time.time() - t0
        files = lm.list_py_files(str(d))
        pkg = lm.main_package(files)
        b1, b1_ids = b1_top5(q, d)
        return {"instance_id": iid, "repo": t["repo"], "gold": gold_files(t["patch"]), "has_ident": bool(toks),
                "n_tokens": len(toks), "n_py": len(files), "main_pkg": pkg, "b1_top5": b1, "b1_ids": b1_ids,
                "comp_time_s": round(el, 3), "snapshot_bytes": peak,
                "comp": {p: [round(c["base"], 6), int(c["pen"]), int(c["pkg"]), round(c["name"], 6)]
                         for p, c in comp.items()}}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def load_features():
    p = OUT / "features.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def cmd_features():
    OUT.mkdir(parents=True, exist_ok=True)
    scratch = os.environ.get("TMPDIR", tempfile.gettempdir())
    done = {r["instance_id"] for r in load_features()}
    tasks = load_tasks()
    with open(OUT / "features.jsonl", "a") as f:
        for i, t in enumerate(tasks, 1):
            if t["instance_id"] in done:
                continue
            r = feature_one(t, scratch)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i}/{len(tasks)}] {r['instance_id']} cands={len(r['comp'])} pkg={r['main_pkg']} {r['comp_time_s']}s", flush=True)


# ---------- scoring from the cache ----------
def rank(rec, w_pen, w_pkg, w_name, k=5):
    sc = {}
    for p, (base, pen, pkg, name) in rec["comp"].items():
        s = lm.final_score(base, bool(pen), bool(pkg), name, w_pen, w_pkg, w_name)
        if s > 0:
            sc[p] = s
    return sorted(sc, key=lambda p: (-sc[p], p))[:k]


def hit(gold, top, k):
    return int(bool(set(gold) & set(top[:k])))


def evaluate(recs, w):
    h = {k: 0 for k in (1, 3, 5)}
    for r in recs:
        top = rank(r, *w)
        for k in h:
            h[k] += hit(r["gold"], top, k)
    return h


def pick_best(recs):
    """max Hit@5, then Hit@1, then earlier in grid order (w_pen, w_pkg, w_name product order)."""
    best, best_key = None, None
    table = []
    for i, w in enumerate(itertools.product(GRID["w_pen"], GRID["w_pkg"], GRID["w_name"])):
        h = evaluate(recs, w)
        table.append({"w": list(w), "h1": h[1], "h3": h[3], "h5": h[5]})
        key = (h[5], h[1], -i)
        if best_key is None or key > best_key:
            best, best_key = w, key
    return best, table


def cmd_grid():
    recs = load_features()
    assert len(recs) == 129, len(recs)
    best, table = pick_best(recs)
    json.dump({"n": len(recs), "best": list(best), "table": table, "note": "in-sample (all 129)"},
              open(OUT / "grid.json", "w"), indent=1)
    print("in-sample best (w_pen, w_pkg, w_name) =", best)
    for row in sorted(table, key=lambda r: (-r["h5"], -r["h1"])):
        print(row)


def cmd_loro():
    recs = load_features()
    res = {"folds": {}, "oof": {}}
    for fname, repos in FOLDS.items():
        train = [r for r in recs if r["repo"] not in repos]
        test = [r for r in recs if r["repo"] in repos]
        best, _ = pick_best(train)
        h = evaluate(test, best)
        res["folds"][fname] = {"n": len(test), "n_train": len(train), "weights": list(best),
                               "h1": h[1], "h3": h[3], "h5": h[5]}
        for r in test:
            res["oof"][r["instance_id"]] = {"weights": list(best), "top5": rank(r, *best)}
    json.dump(res, open(OUT / "loro.json", "w"), indent=1)
    for k, v in res["folds"].items():
        print(k, v)


# ---------- v6 / baselines ----------
def load_v6():
    out = {}
    for name in ("dev", "heldout"):
        for l in (V6 / f"{name}.jsonl").read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                out[r["instance_id"]] = r
    return out


def fmt(h, n):
    return " | ".join(f"{h[k] / n:.3f}" for k in (1, 3, 5))


def hk(recs, topf, ks=(1, 3, 5)):
    return {k: sum(hit(r["gold"], topf(r), k) for r in recs) for k in ks}


# ---------- verify with the real locate.py ----------
def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def cmd_verify():
    recs = load_features()
    scratch = os.environ.get("TMPDIR", tempfile.gettempdir())
    tasks = {t["instance_id"]: t for t in load_tasks()}
    w = (lm.W_PEN, lm.W_PKG, lm.W_NAME)
    rows = []
    for i, r in enumerate(recs, 1):
        t = tasks[r["instance_id"]]
        d = unpack(r["instance_id"], scratch)
        try:
            q = t["problem_statement"][:QUERY_CHARS]
            t0 = time.time()
            p = subprocess.run([sys.executable, str(LOCATE), "--text", q, "--root", str(d), "--k", "5"],
                               capture_output=True, timeout=120)
            el = time.time() - t0
            out = p.stdout.decode("utf-8", "replace")
            real = re.findall(r"^\d+\. (\S+) score=", out, re.M)
            cache = rank(r, *w)
            rows.append({"instance_id": r["instance_id"], "repo": r["repo"], "gold": r["gold"], "real_top5": real,
                         "cache_top5": cache, "same": real == cache, "same_set": set(real) == set(cache),
                         "time_s": round(el, 3), "out_len": len(out), "exit": p.returncode,
                         "error_out": out.startswith("locate error")})
            print(f"[{i}/{len(recs)}] {r['instance_id']} same={real == cache} {el:.2f}s", flush=True)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    meta = {"locate_sha256": hashlib.sha256(LOCATE.read_bytes()).hexdigest(), "weights": list(w),
            "n": len(rows), "same": sum(r["same"] for r in rows), "same_set": sum(r["same_set"] for r in rows),
            "leftover_dirs": sum(1 for p in Path(scratch).iterdir()
                                    if p.is_dir() and re.match(r"(fastapi|rich|requests|httpx)_\d+_", p.name))}
    (OUT / "verify.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (OUT / "verify.meta.json").write_text(json.dumps(meta, indent=1))
    print(meta)


# ---------- summary ----------
def cmd_summary():
    recs = load_features()
    n = len(recs)
    v6 = load_v6()
    loro = json.load(open(OUT / "loro.json"))
    grid = json.load(open(OUT / "grid.json"))
    tbl = {tuple(r["w"]): r for r in grid["table"]}
    best = tuple(grid["best"])
    ver = json.load(open(OUT / "verify.meta.json")) if (OUT / "verify.meta.json").exists() else None
    verrows = [json.loads(l) for l in (OUT / "verify.jsonl").read_text().splitlines()] if ver else []

    top_v6 = lambda r: v6[r["instance_id"]]["ours_top5"]
    top_oof = lambda r: loro["oof"][r["instance_id"]]["top5"]
    top_ins = lambda r: rank(r, *best)
    top_b1 = lambda r: r["b1_top5"]
    top_b0 = lambda r: v6[r["instance_id"]]["b0_top5"]
    pen_of = lambda r, p: bool(r["comp"][p][1]) if p in r["comp"] else lm.penalized(p)

    L = ["# locate_eval2 summary (v7_locate2)", "",
         f"query = first {QUERY_CHARS} chars of problem_statement; gold = .py in `patch` `--- a/` headers; n={n} (all public tasks).",
         "Hit@k = any gold .py in top-k. LORO folds: A=fastapi(67), B=rich(48), C=requests+httpx(14); the weights for a fold are picked on the "
         "other two folds (max Hit@5, then Hit@1, then grid order), evaluated on the held-out fold; LORO numbers are the pooled out-of-fold values.",
         f"locate.py sha256 = {hashlib.sha256(LOCATE.read_bytes()).hexdigest()}", "",
         f"grid: w_pen {GRID['w_pen']}, w_pkg {GRID['w_pkg']}, w_name {GRID['w_name']} (27 cells).",
         "", "## LORO fold weights", "", "| fold | n | train n | w_pen | w_pkg | w_name | oof Hit@1 | Hit@3 | Hit@5 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in loro["folds"].items():
        L.append(f"| {k} | {v['n']} | {v['n_train']} | {v['weights'][0]} | {v['weights'][1]} | {v['weights'][2]} | "
                 f"{v['h1'] / v['n']:.3f} | {v['h3'] / v['n']:.3f} | {v['h5'] / v['n']:.3f} |")
    L += ["", "## methods x fold (Hit@1 | Hit@3 | Hit@5)", "",
          "| method | " + " | ".join(list(FOLDS) + ["ALL (n=129)"]) + " |", "|---|---|---|---|---|"]
    methods = [("v6 (fixed, results/locate_eval)", top_v6), ("v7 LORO (out-of-fold)", top_oof),
               (f"v7 in-sample best {best}", top_ins), ("B1 (3 longest ids, git grep -c)", top_b1),
               ("B0 (longest id, from v6 run; reference)", top_b0)]
    for lab, f in methods:
        cells = []
        for repos in list(FOLDS.values()) + [None]:
            sub = [r for r in recs if repos is None or r["repo"] in repos]
            cells.append(fmt(hk(sub, f), len(sub)))
        L.append(f"| {lab} | " + " | ".join(cells) + " |")
    h6 = hk(recs, top_v6)[5]
    h7 = hk(recs, top_oof)[5]
    hb1 = hk(recs, top_b1)[5]
    L += ["", "## completion criteria", "",
          f"1. LORO v7 Hit@5 - v6 Hit@5 = {h7}/{n} - {h6}/{n} = {(h7 - h6) / n:+.3f} (need >= +0.05)",
          f"2. LORO v7 Hit@5 - B1 Hit@5 = {h7}/{n} - {hb1}/{n} = {(h7 - hb1) / n:+.3f} (need >= +0.10)",
          "3. per-fold: v7 oof Hit@5 >= v6 Hit@5 - 0.03:"]
    for fname, repos in FOLDS.items():
        sub = [r for r in recs if r["repo"] in repos]
        a, b = hk(sub, top_oof)[5] / len(sub), hk(sub, top_v6)[5] / len(sub)
        L.append(f"   - {fname}: v7 {a:.3f} vs v6 {b:.3f} (diff {a - b:+.3f}) -> {'PASS' if a >= b - 0.03 else 'FAIL'}")

    L += ["", "## in-sample 27-cell grid (all 129; chosen cell is in-sample, NOT a generalization estimate)", "",
          "| w_pen | w_pkg | w_name | Hit@1 | Hit@5 |", "|---|---|---|---|---|"]
    for row in sorted(grid["table"], key=lambda r: (-r["h5"], -r["h1"])):
        L.append(f"| {row['w'][0]} | {row['w'][1]} | {row['w'][2]} | {row['h1']}/{n} | {row['h5']}/{n} |")
    ab = tbl[(0.3, 1.0, 0)]
    L += ["", f"ablation (in-sample): cell (0.3,1.0,0) = new penalty list + test-file rule only: Hit@5 {ab['h5']}/{n}; v6 = {h6}/{n}."]

    L += ["", "## error profile (Hit@5 defined above)", "",
          "| method | top1 wrong | top1 in penalized path | Hit@5 with ident (n) | Hit@5 no ident (n) |", "|---|---|---|---|---|"]
    ids = [r for r in recs if r["has_ident"]]
    nid = [r for r in recs if not r["has_ident"]]
    for lab, f in methods[:4]:
        wrong = sum(1 for r in recs if not hit(r["gold"], f(r), 1))
        pen1 = sum(1 for r in recs if f(r) and pen_of(r, f(r)[0]))
        a = hk(ids, f)[5]
        b = hk(nid, f)[5]
        L.append(f"| {lab} | {wrong}/{n} = {wrong / n:.0%} | {pen1} | {a}/{len(ids)} = {a / len(ids):.3f} | "
                 f"{b}/{len(nid)} = {b / max(1, len(nid)):.3f} |")
    L.append("")
    L.append("has-ident = extract_identifiers(query) returned >= 1 token. 'penalized' for v6 = pen flag of the v7 definition (wider list), "
             "so the v6 row counts top-1 paths under the v7 penalty definition, not v6's.")

    if ver:
        ts = [r["time_s"] for r in verrows]
        L += ["", "## real locate.py run on all 129 (final weights, arm64 mac, subprocess incl. interpreter start)", "",
              f"- weights in file: w_pen={ver['weights'][0]} w_pkg={ver['weights'][1]} w_name={ver['weights'][2]}",
              f"- top5 identical (ordered) to cache: {ver['same']}/{ver['n']}; same set: {ver['same_set']}/{ver['n']}",
              f"- time_s p50={pct(ts, .5):.2f} p95={pct(ts, .95):.2f} max={max(ts):.2f}",
              f"- out_len max={max(r['out_len'] for r in verrows)}",
              f"- nonzero exits={sum(1 for r in verrows if r['exit'])}, error outputs={sum(r['error_out'] for r in verrows)}, "
              f"no-candidate={sum(1 for r in verrows if not r['real_top5'])}",
              f"- leftover snapshot dirs in scratch after run: {ver['leftover_dirs']}"]
        mism = [r for r in verrows if not r["same"]]
        for r in mism[:20]:
            L.append(f"  - mismatch {r['instance_id']}: real={r['real_top5']} cache={r['cache_top5']}")
        rh = sum(hit(r["gold"], r["real_top5"], 5) for r in verrows)
        L.append(f"- Hit@5 of real runs (in-sample weights): {rh}/{ver['n']} = {rh / ver['n']:.3f}")
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"features": cmd_features, "grid": cmd_grid, "loro": cmd_loro, "verify": cmd_verify,
     "summary": cmd_summary}[sys.argv[1]]()
