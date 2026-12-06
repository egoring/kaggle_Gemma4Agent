#!/bin/bash
# 비교 커널 LOCAL 모드 (t_c2e16052): vLLM·GPU 없이 로컬 ollama 별칭(gemma-4-31b-it-qat-w4a16-ct = gemma4:e4b)으로 실제 Evaluator.evaluate_task 실행. §1-2 비교 불가.
# 사용: tests/compare/run_local.sh [출력 디렉터리] [과제ID,쉼표구분]   (기본 rich_3006)
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
TASKS=${2:-rich_3006}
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
env SMOKE_LOCAL_OPENAI=1 SMOKE_LOCAL_TASKS="$TASKS" OPENAI_BASE_URL=${OPENAI_BASE_URL:-http://localhost:11434/v1} SMOKE_INPUT_ROOT=$R SMOKE_WORKDIR=$T/work SMOKE_DATA_DIR=$PWD/data/raw \
  ${PYBIN:-.venv_h0211/bin/python} ${KERNEL:-kernels/compare_editpath/compare_editpath.py} > "$T/local.log" 2>&1
echo "exit $?" >> "$T/local.log"
echo "$T"
