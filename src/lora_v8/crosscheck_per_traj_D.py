# t_3ade79a2: cross-check of data/lora_v8_build/traj_calls.jsonl against t_582015dc results/lora_v8_check/per_traj_D.jsonl (calls_total per trajectory). Run from the repo root: python3 src/lora_v8/crosscheck_per_traj_D.py
import json
mine = {}
for l in open('data/lora_v8_build/traj_calls.jsonl'):
    r = json.loads(l); mine[(r['source'], r['id'])] = r
theirs = [json.loads(l) for l in open('results/lora_v8_check/per_traj_D.jsonl')]
from collections import Counter
print(Counter(t['group'] for t in theirs))
mis = []; missing = []; n = 0
for t in theirs:
    g = t['group']
    cand = [k for k in (('teacher', t['uid']), ('native', t['uid']), ('native_valid', t['uid'])) if k in mine and (g == 'teacher') == (k[0] == 'teacher')]
    if not cand:
        missing.append((g, t['uid'])); continue
    m = mine[cand[0]]; n += 1
    if m['calls_total'] != t['calls_total']:
        mis.append((g, t['uid'], m['calls_total'], t['calls_total']))
print('compared', n, 'missing', len(missing), missing[:5], 'mismatch', len(mis), mis[:10])
# kept flags vs their in_train_windows
bad = 0
for t in theirs:
    if t['group'] == 'teacher':
        m = mine[('teacher', t['uid'])]
        if (m['calls_total'] <= 28) != (m['kept']): bad += 1
print('kept-rule bad', bad)
ths = [t for t in theirs if t['group'] == 'teacher']
print('teacher <=28 theirs', sum(1 for t in ths if t['calls_total'] <= 28), 'edit steps in those', sum(t['n_edit_steps_trained'] for t in ths if t['calls_total'] <= 28))
