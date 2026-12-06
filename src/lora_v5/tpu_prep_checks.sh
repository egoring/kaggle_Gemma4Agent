#!/bin/bash
# LoRA v5 TPU push preparation checks (card t_c991d176). LOCAL ONLY: no Kaggle call, no upload, no push, no network.
# Regenerates analysis/lora_v5/tpu_{kernel_diff.txt, dataset_files.txt, dataset_check.json, dataset-metadata.json, kernel_check.json, static_grep.txt, syntax_check.txt, verify_download_selftest.txt}.
#   plus analysis/lora_v5/tpu_mountcheck_check.txt (CPU mount-check kernel: static checks + local PASS/FAIL self-test, review round 1).
#   bash src/lora_v5/tpu_prep_checks.sh        (exit 0 only if every check passes)
set -u
cd "$(dirname "$0")/../.."
PY=${PY:-.venv_h0211/bin/python}
A=analysis/lora_v5; K4=kernels/lora_v4_tpu_train; K5=kernels/lora_v5_tpu_train; DS=data/lora_v5_ds
W=$(mktemp -d "${TPU_PREP_TMP:-${TMPDIR:-/tmp}}/tpu_prep.XXXXXX")
trap 'rm -rf "$W"' EXIT      # scratch holds ~0.6 GB of zip/copies during the self-test
rc=0
note() { echo "== $*"; }

# 1. dataset files table + check_dataset ------------------------------------------------------------------------------
{
  echo "# $DS (uploaded with: kaggle datasets create -p $DS; dataset-metadata.json is read by the CLI as metadata, the 3 data files are the payload)"
  printf "%-24s %12s %8s  %s\n" name bytes lines sha256
  for f in dataset-metadata.json manifest.json think8k_train.jsonl think8k_valid.jsonl; do
    printf "%-24s %12s %8s  %s\n" "$f" "$(wc -c < $DS/$f | tr -d ' ')" "$(wc -l < $DS/$f | tr -d ' ')" "$(shasum -a 256 $DS/$f | cut -d' ' -f1)"
  done
} > $A/tpu_dataset_files.txt
cat $A/tpu_dataset_files.txt
cp $DS/dataset-metadata.json $A/tpu_dataset-metadata.json
$PY src/lora_v5/check_dataset.py $DS > $A/tpu_dataset_check.json || rc=1
note "check_dataset ok=$($PY src/lora_v5/tpu_report.py ok $A/tpu_dataset_check.json)"
# the constants of verify_download.sh must equal the local files
bash src/lora_v5/verify_download.sh $DS > $W/self_local.txt || rc=1

# 2. kernel diff -----------------------------------------------------------------------------------------------------------
diff -r $K4 $K5 > $A/tpu_kernel_diff.txt; [ $? -le 1 ] || rc=1
note "diff -r $K4 $K5: $(grep -c '^[<>]' $A/tpu_kernel_diff.txt) changed lines"
$PY src/lora_v5/check_tpu_kernel.py $K5 $DS > $A/tpu_kernel_check.json || rc=1
note "check_tpu_kernel ok=$($PY src/lora_v5/tpu_report.py ok $A/tpu_kernel_check.json)"

# 3. static grep ---------------------------------------------------------------------------------------------------------------
{
  note "v5 kernel files: every occurrence of the dataset slug (expected: kernel.py DATA_SLUG, kernel-metadata.json dataset_sources)"
  grep -n -o "gemma4-lora-v[0-9]*-data" $K5/kernel.py $K5/kernel-metadata.json
  note "leftover v4 names in the v5 kernel dir (expected 0 lines)"
  grep -n -o -i "lora[-_]v4[-_a-z]*" $K5/kernel.py $K5/kernel-metadata.json || echo "(none)"
  note "kernel.py lines that resolve the data folder (cut at 170 chars)"
  grep -n "DATA_SLUG\|find_one(f\"{INPUT}" $K5/kernel.py | cut -c1-170
  note "embedded trainer (train.py inside kernel.py) lines that name the data files"
  $PY src/lora_v5/tpu_report.py static $A/tpu_kernel_check.json $DS/manifest.json
} > $A/tpu_static_grep.txt
cat $A/tpu_static_grep.txt

# 4. syntax ---------------------------------------------------------------------------------------------------------------------
{
  note "python: $($PY --version 2>&1)"
  cp $K5/kernel.py $W/kernel_v5.py && cmp $K5/kernel.py $W/kernel_v5.py && $PY -m py_compile $W/kernel_v5.py && echo "py_compile kernel.py (byte-identical copy in scratch, so no __pycache__ lands in the kernel dir): OK" || rc=1
  $PY src/lora_v5/tpu_report.py compile $A/tpu_kernel_check.json
  for s in src/lora_v5/make_tpu_dataset.sh src/lora_v5/verify_download.sh src/lora_v5/tpu_prep_checks.sh; do bash -n $s && echo "bash -n $s: OK" || rc=1; done
  cp src/lora_v5/check_tpu_kernel.py $W/check_tpu_kernel.py && $PY -m py_compile $W/check_tpu_kernel.py && echo "py_compile src/lora_v5/check_tpu_kernel.py: OK" || rc=1
  [ -z "$(ls -A $K5 | grep -v -x -e kernel.py -e kernel-metadata.json)" ] && echo "kernel dir holds only kernel.py + kernel-metadata.json: OK ($(ls $K5 | tr '\n' ' '))" || { echo "kernel dir has extra files: $(ls -A $K5)"; rc=1; }
} > $A/tpu_syntax_check.txt
cat $A/tpu_syntax_check.txt

