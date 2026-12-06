#!/bin/bash
# LoRA v5 verify kernel + verdict tests of kanban t_80d29f36: swegemma 0.2.11 venv + the pure-python pytest shim (see tests/run_tests.sh). Usage: tests/lora_v5_verify/run_tests.sh -q
set -e
cd "$(dirname "$0")/../.."
SP=.cache/venv_p1/lib/python3.12/site-packages
SH=.cache/pytest_shim
mkdir -p $SH
for p in pytest _pytest pluggy iniconfig pygments py.py; do
  [ -e $SH/$p ] || { [ -e $SP/$p ] && ln -s "$PWD/$SP/$p" $SH/$p || true; }
done
PYTHONPATH=$PWD/$SH exec .venv_h0211/bin/python -m pytest tests/lora_v5_verify/test_lora_v5_verify.py "$@"
