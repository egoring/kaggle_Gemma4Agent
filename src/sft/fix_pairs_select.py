#!/usr/bin/env python3
"""fix_pairs_select.py — card C1: pick issue->patch pairs from nebius/SWE-rebench (test split) for the fix step.

CPU / network-light only (no GPU, no training, no model-written text). Sub-commands:

  select  parquet -> filters (counts per step) -> fixed-seed pick -> eval/train split by repository
          writes analysis/c1_fix_pairs/{selection.json,selected_train.txt,selected_eval.txt,license_map.json}
  fetch   GitHub raw: ONLY the pre-fix content of the files each selected patch touches
          (<=1 request/s, 429 -> wait Retry-After (default 30 min) and never retry that request immediately,
           other failures: up to 3 attempts; caps: 2 GiB cumulative, 4 h)
  build   per pair: git-init snapshot (<instance_id>.tgz, './' prefix) + tasks_{train,eval}.jsonl
          (hints_text is ALWAYS "" -> no '## Hints:' section in the training prompt)

Rules (user-approved 2026-10-06, kanban t_19c0065f): the four competition repositories are excluded entirely
(repo-name tail AND instance_id prefix, case-insensitive, old owners included); license is a WHITELIST; <=1000
pairs in total (eval split INCLUDED).
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[2]
sys.path.insert(0, str(SCRIPT.parent))
import gold_traj as gt  # noqa: E402  (parse_patch / PlanError)

EXT = ROOT / "data" / "external" / "swe_rebench"
OUTDIR = ROOT / "analysis" / "c1_fix_pairs"
PARQUETS = [EXT / "test_0.parquet", EXT / "test_1.parquet"]
SEED = 20261006
MAX_TOTAL = 1000
EVAL_RANGE = (200, 300)
MAX_PER_REPO = 10
MAX_NON_TEST_PY = 2
MAX_HUNKS = 3
# output names; the `*-v3` sub-commands (LoRA v3 stage 1, kanban t_101c783c) switch these, the C1 commands keep the defaults
FETCH_SUMMARY = "fetch_summary.json"
TASKS_FMT = "tasks_{split}.jsonl"
SKIP_NAME = "build_skipped.json"
REUSE_SNAPSHOTS = False
SEED_V3 = 20261106
OUTDIR_V3 = ROOT / "analysis" / "lora_v3_s1"

# ---- license whitelist: exact strings seen in the test split (anything else -> excluded) -------------------
LICENSE_MAP: dict[str, str] = {}
for _canon, _names in {
    "MIT": ["MIT License", "MIT", "MIT license", "The MIT License (MIT)"],
    "Apache-2.0": ["Apache License 2.0", "Apache 2.0"],
    "BSD-2-Clause": ["BSD 2-Clause \"Simplified\" License", "BSD-2-Clause", "BSD 2-clause license", "BSD-2 License",
                     "Simplified BSD 2-Clause License"],
    "BSD-3-Clause": ["BSD 3-Clause \"New\" or \"Revised\" License", "BSD 3-Clause", "BSD-3-Clause", "BSD 3-Clause License",
                     "New BSD License", "3-clause BSD License", "3-Clause BSD license", "3-Clause BSD License",
                     "Modified BSD License", "Revised BSD License", "BSD-3", "BSD3 License", "BSD-3 Clause",
                     "BSD License (3 Clause)"],
    "ISC": ["ISC License"],
}.items():
    for _n in _names:
        LICENSE_MAP[_n] = _canon
# NOT mapped on purpose: bare "BSD" / "BSD License" (no clause count), dual licenses, MIT-0 / "MIT No Attribution",
# Unlicense, CC0, Zope, MIT-CMU, "MIT/X Consortium", Expat, BSD-2-Clause-Patent, BSD-3-Clause Clear, BSD-4, MPL, None.

# ---- competition repositories (fastapi / rich / requests / httpx), case-insensitive ------------------------
CONTEST_NAMES = ("fastapi", "rich", "requests", "httpx")
CONTEST_OLD_OWNERS = ("tiangolo", "willmcgugan", "kennethreitz")


def is_contest_repo(repo: str, instance_id: str) -> bool:
    r, i = (repo or "").lower(), (instance_id or "").lower()
    if any(r.endswith("/" + n) for n in CONTEST_NAMES) or r.split("/")[-1] in CONTEST_NAMES:
        return True
    if any(f"__{n}-" in i for n in CONTEST_NAMES):
        return True
    if any(r.startswith(o + "/") or i.startswith(o + "__") for o in CONTEST_OLD_OWNERS):
        return True
    return False


_TEST_RE = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_tests?\.py$|(^|/)conftest\.py$")


def is_test_path(p: str) -> bool:
    return bool(_TEST_RE.search(p))


def analyse_patch(patch: str) -> dict[str, Any]:
    """Shape of the gold patch: files, hunks, create/delete/rename, python-only."""
    info: dict[str, Any] = {"ok": False, "files": [], "n_hunks": 0, "unsupported": None, "has_new": False}
    try:
        fps = gt.parse_patch(patch)
    except gt.PlanError as e:
        info["unsupported"] = e.reason + ":" + e.detail[:60]
        return info
    except Exception as e:  # noqa: BLE001
        info["unsupported"] = f"parse:{type(e).__name__}"
        return info
    info.update(ok=True, files=[f.path for f in fps], n_hunks=sum(len(f.hunks) for f in fps),
                has_new=any(f.is_new for f in fps))
    return info


def load_rows() -> list[dict[str, Any]]:
    import pyarrow.parquet as pq
    cols = ["instance_id", "repo", "license_name", "patch", "base_commit", "problem_statement", "hints_text", "created_at"]
    rows: list[dict[str, Any]] = []
    for p in PARQUETS:
        rows += pq.read_table(p, columns=cols).to_pylist()
    return rows


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ===================================================================================== select
def cmd_select(a: argparse.Namespace) -> int:
    rows = load_rows()
    steps: list[tuple[str, int]] = [("rows (test split)", len(rows))]
    # 1) license whitelist (counted BEFORE contest exclusion too, to compare with the reviewer's 18,845)
    lic = [r for r in rows if r["license_name"] in LICENSE_MAP]
    steps.append(("license whitelist", len(lic)))
    # 2) contest repositories
    n_contest_in_lic = sum(is_contest_repo(r["repo"], r["instance_id"]) for r in lic)
    rows2 = [r for r in lic if not is_contest_repo(r["repo"], r["instance_id"])]
    steps.append((f"minus contest repos ({n_contest_in_lic} rows)", len(rows2)))
    # 3) patch shape
    for r in rows2:
        r["_info"] = analyse_patch(r["patch"])
    parsed = [r for r in rows2 if r["_info"]["ok"]]
    steps.append(("patch parseable (no delete/rename/mode/binary)", len(parsed)))
    unsup = collections.Counter((r["_info"]["unsupported"] or "").split(":")[0] for r in rows2 if not r["_info"]["ok"])
    nonew = [r for r in parsed if not r["_info"]["has_new"]]
    steps.append(("no file creation", len(nonew)))
    py = [r for r in nonew if r["_info"]["files"] and all(f.endswith(".py") for f in r["_info"]["files"])]
    steps.append(("Python: every changed file is .py", len(py)))
    nt = [r for r in py if 1 <= sum(not is_test_path(f) for f in r["_info"]["files"]) <= MAX_NON_TEST_PY]
    steps.append((f"1..{MAX_NON_TEST_PY} non-test .py files", len(nt)))
    hk = [r for r in nt if r["_info"]["n_hunks"] <= MAX_HUNKS]
    steps.append((f"<= {MAX_HUNKS} hunks", len(hk)))
    # 4) dedupe instance, drop empty problem statements
    seen: set[str] = set()
    ded = []
    for r in sorted(hk, key=lambda r: r["instance_id"]):
        if r["instance_id"] in seen or not (r["problem_statement"] or "").strip():
            continue
        seen.add(r["instance_id"])
        ded.append(r)
    steps.append(("unique instance, non-empty issue", len(ded)))
    # 5) per-repo cap (fixed seed)
    rng = random.Random(SEED)
    by_repo: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in ded:
        by_repo[r["repo"].lower()].append(r)
    capped: list[dict[str, Any]] = []
    for repo in sorted(by_repo):
        rs = sorted(by_repo[repo], key=lambda r: r["instance_id"])
        rng.shuffle(rs)
        capped += rs[:MAX_PER_REPO]
    steps.append((f"<= {MAX_PER_REPO} per repo ({len(by_repo)} repos)", len(capped)))
    # 6) repo-level eval/train split: shuffle repos, add to eval until >= EVAL_RANGE[0] (never above EVAL_RANGE[1])
    cap_by_repo: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in capped:
        cap_by_repo[r["repo"].lower()].append(r)
    repos = sorted(cap_by_repo)
    rng2 = random.Random(SEED + 1)
    rng2.shuffle(repos)
    eval_repos: list[str] = []
    n_eval = 0
    for repo in repos:
        k = len(cap_by_repo[repo])
        if n_eval >= EVAL_RANGE[0]:
            break
        if n_eval + k > EVAL_RANGE[1]:
            continue
        eval_repos.append(repo)
        n_eval += k
    train_repos = [r for r in repos if r not in set(eval_repos)]
    eval_rows = [r for repo in eval_repos for r in cap_by_repo[repo]]
    train_pool = [r for repo in train_repos for r in cap_by_repo[repo]]
    train_pool.sort(key=lambda r: r["instance_id"])
    random.Random(SEED + 2).shuffle(train_pool)
    n_train = MAX_TOTAL - len(eval_rows)
    train_rows = train_pool[:n_train]
    steps.append((f"eval split ({len(eval_repos)} repos)", len(eval_rows)))
    steps.append((f"train pool ({len(train_repos)} repos)", len(train_pool)))
    steps.append((f"train picked (cap {n_train} = {MAX_TOTAL} - eval)", len(train_rows)))
    steps.append(("FINAL selected (train + eval)", len(train_rows) + len(eval_rows)))
    assert len(train_rows) + len(eval_rows) <= MAX_TOTAL
    assert not ({r["repo"].lower() for r in train_rows} & {r["repo"].lower() for r in eval_rows})

    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / "license_map.json").write_text(json.dumps(LICENSE_MAP, indent=2, ensure_ascii=False, sort_keys=True) + "\n")

    def entry(r: dict[str, Any], split: str) -> dict[str, Any]:
        return {"instance_id": r["instance_id"], "repo": r["repo"], "split": split, "repo_license": r["license_name"],
                "repo_license_norm": LICENSE_MAP[r["license_name"]], "base_commit": r["base_commit"],
                "files": r["_info"]["files"], "n_hunks": r["_info"]["n_hunks"]}

    sel = [entry(r, "train") for r in sorted(train_rows, key=lambda r: r["instance_id"])] + \
          [entry(r, "eval") for r in sorted(eval_rows, key=lambda r: r["instance_id"])]
    lic_counts = collections.Counter(e["repo_license_norm"] for e in sel)
    doc = {
        "seed": SEED, "max_total": MAX_TOTAL, "source": "nebius/SWE-rebench test (CC-BY-4.0)",
        "parquet_sha256": {p.name: sha256_file(p) for p in PARQUETS},
        "filter_steps": steps, "unsupported_patch_shapes": dict(unsup), "n_selected": len(sel),
        "n_train": len(train_rows), "n_eval": len(eval_rows), "n_repos_train": len({e["repo"].lower() for e in sel if e["split"] == "train"}),
        "n_repos_eval": len(eval_repos), "license_counts_selected": dict(lic_counts), "selected": sel,
    }
    (OUTDIR / "selection.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    (OUTDIR / "selected_train.txt").write_text("".join(e["instance_id"] + "\n" for e in sel if e["split"] == "train"))
    (OUTDIR / "selected_eval.txt").write_text("".join(e["instance_id"] + "\n" for e in sel if e["split"] == "eval"))
    for name, n in steps:
        print(f"{n:>7}  {name}")
    print("unsupported patch shapes:", dict(unsup))
    print("license (selected):", dict(lic_counts))
    return 0


# ===================================================================================== fetch
RAW = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"
MAX_BYTES = 2 * 1024 ** 3
MAX_SECONDS = 4 * 3600


def http_get(url: str) -> tuple[int, bytes, dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": "kaggle-gemma4-fixpairs/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, b"", dict(e.headers or {})
    except Exception:  # noqa: BLE001  (timeouts, resets)
        return -1, b"", {}


def cmd_fetch(a: argparse.Namespace) -> int:
    sel = json.loads((OUTDIR / "selection.json").read_text())["selected"]
    files_dir = EXT / "raw_files"
    log_path = EXT / "fetch_log.jsonl"
    done: dict[tuple[str, str], dict[str, Any]] = {}
    if log_path.exists():
        for ln in log_path.read_text().splitlines():
            d = json.loads(ln)
            done[(d["instance_id"], d["path"])] = d
    reqs = [(e, p) for e in sel for p in e["files"]]
    t0 = time.monotonic()
    total = sum(d.get("bytes", 0) for d in done.values())
    last = 0.0
    stop = ""
    with open(log_path, "a") as lf:
        for n, (e, path) in enumerate(reqs, 1):
            key = (e["instance_id"], path)
            if key in done:
                continue
            if time.monotonic() - t0 > MAX_SECONDS:
                stop = "time cap 4h"
                break
            if total >= MAX_BYTES:
                stop = "byte cap 2GiB"
                break
            url = RAW.format(repo=e["repo"], commit=e["base_commit"], path=path)
            status, body, hdr, attempts = -1, b"", {}, 0
            while True:
                wait = 1.0 - (time.monotonic() - last)
                if wait > 0:
                    time.sleep(wait)  # <= 1 request per second
                last = time.monotonic()
                attempts += 1
                status, body, hdr = http_get(url)
                if status == 429:  # never hammer: wait Retry-After (or 30 min), then continue with a fresh request
                    ra = hdr.get("Retry-After", "")
                    secs = int(ra) if ra.isdigit() else 1800
                    print(f"429 -> sleeping {secs}s", flush=True)
                    lf.write(json.dumps({"instance_id": "_", "path": "_429", "status": 429, "sleep": secs}) + "\n")
                    lf.flush()
                    time.sleep(secs)
                    last = time.monotonic()
                    attempts = 0
                    continue
                if status == 200 or status == 404:
                    break
                if attempts >= 3:
                    break
            rec = {"instance_id": e["instance_id"], "path": path, "status": status, "attempts": attempts, "bytes": len(body)}
            if status == 200:
                dst = files_dir / e["instance_id"] / path
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(body)
                rec["sha256"] = hashlib.sha256(body).hexdigest()
                total += len(body)
            lf.write(json.dumps(rec) + "\n")
            lf.flush()
            done[key] = rec
            if n % 50 == 0:
                print(f"{n}/{len(reqs)} bytes={total} elapsed={time.monotonic() - t0:.0f}s", flush=True)
    recs = [d for k, d in done.items()]
    st = collections.Counter(d["status"] for d in recs)
    summ = {"requests_logged": len(recs), "by_status": {str(k): v for k, v in st.items()}, "bytes_total": sum(d.get("bytes", 0) for d in recs),
            "elapsed_seconds_this_run": round(time.monotonic() - t0, 1), "stopped_early": stop or None,
            "planned_file_requests": len(reqs)}
    (EXT / FETCH_SUMMARY).write_text(json.dumps(summ, indent=2) + "\n")
    print(json.dumps(summ))
    return 0


# ===================================================================================== build
def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=c1", "-c", "user.email=c1@local", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


def cmd_build(a: argparse.Namespace) -> int:
    doc = json.loads((OUTDIR / "selection.json").read_text())
    rows = {r["instance_id"]: r for r in load_rows()}
    files_dir = EXT / "raw_files"
    snaps = EXT / "snapshots"
    snaps.mkdir(parents=True, exist_ok=True)
    out = {"train": [], "eval": []}
    skipped: dict[str, str] = {}
    for e in doc["selected"]:
        iid = e["instance_id"]
        miss = [p for p in e["files"] if not (files_dir / iid / p).is_file()]
        if miss:
            skipped[iid] = "raw file missing: " + miss[0]
            continue
        tgz = snaps / f"{iid}.tgz"
        if REUSE_SNAPSHOTS and tgz.exists():   # v3: same instance + same raw files -> same snapshot content, keep it
            r = rows[iid]
            out[e["split"]].append({"instance_id": iid, "repo": e["repo"], "base_commit": e["base_commit"],
                                    "problem_statement": r["problem_statement"], "patch": r["patch"], "hints_text": ""})
            continue
        work = EXT / "_build" / iid
        if work.exists():
            shutil.rmtree(work)
        for p in e["files"]:
            dst = work / p
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(files_dir / iid / p, dst)
        git(work, "init", "-q")
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", "snapshot")
        # tar -czf ... -C work ./ : paths carry the './' prefix like the competition snapshots; mtime/owner fixed is not
        # possible with git objects (commit time), so determinism is not claimed for the archive bytes.
        # COPYFILE_DISABLE=1: macOS tar would otherwise add AppleDouble '._*' entries (xattrs) that leak into the
        # workspace tree shown in the training prompt (found in the first generation run, regenerated).
        subprocess.run(["tar", "-czf", str(tgz), "-C", str(work), "."], check=True,
                       env={**__import__("os").environ, "COPYFILE_DISABLE": "1"})
        names = subprocess.run(["tar", "-tzf", str(tgz)], check=True, capture_output=True, text=True).stdout.splitlines()
        assert not [n for n in names if "/._" in n], f"AppleDouble entries in {tgz.name}"
        shutil.rmtree(work)
        r = rows[iid]
        out[e["split"]].append({"instance_id": iid, "repo": e["repo"], "base_commit": e["base_commit"],
                                "problem_statement": r["problem_statement"], "patch": r["patch"], "hints_text": ""})
    shutil.rmtree(EXT / "_build", ignore_errors=True)
    for split, lst in out.items():
        (EXT / TASKS_FMT.format(split=split)).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lst))
    print({k: len(v) for k, v in out.items()}, "skipped:", len(skipped))
    (EXT / SKIP_NAME).write_text(json.dumps(skipped, indent=1) + "\n")
    return 0


def _chain_to_pool(rows: list[dict[str, Any]]) -> tuple[list[tuple[str, int]], list[dict[str, Any]], dict[str, int]]:
    """The C1 filter chain (cmd_select steps 1-4, same rules, same order) -> (steps, deduplicated pool, unsupported shapes)."""
    steps: list[tuple[str, int]] = [("rows (test split)", len(rows))]
    lic = [r for r in rows if r["license_name"] in LICENSE_MAP]
    steps.append(("license whitelist", len(lic)))
    n_contest_in_lic = sum(is_contest_repo(r["repo"], r["instance_id"]) for r in lic)
    rows2 = [r for r in lic if not is_contest_repo(r["repo"], r["instance_id"])]
    steps.append((f"minus contest repos ({n_contest_in_lic} rows)", len(rows2)))
    for r in rows2:
        r["_info"] = analyse_patch(r["patch"])
    parsed = [r for r in rows2 if r["_info"]["ok"]]
    steps.append(("patch parseable (no delete/rename/mode/binary)", len(parsed)))
    unsup = collections.Counter((r["_info"]["unsupported"] or "").split(":")[0] for r in rows2 if not r["_info"]["ok"])
    nonew = [r for r in parsed if not r["_info"]["has_new"]]
    steps.append(("no file creation", len(nonew)))
    py = [r for r in nonew if r["_info"]["files"] and all(f.endswith(".py") for f in r["_info"]["files"])]
    steps.append(("Python: every changed file is .py", len(py)))
    nt = [r for r in py if 1 <= sum(not is_test_path(f) for f in r["_info"]["files"]) <= MAX_NON_TEST_PY]
    steps.append((f"1..{MAX_NON_TEST_PY} non-test .py files", len(nt)))
    hk = [r for r in nt if r["_info"]["n_hunks"] <= MAX_HUNKS]
    steps.append((f"<= {MAX_HUNKS} hunks", len(hk)))
    seen: set[str] = set()
    ded = []
    for r in sorted(hk, key=lambda r: r["instance_id"]):
        if r["instance_id"] in seen or not (r["problem_statement"] or "").strip():
            continue
        seen.add(r["instance_id"])
        ded.append(r)
    steps.append(("unique instance, non-empty issue", len(ded)))
    return steps, ded, dict(unsup)


def cmd_select_v3(a: argparse.Namespace) -> int:
    """LoRA v3 stage 1 (kanban t_101c783c, design_stage1.md): C1 selection rules with seed 20261106; the repositories of the
    C1 EVALUATION pairs are removed from training and are the only source of the eval pairs (repository-level split).
    Writes an ORDERED candidate list (rank); the generation step later takes the first N_train=360 / N_eval=60 that pass
    every filter (length, round trip, re-execution), so exclusions are replaced by the next candidates in rank order."""
    rows = load_rows()
    steps, ded, unsup = _chain_to_pool(rows)
    rng = random.Random(SEED_V3)
    by_repo: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in ded:
        by_repo[r["repo"].lower()].append(r)
    capped: list[dict[str, Any]] = []
    for repo in sorted(by_repo):
        rs = sorted(by_repo[repo], key=lambda r: r["instance_id"])
        rng.shuffle(rs)
        capped += rs[:MAX_PER_REPO]
    steps.append((f"<= {MAX_PER_REPO} per repo ({len(by_repo)} repos, seed {SEED_V3})", len(capped)))
    c1 = json.loads((OUTDIR / "selection.json").read_text())
    c1_eval_repos = {e["repo"].lower() for e in c1["selected"] if e["split"] == "eval"}
    steps.append((f"C1 eval repositories removed from training ({len(c1_eval_repos)} repos)", len(c1_eval_repos)))
    cap_by_repo: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in capped:
        cap_by_repo[r["repo"].lower()].append(r)
    ev_repos = sorted(r for r in cap_by_repo if r in c1_eval_repos)
    random.Random(SEED_V3 + 1).shuffle(ev_repos)
    eval_pool = [r for repo in ev_repos for r in cap_by_repo[repo]]
    train_pool = sorted((r for r in capped if r["repo"].lower() not in c1_eval_repos), key=lambda r: r["instance_id"])
    random.Random(SEED_V3 + 2).shuffle(train_pool)
    steps.append((f"eval pool ({len(ev_repos)} of the C1 eval repos still have candidates)", len(eval_pool)))
    steps.append((f"train pool ({len({r['repo'].lower() for r in train_pool})} repos)", len(train_pool)))
    tr, ev = train_pool[: a.train_cand], eval_pool[: a.eval_cand]
    steps.append((f"train candidates (rank order, first {a.train_cand})", len(tr)))
    steps.append((f"eval candidates (rank order, first {a.eval_cand})", len(ev)))
    assert not ({r["repo"].lower() for r in tr} & {r["repo"].lower() for r in ev}), "train/eval repository overlap"
    assert not ({r["repo"].lower() for r in tr} & c1_eval_repos)
    OUTDIR_V3.mkdir(parents=True, exist_ok=True)

    def entry(r: dict[str, Any], split: str, rank: int) -> dict[str, Any]:
        return {"instance_id": r["instance_id"], "repo": r["repo"], "split": split, "rank": rank, "repo_license": r["license_name"],
                "repo_license_norm": LICENSE_MAP[r["license_name"]], "base_commit": r["base_commit"],
                "files": r["_info"]["files"], "n_hunks": r["_info"]["n_hunks"]}

    sel = [entry(r, "train", i) for i, r in enumerate(tr)] + [entry(r, "eval", i) for i, r in enumerate(ev)]
    doc = {"seed": SEED_V3, "source": "nebius/SWE-rebench test (CC-BY-4.0)", "targets": {"train": 360, "eval": 60},
           "parquet_sha256": {p.name: sha256_file(p) for p in PARQUETS}, "filter_steps": steps, "unsupported_patch_shapes": unsup,
           "n_train_candidates": len(tr), "n_eval_candidates": len(ev), "n_c1_eval_repos": len(c1_eval_repos),
           "n_repos_train_candidates": len({r["repo"].lower() for r in tr}), "n_repos_eval_candidates": len({r["repo"].lower() for r in ev}),
           "license_counts_selected": dict(collections.Counter(e["repo_license_norm"] for e in sel)), "selected": sel}
    (OUTDIR_V3 / "selection.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    (OUTDIR_V3 / "candidates_train.txt").write_text("".join(e["instance_id"] + "\n" for e in sel if e["split"] == "train"))
    (OUTDIR_V3 / "candidates_eval.txt").write_text("".join(e["instance_id"] + "\n" for e in sel if e["split"] == "eval"))
    for name, n in steps:
        print(f"{n:>7}  {name}")
    print("license (candidates):", doc["license_counts_selected"])
    return 0


def _use_v3() -> None:
    """Point the shared fetch/build code at the v3 selection and output names (C1 files untouched)."""
    global OUTDIR, FETCH_SUMMARY, TASKS_FMT, SKIP_NAME, REUSE_SNAPSHOTS
    OUTDIR, FETCH_SUMMARY, TASKS_FMT, SKIP_NAME, REUSE_SNAPSHOTS = (
        OUTDIR_V3, "fetch_summary_v3.json", "tasks_v3_{split}.jsonl", "build_skipped_v3.json", True)


def cmd_fetch_v3(a: argparse.Namespace) -> int:
    _use_v3()
    return cmd_fetch(a)


def cmd_build_v3(a: argparse.Namespace) -> int:
    _use_v3()
    return cmd_build(a)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("select", cmd_select), ("fetch", cmd_fetch), ("build", cmd_build),
                     ("fetch-v3", cmd_fetch_v3), ("build-v3", cmd_build_v3)):
        sp = sub.add_parser(name)
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("select-v3", help="LoRA v3 stage 1: seed 20261106, C1 eval repositories excluded from training")
    sp.add_argument("--train-cand", type=int, default=1100, help="ordered train candidates to write (target N_train=360)")
    sp.add_argument("--eval-cand", type=int, default=120, help="ordered eval candidates to write (target N_eval=60)")
    sp.set_defaults(fn=cmd_select_v3)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
