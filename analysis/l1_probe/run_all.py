"""Run every scenario twice (fresh process each) and compare fingerprints.
usage (repo root): .venv_h0211/bin/python analysis/l1_probe/run_all.py [scenario ...]"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
PY = sys.executable
names = sys.argv[1:]
if not names:
    import l1_probe
    names = list(l1_probe.S)
(HERE / "logs").mkdir(exist_ok=True)
summary = {}
for n in names:
    fps = []
    for k in (1, 2):
        p = HERE / "logs" / f"{n}.run{k}.json"
        if p.exists():
            p.unlink()
        r = subprocess.run([PY, str(HERE / "l1_probe.py"), n, str(p)], capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not p.exists():
            fps.append("CRASH:" + r.stderr[-300:])
        else:
            fps.append(json.loads(p.read_text())["fingerprint"])
    summary[n] = {"run1": fps[0][:12], "run2": fps[1][:12], "identical": fps[0] == fps[1] and not fps[0].startswith("CRASH")}
    print(n, summary[n], flush=True)
(HERE / "logs" / "summary.json").write_text(json.dumps(summary, indent=1))
print("ALL IDENTICAL:", all(v["identical"] for v in summary.values()))
