#!/usr/bin/env python3
"""replay_v3.py — feed the v3 raw verify data (results/lora_v3_verify/raw/) to the v4 verdict function (C14). Expected: FAIL.

  python3 src/lora_v4/replay_v3.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v4"))
sys.path.insert(0, str(ROOT / "src" / "abv2"))
import verify_summary as VS  # noqa: E402
import abv2_lib as L  # noqa: E402

RAW = ROOT / "results" / "lora_v3_verify" / "raw"


def load(raw: Path = RAW):
    per = [json.loads(l) for l in (raw / "offline_eval_per_prompt.jsonl").read_text().splitlines() if l.strip()]
    recs = [json.loads(l) for l in (raw / "harness_records.jsonl").read_text().splitlines() if l.strip()]
    base = [r for r in recs if r["bundle"] == "base"]
    lora = [r for r in recs if r["bundle"] == "lora"]
    traces = {arm: {r["instance_id"]: json.loads((raw / "harness" / arm / "traces" / f"trace_{r['instance_id']}.json").read_text())["steps"] for r in rs}
              for arm, rs in (("base", base), ("lora", lora))}
    return per, base, lora, traces


def run(raw: Path = RAW) -> dict:
    per, base, lora, traces = load(raw)
    return VS.judge(per, base, lora, traces, 6, 80, L.budget_hit, L.APPLY_FAIL_RE)


if __name__ == "__main__":
    v = run()
    print(v["verdict"])
    g = v["gates"]
    print(json.dumps({"G2_initial_ratio": g["G2_initial"]["think_median_ratio"], "G5_initial_ratio": g["G5_initial"]["completion_median_ratio"], "time_median": g["time"]["median_of_ratios"],
                      "time_mean_excl_capped": g["time"]["mean_ratio_excl_capped"], "ratio_of_means": g["time"]["ratio_of_means"], "G6": g["G6"], "G2_mid": g["G2_mid"], "G5_mid": g["G5_mid"], "G1": g["G1"],
                      "empty": g["empty_patch"], "non_english": g["non_english_text"], "errors": g["harness_errors"]}, indent=1))
    sys.exit(0 if v["verdict"] == "PASS" else 1)
