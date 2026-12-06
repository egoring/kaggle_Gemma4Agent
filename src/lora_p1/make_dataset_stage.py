#!/usr/bin/env python3
"""make_dataset_stage.py — Kaggle 비공개 데이터셋 weense/gemma4-lora-p1-data 업로드용 폴더를 만든다(업로드는 하지 않는다 — 카드 §2-5, fable 점검 후 push 와 같은 단계).

data/lora_p1/{train.jsonl, eval.jsonl, coder_tools.json, manifest.json} -> data/lora_p1_upload/ + dataset-metadata.json
sha256 / 크기를 stage_report.json 에 남긴다. 사용: .venv/bin/python src/lora_p1/make_dataset_stage.py
"""
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "lora_p1"
DST = ROOT / "data" / "lora_p1_upload"
FILES = ["train.jsonl", "eval.jsonl", "coder_tools.json", "manifest.json"]

DST.mkdir(parents=True, exist_ok=True)
rep = {}
for f in FILES:
    shutil.copy2(SRC / f, DST / f)
    b = (DST / f).read_bytes()
    rep[f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
(DST / "dataset-metadata.json").write_text(json.dumps({
    "title": "gemma4-lora-p1-data",
    "id": "weense/gemma4-lora-p1-data",
    "licenses": [{"name": "other"}],
    "subtitle": "Private P1 coder LoRA train/eval data (gemma-4-developer-agent)",
    "description": ("Private dataset (is_private). Contents: train.jsonl (802 tokenized chat samples: 746 SWE-rebench fix pairs [CC-BY-4.0, permissive-licensed repos] + 56 gold-patch "
                    "trajectories from competition public tasks [competition data, not redistributed: private dataset]), eval.jsonl (206 SWE-rebench eval prompts + original files), "
                    "coder_tools.json, manifest.json. See docs/lora_p1.md in the project repo."),
}, indent=2), encoding="utf-8")
rep["dataset-metadata.json"] = {"bytes": (DST / "dataset-metadata.json").stat().st_size}
rep["total_bytes"] = sum(v["bytes"] for v in rep.values())
(DST / "stage_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
print(json.dumps(rep, indent=2))
