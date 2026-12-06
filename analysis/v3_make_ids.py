import json
from pathlib import Path
ids = {}
for l in open('data/raw/tasks.jsonl'):
    d = json.loads(l); ids.setdefault(d['repo'], []).append(d['instance_id'])
fa = ids['fastapi/fastapi']
ot = [i for r, v in ids.items() if r != 'fastapi/fastapi' for i in v]
Path('.cache/ids_fastapi.txt').write_text('\n'.join(sorted(fa)) + '\n')
Path('.cache/ids_other.txt').write_text('\n'.join(sorted(ot)) + '\n')
print(len(fa), len(ot), {r: len(v) for r, v in ids.items()})
