#!/usr/bin/env python3
"""gen_parallel.py — run gold_traj single_v10 over the not-yet-done tasks of a tasks jsonl with N worker processes
(round-robin split in candidate rank order; resume-safe because gold_traj skips tasks that already have a record).
Usage: .venv_h0211/bin/python src/lora_v3/gen_parallel.py --split train --procs 2 --concurrency 5 [--upto-rank K]"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["train", "eval"])
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--upto-rank", type=int, default=10 ** 9, help="only candidates with rank < K")
    a = ap.parse_args()
    tasks = ROOT / f"data/external/swe_rebench/tasks_v3_{a.split}.jsonl"
    have = {json.loads(l)["instance_id"] for l in tasks.read_text().splitlines() if l.strip()}
    sel = [e for e in json.loads((ROOT / "analysis/lora_v3_s1/selection.json").read_text())["selected"] if e["split"] == a.split and e["rank"] < a.upto_rank]
    out = ROOT / f"results/lora_v3_s1/gen_{a.split}/single_v10/_records"
    todo = [e["instance_id"] for e in sel if e["instance_id"] in have and not (out / f"{e['instance_id']}.json").exists()]
    print(f"{a.split}: candidates {len(sel)}, with snapshot {sum(e['instance_id'] in have for e in sel)}, todo {len(todo)}", flush=True)
    env = {**os.environ, "KAGGLE_SANDBOX_DIR": str(ROOT / "data/raw/sandbox")}
    procs = []
    for k in range(a.procs):
        ids = todo[k::a.procs]
        if not ids:
            continue
        cmd = [sys.executable, str(ROOT / "src/sft/gold_traj.py"), "--tasks-jsonl", str(tasks), "--snapshots-dir", str(ROOT / "data/external/swe_rebench/snapshots/"),
               "--out-dir", str(ROOT / f"results/lora_v3_s1/gen_{a.split}"), "--variant", "single_v10", "--concurrency", str(a.concurrency), "--ids", *ids]
        procs.append(subprocess.Popen(cmd, env=env, stdout=open(ROOT / f"results/lora_v3_s1/gen_{a.split}_w{k}.log", "a"), stderr=subprocess.STDOUT))
    return max([p.wait() for p in procs] or [0])


if __name__ == "__main__":
    sys.exit(main())
