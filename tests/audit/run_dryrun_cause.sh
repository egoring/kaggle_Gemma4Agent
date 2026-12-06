#!/bin/bash
# audit_cause DRYRUN (t_9ad31838): 가짜 /kaggle/input 루트로 S0~끝까지 CPU 에서 돌린다(wheel 설치 없음, 가짜 채점, 과제 2개 x {empty,gold} x {A,B}).
# 샌드박스 덤프·프로브 훅은 진짜 SubprocessManager 로 실행한다(로컬 venv 생성).
# 사용: tests/audit/run_dryrun_cause.sh [출력 디렉터리]   -> 출력 디렉터리 경로를 마지막 줄에 찍는다.
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
mkdir -p "$T"
R=$T/input
WH=$R/datasets/metric/gemma-4-developer-agent-wheelhouse
CP=$R/competitions/gemma-4-developer-agent
mkdir -p "$WH" "$CP"
for i in $(seq 1 31); do : > "$WH/pkg$i-1.0-py3-none-any.whl"; done
: > "$WH/vllm-0.19.1-fake.whl"
: > "$CP/tasks.jsonl"
env AUDIT_DRYRUN=1 AUDIT_DRYRUN_N=2 AUDIT_INPUT_ROOT=$R AUDIT_WORKDIR=$T/work AUDIT_DATA_DIR=$PWD/data/raw \
  .venv/bin/python kernels/audit_cause/audit_cause.py > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
