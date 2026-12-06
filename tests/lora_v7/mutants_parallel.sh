#!/bin/bash
# Runs tests/lora_v7/mutants.py in 6 parallel groups (each mutant = one test run, ~30-90 s) and prints the merged result. CPU only, nothing is uploaded.
# Usage: bash tests/lora_v7/mutants_parallel.sh [OUTDIR] | tee analysis/lora_v7/mutants_out.txt
set -u
cd "$(dirname "$0")/../.."
PY=${PY:-.venv_h0211/bin/python}
O=${1:-${TMPDIR:-/tmp}/lora_v7_mut}
mkdir -p "$O"
run() { n=$1; shift; $PY tests/lora_v7/mutants.py "$@" > "$O/g$n.txt" 2>&1; }
run 1 v7:a_thought_loss_on v7:b_tool_name_loss_on v7:c_teacher_x1 v7:closing_token_loss_on v7:turn_end_loss_on v7:head_args_tail_stop_loss_thought_not v7:v6_shape_thought_call_stop_loss &
run 2 v7:closing_brace_not_trained v7:open_brace_trained v7:no_loss_at_all_on_trained_steps v7:split_token_check_removed v7:teacher_x2 v7:native_x2 v7:train_file_teacher_block_not_repeated &
run 3 v7:share_teacher_not_repeated v7:share_native_repeat_ignored v7:min_share_changed_to_30 v7:steps_range_loosened v7:checkpoint_rule_is_the_v4_v6_rule v7:checkpoint_limit_changed error_steps_trained cjk_not_detected cjk_text_kept_in_history &
run 4 wrapper_not_removed heading_not_removed path_not_replaced sanitize_skipped emptied_not_excluded context_units_retrained error_flag_forced thought_scan_skipped_for_contamination &
run 5 v6:explore_loss_back_on v6:teacher_budget_40 v6:zero_loss_windows_kept v6:empty_patch_episode_is_an_error v6:allowance_not_counted v6:submit_trained v6:write_file_trained v6:top_level_modified_trained &
run 6 v6:test_path_trained v6:write_file_on_patch_file_trained v6:read_file_of_patch_file_selected v6:new_file_edit_trained v6:renamed_or_deleted_file_trained v6:edit_of_unpatched_file_trained v6:call_path_not_normalized v6:patch_file_list_ignored v6:patch_header_a_side_only_read &
wait
cat "$O"/g?.txt | grep -E "CAUGHT|SURVIVED"
total=$(cat "$O"/g?.txt | grep -cE "^[A-Za-z_:0-9.]+ +(CAUGHT|SURVIVED)")
caught=$(cat "$O"/g?.txt | grep -cE "^[A-Za-z_:0-9.]+ +CAUGHT")
echo
echo "$caught/$total mutants caught (merged from 6 parallel groups; the mutant list is MUTANTS in tests/lora_v7/mutants.py)"
[ "$caught" = "$total" ]
