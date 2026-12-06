#!/bin/bash
# lorabench DRYRUN (t_3042a301): 서버·GPU·모델 없이 가짜 응답으로 S0~요약까지 CPU 에서 끝까지 돌린다. 가상 시계(요청 시간만큼 앞당김)로 시간 가드를 시험한다.
# 사용: tests/lorabench/run_dryrun.sh <출력 디렉터리> [총 상한 초(기본 10200)]   -> 출력 디렉터리 경로를 마지막 줄에 찍는다.
# 어댑터 2종을 /tmp 쪽에 실제로 만들어(LORABENCH_MAKE_ADAPTERS=1) 번들 어댑터 발견·rank·구조 digest 경로까지 지난다. 속도 값은 가짜(결정적)라 의미 없음.
set -u
cd "$(dirname "$0")/../.."
T=${1:?out dir}
LIMIT=${2:-10200}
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
env LORABENCH_MODE=dryrun LORABENCH_INPUT_ROOT=$R LORABENCH_WORKDIR=$T/work LORABENCH_TMP=$T/tmp LORABENCH_DATA_DIR=$PWD/data/raw \
  LORABENCH_MAKE_ADAPTERS=1 LORABENCH_FAKE_START_S=${FAKE_START_S:-600} LORABENCH_FAKE_MISMATCH=1 LORABENCH_TOTAL_LIMIT_S=$LIMIT \
  ${PYBIN:-.venv_h0211/bin/python} ${KERNEL:-kernels/lorabench/lorabench.py} > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
