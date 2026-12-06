#!/usr/bin/env python3
"""SWE-rebench V1 (test split): license breakdown, and license of rows matching the 4 competition repo names.
Strict Range reader (50MB/file, 500MB/card caps, log -> range_bytes.jsonl). Stats only; writes rebench_v1_license.json."""
import json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import range_reader as rr

SHORTS = ('fastapi', 'rich', 'requests', 'httpx')
def match_short(repo, iid):
    if repo:
        t = repo.rsplit('/', 1)[-1].lower()
        if t in SHORTS: return t
    m = re.search(r'__(fastapi|rich|requests|httpx)-\d+$', (iid or '').lower())
    return m.group(1) if m else None

ds = 'nebius/SWE-rebench'
splits = {'test': ['data/test-00000-of-00002.parquet', 'data/test-00001-of-00002.parquet'], 'filtered': ['data/filtered-00000-of-00001.parquet']}
out = {}
for sp, paths in splits.items():
    b = rr.Budget('rebench_v1_license_' + sp)
    lic = collections.Counter(); comp_lic = collections.Counter(); rows = 0
    for p in paths:
        t, info = rr.plan_file(rr.hf_url(ds, p), p, ['instance_id', 'repo', 'license_name'], b)
        if t is None:
            out[sp] = {'unconfirmed': info['status']}; break
        for i, r, l in zip(t['instance_id'], t['repo'], t['license_name']):
            rows += 1; lic[str(l)] += 1
            s = match_short(r, i)
            if s: comp_lic[f'{s} <- {r} | {l}'] += 1
    else:
        out[sp] = {'rows': rows, 'bytes': b.total, 'license_all': lic.most_common(), 'comp_license': dict(comp_lic)}
json.dump(out, open(os.path.join(rr.OUT, 'rebench_v1_license.json'), 'w'), ensure_ascii=False, indent=1)
for sp, v in out.items():
    print(sp, v.get('rows'), v.get('bytes'), v.get('comp_license'))
    if 'license_all' in v:
        lc = dict(v['license_all'])
        print('  top', v['license_all'][:8], 'n_license_values', len(lc))
