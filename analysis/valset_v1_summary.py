"""Recompute the V1 table and keep list from results/controls_v1/{empty,gold}.jsonl only.
(Logs referenced by log_path are read for failure classification.)  Usage: .venv/bin/python analysis/valset_v1_summary.py [--write-valset]

Keep = empty.resolved==False AND gold.resolved==True AND no harness error in either condition.
Exclusion class (priority order, one per task):
  (e) harness error/timeout   harness_error flag, exit -1, or error starts with 'Evaluation error'/'Snapshot'/'Timeout'
  (b) gold FAIL install/import  log has ModuleNotFoundError | ImportError | 'error during collection' |
                                'recursive dependency involving fixture' | 'fixture ... not found'
  (c) gold FAIL JUnit           gold exit 0 but resolved False (error text from _validate_junit_xml)
  (a) gold FAIL test failure    log has 'FAILED' or ' failed' (and none of the (b) markers)
  (f) other gold FAIL
  (d) empty PASS                gold PASS but empty patch also passes
"""
import argparse, collections, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOS = ['fastapi/fastapi', 'Textualize/rich', 'psf/requests', 'encode/httpx']
B_MARKERS = ['ModuleNotFoundError', 'ImportError', 'error during collection', 'errors during collection',
             'recursive dependency involving fixture']
NAMES = {'a': 'gold FAIL - test failure', 'b': 'gold FAIL - install/import/fixture error',
         'c': 'gold FAIL - JUnit validation failure (exit 0)', 'd': 'empty PASS',
         'e': 'harness error/timeout', 'f': 'other'}


def load(cond):
    out = {}
    for l in (ROOT / 'results/controls_v1' / f'{cond}.jsonl').read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            assert r['instance_id'] not in out, f"duplicate {cond} {r['instance_id']}"
            out[r['instance_id']] = r
    return out


def log_text(r):
    p = ROOT / r['log_path']
    return p.read_text(errors='replace') if p.exists() else ''


def is_harness_err(r):
    e = r.get('error') or ''
    return bool(r.get('harness_error')) or r['test_exit_code'] == -1 or e.startswith(('Evaluation error', 'Snapshot', 'Timeout'))


def classify(e, g):
    """returns (class letter, evidence string) or None if kept"""
    if is_harness_err(e) or is_harness_err(g):
        r = g if is_harness_err(g) else e
        return 'e', (r.get('error') or f"exit {r['test_exit_code']}")[:100]
    if not g['resolved']:
        t = log_text(g)
        if g['test_exit_code'] == 0:
            return 'c', (g.get('error') or '')[:100]
        for m in B_MARKERS:
            if m in t:
                ev = next((ln.strip() for ln in t.splitlines() if m in ln or ln.startswith('E   ') and 'fixture' in ln), m)
                return 'b', ev[:100]
        m = re.search(r'^(\d+ failed.*)$', t, re.M) or re.search(r'^(FAILED .*)$', t, re.M)
        if m:
            return 'a', m.group(1)[:100]
        return 'f', f"exit {g['test_exit_code']}"
    if e['resolved']:
        return 'd', f"empty patch also exit {e['test_exit_code']} resolved"
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--write-valset', action='store_true')
    args = ap.parse_args()
    E, G = load('empty'), load('gold')
    assert set(E) == set(G), 'id sets differ'
    ids = sorted(E)
    print(f'empty.jsonl unique ids={len(E)}  gold.jsonl unique ids={len(G)}  total tasks={len(ids)}')
    keep, excl = [], {}
    for i in ids:
        c = classify(E[i], G[i])
        if c is None: keep.append(i)
        else: excl[i] = c
    repo_of = {i: G[i]['repo'] for i in ids}
    tot = collections.Counter(repo_of.values()); kc = collections.Counter(repo_of[i] for i in keep)
    ec = collections.Counter(repo_of[i] for i in excl)
    print('\nrepo | total | keep | excluded | keep+excluded==total')
    for r in REPOS:
        print(f'{r} | {tot[r]} | {kc[r]} | {ec[r]} | {kc[r] + ec[r] == tot[r]}')
    print(f'TOTAL | {len(ids)} | {len(keep)} | {len(excl)} | {len(keep) + len(excl) == len(ids) == 129}')
    print('\nexclusion class | count | by repo | rep. ids (evidence)')
    for k in 'abcdef':
        m = sorted(i for i, c in excl.items() if c[0] == k)
        by = dict(collections.Counter(repo_of[i] for i in m))
        reps = '; '.join(f'{i}: {excl[i][1]}' for i in m[:2])
        print(f'({k}) {NAMES[k]} | {len(m)} | {by} | {reps}')
    # (b) breakdown by missing module
    mods = collections.Counter()
    for i, c in excl.items():
        if c[0] == 'b':
            ms = set(re.findall(r"No module named '([^']+)'", log_text(G[i])))
            mods[', '.join(sorted(ms)) or ('fixture recursion' if 'recursive dependency' in log_text(G[i]) else 'other import/collection error')] += 1
    print('\n(b) breakdown:', dict(mods))
    print('\nempty PASS ids (any gold outcome):', sorted(i for i in ids if E[i]['resolved']))
    print(f'\nKEEP n={len(keep)}/129: ' + ' '.join(keep))
    if args.write_valset:
        p = ROOT / 'data/valset/valset_v1.txt'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(keep) + '\n'); print('wrote', p)
        print(f"V1 확정: n={len(keep)}/129 (fastapi {kc['fastapi/fastapi']}/67, rich {kc['Textualize/rich']}/48, "
              f"requests {kc['psf/requests']}/13, httpx {kc['encode/httpx']}/1), 플랫폼 linux/amd64.")
    ds = [r['duration_seconds'] for r in list(E.values()) + list(G.values())]
    print(f'\nruns={len(ds)} mean={sum(ds)/len(ds):.1f}s max={max(ds):.1f}s')


if __name__ == '__main__':
    main()
