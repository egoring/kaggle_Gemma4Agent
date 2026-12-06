#!/bin/bash
# Fetch HF Hub metadata (no data download) into results/external_survey/
cd "$(dirname "$0")/../results/external_survey" || exit 1
for id in Lego-X/SWE-Lego-Real-Data Lego-X/SWE-Lego-Synthetic-Data nvidia/SWE-Hero-openhands-trajectories nebius/SWE-rebench-openhands-trajectories togethercomputer/CoderForge-Preview nebius/SWE-agent-trajectories SWE-Gym/OpenHands-SFT-Trajectories SWE-bench/SWE-smith-trajectories nebius/SWE-rebench nebius/SWE-rebench-V2; do
  f="${id//\//__}.hub.json"
  curl -s "https://huggingface.co/api/datasets/$id" -o "$f"
  echo "== $id $(wc -c < "$f")"
  jq -c '{id,license:.cardData.license,size:.cardData.size_categories,files:([.siblings[]?.rfilename]|.[0:30])}' "$f"
done
