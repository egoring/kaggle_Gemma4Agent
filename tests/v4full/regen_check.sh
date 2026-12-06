#!/bin/bash
# 기존 compare 커널 6개(v20·v22·v23·v24·budget·v28)를 새로 만들어 저장소의 현재 파일과 바이트 비교한다 + v4full 2회 생성 sha 비교 (t_4236d96f).
# 사용: tests/v4full/regen_check.sh      (출력 마지막에 YES/NO 요약)
set -u
cd "$(dirname "$0")/../.."
PY=${PYBIN:-python3}
T=$(mktemp -d)
yes=0
for c in v20 v22 v23 v24 budget v28; do
  mkdir -p "$T/$c"
  $PY src/make_compare2_kernel.py $c "$T/$c" > /dev/null || { echo "$c: GENERATOR FAILED"; continue; }
  d=kernels/compare_$c
  if cmp -s "$T/$c/compare_$c.py" "$d/compare_$c.py" && cmp -s "$T/$c/kernel-metadata.json" "$d/kernel-metadata.json"; then
    echo "$c: YES (py $(shasum -a 256 "$d/compare_$c.py" | cut -c1-12))"; yes=$((yes+1))
  else echo "$c: NO"; fi
done
echo "regen identical: $yes/6"
for n in 1 2; do mkdir -p "$T/f$n"; $PY src/make_compare2_kernel.py v4full "$T/f$n" > /dev/null; done
a=$(shasum -a 256 "$T/f1/v4full_v10.py" | cut -d' ' -f1); b=$(shasum -a 256 "$T/f2/v4full_v10.py" | cut -d' ' -f1)
ma=$(shasum -a 256 "$T/f1/kernel-metadata.json" | cut -d' ' -f1); mb=$(shasum -a 256 "$T/f2/kernel-metadata.json" | cut -d' ' -f1)
echo "v4full py sha gen1=$a"; echo "v4full py sha gen2=$b"; echo "v4full meta sha gen1=$ma gen2=$mb"
if [ "$a" = "$b" ] && [ "$ma" = "$mb" ]; then echo "v4full 2회 동일: YES"; else echo "v4full 2회 동일: NO"; fi
if [ -f kernels/v4full_v10/v4full_v10.py ]; then
  cmp -s "$T/f1/v4full_v10.py" kernels/v4full_v10/v4full_v10.py && cmp -s "$T/f1/kernel-metadata.json" kernels/v4full_v10/kernel-metadata.json && echo "저장소 kernels/v4full_v10 와 일치: YES" || echo "저장소 kernels/v4full_v10 와 일치: NO"
fi
