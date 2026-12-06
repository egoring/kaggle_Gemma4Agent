# (B) issue-patch pair datasets: hub metadata, file list, README (metadata only)
import requests, json, os
D = os.path.dirname(os.path.abspath(__file__))
os.makedirs(D + '/readme', exist_ok=True)
C = ['nebius/SWE-rebench', 'nebius/SWE-rebench-V2', 'SWE-Gym/SWE-Gym', 'SWE-Gym/SWE-Gym-Raw', 'SWE-bench/SWE-smith', 'princeton-nlp/SWE-bench',
     'nebius/SWE-bench-extra', 'internlm/SWE-Fixer-Train-110K', 'R2E-Gym/R2E-Gym-Subset']
out = {}
for c in C:
    r = requests.get(f'https://huggingface.co/api/datasets/{c}?blobs=true', timeout=60)
    if r.status_code != 200:
        out[c] = {'error': r.status_code}; continue
    j = r.json()
    files = [(s['rfilename'], s.get('size')) for s in j.get('siblings', [])]
    out[c] = {'license': (j.get('cardData') or {}).get('license'), 'files': files[:40], 'nfiles': len(files)}
    rd = requests.get(f'https://huggingface.co/datasets/{c}/raw/main/README.md', timeout=60)
    if rd.status_code == 200:
        open(f'{D}/readme/{c.replace("/", "__")}.README.md', 'w').write(rd.text)
    print(c, out[c]['license'], len(files), [f for f in files if f[0].endswith(('.parquet', '.jsonl', '.json'))][:8])
json.dump(out, open(D + '/pairs_meta.json', 'w'), indent=1)
