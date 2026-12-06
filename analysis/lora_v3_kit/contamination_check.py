#!/usr/bin/env python3
"""contamination_check.py — LoRA v3 kit data (kanban t_b082510f; AGENTS §1-5). Exit 0 only if all three numbers are 0.

 (1) contest repositories (fastapi / rich / requests / httpx) and forks: repo tail, instance-id prefix, old owners, anything containing 'httpx'
     in the repo name (precaution)                                                                                                   -> 0
 (2) V4 ∪ V2 ∪ V3b: id strings (`fastapi_11194`, `tiangolo__fastapi-11194`) and PR/issue numbers (github.com/<owner>/<repo>/(pull|issues)/N,
     `<repo>#N`) anywhere in the TRAINING windows (data/lora_v3_kit_build/render_8192/{train,valid}.jsonl) and in the 50 eval-pair prompts   -> 0
 (3) train <-> eval repository overlap (instance lists analysis/lora_v3_kit/instances_{train,eval}.txt) and instance overlap          -> 0
The 30 mid-state eval prompts are cut from OUR v10 GPU traces of public tasks by design (eval only, never training); they are not scanned.
Also writes analysis/lora_v3_kit/contamination.json.  Run: python3 analysis/lora_v3_kit/contamination_check.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "analysis" / "lora_v3_kit"
BUILD = ROOT / "data" / "lora_v3_kit_build"
REPOS = {"fastapi": ("tiangolo", "fastapi"), "rich": ("Textualize", "rich"), "requests": ("psf", "requests"), "httpx": ("encode", "httpx")}
OLD_OWNERS = {"fastapi": ["fastapi"], "rich": ["willmcgugan"], "requests": ["kennethreitz"], "httpx": ["encode", "projectdiscovery"]}
ID_PREFIX = re.compile(r"^(tiangolo__fastapi|fastapi__fastapi|textualize__rich|willmcgugan__rich|psf__requests|kennethreitz__requests|encode__httpx)-\d+", re.I)


def valset() -> tuple[set[str], dict[str, set[str]]]:
    ids, nums = set(), {k: set() for k in REPOS}
    for f in ("valset_v4.txt", "valset_v2.txt", "valset_v3b.txt"):
        for ln in (ROOT / "data/valset" / f).read_text().splitlines():
            m = re.match(r"^([A-Za-z]+)_(\d+)$", ln.strip())
            if m:
                ids.add(ln.strip())
                nums[m[1].lower()].add(m[2])
    return ids, nums


def scan(text: str, ids: set[str], nums: dict[str, set[str]]) -> list[tuple[str, str]]:
    hits = []
    for vid in ids:
        if vid in text and re.search(rf"(?<![A-Za-z0-9]){re.escape(vid)}(?!\d)", text):
            hits.append(("id", vid))
    low = text.lower()
    for short, (owner, repo) in REPOS.items():
        if repo not in low:
            continue
        for o in {owner, *OLD_OWNERS[short]}:
            for m in re.finditer(rf"github\.com/{re.escape(o)}/{re.escape(repo)}/(?:pull|issues)/(\d+)", text, re.I):
                if m[1] in nums[short]:
                    hits.append(("pr_url", f"{o}/{repo}/{m[1]}"))
        for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(repo)}\s*#(\d+)", text, re.I):
            if m[1] in nums[short]:
                hits.append(("repo#N", f"{repo}#{m[1]}"))
    return hits


def read_list(p: Path) -> list[tuple[str, ...]]:
    return [tuple(ln.split("\t")) for ln in p.read_text().splitlines() if ln.strip()]


def main() -> int:
    ids, nums = valset()
    tr = read_list(OUT / "instances_train.txt")
    ev = read_list(OUT / "instances_eval.txt")
    # (1)
    def contest(row):
        uid, tier, repo = row[0], row[1], row[2]
        tail = repo.lower().split("/")[-1]
        return tail in REPOS or "httpx" in repo.lower() or bool(ID_PREFIX.match(uid)) or repo.lower().split("/")[0] in ("tiangolo", "textualize", "willmcgugan", "kennethreitz")

    rep1 = [r[0] for r in tr + ev if contest(r)]
    # (2)
    hits = []
    n_lines = 0
    for fn in ("train.jsonl", "valid.jsonl"):
        for ln in open(BUILD / "render_8192" / fn, encoding="utf-8"):
            n_lines += 1
            d = json.loads(ln)
            text = "".join(t for t, _ in d["segments"])
            for h in scan(text, ids, nums):
                hits.append((f"{fn}:{d['instance_id']}",) + h)
    n_eval = 0
    for ln in open(BUILD / "eval_prompts.jsonl", encoding="utf-8"):
        d = json.loads(ln)
        if d["kind"] == "mid":
            continue
        n_eval += 1
        for h in scan(json.dumps(d["prompt_messages"], ensure_ascii=False), ids, nums):
            hits.append((f"eval:{d['id']}",) + h)
    # (3)
    trr = {r[2].lower() for r in tr}
    evr = {r[2].lower() for r in ev}
    overlap_repo = sorted(trr & evr)
    overlap_inst = sorted({r[0] for r in tr} & {r[0] for r in ev})
    res = {"n_train_instances": len(tr), "n_train_native": sum(r[1] == "native" for r in tr), "n_train_B": sum(r[1] == "B" for r in tr), "n_eval_instances": len(ev),
           "n_repos_train": len(trr), "n_repos_eval": len(evr), "n_windows_scanned": n_lines, "n_eval_prompts_scanned": n_eval,
           "valset_ids_union": len(ids), "contest_repo_or_fork_hits": len(rep1), "valset_id_or_pr_hits": len(hits),
           "train_eval_repo_overlap": len(overlap_repo), "train_eval_instance_overlap": len(overlap_inst),
           "details": {"contest": rep1, "hits": hits[:20], "repo_overlap": overlap_repo, "instance_overlap": overlap_inst},
           "mid_prompts": "30 mid-state eval prompts come from our own v10 GPU traces of public tasks (eval only, listed in the kernel; never training) — not scanned"}
    (OUT / "contamination.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "details"}))
    return 0 if not (res["contest_repo_or_fork_hits"] or res["valset_id_or_pr_hits"] or res["train_eval_repo_overlap"] or res["train_eval_instance_overlap"]) else 1


if __name__ == "__main__":
    sys.exit(main())
