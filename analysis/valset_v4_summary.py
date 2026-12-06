"""V4 summary: membership (both rounds: empty FAIL & gold PASS, no harness error), agreement, per-repo counts,
V3b retention, exclusion reasons. Usage: .venv/bin/python analysis/valset_v4_summary.py [--write-valset]"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tasks = {}
for l in open(ROOT / 'data/raw/tasks.jsonl'):
    t = json.loads(l); tasks[t['instance_id']] = t['repo']
R = {}
for rnd in ('r1', 'r2'):
    for cond in ('empty', 'gold'):
        p = ROOT / f'results/controls_v4_{rnd}/{cond}.jsonl'
        rows = {}
        for l in p.read_text().splitlines():
            if l.strip():
                j = json.loads(l); rows[j['instance_id']] = j
        R[(rnd, cond)] = rows
        assert len(rows) == 129, (rnd, cond, len(rows))
ids = sorted(tasks)
agree = sum(R[('r1', c)][i]['resolved'] == R[('r2', c)][i]['resolved'] for i in ids for c in ('empty', 'gold'))
exit_agree = sum(R[('r1', c)][i]['test_exit_code'] == R[('r2', c)][i]['test_exit_code'] for i in ids for c in ('empty', 'gold'))
herr = [(r, c, i) for (r, c), rows in R.items() for i, j in rows.items() if j['harness_error']]
split = sorted(i for i in ids if any(R[('r1', c)][i]['resolved'] != R[('r2', c)][i]['resolved'] for c in ('empty', 'gold')))


def ok(rnd, i):
    e, g = R[(rnd, 'empty')][i], R[(rnd, 'gold')][i]
    return (not e['resolved']) and g['resolved'] and not e['harness_error'] and not g['harness_error']


members = [i for i in ids if ok('r1', i) and ok('r2', i)]
v3b = [l.strip() for l in open(ROOT / 'data/valset/valset_v3b.txt') if l.strip()]
v2 = [l.strip() for l in open(ROOT / 'data/valset/valset_v2.txt') if l.strip()]
lost_v3b = [i for i in v3b if i not in members]
new = [i for i in members if i not in v3b]


def reason(i):
    if i in split:
        return 'round-mismatch'
    e1, g1 = R[('r1', 'empty')][i], R[('r1', 'gold')][i]
    if e1['harness_error'] or g1['harness_error']:
        return 'harness-error'
    if e1['resolved']:
        return 'empty-PASS'
    if g1['error'] and 'Required test node' in g1['error']:
        return 'gold-missing-required-node'
    log = (ROOT / f'results/controls_v4_r1/logs/gold/{i}.log').read_text(errors='replace')
    if re.search(r"unexpected keyword argument 'on_startup'", log):
        return 'gold-on_startup'
    if re.search(r'Interrupted: \d+ errors? during collection', log):
        return 'gold-collection-error'
    m = re.search(r'(\d+ failed.*?) in [\d.]+s', log)
    return 'gold-tests-failed: ' + (m.group(1) if m else 'unknown')


by_repo = defaultdict(lambda: [0, 0])
for i in ids:
    by_repo[tasks[i]][1] += 1
    if i in members:
        by_repo[tasks[i]][0] += 1
excl = {i: reason(i) for i in ids if i not in members}
out = {'n_members': len(members), 'by_repo': {k: v for k, v in by_repo.items()}, 'agree_resolved': f'{agree}/{len(ids)*2}',
       'agree_exit': f'{exit_agree}/{len(ids)*2}', 'harness_errors': herr, 'split': split, 'lost_v3b': lost_v3b, 'new_vs_v3b': new,
       'v2_kept': sum(i in members for i in v2), 'v3b_kept': sum(i in members for i in v3b), 'excluded': excl, 'members': members,
       'gold_pass': {r: sum(R[(r, 'gold')][i]['resolved'] for i in ids) for r in ('r1', 'r2')},
       'empty_pass': {r: sum(R[(r, 'empty')][i]['resolved'] for i in ids) for r in ('r1', 'r2')}}
(ROOT / 'results/valset_v4_summary.json').write_text(json.dumps(out, indent=1, ensure_ascii=False))
print('V4 n =', len(members), dict(by_repo))
print('agree resolved', out['agree_resolved'], 'exit', out['agree_exit'], 'harness errors', len(herr), 'split', split)
print('gold pass r1/r2', out['gold_pass'], 'empty pass', out['empty_pass'])
gp = defaultdict(int)
for i in ids:
    gp[tasks[i]] += R[('r1', 'gold')][i]['resolved']
print('gold PASS per repo (r1)', dict(gp))
for rnd in ('r1', 'r2'):
    fin = sorted(j['finished_at'] for c in ('empty', 'gold') for j in R[(rnd, c)].values())
    tot = sum(j['duration_seconds'] for c in ('empty', 'gold') for j in R[(rnd, c)].values())
    print(rnd, 'finished_at first/last', fin[0], fin[-1], 'sum duration s', round(tot), 'max', max(j['duration_seconds'] for c in ('empty', 'gold') for j in R[(rnd, c)].values()))
print('V2 kept', out['v2_kept'], '/', len(v2), ' V3b kept', out['v3b_kept'], '/', len(v3b), ' lost:', lost_v3b)
print('new vs V3b', len(new), new)
print(Counter(excl.values()))
for i, r in sorted(excl.items()):
    print(' ', i, r)
if '--write-valset' in sys.argv:
    (ROOT / 'data/valset/valset_v4.txt').write_text('\n'.join(members) + '\n')
    print('wrote data/valset/valset_v4.txt')
