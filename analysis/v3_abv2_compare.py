"""Prepare abv2 patch dirs (missing patch file -> empty file = empty patch) and compare local V3 grading with Kaggle records.jsonl.
Usage:
  .venv/bin/python analysis/v3_abv2_compare.py prep       # builds .cache/abv2_patches/<bundle>/
  .venv/bin/python analysis/v3_abv2_compare.py compare    # reads results/v3_abv2/<bundle>.jsonl
"""
import json, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path.home() / '.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2'
BUNDLES = ['v9_budgetfit', 'v10_temp10']
recs = [json.loads(l) for l in (SRC / 'records.jsonl').read_text().splitlines() if l.strip()]
v2 = set((ROOT / 'data/valset/valset_v2.txt').read_text().split())
v3 = set((ROOT / 'data/valset/valset_v3.txt').read_text().split())

if sys.argv[1] == 'prep':
    for b in BUNDLES:
        d = ROOT / '.cache/abv2_patches' / b; d.mkdir(parents=True, exist_ok=True)
        n_empty = 0
        for r in recs:
            if r['bundle'] != b: continue
            s = SRC / b / 'patches' / f"{r['instance_id']}.patch"
            t = d / f"{r['instance_id']}.patch"
            if s.exists(): t.write_bytes(s.read_bytes())
            else: t.write_text(''); n_empty += 1
            # records agent_patch_chars vs file size sanity
            if s.exists() and r['agent_patch_chars'] != len(s.read_text(errors='replace')):
                print('size mismatch', b, r['instance_id'], r['agent_patch_chars'], len(s.read_text(errors='replace')))
        print(b, 'files', len(list(d.glob('*.patch'))), 'missing->empty', n_empty)
else:
    tot = agree = 0
    for b in BUNDLES:
        L = {json.loads(l)['instance_id']: json.loads(l) for l in (ROOT / f'results/v3_abv2/{b}.jsonl').read_text().splitlines() if l.strip()}
        K = {r['instance_id']: r for r in recs if r['bundle'] == b}
        assert set(L) == set(K), (b, set(K) ^ set(L))
        rows = []
        for i in sorted(K):
            rows.append((i, K[i]['resolved'], L[i]['resolved'], K[i]['test_exit_code'], L[i]['test_exit_code'], i in v2, i in v3, K[i]['agent_patch_chars'], L[i]['harness_error']))
        def rate(sel):
            s = [r for r in rows if sel(r)]
            return f'{sum(r[1] == r[2] for r in s)}/{len(s)}'
        print(f'== {b}: all {rate(lambda r: True)} | in V2 {rate(lambda r: r[5])} | in V3a {rate(lambda r: r[6])} | kaggle resolved={sum(r[1] for r in rows)} local resolved={sum(r[2] for r in rows)}')
        for r in rows:
            if r[1] != r[2]:
                print(f'  MISMATCH {r[0]} kaggle={r[1]}(exit {r[3]}) local={r[2]}(exit {r[4]}) inV2={r[5]} inV3a={r[6]} patch_chars={r[7]} harness_err={r[8]}')
    # pooled
    print('pooled computed above per bundle')
