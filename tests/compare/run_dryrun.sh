#!/bin/bash
# 비교 커널 DRYRUN (t_c2e16052): 가짜 /kaggle/input 루트로 끝까지 CPU 에서 돌린다(서버·GPU·wheel 설치 없음, 가짜 TaskResult).
# 사용: tests/compare/run_dryrun.sh [출력 디렉터리] [TAMPER=1: v18 번들 문자열 변조] [FAKE_ADVANCE_S: 가짜 실행 1건당 가상 시계 전진(초)] [TOTAL_LIMIT_S]
# 마지막 줄에 출력 디렉터리 경로를 찍는다.
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
TAMPER=${2:-0}
ADV=${3:-0}
LIM=${4:-}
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
K=${KERNEL:-kernels/compare_editpath/compare_editpath.py}
if [ "$TAMPER" = "1" ]; then
  # v18 프롬프트에만 있는 문구를 한 글자 바꿔 sha 대조 실패를 유도(서버 단계 전 중단 확인용)
  sed 's/exact existing lines/exact existing lanes/' "$K" > "$T/tampered.py"; K="$T/tampered.py"
fi
env SMOKE_DRYRUN=1 COMPARE_FAKE_ADVANCE_S=$ADV ${LIM:+COMPARE_TOTAL_LIMIT_S=$LIM} SMOKE_INPUT_ROOT=$R SMOKE_WORKDIR=$T/work SMOKE_DATA_DIR=$PWD/data/raw \
  ${PYBIN:-.venv_h0211/bin/python} "$K" > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
