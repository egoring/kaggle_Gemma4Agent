#!/bin/bash
# LoRA v8 mutation check: one-line-changed copies of src/lora_v8/kit_build.py (KIT_BUILD_V8) must make tests/lora_v8/test_kit_build.py FAIL (so a green run is not vacuous).
# Mutants live in $TMPDIR only. Exit 0 iff every mutant is detected. Usage: bash tests/lora_v8/mutants.sh
set -u
cd "$(dirname "$0")/../.."
export PYTHONPATH=$PWD/.cache/pytest_shim
T=${TMPDIR:-/tmp}/v8_mutants_$$; mkdir -p "$T"
SRC=src/lora_v8/kit_build.py
K='calls_total or boundary or follows or counts'     # the fast tests (the filter-off rebuild test is slow and not needed here)
bad=0
mut() {  # name, python-regex-old, new
  python3 - "$SRC" "$T/$1.py" "$2" "$3" <<'PY'
import sys
src, dst, old, new = sys.argv[1:5]
s = open(src, encoding="utf-8").read()
assert s.count(old) == 1, (old, s.count(old))
open(dst, "w", encoding="utf-8").write(s.replace(old, new))
PY
  # a mutant copy sits in $T but resolves src/lora_v8 imports through ROOT = parents[2]: give it the real location by copying next to the original
  cp "$T/$1.py" "src/lora_v8/_mut_$1.py"
  KIT_BUILD_V8="$PWD/src/lora_v8/_mut_$1.py" .venv_h0211/bin/python -m pytest tests/lora_v8/test_kit_build.py -q -x -k "$K" > "$T/$1.out" 2>&1; rc=$?
  rm -f "src/lora_v8/_mut_$1.py"
  if [ $rc -ne 0 ]; then echo "DETECTED  $1 (pytest rc=$rc)"; else echo "NOT DETECTED  $1"; bad=1; fi
}
mut le_to_lt        'return n is not None and (max_calls == 0 or n <= max_calls)' 'return n is not None and (max_calls == 0 or n < max_calls)'
mut budget_count    'return sum(1 for m in msgs if m["role"] == "assistant" and m.get("tool_calls"))' 'return sum(1 for m in msgs if m["role"] == "assistant" and m.get("tool_calls") and m["tool_calls"][0]["function"]["name"] not in UNBUDGETED_TOOLS)'
mut off_switch_gone 'return n is not None and (max_calls == 0 or n <= max_calls)' 'return n is not None and n <= (max_calls or 28)'
mut default_limit   'MAX_CALLS = 28   ' 'MAX_CALLS = 40   '
exit $bad
