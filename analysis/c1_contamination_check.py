#!/usr/bin/env python3
"""c1_contamination_check.py — independent contamination check for the C1 fix-pair output.

Why: trace_to_sft.py's V2 check cannot parse `<owner>__<repo>-<N>` ids (split_instance_id returns (id, None)),
so its `excluded_v2_overlap` is NOT evidence for C1 data. This script does not use trace_to_sft.py logic.

Input : out.jsonl + manifest.json written by trace_to_sft.py (instance ids of EVERY line + manifest.kept_instances),
        tasks jsonl files (to map instance_id -> repo)
Report (all three must be 0):
  1. repo name tail matches a competition repo (/fastapi /rich /requests /httpx; old owners tiangolo, willmcgugan,
     kennethreitz), case-insensitive
  2. instance_id prefix matches (__fastapi- __rich- __requests- __httpx-, old owner prefixes), case-insensitive
  3. same repository AND same number as one of the 47 V2 instances (valset_v2.txt)
Also: count of '## Hints:' strings in out.jsonl (must be 0).

Usage: analysis/c1_contamination_check.py --out results/c1/sft/out.jsonl --tasks data/external/swe_rebench/tasks_train.jsonl [...]
Exit 0 only if all four numbers are 0.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("fastapi", "rich", "requests", "httpx")
OLD_OWNERS = ("tiangolo", "willmcgugan", "kennethreitz")


def repo_tail_hit(repo: str) -> bool:
    r = repo.lower()
    return any(r.endswith("/" + n) for n in NAMES) or r.split("/")[-1] in NAMES or any(r.startswith(o + "/") for o in OLD_OWNERS)


def id_prefix_hit(iid: str) -> bool:
    i = iid.lower()
    return any(f"__{n}-" in i for n in NAMES) or any(i.startswith(o + "__") for o in OLD_OWNERS) or \
        any(re.match(rf"^{n}[_-]\d+$", i) for n in NAMES)


def v2_keys(path: Path) -> set[tuple[str, str]]:
    keys = set()
    for ln in path.read_text().splitlines():
        ln = ln.strip()
        m = re.match(r"^([A-Za-z0-9]+)_(\d+)$", ln)
        if m:
            keys.add((m[1].lower(), m[2]))
    return keys


def number_of(iid: str) -> str | None:
    m = re.search(r"-(\d+)$", iid) or re.search(r"_(\d+)$", iid)
    return m[1] if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--tasks", type=Path, nargs="+", required=True)
    ap.add_argument("--valset", type=Path, default=ROOT / "data/valset/valset_v2.txt")
    a = ap.parse_args()
    manifest = a.manifest or a.out.with_name("manifest.json")

    ids: list[str] = []
    n_hints = 0
    for ln in a.out.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            ids.append(json.loads(ln)["instance_id"])
            n_hints += ln.count("## Hints:")
    man_ids = json.loads(manifest.read_text())["kept_instances"]
    all_ids = sorted(set(ids) | set(man_ids))
    repo_of: dict[str, str] = {}
    for t in a.tasks:
        for ln in t.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                repo_of[r["instance_id"]] = r["repo"]
    unknown = [i for i in all_ids if i not in repo_of]
    v2 = v2_keys(a.valset)
    assert len(v2) == 47, f"V2 list has {len(v2)} keys"
    c1 = [i for i in all_ids if i in repo_of and repo_tail_hit(repo_of[i])]
    c2 = [i for i in all_ids if id_prefix_hit(i)]
    c3 = []
    for i in all_ids:
        n = number_of(i)
        repo = repo_of.get(i, "").lower().split("/")[-1]
        if n and (repo, n) in v2:
            c3.append(i)
        m = re.match(r"^.*__([a-z0-9._]+)-(\d+)$", i.lower())
        if m and (m[1], m[2]) in v2 and i not in c3:
            c3.append(i)
    print(f"ids checked: out.jsonl={len(ids)} manifest.kept={len(man_ids)} union={len(all_ids)} (no repo mapping: {len(unknown)})")
    print(f"1. repo-name-tail match (incl. old owners): {len(c1)}  {c1[:5]}")
    print(f"2. instance_id prefix match:                 {len(c2)}  {c2[:5]}")
    print(f"3. same repo+number as V2 47:                {len(c3)}  {c3[:5]}")
    print(f"4. '## Hints:' occurrences in out.jsonl:      {n_hints}")
    print(f"RESULT {len(c1)}/{len(c2)}/{len(c3)} hints={n_hints}")
    return 0 if not (c1 or c2 or c3 or n_hints or unknown) else 1


if __name__ == "__main__":
    sys.exit(main())
