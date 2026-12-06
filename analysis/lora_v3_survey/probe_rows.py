# Probe datasets-server splits + one row's structure (keys, types, truncated) for each candidate
import requests, json, sys
DS = sys.argv[1:]
S = 'https://datasets-server.huggingface.co'
def short(o, d=0):
    if isinstance(o, dict): return {k: short(v, d+1) for k, v in list(o.items())[:14]}
    if isinstance(o, list): return [short(x, d+1) for x in o[:2]] + (['...%d' % len(o)] if len(o) > 2 else [])
    if isinstance(o, str): return o[:80] + ('…' if len(o) > 80 else '')
    return o
for ds in DS:
    print('=====', ds)
    try:
        sp = requests.get(f'{S}/splits', params={'dataset': ds}, timeout=60).json()
        print('splits', [(s['config'], s['split']) for s in sp.get('splits', [])][:10], sp.get('error', ''))
        s0 = sp['splits'][0]
        r = requests.get(f'{S}/rows', params={'dataset': ds, 'config': s0['config'], 'split': s0['split'], 'offset': 0, 'length': 1}, timeout=120).json()
        print('num_rows_total', r.get('num_rows_total'), r.get('error', ''))
        row = r['rows'][0]['row']
        print(json.dumps(short(row), ensure_ascii=False)[:1800])
    except Exception as e:
        print('ERR', repr(e)[:300])
