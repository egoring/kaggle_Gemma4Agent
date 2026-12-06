#!/usr/bin/env python3
"""add_manifest_rule.py — LoRA v7 design change 3: record the checkpoint rule (final first) in the dataset folder's manifest.json (kanban t_1a5485f5). CPU only, offline.

The vendored prep_data.py writes manifest.json and is not changed; this step adds ONE top-level key, `checkpoint_rule` (the dict kit_build.CHECKPOINT_RULE), and rewrites the file in the same
format prep_data uses (json.dumps(indent=1), no trailing newline). Nothing else in the manifest is touched (check_dataset.py recomputes every other field and still has to pass).
Run (after prep_data): .venv_h0211/bin/python src/lora_v7/add_manifest_rule.py data/lora_v7_ds
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_build as K  # noqa: E402


def add_rule(ds: Path) -> dict:
    p = ds / "manifest.json"
    man = json.loads(p.read_text())
    man["checkpoint_rule"] = K.CHECKPOINT_RULE
    p.write_text(json.dumps(man, indent=1))
    return man


if __name__ == "__main__":
    m = add_rule(Path(sys.argv[1]))
    print("checkpoint_rule written:", json.dumps(m["checkpoint_rule"], ensure_ascii=False))
