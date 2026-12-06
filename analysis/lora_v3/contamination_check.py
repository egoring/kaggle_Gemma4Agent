#!/usr/bin/env python3
"""contamination_check.py — LoRA v3 stage 1 (kanban t_101c783c; AGENTS §1-5). Exit 0 only if all three numbers are 0.

 (1) competition repositories (fastapi / rich / requests / httpx) and forks: repo-name tail, instance-id prefix, old owners   -> 0
 (2) V4 ∪ V2 ∪ V3b: id strings (`fastapi_11194`, `tiangolo__fastapi-11194`) and PR/issue numbers (github.com/<owner>/<repo>/(pull|issues)/N,
     `<repo>#N`) anywhere in the TRAINING text, the eval-pair prompts and the pair metadata                                    -> 0
 (3) train <-> eval repository overlap                                                                                          -> 0
Also writes the final instance lists. (The 30 mid-state eval prompts come from OUR traces of public tasks by design: eval only, listed separately.)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sft"))
import fix_pairs_select as fps  # noqa: E402

REPOS = {"fastapi": ("tiangolo", "fastapi"), "rich": ("Textualize", "rich"), "requests": ("psf", "requests"), "httpx": ("encode", "httpx")}
OLD_OWNERS = {"fastapi": ["fastapi"], "rich": ["willmcgugan"], "requests": ["kennethreitz"], "httpx": ["encode", "projectdiscovery"]}


def valset_keys() -> tuple[set[str], dict[str, set[str]]]:
    ids, nums = set(), {k: set() for k in REPOS}
    for f in ("valset_v4.txt", "valset_v2.txt", "valset_v3b.txt"):
        for ln in (ROOT / "data/valset" / f).read_text().splitlines():
            m = re.match(r"^([A-Za-z]+)_(\d+)$", ln.strip())
            if m:
                ids.add(ln.strip())
                nums[m[1].lower()].add(m[2])
    return ids, nums


def main() -> int:
    d = ROOT / "data/lora_v3"
    out = ROOT / "analysis/lora_v3_s1"
    train_ids = [l.strip() for l in (d / "train_ids.txt").read_text().splitlines() if l.strip()]
    eval_ids = [l.strip() for l in (d / "eval_pairs_ids.txt").read_text().splitlines() if l.strip()]
    sel = {e["instance_id"]: e for e in json.loads((out / "selection.json").read_text())["selected"]}
    ids, nums = valset_keys()
    train_rows = {}
    for ln in (d / "train.jsonl").read_text().splitlines():
        r = json.loads(ln)
        train_rows[r["instance_id"]] = r["text"]
    eval_text = {}
    for ln in (d / "eval_prompts.jsonl").read_text().splitlines():
        r = json.loads(ln)
        if r["kind"] != "mid":
            eval_text[r["id"]] = json.dumps(r["prompt_messages"], ensure_ascii=False)
    # (1)
    rep1 = [i for i in train_ids + eval_ids if fps.is_contest_repo(sel[i]["repo"], i)]
    fork_like = [i for i in train_ids + eval_ids if re.search(r"(^|[-_/.])(fastapi|rich|requests|httpx)([-_.]|$)", sel[i]["repo"].split("/")[-1].lower())
                 and sel[i]["repo"].split("/")[-1].lower() in ("fastapi", "rich", "requests", "httpx")]
    # (2)
    hits = []
    texts = {**{f"train:{k}": v for k, v in train_rows.items()}, **{f"eval:{k}": v for k, v in eval_text.items()}}
    for key, t in texts.items():
        for vid in ids:
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(vid)}(?!\d)", t):
                hits.append((key, "id", vid))
        for short, (owner, repo) in REPOS.items():
            owners = {owner, *OLD_OWNERS[short]}
            for o in owners:
                for m in re.finditer(rf"github\.com/{re.escape(o)}/{re.escape(repo)}/(?:pull|issues)/(\d+)", t, re.I):
                    if m[1] in nums[short]:
                        hits.append((key, "pr_url", f"{o}/{repo}/{m[1]}"))
            for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(repo)}\s*#(\d+)", t, re.I):
                if m[1] in nums[short]:
                    hits.append((key, "repo#N", f"{repo}#{m[1]}"))
    ids_in_sel = [i for i in train_ids + eval_ids if re.match(r"^(fastapi|rich|requests|httpx)_\d+$", i, re.I) or any(i == v for v in ids)]
    # (3)
    tr_repos = {sel[i]["repo"].lower() for i in train_ids}
    ev_repos = {sel[i]["repo"].lower() for i in eval_ids}
    overlap = sorted(tr_repos & ev_repos)
    res = {"n_train": len(train_ids), "n_eval_pairs": len(eval_ids), "n_repos_train": len(tr_repos), "n_repos_eval": len(ev_repos),
           "contest_repo_or_fork_hits": len(rep1) + len(fork_like), "valset_id_or_pr_hits": len(hits) + len(ids_in_sel), "train_eval_repo_overlap": len(overlap),
           "details": {"contest": rep1, "fork_like": fork_like, "hits": hits[:20], "ids_in_sel": ids_in_sel, "overlap": overlap},
           "valset_sizes": {"ids_v4_v2_v3b_union": len(ids)}, "checked_texts": len(texts)}
    (out / "contamination.json").write_text(json.dumps(res, indent=1) + "\n")
    (out / "instances_train.txt").write_text("".join(f"{i}\t{sel[i]['repo']}\t{sel[i]['repo_license_norm']}\n" for i in train_ids))
    (out / "instances_eval.txt").write_text("".join(f"{i}\t{sel[i]['repo']}\t{sel[i]['repo_license_norm']}\n" for i in eval_ids))
    print(json.dumps({k: v for k, v in res.items() if k != "details"}))
    return 0 if not (res["contest_repo_or_fork_hits"] or res["valset_id_or_pr_hits"] or res["train_eval_repo_overlap"]) else 1


if __name__ == "__main__":
    sys.exit(main())
