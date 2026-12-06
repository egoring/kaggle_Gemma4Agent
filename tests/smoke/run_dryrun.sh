#!/bin/bash
# smoke DRYRUN (t_f3235437): 가짜 /kaggle/input 루트로 끝까지 CPU 에서 돌린다(서버·GPU·wheel 설치 없음, 가짜 TaskResult).
# 사용: tests/smoke/run_dryrun.sh [출력 디렉터리] [sha 변조=1]  -> 출력 디렉터리 경로를 마지막 줄에 찍는다.
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
TAMPER=${2:-0}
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
K=${KERNEL:-kernels/smoke_v16_navskill/smoke_v16_navskill.py}
if [ "$TAMPER" = "1" ]; then
  # 내장 번들 내용을 한 글자 바꿔 sha 대조 실패를 유도(서버 단계 전 중단 확인용)
  sed 's/Workflow/Workflaw/' "$K" > "$T/tampered.py"; K="$T/tampered.py"
fi
env SMOKE_DRYRUN=1 SMOKE_INPUT_ROOT=$R SMOKE_WORKDIR=$T/work SMOKE_DATA_DIR=$PWD/data/raw \
  ${PYBIN:-.venv_h0211/bin/python} "$K" > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
