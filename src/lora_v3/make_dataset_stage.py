"""make_dataset_stage.py (LoRA v3 stage 1): data/lora_v3/ -> data/lora_v3_upload/ + dataset-metadata.json (PRIVATE; not uploaded here).

Contents: train.jsonl (tokenized SFT samples from SWE-rebench issue/patch pairs, CC-BY-4.0, whitelisted permissive repos),
eval_prompts.jsonl (60 eval pairs x {initial, preedit} + 30 mid-state prompts cut from OUR v10 GPU traces of PUBLIC competition tasks
-> competition data: keep the dataset private), v10_request.json (captured v10 request: tools/system/sampling), manifest.json,
and the two offline wheels (peft, accelerate) so the kernel can run with internet off.
"""
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "lora_v3"
DST = ROOT / "data" / "lora_v3_upload"
WHEELS_FROM = ROOT / "data" / "lora_p1_upload"
FILES = ["train.jsonl", "eval_prompts.jsonl", "v10_request.json", "manifest.json"]
WHEELS = ["peft-0.21.2-py3-none-any.whl", "accelerate-1.15.0-py3-none-any.whl"]


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    rep = {}
    for f in FILES:
        shutil.copy2(SRC / ("manifest_train.json" if f == "manifest.json" else f), DST / f)
    for w in WHEELS:
        shutil.copy2(WHEELS_FROM / w, DST / w)
    for f in FILES + WHEELS:
        b = (DST / f).read_bytes()
        rep[f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    (DST / "dataset-metadata.json").write_text(json.dumps({
        "title": "gemma4-lora-v3-s1-data", "id": "weense/gemma4-lora-v3-s1-data", "licenses": [{"name": "other"}],
        "subtitle": "Private LoRA v3 stage-1 data (gemma-4-developer-agent)",
        "description": ("Private dataset. train.jsonl: SFT samples built from nebius/SWE-rebench (CC-BY-4.0) issue/patch pairs of permissive-licensed repositories; "
                        "eval_prompts.jsonl includes mid-state prompts from our own v10 traces of public competition tasks (competition data -> private only); "
                        "v10_request.json, manifest.json, peft/accelerate wheels."),
        "isPrivate": True}, indent=2), encoding="utf-8")
    rep["total_bytes"] = sum(v["bytes"] for v in rep.values())
    (DST / "stage_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
