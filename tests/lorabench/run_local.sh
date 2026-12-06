#!/bin/bash
# lorabench LOCAL(ollama) 모드 (t_3042a301, AGENTS §2 ②): 로컬 gemma4:e4b 로 재생 파이프라인(요청 구성·min_tokens 처리·기록 형식)과 실제 Evaluator 경로를 확인한다.
# 어댑터 부착은 로컬에서 시험할 수 없다(lora_loaded=null). 점수·시간은 §1-2 에 따라 비교 불가.
# 사용: tests/lorabench/run_local.sh <출력 디렉터리> [트레이스 수=1] [트레이스당 최대 스텝=3] [부착 확인 과제(쉼표)=rich_3905]
set -u
cd "$(dirname "$0")/../.."
T=${1:?out dir}
NT=${2:-1}
NS=${3:-3}
TASKS=${4:-rich_3905}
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
env LORABENCH_MODE=ollama LORABENCH_INPUT_ROOT=$R LORABENCH_WORKDIR=$T/work LORABENCH_TMP=$T/tmp LORABENCH_DATA_DIR=$PWD/data/raw \
  LORABENCH_MAKE_ADAPTERS=1 LORABENCH_TRACES=$NT LORABENCH_MAX_STEPS=$NS LORABENCH_ATTACH_TASKS=$TASKS \
  OLLAMA_MODEL=${OLLAMA_MODEL:-gemma4:e4b} OPENAI_BASE_URL=${OPENAI_BASE_URL:-http://localhost:11434/v1} LORABENCH_TOTAL_LIMIT_S=${LIMIT:-3000} \
  ${PYBIN:-.venv_h0211/bin/python} ${KERNEL:-kernels/lorabench/lorabench.py} > "$T/local.log" 2>&1
echo "exit $?" >> "$T/local.log"
echo "$T"
