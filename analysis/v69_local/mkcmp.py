# v55 렌더 확인용 비교 커널 생성: 번들 1개(v36 또는 v55) x 과제 목록(기본 actbatch 11개) — 로컬 전용, 번들·kernels/ 는 건드리지 않는다.
# 사용: python3 mkcmp.py <번들이름> <출력 폴더> [TASK_ID,TASK_ID...]
import sys, hashlib, re
sys.path.insert(0, '~/kaggle/gemma4-agent/src')
import make_compare2_kernel as m
from pathlib import Path
name = sys.argv[1]
cfg = dict(m.CONFIGS['actbatch'])
cfg['bundles'] = [(name, hashlib.sha256(open(f'~/kaggle/gemma4-agent/submissions/{name}.zip', 'rb').read()).hexdigest())]
src, meta, tasks = m.build(cfg)
if len(sys.argv) > 3:
    ids = sys.argv[3].split(',')
    src, n = re.subn(r'^TASK_IDS = \[.*?\]', 'TASK_IDS = ' + repr(ids), src, count=1, flags=re.M)
    assert n == 1
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
(out / 'compare_actbatch.py').write_text(src, encoding='utf-8')
print('ok', name, len(src))
