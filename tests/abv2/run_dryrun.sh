#!/bin/bash
# abv2 DRYRUN (t_a91556d8): 가짜 /kaggle/input 루트로 S0~끝까지 CPU 에서 돌린다(서버·GPU·wheel 설치 없음, 가짜 TaskResult).
# 사용: tests/abv2/run_dryrun.sh [출력 디렉터리]   -> 출력 디렉터리 경로를 마지막 줄에 찍는다.
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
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
env ABV2_DRYRUN=1 ABV2_INPUT_ROOT=$R ABV2_WORKDIR=$T/work ABV2_DATA_DIR=$PWD/data/raw \
  .venv/bin/python kernels/abv2_v9v10/abv2_v9v10.py > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
