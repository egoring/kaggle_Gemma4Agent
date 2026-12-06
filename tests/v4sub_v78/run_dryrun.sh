#!/bin/bash
# v4sub_v78 kernel DRYRUN (CPU, no server/GPU/model): fake /kaggle/input incl. a fake v78-submit-notebook output holding the REAL submitted zip (symlink, sha is checked for real),
# fake evaluator + virtual clock. Usage: tests/v4sub_v78/run_dryrun.sh [WORKDIR] ; env: KERNEL=path/to/kernel.py (default k1), ZIP=path/to/v78 zip (default the committed one),
# extra V4SUB_FAKE_* knobs pass through. PIP_NO_INDEX=1 keeps the network closed. Prints the work dir; outputs in $T/work, log in $T/dry.log (last line "exit N").
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
mkdir -p "$T"
R=$T/input
WH=$R/datasets/metric/gemma-4-developer-agent-wheelhouse
SV=$R/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2
CP=$R/competitions/gemma-4-developer-agent
SUBK=$R/notebooks/weense/gemma4-agent-submit-v78-lora-v7
mkdir -p "$WH" "$SV" "$CP" "$SUBK"
for i in $(seq 1 31); do : > "$WH/pkg$i-1.0-py3-none-any.whl"; done
echo '{}' > "$SV/config.json"
: > "$CP/tasks.jsonl"
if [ "${NO_ZIP:-0}" != "1" ]; then
  ZIP=${ZIP:-$PWD/submissions/v78_lora_v7.zip}
  ln -sf "$ZIP" "$SUBK/submission.zip"
fi
KERNEL=${KERNEL:-kernels/v4sub_v78_k1/v4sub_v78_k1.py}
env V4SUB_MODE=dryrun V4SUB_INPUT_ROOT=$R V4SUB_WORKDIR=$T/work V4SUB_TMP=$T/tmp V4SUB_DATA_DIR=$CP \
  PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
  .venv_h0211/bin/python "$KERNEL" > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
