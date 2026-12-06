"""Phase1: control grading (empty / gold patch) through the official swegemma verify_task.

Usage:
  .venv/bin/python src/control_grade.py --conditions empty gold --concurrency 4
  .venv/bin/python src/control_grade.py --ids-file ids.txt --conditions empty gold --out-dir results/controls_v1_gate

EvalConfig = swegemma defaults except (all documented in docs/valset_v1.md):
  sandbox='docker', image='swebench-sandbox:latest' (built --platform linux/amd64),
  wheels_dir=data/raw/wheels, snapshots_dir=data/raw/snapshots,
  tasks_path=data/raw/tasks.jsonl, concurrency=<arg>. Harness code is NOT modified.
Resumable: (instance_id, condition) pairs already in <out-dir>/<condition>.jsonl are skipped.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from swegemma.config import EvalConfig
from swegemma.deduplication import resolve_task_snapshot_paths
from swegemma.evaluate import Evaluator
from swegemma.harness.verification import verify_task
from swegemma.models import load_tasks
try:
    from swegemma.models import setup_gemma_model_registry
except ImportError:   # swegemma 0.2.11 에는 없다(t_9ad31838): 채점은 모델을 쓰지 않으므로 빈 ModelRegistry 로 대체
    from adk_submission import ModelRegistry

    def setup_gemma_model_registry():
        return ModelRegistry()

ROOT = Path(__file__).resolve().parent.parent
ERR_MAX = 2000


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec='seconds')


def wheels_key(wheels_dir: Path) -> tuple[str, int]:
    """sha256[:12] of the sorted (filename, file sha256) pairs of *.whl in wheels_dir, and the wheel count."""
    parts = []
    for w in sorted(wheels_dir.glob('*.whl'), key=lambda p: p.name):
        h = hashlib.sha256()
        with open(w, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                h.update(chunk)
        parts.append(f'{w.name}{h.hexdigest()}')
    return hashlib.sha256(''.join(parts).encode()).hexdigest()[:12], len(parts)


def read_done(path: Path) -> set[str]:
    done: set[str] = set()
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                done.add(json.loads(line)['instance_id'])
    return done


async def grade_one(ev: Evaluator, config: EvalConfig, task, condition: str) -> dict:
    snap, base_snap, patch_path = resolve_task_snapshot_paths(
        config.snapshots_dir, task.instance_id, task.repo
    )
    agent_patch = '' if condition == 'empty' else task.patch
    start = time.perf_counter()
    harness_error = False
    if not snap.exists():
        res = None
        err = f'Snapshot file not found: {snap}'
        harness_error = True
        output, exit_code, resolved = '', -1, False
    else:
        try:
            res = await verify_task(
                ev.docker, config, task, snap,
                base_snapshot_path=base_snap, patch_path=patch_path,
                agent_patch=agent_patch, start_time=start,
            )
            err, output, exit_code, resolved = res.error, res.test_output, res.test_exit_code, res.resolved
            # verify_task converts exceptions into 'Evaluation error: ...'
            harness_error = bool(err) and str(err).startswith('Evaluation error')
        except Exception as e:  # ContainerSetupError etc. propagate out of verify_task
            err, output, exit_code, resolved = f'{type(e).__name__}: {e}', '', -1, False
            harness_error = True
    dur = time.perf_counter() - start
    return {
        'instance_id': task.instance_id, 'repo': task.repo, 'condition': condition,
        'resolved': bool(resolved), 'test_exit_code': exit_code,
        'duration_seconds': round(dur, 2), 'harness_error': harness_error,
        'error': (str(err)[:ERR_MAX] if err else None),
        'finished_at': now_iso(), '_output': output,
    }


async def main_async(args) -> int:
    out_dir = ROOT / args.out_dir
    (out_dir / 'logs').mkdir(parents=True, exist_ok=True)
    # swegemma caches the unpacked-wheels tar at <tempdir>/swegemma_sp_cache_v8/sp_base.tar under a FIXED name,
    # reused regardless of wheels_dir -> isolate the cache per wheels set. Must run before EvalConfig/first tempfile use.
    wkey, n_wheels = wheels_key(ROOT / args.wheels_dir)
    tmp_dir = ROOT / args.tmp_root / wkey
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(tmp_dir)
    print(f'wheels_key={wkey} wheels={n_wheels} wheels_dir={args.wheels_dir} tmpdir={tmp_dir}', flush=True)
    config = EvalConfig(
        tasks_path=ROOT / 'data/raw/tasks.jsonl',
        snapshots_dir=ROOT / 'data/raw/snapshots',
        results_dir=out_dir / 'swegemma_results',
        submission_dir=ROOT / 'data/raw/sample_submission',
        models=setup_gemma_model_registry(),
        image=args.image, sandbox='docker',
        wheels_dir=ROOT / args.wheels_dir,
        concurrency=args.concurrency, display_mode='quiet',
    )
    ev = Evaluator(config)
    tasks = load_tasks(config.tasks_path)
    ids = None
    if args.ids_file:
        ids = [l.strip() for l in Path(args.ids_file).read_text().splitlines() if l.strip()]
    elif args.ids:
        ids = args.ids
    if ids is not None:
        s = set(ids)
        tasks = [t for t in tasks if t.instance_id in s]
        missing = s - {t.instance_id for t in tasks}
        if missing:
            print('unknown ids:', sorted(missing)); return 2
    total = len(tasks) * len(args.conditions)

    # work list (skip already recorded)
    work = []
    for cond in args.conditions:
        done = read_done(out_dir / f'{cond}.jsonl')
        work += [(t, cond) for t in tasks if t.instance_id not in done]
    prog = {'total': total, 'done': total - len(work), 'per_condition_done': {c: 0 for c in args.conditions},
            'failed': 0, 'wheels_key': wkey, 'wheels_count': n_wheels, 'started_at': now_iso(), 'last_update': now_iso(), 'avg_seconds_per_task': None}
    for c in args.conditions:
        prog['per_condition_done'][c] = len(read_done(out_dir / f'{c}.jsonl'))
    durs: list[float] = []
    lock = asyncio.Lock()
    sem = asyncio.Semaphore(max(1, args.concurrency))
    prog_path = out_dir / 'progress.json'

    def write_progress():
        prog['avg_seconds_per_task'] = round(sum(durs) / len(durs), 2) if durs else None
        prog['last_update'] = now_iso()
        prog_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2))

    write_progress()
    print(f'work={len(work)} (total {total}) concurrency={args.concurrency}', flush=True)

    async def run(t, cond):
        async with sem:
            rec = await grade_one(ev, config, t, cond)
        log_dir = out_dir / 'logs' / cond
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f'{t.instance_id}.log'
        log_path.write_text(
            f"# {t.instance_id} condition={cond} resolved={rec['resolved']} exit={rec['test_exit_code']} "
            f"error={rec['error']}\n" + rec.pop('_output'), encoding='utf-8')
        rec['log_path'] = str(log_path.relative_to(ROOT))
        async with lock:
            with open(out_dir / f'{cond}.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            prog['done'] += 1
            prog['per_condition_done'][cond] += 1
            if rec['harness_error']:
                prog['failed'] += 1
            durs.append(rec['duration_seconds'])
            write_progress()
        print(f"[{prog['done']}/{total}] {cond} {t.instance_id} resolved={rec['resolved']} "
              f"exit={rec['test_exit_code']} {rec['duration_seconds']}s err={str(rec['error'])[:100]}", flush=True)

    # interleave conditions per task so partial runs have both conditions
    work.sort(key=lambda w: (w[0].instance_id, w[1]))
    await asyncio.gather(*(run(t, c) for t, c in work))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--conditions', nargs='+', choices=['empty', 'gold'], default=['empty', 'gold'])
    ap.add_argument('--ids', nargs='*')
    ap.add_argument('--ids-file')
    ap.add_argument('--concurrency', type=int, default=4)
    ap.add_argument('--out-dir', default='results/controls_v1')
    ap.add_argument('--image', default='swebench-sandbox:latest')
    ap.add_argument('--wheels-dir', default='data/raw/wheels')  # V2: data/raw/wheels_v2
    ap.add_argument('--tmp-root', default='.cache/swegemma_tmp')  # per-wheels_key tempdir root (sp_base.tar cache)
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == '__main__':
    sys.exit(main())
