# (B) human issue->patch pair datasets: counts excluding competition repos, single-file patch ratio, F2P ratio, overlap with C1, valset grep.
# Strict Range reader (src/survey/range_reader.py). Stats only; no rows saved.   usage: pairs_stats.py <key>
import json, os, re, sys, collections
D = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(D + '/../..')
sys.path.insert(0, D)
import rr2 as rr

def P(k): return [f'data/train-{i:05d}-of-{k:05d}.parquet' for i in range(k)]
CARDS = {
 'rebench_v1_test': ('nebius/SWE-rebench', ['data/test-00000-of-00002.parquet', 'data/test-00001-of-00002.parquet'], 'cc-by-4.0'),
 'rebench_v2':      ('nebius/SWE-rebench-V2', ['data/train-00000-of-00001.parquet'], 'cc-by-4.0'),
 'swe_gym':         ('SWE-Gym/SWE-Gym', ['data/train-00000-of-00001.parquet'], 'mit'),
 'swe_gym_raw':     ('SWE-Gym/SWE-Gym-Raw', P(6), None),
 'swe_smith':       ('SWE-bench/SWE-smith', P(11), 'mit'),
 'swebench_train':  ('princeton-nlp/SWE-bench', ['data/train-00000-of-00001.parquet'], None),
 'swebench_extra':  ('nebius/SWE-bench-extra', ['data/train-00000-of-00001.parquet'], 'cc-by-4.0'),
}
COLS = os.environ.get('PS_COLS', 'instance_id,repo,FAIL_TO_PASS,language,license,license_name').split(',')   # patch via 200-row sample (columns too big for 50 MB cap)
SHORTS = ('fastapi', 'rich', 'requests', 'httpx')
def match_short(repo, iid):
    if repo:
        tail = repo.rsplit('/', 1)[-1].lower()
        if tail in SHORTS: return tail
    m = re.search(r'__(fastapi|rich|requests|httpx)(?:-\d+$|\.[0-9a-f]{8}\.)', (iid or '').lower())
    return m.group(1) if m else None
VAL = set()
for f in ('valset_v4', 'valset_v2', 'valset_v3b'):
    for l in open(f'{ROOT}/data/valset/{f}.txt'):
        if l.strip(): VAL.add(l.strip().lower())
C1 = set(l.strip() for f in ('selected_train.txt', 'selected_eval.txt') for l in open(f'{ROOT}/analysis/c1_fix_pairs/{f}') if l.strip())
C1_TRAIN = set(l.strip() for l in open(f'{ROOT}/analysis/c1_fix_pairs/selected_train.txt') if l.strip())

def nfiles(patch):
    return len(re.findall(r'^diff --git ', patch or '', re.M)) or len(set(re.findall(r'^\+\+\+ b/(\S+)', patch or '', re.M)))
def f2p_nonempty(v):
    if v is None: return False
    if isinstance(v, (list, tuple)): return len(v) > 0
    return str(v).strip() not in ('', '[]', 'null', 'None')

key = sys.argv[1]; ds, paths, lic = CARDS[key]
b = rr.Budget('pairs_' + key)
st = collections.Counter(); lic_c = collections.Counter(); lang_c = collections.Counter(); unconf = []; comp_ids = []; val_hits = []; c1_hits = []; c1t_hits = []
iids = set(); missing = set()
for p in paths:
    t, info = rr.plan_file(rr.hf_url(ds, p), p, COLS, b)
    missing |= set(info.get('missing_columns', []))
    if t is None: unconf.append((p, info['status'])); continue
    n = len(t['instance_id']) if 'instance_id' in t else len(next(iter(t.values())))
    for j in range(n):
        iid = t['instance_id'][j] if 'instance_id' in t else None
        repo = t['repo'][j] if 'repo' in t else None
        lang = t['language'][j] if 'language' in t else 'python'   # non-V2 sets are Python-only per their cards/papers
        st['rows'] += 1; lang_c[lang] += 1
        s = match_short(repo, iid)
        if s:
            st['comp_rows'] += 1; comp_ids.append(iid)
            m = re.search(r'-(\d+)$', iid or '')
            if m and f'{s}_{m.group(1)}' in VAL: val_hits.append(iid)
            continue
        if lang != 'python': continue
        st['python_excl_comp'] += 1
        if iid in iids: st['dup_instance_id'] += 1
        iids.add(iid)
        pa = t['patch'][j] if 'patch' in t else None
        if pa is not None:
            st['patch_known'] += 1
            if nfiles(pa) == 1: st['single_file'] += 1
        if 'FAIL_TO_PASS' in t:
            st['f2p_known'] += 1
            if f2p_nonempty(t['FAIL_TO_PASS'][j]): st['f2p_nonempty'] += 1
        for lc in ('license', 'license_name'):
            if lc in t: lic_c[str(t[lc][j])] += 1
        if iid in C1: c1_hits.append(iid)
        if iid in C1_TRAIN: c1t_hits.append(iid)
out = dict(key=key, dataset=ds, hub_license=lic, columns_missing=sorted(missing), unconfirmed=unconf, bytes=b.total,
           counts=dict(st), lang=dict(lang_c.most_common(8)), comp_instance_ids_sample=comp_ids[:15], comp_ids_n=len(comp_ids),
           valset_instance_hits=val_hits, c1_overlap_1000=len(set(c1_hits)), c1_overlap_train793=len(set(c1t_hits)),
           repo_license_top=lic_c.most_common(10))
path = D + '/pairs_stats.json'
allr = json.load(open(path)) if os.path.exists(path) else {}
allr[key] = out; json.dump(allr, open(path, 'w'), indent=1)
print(json.dumps(out)[:2200])
