#!/bin/bash
# Fetch dataset card READMEs (small text) into results/external_survey/readme/
cd "$(dirname "$0")/../results/external_survey" || exit 1
mkdir -p readme
for id in Lego-X/SWE-Lego-Real-Data Lego-X/SWE-Lego-Synthetic-Data nvidia/SWE-Hero-openhands-trajectories nebius/SWE-rebench-openhands-trajectories togethercomputer/CoderForge-Preview nebius/SWE-agent-trajectories SWE-Gym/OpenHands-SFT-Trajectories SWE-bench/SWE-smith-trajectories nebius/SWE-rebench nebius/SWE-rebench-V2; do
  f="readme/${id//\//__}.README.md"
  code=$(curl -s -L -o "$f" -w "%{http_code}" "https://huggingface.co/datasets/$id/raw/main/README.md")
  echo "$id http=$code bytes=$(wc -c < "$f")"
done
for id in nebius/SWE-rebench-openhands-trajectories nebius/SWE-rebench-V2; do
  f="readme/${id//\//__}.LICENSE"
  curl -s -L -o "$f" "https://huggingface.co/datasets/$id/raw/main/LICENSE"
  echo "$id LICENSE bytes=$(wc -c < "$f")"
done
