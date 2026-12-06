"""V3 summary from results/controls_v3_r1, r2.
Usage: .venv/bin/python analysis/valset_v3_summary.py [--write-valset]

V3a member = classify(...) is None in BOTH rounds (empty FAIL & gold PASS, no harness error) and
resolved identical across rounds for both conditions. Classifier = valset_v1_summary.classify (same as V1/V2).
"""
import argparse, collections, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valset_v1_summary import classify, REPOS, NAMES

ROOT = Path(__file__).resolve().parent.parent


def load(d, cond):
    out = {}
    p = ROOT / d / f'{cond}.jsonl'
    if p.exists():
        for l in p.read_text().splitlines():
            if l.strip():
                r = json.loads(l); assert r['instance_id'] not in out, (d, cond, r['instance_id']); out[r['instance_id']] = r
    return out


def judge(d):
    E, G = load(d, 'empty'), load(d, 'gold')
    return E, G, {i: classify(E[i], G[i]) for i in E if i in G}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--write-valset', action='store_true')
    args = ap.parse_args()
    E1, G1, C1 = judge('results/controls_v3_r1'); E2, G2, C2 = judge('results/controls_v3_r2')
    ids = sorted(E1)
    assert set(ids) == set(G1) == set(E2) == set(G2) and len(ids) == 129, (len(E1), len(G1), len(E2), len(G2))
    repo_of = {i: G1[i]['repo'] for i in ids}
    dis = [(i, c, a[i]['resolved'], b[i]['resolved']) for i in ids for c, a, b in (('empty', E1, E2), ('gold', G1, G2)) if a[i]['resolved'] != b[i]['resolved']]
    exit_dis = [(i, c, a[i]['test_exit_code'], b[i]['test_exit_code']) for i in ids for c, a, b in (('empty', E1, E2), ('gold', G1, G2)) if a[i]['resolved'] == b[i]['resolved'] and a[i]['test_exit_code'] != b[i]['test_exit_code']]
    n_cond = 129 * 2
    print(f'round agreement (resolved) {n_cond - len(dis)}/{n_cond} = {(n_cond - len(dis)) / n_cond:.4f}; resolved-disagreements={len(dis)}')
    for d in dis: print('  RESOLVED-DIFF', d)
    print(f'same resolved but different exit code: {len(exit_dis)}', exit_dis)
    flip = {d[0] for d in dis}
    keep = [i for i in ids if C1[i] is None and C2[i] is None and i not in flip]
    excl = {}
    for i in ids:
        if i in keep: continue
        if i in flip or (C1[i] is None) != (C2[i] is None):
            excl[i] = ('g', 'round disagreement: ' + (', '.join(f'{d[1]} {d[2]}->{d[3]}' for d in dis if d[0] == i) or f'class r1={C1[i]} r2={C2[i]}'))
        else:
            excl[i] = C1[i]
    tot = collections.Counter(repo_of.values()); kc = collections.Counter(repo_of[i] for i in keep); ec = collections.Counter(repo_of[i] for i in excl)
    print('\nV3a: repo | total | keep | excluded | sum ok')
    for r in REPOS: print(f'{r} | {tot[r]} | {kc[r]} | {ec[r]} | {kc[r] + ec[r] == tot[r]}')
    print(f'TOTAL | 129 | {len(keep)} | {len(excl)} | {len(keep) + len(excl) == 129}')
    print('\nexclusion classes (V3a):')
    for k in 'abcdefg':
        m = sorted(i for i, c in excl.items() if c[0] == k)
        print(f"({k}) {NAMES.get(k, 'round disagreement')} | {len(m)} | {dict(collections.Counter(repo_of[i] for i in m))} | " + '; '.join(f'{i}: {excl[i][1]}' for i in m[:3]))
    mods = collections.Counter()
    for i, c in excl.items():
        if c[0] == 'b':
            t = (ROOT / G1[i]['log_path']).read_text(errors='replace')
            ms = set(re.findall(r"No module named '([^']+)'", t))
            mods[', '.join(sorted(ms)) or ('fixture recursion' if 'recursive dependency' in t else 'other import/collection error')] += 1
    print('(b) breakdown:', dict(mods))
    on_startup = sorted(i for i in ids if "unexpected keyword argument 'on_startup'" in (ROOT / G1[i]['log_path']).read_text(errors='replace'))
    print(f'on_startup in r1 gold log: {len(on_startup)} {on_startup}')
    v2 = set((ROOT / 'data/valset/valset_v2.txt').read_text().split())
    k = set(keep)
    print(f'\nV2 kept in V3a: {len(v2 & k)}/{len(v2)}  lost={sorted(v2 - k)}  gained={len(k - v2)}')
    for r in REPOS:
        print(f"  {r}: V2 {sum(repo_of[i] == r for i in v2)} -> V3a {kc[r]}  (V2 members kept {sum(repo_of[i] == r and i in k for i in v2)})")
    for i in sorted(v2 - k): print('  V2-LOST', i, excl.get(i))
    print('  V3a gained:', sorted(k - v2))
    for name, EE, GG in (('r1', E1, G1), ('r2', E2, G2)):
        rs = list(EE.values()) + list(GG.values())
        d = [r['duration_seconds'] for r in rs]; ts = sorted(r['finished_at'] for r in rs)
        print(f'{name}: runs={len(d)} sum={sum(d):.0f}s mean={sum(d)/len(d):.1f}s max={max(d):.1f}s finished {ts[0]} .. {ts[-1]}; harness_errors={sum(r["harness_error"] for r in rs)}')
    print(f'\nV3a n={len(keep)}: ' + ' '.join(keep))
    if args.write_valset:
        p = ROOT / 'data/valset/valset_v3.txt'; p.write_text('\n'.join(keep) + '\n'); print('wrote', p)
    json.dump({'excl': {i: list(c) for i, c in excl.items()}, 'keep': keep, 'on_startup': on_startup}, open(ROOT / '.cache/v3a_state.json', 'w'))


if __name__ == '__main__':
    main()
