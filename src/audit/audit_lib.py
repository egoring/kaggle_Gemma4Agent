"""audit_sandbox 순수 로직 (kanban t_621917c8): 작업 목록, 기록 행, 시간 가드가 있는 회차 실행기.

커널(make_audit_kernel.py)이 이 파일을 그대로 내장해 src_audit/audit_lib.py 로 풀어 쓴다. 표준 라이브러리만 사용 ->
로컬 pytest 와 커널이 같은 코드를 쓴다.
"""
import asyncio
import json
import time

ROUNDS = ("r1", "r2")
CONDS = ("empty", "gold")
TOTAL_LIMIT_S = int(10.5 * 3600)   # 노트북 시작 기준 벽시계 상한(Kaggle CPU 12h 제한 안쪽)
JOB_CAP_S = 20 * 60                # 검증 1건 행 방지 상한
MAX_CONCURRENCY = 4
ERR_MAX = 500


def pick_concurrency(cpu_count):
    """동시 실행 수 = min(4, cpu_count). cpu_count 를 모르면 1."""
    return max(1, min(MAX_CONCURRENCY, cpu_count or 1))


def make_row(*, instance_id, resolved, test_exit_code, duration_s, harness_error, error):
    """결과 행. 대회 데이터(테스트 출력, 패치)는 넣지 않는다 - 과제 ID, exit code, 오류 한 줄 앞 500자만."""
    err = None if error in (None, "") else " ".join(str(error).split())[:ERR_MAX]
    return {"instance_id": instance_id, "resolved": bool(resolved), "test_exit_code": test_exit_code,
            "duration_s": round(float(duration_s), 2), "harness_error": bool(harness_error), "error": err}


def make_jobs(task_ids):
    """과제를 ID 순으로 정렬하고 과제마다 empty, gold 를 이어 붙인다(중간에 끊겨도 두 조건이 같이 남게)."""
    return [(i, c) for i in sorted(task_ids) for c in CONDS]


def append_row(path, row):
    """한 줄 즉시 flush (시간 초과로 끊겨도 부분 결과가 남게)."""
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()


def launch_deadline(total_limit=TOTAL_LIMIT_S, job_cap=JOB_CAP_S):
    """이 시각 이후에는 새 검증을 시작하지 않는다. 진행 중인 검증도 job_cap 안에 끝나므로 total_limit 안에 전부 끝난다."""
    return total_limit - job_cap


async def run_round(rnd, task_ids, grade, out_dir, concurrency, now, total_limit=TOTAL_LIMIT_S, job_cap=JOB_CAP_S, on_row=None):
    """한 회차: 모든 (과제, 조건)을 grade(instance_id, cond) -> row dict 로 채점해 out_dir/<rnd>/<cond>.jsonl 에 이어쓴다.
    now() = 노트북 시작 후 경과 초. 시작 시점 now() >= launch_deadline 이면 그 작업은 건너뛴다(skipped).
    한 건의 상한 = min(job_cap, total_limit - now()). 시간 초과/예외는 harness_error=True 행으로 남긴다.
    반환 {"done": n, "skipped": n, "timeout": n, "exception": n}."""
    from pathlib import Path
    d = Path(out_dir) / rnd
    d.mkdir(parents=True, exist_ok=True)
    stat = {"done": 0, "skipped": 0, "timeout": 0, "exception": 0}
    sem = asyncio.Semaphore(max(1, concurrency))
    dl = launch_deadline(total_limit, job_cap)

    async def one(iid, cond):
        async with sem:
            if now() >= dl:
                stat["skipped"] += 1
                return
            cap = max(1.0, min(job_cap, total_limit - now()))
            t0 = time.time()
            try:
                row = await asyncio.wait_for(grade(iid, cond), timeout=cap)
            except asyncio.TimeoutError:
                stat["timeout"] += 1
                row = make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.time() - t0,
                               harness_error=True, error=f"audit_job_cap: no result after {cap:.0f}s")
            except Exception as e:  # noqa: BLE001
                stat["exception"] += 1
                row = make_row(instance_id=iid, resolved=False, test_exit_code=-1, duration_s=time.time() - t0,
                               harness_error=True, error=f"{type(e).__name__}: {e}")
            append_row(d / f"{cond}.jsonl", row)
            stat["done"] += 1
            if on_row:
                on_row(rnd, cond, row)

    await asyncio.gather(*(one(i, c) for i, c in make_jobs(task_ids)))
    return stat
