"""Recompute the V2 table, keep list, V1 delta and stability exclusions from jsonl only.
(Logs referenced by log_path are read for failure classification.)
Usage: .venv/bin/python analysis/valset_v2_summary.py [--write-valset] [--stab-ids]

Inputs: results/controls_v2/{empty,gold}.jsonl (final full run, wheels_v2), data/valset/valset_v1.txt,
        results/controls_v2_stab/gold.jsonl (optional; gold re-grade of 10 keep ids picked with random.Random(0)).
Keep (pre-stability) = empty.resolved==False AND gold.resolved==True AND no harness error in either condition.
V2 keep = pre-stability keep minus ids whose stability gold re-run result differs (class (g) unstable).
Exclusion classes a-f are the same as V1 (see valset_v1_summary.py); (g) unstable is new.
"""
import argparse, collections, json, random, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valset_v1_summary import classify, REPOS, NAMES  # same classifier as V1 (logs-based)

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / 'results/controls_v2'
NAMES = dict(NAMES, g='unstable (gold result changed on re-run, seed 0 sample)')


def load(path):
    out = {}
    if not path.exists():
        return out
    for l in path.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            assert r['instance_id'] not in out, f"duplicate {path.name} {r['instance_id']}"
            out[r['instance_id']] = r
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--write-valset', action='store_true')
    ap.add_argument('--stab-ids', action='store_true', help='write data/valset/valset_v2_stab_ids.txt (10 pre-stability keep ids, seed 0)')
    args = ap.parse_args()
    E, G = load(D / 'empty.jsonl'), load(D / 'gold.jsonl')
    S = load(ROOT / 'results/controls_v2_stab/gold.jsonl')
    v1 = set((ROOT / 'data/valset/valset_v1.txt').read_text().split())
    assert set(E) == set(G), 'id sets differ'
    ids = sorted(E)
    print(f'empty.jsonl unique ids={len(E)}  gold.jsonl unique ids={len(G)}  total tasks={len(ids)}')
    pre, excl = [], {}
    for i in ids:
        c = classify(E[i], G[i])
        if c is None: pre.append(i)
        else: excl[i] = c
    if args.stab_ids:
        pick = sorted(random.Random(0).sample(pre, 10))
        p = ROOT / 'data/valset/valset_v2_stab_ids.txt'; p.write_text('\n'.join(pick) + '\n'); print('stab ids ->', p, pick)
    unstable = {}
    for i, s in S.items():
        if i in pre and (s['resolved'] != G[i]['resolved'] or s['test_exit_code'] != G[i]['test_exit_code'] or s['harness_error']):
            unstable[i] = ('g', f"gold run1 resolved={G[i]['resolved']} exit={G[i]['test_exit_code']} / run2 resolved={s['resolved']} exit={s['test_exit_code']}")
    keep = [i for i in pre if i not in unstable]
    excl.update(unstable)
    repo_of = {i: G[i]['repo'] for i in ids}
    tot = collections.Counter(repo_of.values()); kc = collections.Counter(repo_of[i] for i in keep)
    ec = collections.Counter(repo_of[i] for i in excl)
    print(f'\nstability re-run: {len(S)} ids re-graded (gold only), unstable={len(unstable)} {sorted(unstable)}')
    print('\nrepo | total | keep | excluded | keep+excluded==total')
    for r in REPOS:
        print(f'{r} | {tot[r]} | {kc[r]} | {ec[r]} | {kc[r] + ec[r] == tot[r]}')
    print(f'TOTAL | {len(ids)} | {len(keep)} | {len(excl)} | {len(keep) + len(excl) == len(ids) == 129}')
    print('\nexclusion class | count | by repo | rep. ids (evidence)')
    for k in 'abcdefg':
        m = sorted(i for i, c in excl.items() if c[0] == k)
        by = dict(collections.Counter(repo_of[i] for i in m))
        reps = '; '.join(f'{i}: {excl[i][1]}' for i in m[:2])
        print(f'({k}) {NAMES[k]} | {len(m)} | {by} | {reps}')
    mods = collections.Counter()
    for i, c in excl.items():
        if c[0] == 'b':
            t = (ROOT / G[i]['log_path']).read_text(errors='replace')
            ms = set(re.findall(r"No module named '([^']+)'", t))
            mods[', '.join(sorted(ms)) or ('fixture recursion' if 'recursive dependency' in t else 'other import/collection error')] += 1
    print('\n(b) breakdown:', dict(mods))
    print('\nempty PASS ids:', sorted(i for i in ids if E[i]['resolved']))
    k2 = set(keep)
    gained, lost = sorted(k2 - v1), sorted(v1 - k2)
    print(f'\nV1 vs V2: V1 n={len(v1)} V2 n={len(k2)}  gained={len(gained)} lost={len(lost)} kept_from_V1={len(v1 & k2)}')
    print('repo | V1 keep | V2 keep | gained | lost')
    for r in REPOS:
        print(f"{r} | {sum(repo_of.get(i) == r for i in v1)} | {kc[r]} | {sum(repo_of[i] == r for i in gained)} | {sum(repo_of[i] == r for i in lost)}")
    for i in lost:
        print(f'  LOST {i}: {excl[i][0]} {excl[i][1]}')
    ds = [r['duration_seconds'] for r in list(E.values()) + list(G.values())]
    print(f'\nruns={len(ds)} mean={sum(ds)/len(ds):.1f}s max={max(ds):.1f}s sum={sum(ds):.0f}s')
    ts = sorted(r['finished_at'] for r in list(E.values()) + list(G.values()))
    print(f'finished_at first={ts[0]} last={ts[-1]}')
    print(f'\nKEEP n={len(keep)}/129: ' + ' '.join(keep))
    if args.write_valset:
        p = ROOT / 'data/valset/valset_v2.txt'; p.write_text('\n'.join(keep) + '\n'); print('wrote', p)
        print(f"V2 확정: n={len(keep)}/129 (fastapi {kc['fastapi/fastapi']}/67, rich {kc['Textualize/rich']}/48, "
              f"requests {kc['psf/requests']}/13, httpx {kc['encode/httpx']}/1)")


if __name__ == '__main__':
    main()
