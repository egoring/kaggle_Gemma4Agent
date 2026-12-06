#!/usr/bin/env python3
"""c1_stats.py — numbers for docs/fix_pairs.md (reads results/c1 + data/external/swe_rebench; no network)."""
from __future__ import annotations

import collections
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "data/external/swe_rebench"


def q(v: list[float]) -> str:
    return f"min {min(v)} / median {statistics.median(v)} / max {max(v)}" if v else "-"


out: dict = {}
repos = {}
for split in ("train", "eval"):
    recs = [json.loads(p.read_text()) for p in (ROOT / f"results/c1/{split}/coder_only/_records").glob("*.json")]
    ok = [r for r in recs if r["resolved"]]
    calls = [r["tool_calls"] for r in ok]
    ident = sum(1 for r in ok if r.get("replay_outputs_identical", "").split("/")[0] == r.get("replay_outputs_identical", "").split("/")[-1])
    lines = [json.loads(l) for l in (ROOT / f"results/c1/sft_{split}/out.jsonl").read_text().splitlines()]
    tree = []
    for it in lines:
        u = next(m["content"] for m in it["messages"] if m["role"] == "user")
        # directory tree = lines between the workspace header and the next blank line
        ls = u.split("\n")
        idx = next((i for i, l in enumerate(ls) if "workspace" in l.lower() and ("tree" in l.lower() or "structure" in l.lower())), None)
        if idx is None:
            tree.append(-1)
            continue
        n = 0
        for l in ls[idx + 1:]:
            if l.strip() == "" and n:
                break
            if l.strip():
                n += 1
        tree.append(n)
    rs = {json.loads(l)["repo"].lower() for l in (EXT / f"tasks_{split}.jsonl").read_text().splitlines()}
    repos[split] = rs
    out[split] = {"n_tasks": len(recs), "resolved_replay_ok": len(ok), "fail": collections.Counter(r["failure_reason"] for r in recs if not r["resolved"]),
                  "tool_calls": q(calls), "replay_outputs_identical_all": f"{ident}/{len(ok)}", "tree_lines": q([t for t in tree if t >= 0]),
                  "tree_unparsed": sum(t < 0 for t in tree), "sft_lines": len(lines), "n_repos": len(rs),
                  "seconds_sum": round(sum(r["duration_seconds"] for r in recs), 1)}
out["repo_overlap_train_eval"] = len(repos["train"] & repos["eval"])
fl = [json.loads(l) for l in (EXT / "fetch_log.jsonl").read_text().splitlines()]
st = collections.Counter(d["status"] for d in fl)
out["fetch"] = {"requests": len(fl), "by_status": dict(st), "bytes": sum(d.get("bytes", 0) for d in fl),
                "ratio_404": round(st.get(404, 0) / len(fl), 4)}
print(json.dumps(out, indent=1, default=str))
