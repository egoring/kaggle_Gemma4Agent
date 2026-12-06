# Sample <=200 rows/dataset (10 spread offsets x 20 rows) via datasets-server /rows; compute format/length/contamination stats.
# No raw rows are saved; only aggregate JSON. usage: sample_stats.py <key> [<key>...]
import requests, json, re, sys, os, statistics, time
D = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(D + '/../..')
S = 'https://datasets-server.huggingface.co'
# key: (dataset, config, split, message field, resolved field or None)
CFG = {
 'lego_real_res':  ('Lego-X/SWE-Lego-Real-Data', 'default', 'resolved', 'messages', None),
 'lego_synth_res': ('Lego-X/SWE-Lego-Synthetic-Data', 'default', 'resolved', 'messages', None),
 'nebius_oh':      ('nebius/SWE-rebench-openhands-trajectories', 'default', 'train', 'trajectory', 'resolved'),
 'hero':           ('nvidia/SWE-Hero-openhands-trajectories', 'default', 'train', 'trajectory', None),
 'zero':           ('nvidia/SWE-Zero-openhands-trajectories', 'default', 'train', 'trajectory', None),
 'nemo_swe_v1':    ('nvidia/Nemotron-SWE-v1', 'default', 'r2e_gym', 'messages', None),
 'kwai':           ('Kwai-Klear/SWE-smith-mini_swe_agent_plus-trajectories-66k', 'default', 'train', 'messages', None),
 'kimi':           ('SWE-Factory/DeepSWE-Agent-Kimi-K2-Trajectories-2.8K', 'default', 'train', 'messages', None),
 'r2e_sft':        ('R2E-Gym/R2EGym-SFT-Trajectories', 'default', 'train', 'messages', None),
 'swedev_sft':     ('zai-org/SWE-Dev-train', 'default', 'sft', 'input', None),
 'swedev_rft':     ('zai-org/SWE-Dev-train', 'default', 'rft', 'input', None),
 'gym_sampled':    ('SWE-Gym/OpenHands-Sampled-Trajectories', 'default', 'train.raw', 'messages', 'resolved'),
 'gym_sft':        ('SWE-Gym/OpenHands-SFT-Trajectories', 'default', 'train.success.oss', 'messages', None),
 'smith_tool':     ('SWE-bench/SWE-smith-trajectories', 'default', 'tool', 'messages', 'resolved'),
 'agent_traj':     ('nebius/SWE-agent-trajectories', 'default', 'train', 'trajectory', 'target'),
 'coderforge':     ('togethercomputer/CoderForge-Preview', 'trajectories', 'filtered_reward1', 'messages', 'reward'),
}
COMP_RE = re.compile(r'(fastapi__fastapi|textualize__rich|psf__requests|encode__httpx|tiangolo__fastapi)[-_.](\d+)', re.I)
REPO_RE = re.compile(r'(fastapi/fastapi|textualize/rich|psf/requests|encode/httpx|tiangolo/fastapi|willmcgugan/rich|kennethreitz/requests)', re.I)
VAL = set()
for f in ('valset_v4', 'valset_v2', 'valset_v3b'):
    for l in open(f'{ROOT}/data/valset/{f}.txt'):
        l = l.strip()
        if l: VAL.add(l.lower())
VALNUM = {}
for v in VAL:
    n, num = v.rsplit('_', 1); VALNUM[(n, num)] = v
SHORT = {'fastapi__fastapi': 'fastapi', 'tiangolo__fastapi': 'fastapi', 'textualize__rich': 'rich', 'psf__requests': 'requests', 'encode__httpx': 'httpx'}
TOOLCALL_RE = re.compile(r'<function=([A-Za-z_0-9]+)>')
COMP_REPOS = ('fastapi/fastapi', 'textualize/rich', 'psf/requests', 'encode/httpx')

def get_rows(ds, cfg, split, off, n):
    err = None
    for a in range(4):
        try:
            r = requests.get(f'{S}/rows', params={'dataset': ds, 'config': cfg, 'split': split, 'offset': off, 'length': n}, timeout=180)
            if r.status_code == 200:
                return r.json()
            err = r.text[:200]
        except Exception as e:
            err = repr(e)[:200]
        time.sleep(3 * (a + 1))
    return {'error': err, 'rows': []}

def as_text(c):
    if c is None: return ''
    if isinstance(c, str): return c
    return json.dumps(c, ensure_ascii=False)

