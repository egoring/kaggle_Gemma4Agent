"""One-off (t_4c0a5201): move the requests rows of V4 r1/r2 (attempt 1, env without the plugin chain's deps) to
results/controls_v4_requests_attempt1_<rnd>/ so that requests can be re-run with the P5 environment. Other repos untouched."""
import json, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
for rnd in ('r1', 'r2'):
    src = ROOT / f'results/controls_v4_{rnd}'
    dst = ROOT / f'results/controls_v4_requests_attempt1_{rnd}'
    (dst / 'logs').mkdir(parents=True, exist_ok=True)
    for cond in ('empty', 'gold'):
        keep, moved = [], []
        for l in (src / f'{cond}.jsonl').read_text().splitlines():
            (moved if json.loads(l)['instance_id'].startswith('requests_') else keep).append(l)
        (dst / f'{cond}.jsonl').write_text('\n'.join(moved) + '\n')
        (src / f'{cond}.jsonl').write_text('\n'.join(keep) + '\n')
        (dst / 'logs' / cond).mkdir(exist_ok=True)
        for p in (src / 'logs' / cond).glob('requests_*.log'):
            shutil.move(str(p), dst / 'logs' / cond / p.name)
        print(rnd, cond, 'moved', len(moved), 'kept', len(keep))
