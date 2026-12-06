"""Cross-check: run harness sample_verification (exit-code only) on 12 tasks (seed 0) and write results/controls_v1/sample_verification.jsonl."""
import json, random, sys
from pathlib import Path
from swegemma.harness.sample_verification import verify_sample_task_airgapped
from swegemma.models import load_tasks

tasks = load_tasks(Path('data/raw/tasks.jsonl'))
by = {}
for t in tasks:
    by.setdefault(t.repo, []).append(t)
rng = random.Random(0)
pick = []
for repo, n in (('fastapi/fastapi', 4), ('Textualize/rich', 4), ('psf/requests', 3), ('encode/httpx', 1)):
    pick += rng.sample(sorted(by[repo], key=lambda t: t.instance_id), n)
out = Path('results/controls_v1/sample_verification.jsonl')
out.write_text('')
for t in pick:
    snap = Path(f'data/raw/snapshots/{t.instance_id}.tgz')
    r = verify_sample_task_airgapped(t, snapshot_path=snap)
    d = r.to_dict()
    d['base_stdout_tail'] = r.base_stdout[-300:]
    d['patch_stdout_tail'] = r.patch_stdout[-300:]
    with out.open('a') as f:
        f.write(json.dumps(d, ensure_ascii=False) + '\n')
    print(t.instance_id, 'base', r.base_exit_code, 'patch', r.patch_exit_code, 'passed', r.passed_criteria, r.error, flush=True)
