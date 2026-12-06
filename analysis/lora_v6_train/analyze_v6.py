#!/usr/bin/env python3
"""LoRA v6 TPU 학습 결과 분석 (읽기 전용): 체크포인트 선택 규칙, 손실 추이, 시간.
사용: python3 analyze_v6.py <train_out 폴더> > analyze_v6_out.txt
"""
import json
import statistics as st
import sys

d = sys.argv[1].rstrip('/') + '/'
m = json.load(open(d + 'metrics.json'))
print('top keys:', list(m.keys()))
print('phases:', json.dumps(m.get('phases'))[:800])
print('config:', json.dumps(m.get('config'))[:600])
print('chosen_config:', json.dumps(m.get('chosen_config'))[:300])
print('lora:', json.dumps(m.get('lora'))[:400])
print('sweep:', json.dumps(m.get('sweep'))[:400])
print('compile:', json.dumps(m.get('compile'))[:300])
for k in ['elapsed_s', 'train_s', 'load_s', 'guard_s', 'hbm_limit_gb', 'stopped_by_guard', 'done']:
    print(k, m.get(k))

# 체크포인트별 검증 손실 (전체 자릿수)
print('\n== checkpoints (native val loss, 64 windows, 14085 targets) ==')
cks = m['checkpoints']
for c in cks:
    print(f"{c['name']:18s} step={c.get('step')} windows={c.get('windows')} val_loss={c['val_loss']:.6f} elapsed_h={c.get('elapsed_h'):.3f} bytes={c.get('bytes')} tensors={c.get('tensors')} verify_pass={(c.get('verify') or {}).get('pass')} worst_rel={(c.get('verify') or {}).get('worst_delta_rel_err')}")
base = [c for c in cks if c['name'] == 'ckpt_00000_base'][0]['val_loss']
tr = [c for c in cks if c['name'] != 'ckpt_00000_base']
mn = min(tr, key=lambda c: c['val_loss'])
fin = [c for c in cks if c['name'] == 'ckpt_final'][0]
print(f"\nbase={base:.6f}  trained_min={mn['name']} {mn['val_loss']:.6f}  x1.05={mn['val_loss']*1.05:.6f}  final={fin['val_loss']:.6f}")
print('rule: final<=min*1.05 ->', fin['val_loss'] <= mn['val_loss'] * 1.05, '=> pick', 'ckpt_final' if fin['val_loss'] <= mn['val_loss'] * 1.05 else mn['name'])
thr = 0.19183 * 1.25
print(f"T1 threshold 0.19183*1.25={thr:.6f}; final={fin['val_loss']:.6f} -> {'<=' if fin['val_loss']<=0.2398 else '>'} 0.2398")
print('final/base ratio', fin['val_loss'] / base)
print('all trained ckpts <=0.2398:', all(c['val_loss'] <= 0.2398 for c in tr))

# 학습 손실
steps = m.get('steps')
print('\n== steps type', type(steps), (len(steps) if hasattr(steps, '__len__') else ''))
if isinstance(steps, list) and steps:
    print('first:', json.dumps(steps[0])[:400])
    print('last:', json.dumps(steps[-1])[:400])
    keys = list(steps[0].keys()) if isinstance(steps[0], dict) else None
    print('keys', keys)
    if isinstance(steps[0], dict) and 'loss' in steps[0]:
        L = [(s['step'], s['loss']) for s in steps if s.get('loss') is not None]
        ts = [s.get('t_step') or s.get('dt') or s.get('step_s') for s in steps]
        print('n loss points', len(L))
        print('step10-ish:', L[:5])
        n = len(L)
        half = n // 2
        e1 = [l for s, l in L if s < 1667]
        e2 = [l for s, l in L if s >= 1667]
        print(f'epoch1 mean={st.mean(e1):.4f} (n={len(e1)}) epoch2 mean={st.mean(e2):.4f} (n={len(e2)})')
        print('first50 mean', st.mean([l for _, l in L[:50]]), 'last50 mean', st.mean([l for _, l in L[-50:]]))
        # 500 스텝 구간 평균
        for lo in range(0, 3400, 500):
            seg = [l for s, l in L if lo <= s < lo + 500]
            if seg:
                print(f'  steps {lo:5d}-{lo+499:5d}: mean loss {st.mean(seg):.4f} (n={len(seg)})')
print('\nsummary:', json.dumps(m.get('summary'))[:1500])
print('horizon_updates count', len(m.get('horizon_updates', [])))
print('last horizon update', json.dumps(m.get('horizon_updates', [])[-1])[:400])
print('probe', json.dumps(m.get('probe'))[:500])
print('lora_applied', json.dumps(m.get('lora_applied'))[:300])
