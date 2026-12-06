#!/bin/bash
# Runs tests/lora_v6/mutants.py in 5 parallel groups (each mutant = one test run, ~30-60 s) and prints the merged result. CPU only, nothing is uploaded.
# Usage: bash tests/lora_v6/mutants_parallel.sh [OUTDIR] | tee analysis/lora_v6/mutants_out.txt
set -u
cd "$(dirname "$0")/../.."
PY=${PY:-.venv_h0211/bin/python}
O=${1:-${TMPDIR:-/tmp}/lora_v6_mut}
mkdir -p "$O"
run() { n=$1; shift; $PY tests/lora_v6/mutants.py "$@" > "$O/g$n.txt" 2>&1; }
run 1 error_steps_trained cjk_not_detected cjk_text_kept_in_history wrapper_not_removed heading_not_removed path_not_replaced sanitize_skipped &
run 2 emptied_not_excluded thought_not_trained_v3_style stop_token_not_trained context_units_retrained error_flag_forced native_once thought_scan_skipped_for_contamination &
run 3 v6:explore_loss_back_on v6:teacher_budget_40 v6:zero_loss_windows_kept v6:empty_patch_episode_is_an_error v6:allowance_not_counted v6:submit_trained v6:write_file_trained v6:top_level_modified_trained &
run 4 v6:test_path_trained v6:write_file_on_patch_file_trained v6:read_file_of_patch_file_selected v6:new_file_edit_trained v6:renamed_or_deleted_file_trained v6:edit_of_unpatched_file_trained &
run 5 v6:call_path_not_normalized v6:patch_file_list_ignored v6:patch_header_a_side_only_read v6:loss_share_native_not_repeated &
wait
cat "$O"/g?.txt | grep -E "CAUGHT|SURVIVED"
total=$(cat "$O"/g?.txt | grep -cE "^[A-Za-z_:0-9]+ +(CAUGHT|SURVIVED)")
caught=$(cat "$O"/g?.txt | grep -cE "^[A-Za-z_:0-9]+ +CAUGHT")
echo
echo "$caught/$total mutants caught (merged from 5 parallel groups; the mutant list is MUTANTS in tests/lora_v6/mutants.py)"
[ "$caught" = "$total" ]
