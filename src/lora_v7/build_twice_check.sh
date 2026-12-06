#!/bin/bash
# LoRA v7 D1^7 "two builds, same sha" (card t_1a5485f5). Build A = the real output dirs (data/lora_v7_build, analysis/lora_v7, data/lora_v7_ds);
# build B = a scratch dir ($S, default under $TMPDIR). Prints SAME/DIFFERENT for every output file. Nothing is uploaded. CPU only (~3 min).
# Run: bash src/lora_v7/build_twice_check.sh | tee analysis/lora_v7/twice_build_sha.txt
set -eu
cd "$(dirname "$0")/../.."
S=${S:-${TMPDIR:-/tmp}/lora_v7_twice}
rm -rf "$S"; mkdir -p "$S"
PY=${PY:-.venv_h0211/bin/python}
echo "kit_build.py sha256 $(shasum -a 256 src/lora_v7/kit_build.py | cut -d' ' -f1)"
echo "== build A"; $PY src/lora_v7/kit_build.py all > "$S/buildA.out" 2>&1; head -1 "$S/buildA.out" | cut -c1-300
bash src/lora_v7/make_tpu_dataset.sh > "$S/dsA.out" 2>&1; tail -1 "$S/dsA.out" | cut -c1-200
echo "== build B (different build / analysis / dataset dirs)"
$PY src/lora_v7/kit_build.py all --build-dir "$S/bB" --analysis-dir "$S/aB" > "$S/buildB.out" 2>&1; head -1 "$S/buildB.out" | cut -c1-300
OUT="$S/dsB" RENDER="$S/bB/render_8192" bash src/lora_v7/make_tpu_dataset.sh > "$S/dsB.out" 2>&1; tail -1 "$S/dsB.out" | cut -c1-200
echo "== sha256 A vs B"
bad=0
for f in "data/lora_v7_build/render_8192/train.jsonl:$S/bB/render_8192/train.jsonl" "data/lora_v7_build/render_8192/valid.jsonl:$S/bB/render_8192/valid.jsonl" \
         "analysis/lora_v7/build_report.json:$S/aB/build_report.json" "analysis/lora_v7/instances_train.txt:$S/aB/instances_train.txt" "analysis/lora_v7/trained_steps.tsv:$S/aB/trained_steps.tsv" \
         "data/lora_v7_ds/think8k_train.jsonl:$S/dsB/think8k_train.jsonl" "data/lora_v7_ds/think8k_valid.jsonl:$S/dsB/think8k_valid.jsonl" "data/lora_v7_ds/manifest.json:$S/dsB/manifest.json" \
         "data/lora_v7_ds/dataset-metadata.json:$S/dsB/dataset-metadata.json"; do
  a=${f%%:*}; b=${f##*:}
  sa=$(shasum -a 256 "$a" | cut -d' ' -f1); sb=$(shasum -a 256 "$b" | cut -d' ' -f1)
  if [ "$sa" = "$sb" ]; then r=SAME; else r=DIFFERENT; bad=1; fi
  echo "$r  $sa  $a"
done
[ $bad = 0 ] && echo "== ALL SAME (9/9)" || echo "== DIFFERENCE FOUND"
exit $bad
