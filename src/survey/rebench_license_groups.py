#!/usr/bin/env python3
"""SWE-rebench V1 license grouping (MIT / Apache-2.0 / BSD-3 / other) excluding competition repos, and V2 license x language
cross-tab (python only). Strict Range reader; stats only. Writes rebench_license_groups.json."""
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

def group(l):
    return {'MIT License': 'MIT', 'Apache License 2.0': 'Apache-2.0', 'BSD 3-Clause "New" or "Revised" License': 'BSD-3',
            'MIT': 'MIT', 'Apache-2.0': 'Apache-2.0', 'BSD-3-Clause': 'BSD-3'}.get(l, 'other/none')

out = {}
b = rr.Budget('rebench_license_groups_v1')
g = collections.Counter(); gx = collections.Counter(); rows = 0; comp = collections.Counter()
for p in ['data/test-00000-of-00002.parquet', 'data/test-00001-of-00002.parquet']:
    t, info = rr.plan_file(rr.hf_url('nebius/SWE-rebench', p), p, ['instance_id', 'repo', 'license_name'], b)
    for i, r, l in zip(t['instance_id'], t['repo'], t['license_name']):
        rows += 1; g[group(l)] += 1
        s = match_short(r, i)
        if s:
            comp[f'{s} <- {r} | {l}'] += 1
        else:
            gx[group(l)] += 1
out['v1_test'] = {'rows': rows, 'by_group': dict(g), 'excluding_comp_repos': dict(gx), 'comp_matched': dict(comp), 'bytes': b.total}

b = rr.Budget('rebench_license_groups_v2')
p = 'data/train-00000-of-00001.parquet'
t, info = rr.plan_file(rr.hf_url('nebius/SWE-rebench-V2', p), p, ['instance_id', 'repo', 'license', 'language'], b)
cross = collections.Counter(); crossx = collections.Counter(); comp = collections.Counter(); langs = collections.Counter()
for i, r, l, lang in zip(t['instance_id'], t['repo'], t['license'], t['language']):
    langs[lang] += 1
    if lang != 'python': continue
    cross[group(l)] += 1
    s = match_short(r, i)
    if s: comp[f'{s} <- {r} | {l}'] += 1
    else: crossx[group(l)] += 1
out['v2'] = {'rows': len(t['instance_id']), 'python_by_group': dict(cross), 'python_excluding_comp_repos': dict(crossx), 'python_comp_matched': dict(comp), 'bytes': b.total,
             'python_total': langs['python'], 'license_python_other_top': None}
json.dump(out, open(os.path.join(rr.OUT, 'rebench_license_groups.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
