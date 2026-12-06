#!/usr/bin/env python3
"""filter_note.py — prints the v8 filter sentence for the dataset manifest `source` (read from the build report of src/lora_v8/kit_build.py). CPU only.

  .venv_h0211/bin/python src/lora_v8/filter_note.py analysis/lora_v8/build_report.json
"""
import json
import sys

rep = json.load(open(sys.argv[1], encoding="utf-8"))
f = rep["filter"]
t, n, e = f["teacher"], f["native"], f["edit_steps_trained"]
if not f["max_calls"]:
    print("FILTER OFF (max_calls 0): all 593 teacher and all native trajectories")
else:
    print(f"v8 FILTER: only trajectories with calls_total <= {f['max_calls']} (tool calls of the original trajectory, submit_patch and get_status included) are used; "
          f"teacher kept {t['kept']}/{t['candidates']}, native train episodes kept {n['kept']}/{n['train_episodes']} (kit native resolved 103 = {n['train_episodes']} train + valid episodes, valid file unfiltered); "
          f"edit steps trained {e['kept']} of {e['of']}; teacher windows {rep['windows']['teacher_unique']} x {rep['windows']['teacher_repeat']}, native windows {rep['windows']['native_unique']} x {rep['windows']['native_repeat']}")
