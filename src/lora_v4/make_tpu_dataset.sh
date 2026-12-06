#!/bin/bash
# LoRA v4 TPU dataset folder: vendored kit prep_data.py (unchanged) over the build_native_rft.py render (CPU only, seconds).
# Private by default (do NOT pass --public to `kaggle datasets create`). This script does NOT upload anything.
set -eu
cd "$(dirname "$0")/../.."
PY=${PY:-.venv_h0211/bin/python}
OUT=${OUT:-data/lora_v4_tpu_ds}
RENDER=${RENDER:-data/lora_v4_build/render_8192}
rm -rf "$OUT"
$PY vendor/gemma4_swe_kit_tpu/examples/tpu/prep_data.py "$OUT" \
  --tokenizer data/lora_p1/tok/serve_w4a16_ct/tokenizer.json \
  --dataset-id weense/gemma4-lora-v4-data \
  --variant think8k="$RENDER" \
  --source "kit dmitriigluzdov/gemma-4-serving-and-lora-verification-kit (CC BY 4.0): native resolved 103 only (Gemma trajectories); one window per main turn = served prompt tail -> served completion (src/lora_v4/build_native_rft.py); loss on the whole generated completion" \
  --description "LoRA v4 training windows (max 8192 tokens) for Gemma 4 31B: Kaggle kit dmitriigluzdov/gemma-4-serving-and-lora-verification-kit (CC BY 4.0), native Gemma trajectories only, converted to per-turn served-prompt/served-completion windows. Private."
