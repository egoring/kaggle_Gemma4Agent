#!/bin/bash
# sequential strict-range runs; each card logs to results/external_survey/run_<card>.log
cd "$(dirname "$0")/../.." || exit 1
rm -f results/external_survey/range_bytes.jsonl.bak
for c in lego_real_resolved lego_real_unresolved lego_synth_resolved rebench_filtered rebench_test rebench_v2 openhands coderforge_probe hero; do
  python3 src/survey/run_card.py "$c" > "results/external_survey/run_$c.log" 2>&1
done
echo ALLDONE > results/external_survey/run_done.flag
