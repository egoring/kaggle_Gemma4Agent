#!/bin/bash
# P1 테스트 실행기: .venv(transformers 5.18.0 = trace_to_sft 파서가 있는 환경)에서 pytest 를 돌린다.
# .venv 에는 pytest 가 없고 설치는 막혀 있어서, P1 venv 의 순수 파이썬 pytest 패키지만 심볼릭 링크한 폴더를 PYTHONPATH 에 둔다.
set -e
cd "$(dirname "$0")/.."
SP=.cache/venv_p1/lib/python3.12/site-packages
SH=.cache/pytest_shim
mkdir -p $SH
for p in pytest _pytest pluggy iniconfig pygments py.py; do
  [ -e $SH/$p ] || { [ -e $SP/$p ] && ln -s "$PWD/$SP/$p" $SH/$p || true; }
done
PYTHONPATH=$PWD/$SH exec .venv/bin/python -m pytest "$@"
