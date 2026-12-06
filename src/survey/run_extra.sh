#!/bin/bash
cd "$(dirname "$0")/../.." || exit 1
for c in lego_synth_resolved smith_tool agent_traj; do
  python3 src/survey/run_card.py "$c" > "results/external_survey/run_$c.log" 2>&1
done
echo done > results/external_survey/run_done2.flag
