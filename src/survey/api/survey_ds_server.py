#!/usr/bin/env python3
"""Fetch datasets-server /splits /size /statistics for survey datasets. Saves raw JSON (no rows) to results/external_survey/."""
import json, os, sys, time, urllib.request, urllib.parse

OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey')
BASE = 'https://datasets-server.huggingface.co'
DS = ['Lego-X/SWE-Lego-Real-Data', 'Lego-X/SWE-Lego-Synthetic-Data', 'nvidia/SWE-Hero-openhands-trajectories',
      'nebius/SWE-rebench-openhands-trajectories', 'togethercomputer/CoderForge-Preview', 'nebius/SWE-agent-trajectories',
      'SWE-Gym/OpenHands-SFT-Trajectories', 'SWE-bench/SWE-smith-trajectories', 'nebius/SWE-rebench', 'nebius/SWE-rebench-V2']


def get(path, params):
    url = BASE + path + '?' + urllib.parse.urlencode(params)
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'survey'})
            with urllib.request.urlopen(req, timeout=120) as f:
                return f.status, json.loads(f.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode()[:500]
            return e.code, {'error_body': body}
        except Exception as e:
            err = str(e)
            time.sleep(2)
    return -1, {'error': err}


if __name__ == '__main__':
    for ds in DS:
        tag = ds.replace('/', '__')
        code, sp = get('/splits', {'dataset': ds})
        json.dump({'http': code, 'resp': sp}, open(f'{OUT}/{tag}.splits.json', 'w'), indent=1)
        print(ds, 'splits http', code, [(s['config'], s['split']) for s in sp.get('splits', [])])
        code, sz = get('/size', {'dataset': ds})
        json.dump({'http': code, 'resp': sz}, open(f'{OUT}/{tag}.size.json', 'w'), indent=1)
        if code == 200:
            for s in sz['size'].get('splits', []):
                print('   size', s['config'], s['split'], 'rows', s['num_rows'], 'parquet_MB', round(s['num_bytes_parquet_files'] / 1e6, 1))
        else:
            print('   size http', code, sz)
