#!/bin/bash
# LoRA v6 verify kernel DRYRUN (CPU, no server/GPU/model): fake /kaggle/input incl. a fake TPU-kernel output holding a structurally valid dummy adapter,
# fake evaluator + virtual clock. Usage: tests/lora_v6_verify/run_verify_dryrun.sh [WORKDIR] ; env: KERNEL=path/to/kernel.py, extra LORA_V6_FAKE_* knobs pass through.
# PIP_NO_INDEX=1 keeps the network closed. Prints the work dir; the verdict is in $T/work/lora_v6_verify_summary.json and $T/dry.log.
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
mkdir -p "$T"
R=$T/input
WH=$R/datasets/metric/gemma-4-developer-agent-wheelhouse
SV=$R/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2
CP=$R/competitions/gemma-4-developer-agent
TPU=$R/gemma4-lora-v6-tpu-train/${LORA_V6_FAKE_SUBDIR:-ckpt_01000}
mkdir -p "$WH" "$SV" "$CP" "$TPU"
for i in $(seq 1 31); do : > "$WH/pkg$i-1.0-py3-none-any.whl"; done
echo '{}' > "$SV/config.json"
: > "$CP/tasks.jsonl"
cp data/lora_dummy/attn/adapter_config.json data/lora_dummy/attn/adapter_model.safetensors "$TPU/"
KERNEL=${KERNEL:-kernels/lora_v6_verify/lora_v6_verify.py}
env LORA_V6_VERIFY_MODE=dryrun LORA_V6_VERIFY_INPUT_ROOT=$R LORA_V6_VERIFY_WORKDIR=$T/work LORA_V6_VERIFY_TMP=$T/tmp LORA_V6_VERIFY_DATA_DIR=$CP \
  PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
  .venv_h0211/bin/python "$KERNEL" > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
