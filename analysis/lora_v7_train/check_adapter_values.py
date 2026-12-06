#!/usr/bin/env python3
"""어댑터 값 점검(읽기 전용): bf16 비유한값(inf/nan) 개수, B 텐서 전부 0인지, A/B 노름 범위.
numpy 필요(.venv_h0211). 사용: .venv_h0211/bin/python check_adapter_values.py <adapter_dir>"""
import json
import struct
import sys

import numpy as np

p = sys.argv[1].rstrip('/') + '/adapter_model.safetensors'
with open(p, 'rb') as f:
    n = struct.unpack('<Q', f.read(8))[0]
    hdr = json.loads(f.read(n))
    base = 8 + n
    hdr.pop('__metadata__', None)
    nonfinite = 0
    zeroB = 0
    nB = 0
    bn, an = [], []
    for k, v in hdr.items():
        s, e = v['data_offsets']
        f.seek(base + s)
        raw = np.frombuffer(f.read(e - s), dtype=np.uint16)
        # bf16 -> float32 (상위 16비트)
        x = (raw.astype(np.uint32) << 16).view(np.float32)
        nonfinite += int((~np.isfinite(x)).sum())
        nrm = float(np.sqrt((x.astype(np.float64) ** 2).sum()))
        if k.endswith('lora_B.weight'):
            nB += 1
            bn.append(nrm)
            if nrm == 0.0:
                zeroB += 1
        else:
            an.append(nrm)
print('nonfinite values:', nonfinite)
print('B tensors', nB, 'all-zero B', zeroB, 'B norm min/max', min(bn), max(bn))
print('A norm min/max', min(an), max(an))
