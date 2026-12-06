# Competition-repo x resolved joint counts via the strict Range reader (src/survey/range_reader.py). Stats only, no rows saved.
# usage: joint_counts.py <card>
import json, os, re, sys, collections
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(D + '/../../src/survey'))
import range_reader as rr

CARDS = {
 'openhands': ('nebius/SWE-rebench-openhands-trajectories', ['trajectories.parquet'], ['instance_id', 'repo', 'resolved']),
 'zero': ('nvidia/SWE-Zero-openhands-trajectories', [f'data/train-{i:05d}-of-00064.parquet' for i in range(64)], ['instance_id', 'repo', 'license', 'dataset']),
 'kwai': ('Kwai-Klear/SWE-smith-mini_swe_agent_plus-trajectories-66k', [f'data/train-{i:05d}-of-00047.parquet' for i in range(47)], ['instance_id']),
 'hero': ('nvidia/SWE-Hero-openhands-trajectories', [f'data/train-{i:05d}-of-00014.parquet' for i in range(14)], ['instance_id', 'repo', 'license', 'dataset']),
}
SHORTS = ('fastapi', 'rich', 'requests', 'httpx')
def match_short(repo, iid):
    if repo:
        tail = repo.rsplit('/', 1)[-1].lower()
        if tail in SHORTS: return tail
    m = re.search(r'__(fastapi|rich|requests|httpx)(?:-\d+$|\.[0-9a-f]{8}\.)', (iid or '').lower())
    return m.group(1) if m else None

card = sys.argv[1]
ds, paths, cols = CARDS[card]
b = rr.Budget('joint_' + card)
tot = 0; comp = collections.Counter(); comp_res = collections.Counter(); res = collections.Counter()
comp_names = collections.Counter(); uniq = set(); uniq_res = set(); uniq_comp = set(); unconf = []; lic = collections.Counter(); srcs = collections.Counter()
valnum = {}
for f in ('valset_v4', 'valset_v2', 'valset_v3b'):
    for l in open(os.path.abspath(D + f'/../../data/valset/{f}.txt')):
        l = l.strip()
        if l: valnum[l.lower()] = 1
iids_dummy = None
val_hit = []
for p in paths:
    t, info = rr.plan_file(rr.hf_url(ds, p), p, cols, b)
    if t is None:
        unconf.append((p, info['status'])); continue
    n = len(t['instance_id']); tot += n
    for j in range(n):
        iid = t['instance_id'][j]; repo = t['repo'][j] if 'repo' in t else None
        r = str(t['resolved'][j]) if 'resolved' in t else None
        if r is not None: res[r] += 1
        uniq.add(iid)
        if r == '1': uniq_res.add(iid)
        if 'license' in t: lic[t['license'][j]] += 1
        if 'dataset' in t: srcs[t['dataset'][j]] += 1
        s = match_short(repo, iid)
        if s:
            comp[s] += 1; comp_names[f'{s} <- {repo or iid}'] += 1; uniq_comp.add(iid)
            if r is not None: comp_res[f'{s}|resolved={r}'] += 1
            m = re.search(r'-(\d+)$', iid or '')
            if m and f'{s}_{m.group(1)}' in valnum: val_hit.append(iid)
out = dict(card=card, dataset=ds, rows=tot, files_total=len(paths), unconfirmed=unconf, bytes=b.total, unique_instances=len(uniq), unique_resolved_instances=len(uniq_res),
           resolved=dict(res), comp_rows=dict(comp), comp_by_resolved=dict(comp_res), comp_unique_instances=len(uniq_comp),
           comp_names=dict(comp_names), valset_instance_hits=val_hit, license=lic.most_common(12), source_dataset=dict(srcs))
path = D + '/joint_counts.json'
allr = json.load(open(path)) if os.path.exists(path) else {}
allr[card] = out; json.dump(allr, open(path, 'w'), indent=1)
print(json.dumps(out)[:2500])
