#!/bin/bash
# LoRA v8 tests of kanban t_3ade79a2: swegemma 0.2.11 venv + the pure-python pytest shim (see tests/run_tests.sh). Usage: tests/lora_v8/run_tests.sh -q
# Run 1: the v7 kit_build tests (tests/lora_v7/test_kit_build.py, unchanged) against src/lora_v8/kit_build.py (KIT_BUILD_V7 points them at the v8 file = everything except the filter is still the v7 build) + the v5 alignment tests.
# (deselected in run 1: test_two_small_builds_are_identical_and_native_is_copied hardcodes the UNFILTERED native tail (1,368 windows) and the first 3 sorted teacher episodes are all dropped by the filter; the v8 tests below cover the same facts: layout test, filter-off == v7 render, tests/lora_v8 build_twice_check.sh.)
# Run 2: the v8 filter tests (tests/lora_v8/test_kit_build.py).
set -e
cd "$(dirname "$0")/../.."
SP=.cache/venv_p1/lib/python3.12/site-packages
SH=.cache/pytest_shim
mkdir -p $SH
for p in pytest _pytest pluggy iniconfig pygments py.py; do
  [ -e $SH/$p ] || { [ -e $SP/$p ] && ln -s "$PWD/$SP/$p" $SH/$p || true; }
done
export PYTHONPATH=$PWD/$SH
KIT_BUILD_V7=$PWD/src/lora_v8/kit_build.py .venv_h0211/bin/python -m pytest tests/lora_v5/test_restore.py tests/lora_v7/test_kit_build.py --deselect tests/lora_v7/test_kit_build.py::test_two_small_builds_are_identical_and_native_is_copied "$@"
.venv_h0211/bin/python -m pytest tests/lora_v8/test_kit_build.py "$@"