# 5. verify_download.sh self-test (local copies only): positive, 0 B file, missing file, 1 flipped byte, 0 B zip, good zip -------------
{
  note "positive: the local folder"; bash src/lora_v5/verify_download.sh $DS; echo "exit=$?"
  T=$W/neg; mkdir -p $T/zero $T/missing $T/flip $T/zip
  for d in zero missing flip; do for f in manifest.json think8k_train.jsonl think8k_valid.jsonl; do ln -s "$PWD/$DS/$f" $T/$d/$f; done; done
  rm -f $T/zero/think8k_train.jsonl; : > $T/zero/think8k_train.jsonl            # 0 B train file
  rm -f $T/missing/think8k_valid.jsonl                                           # valid file absent
  rm -f $T/flip/manifest.json; cp $DS/manifest.json $T/flip/manifest.json; printf 'X' | dd of=$T/flip/manifest.json bs=1 seek=100 conv=notrunc 2>/dev/null   # same size, 1 byte changed
  note "negative: 0 B train file (expect FAIL)"; bash src/lora_v5/verify_download.sh $T/zero; echo "exit=$?"
  note "negative: valid file missing (expect FAIL)"; bash src/lora_v5/verify_download.sh $T/missing; echo "exit=$?"
  note "negative: manifest.json with 1 byte flipped, same size (expect FAIL)"; bash src/lora_v5/verify_download.sh $T/flip; echo "exit=$?"
  : > $T/zip/empty.zip
  note "negative: 0 B archive (expect FAIL on the zip even though the folder is fine)"; bash src/lora_v5/verify_download.sh $DS $T/zip/empty.zip; echo "exit=$?"
  (cd $DS && zip -q -0 $T/zip/gemma4-lora-v5-data.zip manifest.json think8k_train.jsonl think8k_valid.jsonl)
  note "positive: stored zip of the three files + the local folder"; bash src/lora_v5/verify_download.sh $DS $T/zip/gemma4-lora-v5-data.zip; echo "exit=$?"
  mkdir -p $T/unz && unzip -q $T/zip/gemma4-lora-v5-data.zip -d $T/unz
  note "positive: the zip unzipped into a new folder"; bash src/lora_v5/verify_download.sh $T/unz; echo "exit=$?"
} > $A/tpu_verify_download_selftest.txt 2>&1
cat $A/tpu_verify_download_selftest.txt | grep -E "^==|^exit=|VERIFY|FAIL"
n_pass=$(grep -c "^exit=0" $A/tpu_verify_download_selftest.txt); n_fail=$(grep -c "^exit=1" $A/tpu_verify_download_selftest.txt)
note "verify_download self-test: exit 0 x$n_pass (want 3), exit 1 x$n_fail (want 4)"
[ "$n_pass" = 3 ] && [ "$n_fail" = 4 ] || rc=1
# 6. CPU mount-check kernel (kernels/lora_v5_ds_mountcheck, NOT pushed): static checks + local PASS / tamper FAIL self-test -------------
MC=kernels/lora_v5_ds_mountcheck
{
  note "mount-check kernel files (sha256 are the values of runbook section 1)"
  (cd $MC && shasum -a 256 kernel-metadata.json lora_v5_ds_mountcheck.py)
  note "static checks"
  $PY src/lora_v5/check_mountcheck.py static $MC $K5 $DS || rc=1
  note "self-test: the kernel script run against fake /kaggle/input trees (1 PASS expected, 4 FAIL expected)"
  $PY src/lora_v5/check_mountcheck.py selftest $MC $DS $W/mc || rc=1
  bash -n src/lora_v5/tpu_prep_checks.sh && echo "bash -n tpu_prep_checks.sh: OK"
} > $A/tpu_mountcheck_check.txt 2>&1
grep -E "^==|^FAIL|MOUNTCHECK|^PASS case|^FAIL case" $A/tpu_mountcheck_check.txt
grep -q "MOUNTCHECK STATIC PASS" $A/tpu_mountcheck_check.txt && grep -q "MOUNTCHECK SELFTEST PASS" $A/tpu_mountcheck_check.txt || rc=1

# 7. runbook section 1 holds the real sha256 of every file it names (the runbook is edited by hand, so this catches drift) ------------------
RB=$A/tpu_push_runbook.md; n_rb=0
for f in $DS/manifest.json $DS/think8k_train.jsonl $DS/think8k_valid.jsonl $DS/dataset-metadata.json $K5/kernel.py $K5/kernel-metadata.json $MC/lora_v5_ds_mountcheck.py $MC/kernel-metadata.json; do
  s=$(shasum -a 256 $f | cut -d' ' -f1)
  if grep -q "$s" $RB; then n_rb=$((n_rb+1)); else echo "runbook is missing the sha256 of $f ($s)"; rc=1; fi
done
note "runbook section 1 sha256 rows present: $n_rb/8"

echo "scratch (removed on exit): $W"
[ $rc = 0 ] && echo "ALL LOCAL CHECKS PASS" || echo "SOME CHECK FAILED (rc=$rc)"
exit $rc
