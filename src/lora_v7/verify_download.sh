#!/bin/bash
# LoRA v7 dataset download check ("0 B archive" guard). Reads only; does NOT call Kaggle, upload or push anything.
#
#   src/lora_v7/verify_download.sh DIR [ZIP]
#
# DIR = folder holding the files that `kaggle datasets download weense/gemma4-lora-v7-data` (unzipped) returned.
# ZIP = (optional) the downloaded archive itself: must be > 0 B and pass `unzip -t`.
# Every expected file must exist, be > 0 B, have the expected byte size and the expected sha256 (values of data/lora_v7_ds, kept in analysis/lora_v7_train/tpu_sha_table.txt;
# check_dataset.py + the 9/9 twice-build table analysis/lora_v7/twice_build_sha.txt pin the same values).
# Exit 0 only if everything matches; otherwise prints each failure and exits 1.
set -u
DIR=${1:?usage: verify_download.sh DIR [ZIP]}
ZIP=${2:-}
EXPECT="manifest.json 29869 458163698dfa642d1934d6dd82bd3f563964b0e700dcd9948055b25be5539f13
think8k_train.jsonl 90200798 f5ce446ff43e64cb8e59cc4a5b02684f5de665cb58a1b79c89d85139523d5a0c
think8k_valid.jsonl 5860224 043f1632d81873f9c5cf400d9c44ceeb31bca8aacaffd7693cd6ad6c87b06a37"
fail=0
if [ -n "$ZIP" ]; then
  if [ ! -f "$ZIP" ]; then
    echo "FAIL zip missing: $ZIP"; fail=1
  else
    zs=$(wc -c < "$ZIP" | tr -d ' ')
    if [ "$zs" -le 0 ]; then echo "FAIL zip is 0 B: $(basename "$ZIP")"; fail=1
    elif unzip -tq "$ZIP" > /dev/null 2>&1; then echo "ok   zip $zs B, unzip -t passes"
    else echo "FAIL zip $zs B but unzip -t fails: $(basename "$ZIP")"; fail=1; fi
  fi
fi
while read -r name size want; do
  f="$DIR/$name"
  if [ ! -f "$f" ]; then echo "FAIL $name missing"; fail=1; continue; fi
  got_size=$(wc -c < "$f" | tr -d ' ')
  got_sha=$(shasum -a 256 "$f" | cut -d' ' -f1)
  if [ "$got_size" -le 0 ]; then echo "FAIL $name is 0 B"; fail=1
  elif [ "$got_size" != "$size" ]; then echo "FAIL $name size $got_size != expected $size"; fail=1
  elif [ "$got_sha" != "$want" ]; then echo "FAIL $name sha256 $got_sha != expected $want"; fail=1
  else echo "ok   $name $got_size B sha256 $got_sha"; fi
done <<< "$EXPECT"
if [ "$fail" = 0 ]; then echo "VERIFY PASS: all 3 files present, non-empty, size and sha256 as expected"; exit 0; fi
echo "VERIFY FAIL"; exit 1
