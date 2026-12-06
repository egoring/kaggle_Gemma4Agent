#!/usr/bin/env python3
"""Count competition-repo rows per dataset via datasets-server /filter (num_rows_total). Saves raw responses (counts only)."""
import json, os, sys, urllib.request, urllib.parse, urllib.error, time
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey')
BASE = 'https://datasets-server.huggingface.co'
REPOS = ['fastapi/fastapi', 'Textualize/rich', 'psf/requests', 'encode/httpx']
# (dataset, config, split, repo-column)
JOBS = [
 ('Lego-X/SWE-Lego-Real-Data', 'default', 'resolved', 'repo'),
 ('Lego-X/SWE-Lego-Real-Data', 'default', 'unresolved', 'repo'),
 ('Lego-X/SWE-Lego-Synthetic-Data', 'default', 'resolved', 'repo'),
 ('nvidia/SWE-Hero-openhands-trajectories', 'default', 'train', 'repo'),
 ('nebius/SWE-rebench-openhands-trajectories', 'default', 'train', 'repo'),
 ('nebius/SWE-rebench', 'default', 'test', 'repo'),
 ('nebius/SWE-rebench', 'default', 'filtered', 'repo'),
 ('nebius/SWE-rebench-V2', 'default', 'train', 'repo'),
 ('SWE-bench/SWE-smith-trajectories', 'default', 'tool', 'instance_id'),
 ('nebius/SWE-agent-trajectories', 'default', 'train', 'instance_id'),
]
def get(params):
    url = BASE + '/filter?' + urllib.parse.urlencode(params)
    last = None
    for i in range(10):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'survey'}), timeout=180) as f:
                return f.status, json.loads(f.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode()[:300]
            if e.code in (429, 500, 501, 502, 503) or 'loading' in body:
                time.sleep(15 * (i + 1)); last = (e.code, body); continue
            return e.code, {'error_body': body}
        except Exception as ex:
            last = (-1, str(ex)); time.sleep(5)
    return last[0], {'error_body': last[1]}
if __name__ == '__main__':
    path = os.path.join(OUT, 'repo_counts.json')
    res = json.load(open(path)) if os.path.exists(path) else {}
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for ds, cfg, sp, col in JOBS:
        if only and only not in ds: continue
        for repo in REPOS:
            key = f'{ds}|{cfg}|{sp}|{repo}'
            if key in res and res[key].get('http') == 200: continue
            if col == 'repo':
                where = f'"{col}"=\'{repo}\''
            else:  # instance_id prefix style: owner__repo-NNN or owner__repo
                where = f'"{col}" LIKE \'{repo.replace("/", "__")}%\''
            code, r = get({'dataset': ds, 'config': cfg, 'split': sp, 'where': where, 'offset': 0, 'length': 1})
            res[key] = {'http': code, 'where': where, 'num_rows_total': r.get('num_rows_total') if code == 200 else None, 'partial': r.get('partial') if code == 200 else None, 'err': None if code == 200 else r}
            print(key, code, res[key]['num_rows_total'], flush=True)
            json.dump(res, open(path, 'w'), indent=1)
            time.sleep(1)
