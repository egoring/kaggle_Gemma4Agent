"""Run the 8 pre-registered fake-model runs (S1..S4 x B1,B2) + the 2 supplementary S2x runs, each in a fresh process, then repeat all of them once
more in fresh processes (determinism check: same request log / trace / docker commands => same fingerprint).
usage (repo root): .venv_h0211/bin/python analysis/lora_v6b/run_all.py [results_dir]
writes <results_dir>/{runs,requests_dump}/..., run_status.json (rc, seconds per run), repeat/ (second pass), determinism.txt"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import scenarios as SC

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = str(ROOT / ".venv_h0211/bin/python")


def one(form, scn, out):
    t0 = time.time()
    r = subprocess.run([PY, str(HERE / "probe_run.py"), form, scn, str(out)], capture_output=True, text=True, cwd=HERE, timeout=600)
    fp = None
    p = out / "runs" / f"{form}_{scn}.json"
    if p.exists():
        fp = json.loads(p.read_text())["fingerprint"]
    return {"rc": r.returncode, "seconds": round(time.time() - t0, 1), "fingerprint": fp, "stdout": r.stdout.strip()[-600:], "stderr_tail": r.stderr.strip()[-400:]}


def main(res_dir: Path):
    res_dir.mkdir(parents=True, exist_ok=True)
    keys = [(f, s) for s in SC.MAIN + SC.SUPPLEMENTARY for f in ("B1", "B2")]
    status, status2 = {}, {}
    for f, s in keys:
        status[f"{f}_{s}"] = one(f, s, res_dir)
        print(f"{f}_{s} rc={status[f'{f}_{s}']['rc']} {status[f'{f}_{s}']['stdout'][-200:]}", flush=True)
    (res_dir / "run_status.json").write_text(json.dumps(status, indent=1))
    rep = res_dir / "repeat"
    for f, s in keys:
        status2[f"{f}_{s}"] = one(f, s, rep)
    lines = ["determinism: every run repeated once in a fresh process; fingerprint = sha256 of requests + trace + docker cmds + ctx + session", ""]
    allsame = True
    for k in status:
        a, b = status[k]["fingerprint"], status2[k]["fingerprint"]
        same = a is not None and a == b
        allsame &= same
        lines.append(f"{k:8} run1 rc={status[k]['rc']} fp={str(a)[:12]}  run2 rc={status2[k]['rc']} fp={str(b)[:12]}  {'IDENTICAL' if same else 'DIFFERENT'}")
    lines.append(f"ALL IDENTICAL: {allsame}")
    (res_dir / "determinism.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if all(v["rc"] == 0 for v in status.values()) else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "lora_v6b"))
