#!/bin/bash
# LoRA v6 D1' "two builds, same sha" (card t_48660de7). Build A = the real output dirs (data/lora_v6_build, analysis/lora_v6, data/lora_v6_ds);
# build B = a scratch dir ($S, default under $TMPDIR). Prints SAME/DIFFERENT for every output file. Nothing is uploaded. CPU only (~3 min).
# Run: bash src/lora_v6/build_twice_check.sh | tee analysis/lora_v6/twice_build_sha.txt
set -eu
cd "$(dirname "$0")/../.."
S=${S:-${TMPDIR:-/tmp}/lora_v6_twice}
rm -rf "$S"; mkdir -p "$S"
PY=${PY:-.venv_h0211/bin/python}
echo "kit_build.py sha256 $(shasum -a 256 src/lora_v6/kit_build.py | cut -d' ' -f1)"
echo "== build A"; $PY src/lora_v6/kit_build.py all > "$S/buildA.out" 2>&1; head -1 "$S/buildA.out" | cut -c1-300
bash src/lora_v6/make_tpu_dataset.sh > "$S/dsA.out" 2>&1; tail -1 "$S/dsA.out" | cut -c1-200
echo "== build B (different build / analysis / dataset dirs)"
$PY src/lora_v6/kit_build.py all --build-dir "$S/bB" --analysis-dir "$S/aB" > "$S/buildB.out" 2>&1; head -1 "$S/buildB.out" | cut -c1-300
OUT="$S/dsB" RENDER="$S/bB/render_8192" bash src/lora_v6/make_tpu_dataset.sh > "$S/dsB.out" 2>&1; tail -1 "$S/dsB.out" | cut -c1-200
echo "== sha256 A vs B"
bad=0
for f in "data/lora_v6_build/render_8192/train.jsonl:$S/bB/render_8192/train.jsonl" "data/lora_v6_build/render_8192/valid.jsonl:$S/bB/render_8192/valid.jsonl" \
         "analysis/lora_v6/build_report.json:$S/aB/build_report.json" "analysis/lora_v6/instances_train.txt:$S/aB/instances_train.txt" \
         "data/lora_v6_ds/think8k_train.jsonl:$S/dsB/think8k_train.jsonl" "data/lora_v6_ds/think8k_valid.jsonl:$S/dsB/think8k_valid.jsonl" "data/lora_v6_ds/manifest.json:$S/dsB/manifest.json" \
         "data/lora_v6_ds/dataset-metadata.json:$S/dsB/dataset-metadata.json"; do
  a=${f%%:*}; b=${f##*:}
  sa=$(shasum -a 256 "$a" | cut -d' ' -f1); sb=$(shasum -a 256 "$b" | cut -d' ' -f1)
  if [ "$sa" = "$sb" ]; then r=SAME; else r=DIFFERENT; bad=1; fi
  echo "$r  $sa  $a"
done
[ $bad = 0 ] && echo "== ALL SAME (8/8)" || echo "== DIFFERENCE FOUND"
exit $bad
