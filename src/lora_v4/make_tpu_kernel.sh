#!/bin/bash
# LoRA v4 TPU training kernel (kernels/lora_v4_tpu_train/): vendored kit build_kernel.py output + ONE launcher-guard line (8.5 -> 3.0 h). Files only; nothing is pushed.
set -eu
cd "$(dirname "$0")/../.."
PY=${PY:-.venv_h0211/bin/python}
OUT=${OUT:-kernels/lora_v4_tpu_train}
GUARD_H=3.0
# session timeout = guard + 600 s = 3.0*3600 + 600
$PY vendor/gemma4_swe_kit_tpu/examples/tpu/build_kernel.py --out-dir "$OUT" --kernel-id weense/gemma4-lora-v4-tpu-train --dataset weense/gemma4-lora-v4-data \
  --session-timeout-s 11400 \
  C2_CONFIGS='d:q,o,down@30-59@8k' SMOKE_RANK=32 SMOKE_ALPHA=32 C2_LR=2e-4 C2_SWEEP=off C2_EPOCHS=2 SMOKE_EXPECT_DEVICES=8
sed -i.bak "s/os.environ.get(\"SMOKE_LAUNCHER_GUARD_S\", 8.5 \* 3600)/os.environ.get(\"SMOKE_LAUNCHER_GUARD_S\", ${GUARD_H} * 3600)/" "$OUT/kernel.py"
rm -f "$OUT/kernel.py.bak"
$PY src/lora_v4/check_tpu_kernel.py "$OUT"
