# (B) 200-row spread sample (10 offsets x 20 rows) via datasets-server /rows: single-file patch ratio and F2P non-empty ratio.
import requests, json, re, sys, os, time
D = os.path.dirname(os.path.abspath(__file__))
S = 'https://datasets-server.huggingface.co'
CFG = {'rebench_v1_test': ('nebius/SWE-rebench', 'default', 'test'), 'rebench_v2': ('nebius/SWE-rebench-V2', 'default', 'train'),
       'swe_gym': ('SWE-Gym/SWE-Gym', 'default', 'train'), 'swe_gym_raw': ('SWE-Gym/SWE-Gym-Raw', 'default', 'train'),
       'swe_smith': ('SWE-bench/SWE-smith', 'default', 'train'), 'swebench_train': ('princeton-nlp/SWE-bench', 'default', 'train'),
       'swebench_extra': ('nebius/SWE-bench-extra', 'default', 'train'), 'swe_fixer': ('internlm/SWE-Fixer-Train-110K', 'default', 'train')}
def nfiles(p): return len(re.findall(r'^diff --git ', p or '', re.M)) or len(set(re.findall(r'^\+\+\+ b/(\S+)', p or '', re.M)))
def nonempty(v):
    if v is None: return False
    if isinstance(v, (list, tuple)): return len(v) > 0
    return str(v).strip() not in ('', '[]', 'null', 'None')
def get(ds, cfg, sp, off, n):
    for a in range(5):
        try:
            r = requests.get(f'{S}/rows', params={'dataset': ds, 'config': cfg, 'split': sp, 'offset': off, 'length': n}, timeout=180)
            if r.status_code == 200: return r.json()
        except Exception: pass
        time.sleep(4 * (a + 1))
    return {'rows': []}
path = D + '/pairs_sample.json'
allr = json.load(open(path)) if os.path.exists(path) else {}
for key in sys.argv[1:]:
    ds, cfg, sp = CFG[key]
    tot = get(ds, cfg, sp, 0, 1).get('num_rows_total') or 0
    offs = sorted(set(int(i * (tot - 20) / 9) for i in range(10))) if tot > 20 else [0]
    rows = []; cols = set()
    for o in offs:
        for it in get(ds, cfg, sp, o, 20).get('rows', []):
            rows.append(it['row']); cols |= set(it['row'].keys())
    st = dict(key=key, total=tot, n=len(rows), cols=sorted(cols))
    pk = 'patch' if 'patch' in cols else None
    if pk:
        known = [r for r in rows if r.get(pk)]
        st['patch_n'] = len(known); st['single_file'] = sum(nfiles(r[pk]) == 1 for r in known)
        st['patch_files_median'] = sorted(nfiles(r[pk]) for r in known)[len(known) // 2] if known else None
    if 'FAIL_TO_PASS' in cols:
        st['f2p_nonempty'] = sum(nonempty(r.get('FAIL_TO_PASS')) for r in rows)
    if 'language' in cols:
        st['lang'] = {l: sum(r.get('language') == l for r in rows) for l in set(r.get('language') for r in rows)}
    allr[key] = st; json.dump(allr, open(path, 'w'), indent=1)
    print(key, {k: v for k, v in st.items() if k != 'cols'}, flush=True)
