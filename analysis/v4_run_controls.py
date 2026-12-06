"""V4 control runs: for each round, each distinct V4 env folder -> src/control_grade.py (unchanged) on its tasks, {empty,gold}, concurrency 4.
Usage: .venv/bin/python analysis/v4_run_controls.py r1 [r2]
Resumable (control_grade skips recorded pairs)."""
import json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / 'configs/valset_v4_envs.json').read_text())['tasks']
only = [a[5:] for a in sys.argv[1:] if a.startswith('only=')]  # e.g. only=requests_ : restrict to tasks with this id prefix
rounds = [a for a in sys.argv[1:] if not a.startswith('only=')]
by = {}
for iid, v in cfg.items():
    if only and not any(iid.startswith(p) for p in only):
        continue
    by.setdefault(v['wheels_dir'], []).append(iid)
for rnd in rounds:
    out = ROOT / f'results/controls_v4_{rnd}'
    out.mkdir(parents=True, exist_ok=True)
    (out / '_start.txt').write_text(time.strftime('%FT%T'))
    for wd, ids in sorted(by.items()):
        idf = ROOT / f'.cache/ids_v4_{Path(wd).name}.txt'
        idf.write_text('\n'.join(sorted(ids)) + '\n')
        log = ROOT / f'results/controls_v4_{rnd}.{Path(wd).name}.log'
        with open(log, 'w') as f:
            subprocess.run([str(ROOT / '.venv/bin/python'), 'src/control_grade.py', '--ids-file', str(idf), '--wheels-dir', wd,
                            '--out-dir', f'results/controls_v4_{rnd}', '--concurrency', '4'], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
        print(rnd, wd, len(ids), 'done', time.strftime('%T'), flush=True)
    (out / '_end.txt').write_text(time.strftime('%FT%T'))
(ROOT / 'results/controls_v4_done.txt').write_text('ALLDONE\n')
