#!/usr/bin/env python3
"""LoRA v7 어댑터 키·형상 검사 (읽기 전용, safetensors 헤더만 파싱, 외부 패키지 없음).
기대 키: adapter_config의 target_modules(q_proj,o_proj,down_proj) x 층 30~59 x (lora_A, lora_B) = 180.
기대 형상: data/gemma4_31b_config.json 의 층 유형(전역층 512x32 / 슬라이딩 256x32)에서 계산.
사용: python3 check_adapter_keys.py <adapter_dir> [모델 config json]"""
import hashlib
import json
import math
import re
import struct
import sys

ad = sys.argv[1].rstrip('/')
cfgp = sys.argv[2] if len(sys.argv) > 2 else 'data/gemma4_31b_config.json'
p = ad + '/adapter_model.safetensors'
with open(p, 'rb') as f:
    n = struct.unpack('<Q', f.read(8))[0]
    hdr = json.loads(f.read(n))
meta = hdr.pop('__metadata__', None)
print('metadata:', meta)
keys = sorted(hdr)
print('n tensors', len(keys))
ac = json.load(open(ad + '/adapter_config.json'))
print('adapter_config:', json.dumps(ac, ensure_ascii=False))
dtypes = sorted({hdr[k]['dtype'] for k in keys})
print('dtypes', dtypes)

mc = json.load(open(cfgp))
tc = mc.get('text_config', mc)
print('model cfg: hidden', tc.get('hidden_size'), 'inter', tc.get('intermediate_size'), 'heads', tc.get('num_attention_heads'),
      'head_dim', tc.get('head_dim'), 'global_head_dim', tc.get('global_head_dim'), 'layers', tc.get('num_hidden_layers'))
lt = tc.get('layer_types')
print('layer_types sample', lt[:8] if lt else None, 'n_full', sum(1 for x in lt if 'full' in x) if lt else None)

# 키 이름 패턴 보기
print('first 6 keys', keys[:6])
pat = re.compile(r'layers\.(\d+)\.(self_attn\.q_proj|self_attn\.o_proj|mlp\.down_proj)\.lora_([AB])\.weight$')
layers, mods = set(), set()
unmatched = []
for k in keys:
    mt = pat.search(k)
    if not mt:
        unmatched.append(k)
        continue
    layers.add(int(mt.group(1)))
    mods.add(mt.group(2))
print('layers', min(layers), max(layers), len(layers), 'mods', sorted(mods), 'unmatched', unmatched[:5], len(unmatched))

# 기대 키 집합 (접두사는 실제 키에서 가져온다)
prefix = re.match(r'(.*layers\.)\d+\.', keys[0]).group(1)
exp = set()
for L in range(30, 60):
    for m_ in ('self_attn.q_proj', 'self_attn.o_proj', 'mlp.down_proj'):
        for ab in 'AB':
            exp.add(f'{prefix}{L}.{m_}.lora_{ab}.weight')
got = set(keys)
print('expected', len(exp), 'got', len(got), 'missing', len(exp - got), 'extra', len(got - exp))
if exp - got:
    print(' missing sample', sorted(exp - got)[:5])
if got - exp:
    print(' extra sample', sorted(got - exp)[:5])

# 형상: r=32. q: A [32,5376], B [heads*hd,32]; o: A [32,heads*hd], B [5376,32]; down: A [32,21504], B [5376,32]
H = tc['hidden_size']
I = tc['intermediate_size']
nh = tc['num_attention_heads']
bad = []
for L in range(30, 60):
    full = lt[L].startswith('full') if lt else None
    hd = tc.get('global_head_dim') if full else tc.get('head_dim')
    for m_, ea, eb in (('self_attn.q_proj', [32, H], [nh * hd, 32]),
                       ('self_attn.o_proj', [32, nh * hd], [H, 32]),
                       ('mlp.down_proj', [32, I], [H, 32])):
        for ab, es in (('A', ea), ('B', eb)):
            k = f'{prefix}{L}.{m_}.lora_{ab}.weight'
            if k in hdr and hdr[k]['shape'] != es:
                bad.append((k, hdr[k]['shape'], es))
print('shape mismatches vs model config:', len(bad), bad[:5])
print('total params', sum(math.prod(hdr[k]['shape']) for k in keys))
for fn in ('adapter_model.safetensors', 'adapter_config.json'):
    h = hashlib.sha256(open(ad + '/' + fn, 'rb').read()).hexdigest()
    print(fn, h)
