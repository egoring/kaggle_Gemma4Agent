"""DIAGNOSTIC ONLY (not part of V4, rule not changed): why do the 7 late requests tasks fail? Hypothesis: httpbin 0.10.1 needs werkzeug<3.1
(`parse_authorization_header`). Build a copy of their V4 folder with werkzeug 2.3.8 + flask 2.3.3 and run {empty,gold} once."""
import json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from control_grade import wheels_key
cfg = json.loads((ROOT / 'configs/valset_v4_envs.json').read_text())['tasks']
ids = ['requests_7309', 'requests_7315', 'requests_7328', 'requests_7427', 'requests_7433', 'requests_7502', 'requests_7505']
src = {ROOT / cfg[i]['wheels_dir'] for i in ids}
assert len(src) == 1, src
src = src.pop()
dst = ROOT / 'data/raw/wheels_v4/_diag_werk23'
dst.mkdir(exist_ok=True)
pool = ROOT / 'data/raw/wheels_v2'
for w in src.glob('*.whl'):
    n = w.name.lower()
    if n.startswith('werkzeug-') or n.startswith('flask-'):
        continue
    if not (dst / w.name).exists():
        os.link(w, dst / w.name)
for n in ('werkzeug-2.3.8-py3-none-any.whl', 'flask-2.3.3-py3-none-any.whl'):
    if not (dst / n).exists():
        os.link(pool / n, dst / n)
print('folder', dst.name, wheels_key(dst))
(ROOT / '.cache/ids_diag_werk23.txt').write_text('\n'.join(ids) + '\n')
subprocess.run([str(ROOT / '.venv/bin/python'), 'src/control_grade.py', '--ids-file', '.cache/ids_diag_werk23.txt', '--wheels-dir', str(dst.relative_to(ROOT)),
                '--out-dir', 'results/diag_v4_requests_werk23', '--concurrency', '4'], cwd=ROOT)
