"""V3 agent-patch grader: each patch file is graded with verify_task in its repo's V3 environment.

Usage:
  .venv/bin/python src/grade_patches_v3.py --patches-dir <dir> --out <jsonl> [--concurrency 4]

Patch file name: <instance_id>.patch (an empty file = empty patch). Envs: configs/valset_v3_envs.yaml.
Harness code is NOT modified; grade_one()/wheels_key() come from src/control_grade.py.
Resumable: instance_ids already in --out are skipped. Output per line:
  instance_id, repo, env, wheels_key, resolved, test_exit_code, duration_seconds, harness_error, error, patch_chars
"""
from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control_grade as cg  # noqa: E402
from swegemma.config import EvalConfig  # noqa: E402
from swegemma.evaluate import Evaluator  # noqa: E402
from swegemma.models import load_tasks, setup_gemma_model_registry  # noqa: E402

ROOT = cg.ROOT


async def main_async(args) -> int:
    envs = yaml.safe_load((ROOT / args.envs).read_text())
    tasks = {t.instance_id: t for t in load_tasks(ROOT / 'data/raw/tasks.jsonl')}
    pdir = Path(args.patches_dir).expanduser()
    patches = {p.stem: p for p in sorted(pdir.glob('*.patch'))}
    unknown = sorted(set(patches) - set(tasks))
    if unknown:
        print('unknown instance ids:', unknown); return 2
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = cg.read_done(out)
    log_dir = out.with_suffix('.logs'); log_dir.mkdir(exist_ok=True)
    # group by env (wheels dir); tempfile.tempdir is process-global, so env groups run one after another
    # per-task override (E_fastapi_old, V3b): configs/valset_v3b_starlette.json (on_startup fastapi tasks -> single-starlette folder)
    old = {}
    if not args.no_v3b:
        pj = ROOT / 'configs/valset_v3b_starlette.json'
        old = json.loads(pj.read_text()) if pj.exists() else {}
    groups: dict[str, list[str]] = {}
    envs_all = dict(envs['envs'])
    # V4 (opt-in): per-task env from configs/valset_v4_envs.json (task -> wheels_dir/wheels_key); overrides V3/V3b selection
    v4 = json.loads((ROOT / args.v4_envs).read_text())['tasks'] if args.v4_envs else {}
    for iid in patches:
        if iid in done:
            continue
        if v4:
            name = f"E_v4@{Path(v4[iid]['wheels_dir']).name}"
            envs_all[name] = {'wheels_dir': v4[iid]['wheels_dir'], 'wheels_key': v4[iid]['wheels_key']}
        elif iid in old:
            name = f"E_fastapi_old@starlette_{old[iid]['starlette']}"
            envs_all[name] = {'wheels_dir': old[iid]['wheels_dir'], 'wheels_key': old[iid]['wheels_key']}
        else:
            name = envs['repo_env'][tasks[iid].repo]
        groups.setdefault(name, []).append(iid)
    print({e: len(v) for e, v in groups.items()}, 'skipped', len(done), flush=True)
    for env_name, iids in groups.items():
        env = envs_all[env_name]
        wkey, n = cg.wheels_key(ROOT / env['wheels_dir'])
        if wkey != env['wheels_key']:
            print(f'wheels_key mismatch {env_name}: yaml {env["wheels_key"]} actual {wkey}'); return 3
        tmp_dir = ROOT / args.tmp_root / wkey; tmp_dir.mkdir(parents=True, exist_ok=True)
        tempfile.tempdir = str(tmp_dir)
        config = EvalConfig(
            tasks_path=ROOT / 'data/raw/tasks.jsonl', snapshots_dir=ROOT / 'data/raw/snapshots',
            results_dir=out.with_suffix('.swegemma_results'), submission_dir=ROOT / 'data/raw/sample_submission',
            models=setup_gemma_model_registry(), image=args.image, sandbox='docker',
            wheels_dir=ROOT / env['wheels_dir'], concurrency=args.concurrency, display_mode='quiet')
        ev = Evaluator(config)
        sem = asyncio.Semaphore(max(1, args.concurrency)); lock = asyncio.Lock()

        async def run(iid):
            task = tasks[iid]
            text = patches[iid].read_text(encoding='utf-8', errors='replace')
            async with sem:
                # grade_one picks the patch by condition; pass a task copy whose .patch is the agent patch
                task_copy = dataclasses.replace(task, patch=text)  # Task is a frozen dataclass
                rec = await cg.grade_one(ev, config, task_copy, 'gold')
            output = rec.pop('_output')
            (log_dir / f'{iid}.log').write_text(
                f"# {iid} env={env_name} resolved={rec['resolved']} exit={rec['test_exit_code']} error={rec['error']}\n" + output,
                encoding='utf-8')
            row = {'instance_id': iid, 'repo': task.repo, 'env': env_name, 'wheels_key': wkey,
                   'resolved': rec['resolved'], 'test_exit_code': rec['test_exit_code'],
                   'duration_seconds': rec['duration_seconds'], 'harness_error': rec['harness_error'],
                   'error': rec['error'], 'patch_chars': len(text)}
            async with lock:
                with open(out, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(row, ensure_ascii=False) + '\n')
            print(f"{env_name} {iid} resolved={row['resolved']} exit={row['test_exit_code']} {row['duration_seconds']}s", flush=True)

        await asyncio.gather(*(run(i) for i in iids))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--patches-dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--envs', default='configs/valset_v3_envs.yaml')
    ap.add_argument('--no-v3b', action='store_true', help='ignore the E_fastapi_old per-task override (V3a environments only)')
    ap.add_argument('--v4-envs', default=None, help='e.g. configs/valset_v4_envs.json: use the V4 per-task environments (default: V3/V3b behaviour)')
    ap.add_argument('--concurrency', type=int, default=4)
    ap.add_argument('--image', default='swebench-sandbox:latest')
    ap.add_argument('--tmp-root', default='.cache/swegemma_tmp')
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == '__main__':
    sys.exit(main())