def analyze(row, mf, rf):
    msgs = row.get(mf)
    if isinstance(msgs, str):
        try: msgs = json.loads(msgs)
        except Exception: msgs = []
    msgs = msgs or []
    chars = 0; roles = {}; tools = {}; native_calls = 0; texts = []
    for m in msgs:
        role = m.get('role') or m.get('from') or '?'
        roles[role] = roles.get(role, 0) + 1
        t = as_text(m.get('content') if 'content' in m else m.get('text'))
        for tc in (m.get('tool_calls') or []):
            fn = (tc.get('function') or {})
            nm = fn.get('name'); native_calls += 1
            tools[nm] = tools.get(nm, 0) + 1
            t += as_text(fn.get('arguments'))
        if role == 'assistant':
            c = as_text(m.get('content'))
            for nm in TOOLCALL_RE.findall(c):
                tools['<function=%s>' % nm] = tools.get('<function=%s>' % nm, 0) + 1
            if 'mswea_bash_command' in c or '```bash' in c:
                tools['```bash block'] = tools.get('```bash block', 0) + 1
        chars += len(t); texts.append(t)
    blob = '\n'.join(texts)
    comp_pairs = set()
    for mm in COMP_RE.finditer(blob):
        comp_pairs.add((SHORT[mm.group(1).lower()], mm.group(2)))
    val_hits = [VALNUM[(a, b)] for a, b in comp_pairs if (a, b) in VALNUM]
    lb = blob.lower()
    idhits = [v for v in VAL if re.search(r'(?<![a-z0-9])' + re.escape(v) + r'(?!\d)', lb)]
    repohit = sorted(set(m.group(1).lower() for m in REPO_RE.finditer(blob)))
    iid = row.get('instance_id') or ''
    repo = row.get('repo') or ''
    row_comp = None
    mm = COMP_RE.search(iid)
    if mm: row_comp = SHORT[mm.group(1).lower()]
    if repo.lower() in COMP_REPOS: row_comp = repo.split('/')[1].lower()
    tid = row.get('trajectory_id') or ''
    if not row_comp and tid:
        m2 = re.match(r'(.+?)__(.+)-(\d+)', tid)
        if m2 and (m2.group(1) + '/' + m2.group(2)).lower() in COMP_REPOS: row_comp = m2.group(2).lower()
    return dict(n_msgs=len(msgs), chars=chars, roles=roles, tools=tools, native_calls=native_calls,
                resolved=(row.get(rf) if rf else None), val_hits=val_hits, id_hits=idhits, repo_hits=repohit,
                row_comp=row_comp, iid=iid, repo=repo)

def pct(a, q):
    a = sorted(a)
    return a[min(len(a) - 1, int(q * len(a)))] if a else None

def run(key):
    ds, cfg, split, mf, rf = CFG[key]
    first = get_rows(ds, cfg, split, 0, 1)
    total = first.get('num_rows_total')
    if not total:
        return {'key': key, 'error': first.get('error', 'no total')}
    offs = sorted(set(int(i * (total - 20) / 9) if total > 20 else 0 for i in range(10)))
    res = []; trunc = 0; err = None
    for o in offs:
        r = get_rows(ds, cfg, split, o, 20)
        if r.get('error'): err = r['error']
        for it in r.get('rows', []):
            if it.get('truncated_cells'): trunc += 1
            res.append(analyze(it['row'], mf, rf))
    if not res: return {'key': key, 'error': err}
    chars = [x['chars'] for x in res]; tok = [c / 4 for c in chars]
    nm = [x['n_msgs'] for x in res]
    tools = {}
    for x in res:
        for k, v in x['tools'].items(): tools[k] = tools.get(k, 0) + v
    roles = {}
    for x in res:
        for k, v in x['roles'].items(): roles[k] = roles.get(k, 0) + v
    return dict(key=key, dataset=ds, split=split, total_rows=total, sampled=len(res), offsets=offs, truncated_cell_rows=trunc,
               chars_per4_tokens=dict(median=statistics.median(tok), p90=pct(tok, .9), max=max(tok), min=min(tok)),
               frac_le_32k_tokens=sum(t <= 32768 for t in tok) / len(tok), frac_le_16k_tokens=sum(t <= 16384 for t in tok) / len(tok),
               msgs=dict(median=statistics.median(nm), p90=pct(nm, .9)), roles=roles, tool_names=dict(sorted(tools.items(), key=lambda x: -x[1])[:15]),
               native_tool_calls_total=sum(x['native_calls'] for x in res),
               resolved_counts=({str(k): sum(1 for x in res if x['resolved'] == k) for k in set(x['resolved'] for x in res)} if rf else None),
               sample_comp_repo_rows=sum(1 for x in res if x['row_comp']), sample_comp_instances=[x['iid'] for x in res if x['row_comp']][:10],
               grep_valset_pairs_rows=sum(1 for x in res if x['val_hits']), grep_valset_pairs=sorted(set(h for x in res for h in x['val_hits'])),
               grep_valset_idstr_rows=sum(1 for x in res if x['id_hits']), grep_valset_idstr=sorted(set(h for x in res for h in x['id_hits'])),
               grep_comp_repo_name_rows=sum(1 for x in res if x['repo_hits']), grep_comp_repo_names=sorted(set(h for x in res for h in x['repo_hits'])),
               tokenizer='chars/4 (NOT Gemma tokenizer); tools schema stored outside messages not counted', error=err)

if __name__ == '__main__':
    path = D + '/' + os.environ.get('SS_OUT', 'sample_stats.json')
    allr = json.load(open(path)) if os.path.exists(path) else {}
    for k in sys.argv[1:]:
        t0 = time.time()
        allr[k] = run(k); json.dump(allr, open(path, 'w'), indent=1, ensure_ascii=False)
        v = allr[k]
        if 'sampled' not in v:
            print(k, 'ERR', v.get('error')); continue
        print(k, v['sampled'], v['chars_per4_tokens'], 'le32k', v['frac_le_32k_tokens'], v['tool_names'], v['roles'], v['resolved_counts'],
              'comp', v['sample_comp_repo_rows'], 'valpairs', v['grep_valset_pairs_rows'], 'idstr', v['grep_valset_idstr_rows'],
              'repohit', v['grep_comp_repo_name_rows'], 'trunc', v['truncated_cell_rows'], round(time.time() - t0))
