#!/bin/bash
# Build a pinned verify kernel for the dummy adapter into $1 and run the DRYRUN into $2 (helper for the tests / manual runs).
set -eu
cd "$(dirname "$0")/../.."
K=$1; T=$2
SHA=$(shasum -a 256 data/lora_dummy/attn/adapter_model.safetensors | cut -d' ' -f1)
python3 src/make_lora_v3_verify_kernel.py --out-dir "$K" --adapter-sha256 "$SHA" > /dev/null
KERNEL=$K/lora_v3_verify.py tests/lora_v3/run_verify_dryrun.sh "$T"
