#!/bin/bash
# LoRA v6 tests of kanban t_48660de7: swegemma 0.2.11 venv + the pure-python pytest shim (see tests/run_tests.sh). Usage: tests/lora_v6/run_tests.sh -q
# Runs the v6 kit_build tests and (unchanged, shared restore_thoughts.py) the v5 alignment tests.
set -e
cd "$(dirname "$0")/../.."
SP=.cache/venv_p1/lib/python3.12/site-packages
SH=.cache/pytest_shim
mkdir -p $SH
for p in pytest _pytest pluggy iniconfig pygments py.py; do
  [ -e $SH/$p ] || { [ -e $SP/$p ] && ln -s "$PWD/$SP/$p" $SH/$p || true; }
done
PYTHONPATH=$PWD/$SH exec .venv_h0211/bin/python -m pytest tests/lora_v5/test_restore.py tests/lora_v6/test_kit_build.py "$@"
