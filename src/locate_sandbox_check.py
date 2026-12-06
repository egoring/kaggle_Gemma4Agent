"""locate_sandbox_check.py — run locate.py inside the swebench-sandbox Docker image the same way the ADK does.

  .venv/bin/python src/locate_sandbox_check.py <bundle_dir> <out.json>

Wrapper code = google.adk SkillToolset._build_wrapper_code(skill, 'scripts/locate.py', {'text': ...}) (private method
called directly; only the executor is replaced by `docker run`). linux/amd64, --memory 4g --cpus 2,
snapshot mounted read-only at /workspace (unpacked to scratch, removed afterwards).
"""
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
from google.adk.skills import load_skill_from_dir  # noqa: E402
from google.adk.tools.skill_toolset import _SkillScriptCodeExecutor  # noqa: E402
from google.adk.code_executors.unsafe_local_code_executor import UnsafeLocalCodeExecutor  # noqa: E402

bundle = Path(sys.argv[1]).resolve()
out_path = Path(sys.argv[2])
skill = load_skill_from_dir(bundle / "skills" / "locate")
tool = _SkillScriptCodeExecutor(UnsafeLocalCodeExecutor(), 30)  # only used to build the wrapper code
tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(ROOT / "data/raw/tasks.jsonl")}
scratch = os.environ.get("TMPDIR", tempfile.gettempdir())

CASES = [("rich_3061", None), ("fastapi_15800", None), ("rich_3061", "- leading dash: Text.extend_tabs fails with --weird flag")]
results = []
for iid, override in CASES:
    text = override if override is not None else tasks[iid]["problem_statement"][:1500]
    code = tool._build_wrapper_code(skill, "scripts/locate.py", {"text": text})
    d = Path(tempfile.mkdtemp(prefix=iid + "_", dir=scratch))
    try:
        with tarfile.open(ROOT / "data/raw/snapshots" / f"{iid}.tgz") as tf:
            tf.extractall(d)
        (d / "run.py").write_text(code)
        t0 = time.time()
        p = subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", "--memory", "4g", "--cpus", "2",
                            "-v", f"{d}:/workspace:ro", "-v", f"{d / 'run.py'}:/tmp/run.py:ro",
                            "swebench-sandbox:latest", "python3", "/tmp/run.py"], capture_output=True, timeout=300)
        el = time.time() - t0
        o = p.stdout.decode("utf-8", "replace")
        results.append({"case": iid, "dash_text": override is not None, "exit": p.returncode, "time_s": round(el, 2),
                        "out_len": len(o), "stderr": p.stderr.decode("utf-8", "replace")[:300], "stdout_head": o[:700]})
        print(results[-1]["case"], results[-1]["exit"], results[-1]["time_s"], results[-1]["out_len"], flush=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False))
