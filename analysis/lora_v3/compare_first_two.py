#!/usr/bin/env python3
"""compare_first_two.py — card t_101c783c criterion 1: are the first two messages of gold_traj `single_v10`
byte-identical to the first two messages of REAL v10 GPU traces?

For each distinct task that has a v10_temp10 trace (data/compare_*_gpu/compare/v10_temp10/traces/trace_<id>.json):
  system : gold_traj.v10_instruction() (harness compile_submission of submissions/v10_temp10)  vs trace steps[0].message
  user   : gold_traj.build_user_prompt(task, tree, "single_v10") with the tree from a REAL sandbox prepared with the
           0.2.11 workspace-tree command                                                            vs trace steps[1].message
No model, no GPU. Public tasks are used here only for this format check (never for training).

Run: .venv_h0211/bin/python analysis/lora_v3/compare_first_two.py [--limit N] [--out analysis/lora_v3/compare_first_two.json]
"""
from __future__ import annotations

import argparse
import difflib
import glob
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "src"))
import gold_traj as gt  # noqa: E402


def trace_files() -> dict[str, Path]:
    """task id -> newest v10_temp10 trace (sorted by path; identical prompts are expected across runs)."""
    out: dict[str, Path] = {}
    for p in sorted(glob.glob(str(ROOT / "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json"))):
        tid = Path(p).stem[len("trace_"):]
        out.setdefault(tid, Path(p))
    return out


def first_diff(a: str, b: str) -> str:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"first diff at char {i}: ours={a[max(0, i - 30):i + 40]!r} trace={b[max(0, i - 30):i + 40]!r}"
    return f"one is a prefix of the other (ours {len(a)} chars, trace {len(b)} chars)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/lora_v3/compare_first_two.json")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--image", default="swebench-sandbox:latest")
    a = ap.parse_args()

    gt._adk()
    from swegemma.config import EvalConfig
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.evaluate import Evaluator
    from control_grade import wheels_key

    tasks_path = ROOT / "data/raw/tasks.jsonl"
    rows = {}
    for ln in tasks_path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            rows[r["instance_id"]] = r
    traces = trace_files()
    ids = sorted(traces)
    if a.limit:
        ids = ids[: a.limit]
    wheels_dir = ROOT / "data/raw/wheels_v2"
    wkey, _ = wheels_key(wheels_dir)
    tmp = ROOT / ".cache/swegemma_tmp" / wkey
    tmp.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(tmp)
    config = EvalConfig(tasks_path=tasks_path.resolve(), snapshots_dir=(ROOT / "data/raw/snapshots").resolve(),
                        results_dir=ROOT / "results/lora_v3_s1/_cmp_tmp", submission_dir=ROOT / "data/raw/sample_submission",
                        models=gt.model_registry(), image=a.image, sandbox="docker", wheels_dir=wheels_dir.resolve(),
                        concurrency=a.concurrency, display_mode="quiet")
    ev = Evaluator(config)
    tree_cmd = "collated"
    sys_ours = gt.v10_instruction()

    def one(tid: str) -> dict:
        r = rows.get(tid)
        res = {"task": tid, "trace": str(traces[tid].relative_to(ROOT))}
        if r is None:
            return {**res, "error": "not in tasks.jsonl"}
        tr = json.loads(traces[tid].read_text(encoding="utf-8"))
        s0, s1 = tr["steps"][0]["message"], tr["steps"][1]["message"]
        task = gt.SimpleNamespace(instance_id=tid, repo=r["repo"], base_commit=r.get("base_commit", ""),
                                  problem_statement=r.get("problem_statement", ""), hints_text=r.get("hints_text", "") or "",
                                  patch=r.get("patch", ""), snapshot=r.get("snapshot"))
        snap = resolve_task_snapshot_paths(config.snapshots_dir, tid, r["repo"])
        env = gt.DockerEnv(ev, config, task, snap, tree_cmd)
        try:
            tree = env.prepare()
        except Exception as e:  # noqa: BLE001
            return {**res, "error": f"sandbox: {type(e).__name__}: {e}"[:300]}
        finally:
            env.close()
        user = gt.build_user_prompt(task, tree, "single_v10")
        res.update(system_equal=sys_ours == s0, user_equal=user == s1, system_len=(len(sys_ours), len(s0)), user_len=(len(user), len(s1)))
        if sys_ours != s0:
            res["system_diff"] = first_diff(sys_ours, s0)
        if user != s1:
            res["user_diff"] = first_diff(user, s1)
            res["user_unified_diff_head"] = "".join(list(difflib.unified_diff(s1.splitlines(True), user.splitlines(True), "trace", "ours", n=0))[:40])
        return res

    with ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as ex:
        results = list(ex.map(one, ids))
    ok = [r for r in results if r.get("system_equal") and r.get("user_equal")]
    summ = {"n_tasks": len(results), "n_both_identical": len(ok), "n_system_identical": sum(bool(r.get("system_equal")) for r in results),
            "n_user_identical": sum(bool(r.get("user_equal")) for r in results), "n_error": sum("error" in r for r in results),
            "results": results}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(summ, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summ.items() if k != "results"}))
    for r in results:
        if not (r.get("system_equal") and r.get("user_equal")):
            print("DIFF", r["task"], r.get("error") or r.get("system_diff") or r.get("user_diff"))
    return 0 if len(ok) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
