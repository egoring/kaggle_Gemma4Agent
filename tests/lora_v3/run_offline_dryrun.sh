#!/bin/bash
# 오프라인 DRYRUN (t_bbfa69f0, t_af434184): PIP_NO_INDEX=1 로 인터넷 차단, 설치 단계는 --target 임시 디렉터리.
# t_af434184: 가짜 /kaggle/input 루트($T/input)를 만들어 LORA_V3_INPUT_ROOT 로 주입한다(S0 트리·경로 5종 탐색·휠 30개 가드가 실제로 돈다).
set -u
cd "$(dirname "$0")/../.."
T=${1:-$(mktemp -d)}
mkdir -p "$T"
R=$T/input
WH=$R/datasets/metric/gemma-4-developer-agent-wheelhouse
SV=$R/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2
TR=$R/models/google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2
CP=$R/competitions/gemma-4-developer-agent
mkdir -p "$WH" "$SV" "$TR" "$CP" "$R/datasets/weense"
for i in $(seq 1 31); do : > "$WH/pkg$i-1.0-py3-none-any.whl"; done
: > "$WH/vllm-0.19.1-fake.whl"
echo '{}' > "$SV/config.json"
echo '{}' > "$TR/config.json"
: > "$CP/tasks.jsonl"
[ -e "$R/datasets/weense/gemma4-lora-v3-s1-data" ] || ln -s "${DS:-$PWD/data/lora_v3_upload}" "$R/datasets/weense/gemma4-lora-v3-s1-data"
env LORA_V3_DRYRUN=1 LORA_V3_DATA_DIR=$PWD/data/raw LORA_V3_DATASET_DIR=${DS:-$PWD/data/lora_v3_upload} LORA_V3_INPUT_ROOT=$R \
  LORA_V3_WORKDIR=$T/work LORA_V3_OFFLINE_TARGET=$T/site \
  LORA_V3_TINY_CONFIG_DIR=$PWD/data/lora_p1/tok/train_q4_0_unq \
  PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
  .cache/venv_p1/bin/python kernels/lora_v3_s1/lora_v3_s1.py > "$T/dry.log" 2>&1
echo "exit $?" >> "$T/dry.log"
echo "$T"
