#!/usr/bin/env python3
"""c1_finalize.py — card C1 post-processing: trace_to_sft (unchanged) per split + sidecar manifest + contamination check.

Writes results/c1/sft_<split>/{out.jsonl,manifest.json} (trace_to_sft) and results/c1/sft_<split>/c1_manifest.jsonl
(one line per sample: source_dataset,row_id,repo,repo_license,generator,split).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = "/opt/anaconda3/bin/python"
EXT = ROOT / "data/external/swe_rebench"
sel = {e["instance_id"]: e for e in json.loads((ROOT / "analysis/c1_fix_pairs/selection.json").read_text())["selected"]}
rc_all = 0
for split in ("train", "eval"):
    base = ROOT / "results/c1" / split / "coder_only"
    dirs = sorted(str(d) for d in base.iterdir() if d.is_dir() and d.name != "_records" and (d / "task_results.jsonl").exists())
    out = ROOT / "results/c1" / f"sft_{split}" / "out.jsonl"
    r = subprocess.run([PY, str(ROOT / "src/sft/trace_to_sft.py"), *dirs, "--out", str(out)], capture_output=True, text=True)
    print(split, "trace_to_sft exit", r.returncode, (r.stdout or r.stderr).strip()[:500])
    rc_all |= r.returncode
    if r.returncode:
        continue
    lines = [json.loads(l) for l in out.read_text().splitlines() if l.strip()]
    with open(out.with_name("c1_manifest.jsonl"), "w") as f:
        for it in lines:
            e = sel[it["instance_id"]]
            f.write(json.dumps({"instance_id": it["instance_id"], "source_dataset": "nebius/SWE-rebench (CC-BY-4.0)",
                                "row_id": it["instance_id"], "repo": e["repo"], "repo_license": e["repo_license"],
                                "repo_license_norm": e["repo_license_norm"], "generator": "gold_traj/1 coder_only (no model)",
                                "split": split}) + "\n")
    c = subprocess.run([PY, str(ROOT / "analysis/c1_contamination_check.py"), "--out", str(out), "--tasks",
                        str(EXT / f"tasks_{split}.jsonl")], capture_output=True, text=True)
    print(c.stdout.strip(), "| exit", c.returncode)
    rc_all |= c.returncode
sys.exit(rc_all)
