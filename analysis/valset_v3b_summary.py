"""V3b = V3a + on_startup fastapi tasks that pass the control in E_fastapi_old in BOTH rounds.
Usage: .venv/bin/python analysis/valset_v3b_summary.py [--write-valset]
Reads results/controls_v3b_old_r{1,2}, configs/valset_v3b_starlette.json, data/valset/valset_v3.txt.
"""
import argparse, collections, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valset_v3_summary import judge

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser(); ap.add_argument('--write-valset', action='store_true'); args = ap.parse_args()
meta = json.loads((ROOT / 'configs/valset_v3b_starlette.json').read_text())
E1, G1, C1 = judge('results/controls_v3b_old_r1'); E2, G2, C2 = judge('results/controls_v3b_old_r2')
ids = sorted(meta)
assert set(ids) == set(E1) == set(G1) == set(E2) == set(G2), 'id sets differ'
dis = [(i, c, a[i]['resolved'], b[i]['resolved']) for i in ids for c, a, b in (('empty', E1, E2), ('gold', G1, G2)) if a[i]['resolved'] != b[i]['resolved']]
n = len(ids) * 2
print(f'E_fastapi_old: {len(ids)} on_startup tasks; round agreement {n - len(dis)}/{n}; disagreements {dis}')
add = [i for i in ids if C1[i] is None and C2[i] is None and not any(d[0] == i for d in dis)]
rest = {i: (C1[i] if C1[i] else C2[i]) for i in ids if i not in add}
v3a = (ROOT / 'data/valset/valset_v3.txt').read_text().split()
assert not set(add) & set(v3a)
print(f'added to V3b: {len(add)} {add}')
print('still excluded:', len(rest))
print('  by class', dict(collections.Counter(c[0] for c in rest.values() if c)))
for i, c in sorted(rest.items()): print(f'  {i} [{meta[i]["starlette"]}] {c}')
byv = collections.defaultdict(lambda: [0, 0])
for i in ids:
    byv[meta[i]['starlette']][0] += 1; byv[meta[i]['starlette']][1] += i in add
print('per starlette version [tasks, added]:', dict(byv))
v3b = sorted(set(v3a) | set(add))
rc = collections.Counter(i.split('_')[0] for i in v3b)
print(f'V3b n={len(v3b)} (fastapi {rc["fastapi"]}, rich {rc["rich"]})')
rs = list(E1.values()) + list(G1.values()) + list(E2.values()) + list(G2.values())
print(f'runs={len(rs)} sum={sum(r["duration_seconds"] for r in rs):.0f}s harness_errors={sum(r["harness_error"] for r in rs)}')
if args.write_valset:
    (ROOT / 'data/valset/valset_v3b.txt').write_text('\n'.join(v3b) + '\n'); print('wrote valset_v3b.txt')
