#!/usr/bin/env python3
"""d0_crosscheck.py — independent recount of the D0 thought share straight from the source parquet (does not use restore_thoughts.align).
For the 593 candidate trajectories: per action message (every assistant message whose call is not think/task_tracker), is there any non-blank assistant text
(content of that message, content of the planning messages since the previous action, or a think `thought`) before it?
Counts all steps (the error-masked ones are not removed here, so the number is the all-steps share, 72.36% in d0_report.json).
Run: .venv_h0211/bin/python analysis/lora_v5/d0_crosscheck.py
"""
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
ids = {json.loads(l)["id"] for l in open(ROOT / "data" / "lora_v5_src" / "restored.jsonl", encoding="utf-8")}
pf = pq.ParquetFile(ROOT / "data" / "lora_v5_src" / "trajectories.parquet")
n_act = n_text = n_own = n_think_only = n_rescued = 0
n_traj = 0
for batch in pf.iter_batches(batch_size=64, columns=["trajectory_id", "trajectory"]):
    tid = batch.column(0).to_pylist()
    idx = [i for i, t in enumerate(tid) if t in ids]
    if not idx:
        continue
    for row in batch.take(idx).to_pylist():
        n_traj += 1
        seen = False
        for m in row["trajectory"]:
            if m["role"] != "assistant":
                continue
            c = m["tool_calls"][0]["function"]
            name = c["name"]
            own = bool((m.get("content") or "").strip())
            if name == "think":
                seen = seen or own or bool((json.loads(c["arguments"]).get("thought") or "").strip())
                continue
            if name == "task_tracker":
                seen = seen or own
                continue
            n_act += 1
            n_own += own
            if seen or own:
                n_text += 1
            elif name == "finish" and (json.loads(c["arguments"]).get("message") or "").strip():
                n_rescued += 1                      # a final step without text whose `finish` message is not blank
            seen = False
print(json.dumps({"trajectories": n_traj, "action_steps": n_act, "steps_with_any_text": n_text, "share_pct": round(100 * n_text / n_act, 2),
                  "steps_whose_own_message_has_content": n_own, "own_content_share_pct": round(100 * n_own / n_act, 2),
                  "final_steps_without_text_but_with_finish_message": n_rescued}))
