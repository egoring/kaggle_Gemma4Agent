#!/usr/bin/env python3
"""Fetch /statistics (list-length stats of message columns) and /first-rows schema for survey datasets."""
import json, os, urllib.request, urllib.parse, urllib.error, time
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey')
BASE = 'https://datasets-server.huggingface.co'
JOBS = [
 ('Lego-X/SWE-Lego-Real-Data','default','resolved'),
 ('Lego-X/SWE-Lego-Real-Data','default','unresolved'),
 ('Lego-X/SWE-Lego-Synthetic-Data','default','resolved'),
 ('nvidia/SWE-Hero-openhands-trajectories','default','train'),
 ('nebius/SWE-rebench-openhands-trajectories','default','train'),
 ('nebius/SWE-agent-trajectories','default','train'),
 ('togethercomputer/CoderForge-Preview','trajectories','SWE_Rebench'),
 ('togethercomputer/CoderForge-Preview','trajectories','filtered_reward1'),
 ('SWE-Gym/OpenHands-SFT-Trajectories','default','train.success.oss'),
 ('SWE-bench/SWE-smith-trajectories','default','tool'),
 ('nebius/SWE-rebench','default','test'),
 ('nebius/SWE-rebench-V2','default','train'),
]
def get(path, params):
    url = BASE + path + '?' + urllib.parse.urlencode(params)
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'survey'}), timeout=180) as f:
                return f.status, json.loads(f.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, {'error_body': e.read().decode()[:500]}
        except Exception as e:
            last = str(e); time.sleep(3)
    return -1, {'error': last}
for ds, cfg, sp in JOBS:
    tag = f"{ds.replace('/','__')}.{cfg}.{sp}.statistics.json"
    code, r = get('/statistics', {'dataset': ds, 'config': cfg, 'split': sp})
    # retry while the job is still computing
    if code == 500 or (isinstance(r, dict) and r.get('error') and 'retry' in str(r).lower()):
        time.sleep(5)
    json.dump({'http': code, 'resp': r}, open(os.path.join(OUT, tag), 'w'))
    print(ds, cfg, sp, 'http', code, 'size_bytes', os.path.getsize(os.path.join(OUT, tag)))
    if code == 200:
        for c in r.get('statistics', []):
            print('    col', c['column_name'], c['column_type'], c.get('column_statistics', {}).get('nan_count') if isinstance(c.get('column_statistics'), dict) else None)
    else:
        print('    ', str(r)[:300])
