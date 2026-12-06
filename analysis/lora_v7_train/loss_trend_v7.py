#!/usr/bin/env python3
"""LoRA v7 학습 손실 추이 (읽기 전용). 사용: python3 loss_trend_v7.py <train_out 폴더>
steps.loss 는 스텝당 값(3162개). 스텝은 창 2개, 에폭당 1581스텝."""
import json
import statistics as st
import sys

d = sys.argv[1].rstrip('/') + '/'
m = json.load(open(d + 'metrics.json'))
S = m['steps']
L, T, G, SS = S['loss'], S['targets'], S['grad_norm'], S['step_s']
n = len(L)
print('n steps', n, 'finite all', all(x == x and abs(x) < 1e9 for x in L))
print('first 10 steps mean', round(st.mean(L[:10]), 4), ' step10 value', L[9])
e1, e2 = L[:1581], L[1581:]
print(f'epoch1 mean {st.mean(e1):.4f} | epoch2 mean {st.mean(e2):.4f}')
# 타깃 토큰 가중 평균
def wmean(a, w):
    return sum(x * y for x, y in zip(a, w)) / sum(w)
print(f'target-weighted: epoch1 {wmean(e1, T[:1581]):.4f} | epoch2 {wmean(e2, T[1581:]):.4f}')
print('first100 mean', round(st.mean(L[:100]), 4), 'last100 mean', round(st.mean(L[-100:]), 4))
print('\n500-step segments (mean loss, weighted mean, grad_norm mean):')
for lo in range(0, n, 500):
    hi = min(lo + 500, n)
    print(f'  {lo:5d}-{hi-1:5d}: {st.mean(L[lo:hi]):.4f}  w={wmean(L[lo:hi], T[lo:hi]):.4f}  gn={st.mean(G[lo:hi]):.3f}')
print('\ngrad_norm: max', max(G), 'median', st.median(G), 'n>5', sum(1 for g in G if g > 5))
print('loss max', max(L), 'at step', L.index(max(L)))
print('step_s median', st.median(SS), 'min', min(SS), 'max', max(SS), 'sum_h', round(sum(SS) / 3600, 3))
print('lr first/peak/last', S['lr'][0], max(S['lr']), S['lr'][-1])
