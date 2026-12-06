#!/bin/bash
# smoke LOCAL 모드 (t_f3235437 round1): vLLM·GPU 없이 로컬 ollama 별칭(gemma-4-31b-it-qat-w4a16-ct)으로 실제 Evaluator.evaluate_task 실행.
# 사용: tests/smoke/run_local.sh [출력 디렉터리] [과제ID,쉼표구분]   (기본 rich_3676). 기본 PYBIN=.venv_h0211 (swegemma 0.2.11)
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
TASKS=${2:-rich_3676}
mkdir -p "$T"
R=$T/input
WH=$R/datasets/metric/gemma-4-developer-agent-wheelhouse
SV=$R/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2
CP=$R/competitions/gemma-4-developer-agent
mkdir -p "$WH" "$SV" "$CP"
for i in $(seq 1 31); do : > "$WH/pkg$i-1.0-py3-none-any.whl"; done
: > "$WH/vllm-0.19.1-fake.whl"
echo '{}' > "$SV/config.json"
: > "$CP/tasks.jsonl"
env SMOKE_LOCAL_OPENAI=1 SMOKE_LOCAL_TASKS="$TASKS" OPENAI_BASE_URL=http://localhost:11434/v1 SMOKE_INPUT_ROOT=$R SMOKE_WORKDIR=$T/work SMOKE_DATA_DIR=$PWD/data/raw \
  ${PYBIN:-.venv_h0211/bin/python} ${KERNEL:-kernels/smoke_v16_navskill/smoke_v16_navskill.py} > "$T/local.log" 2>&1
echo "exit $?" >> "$T/local.log"
echo "$T"
