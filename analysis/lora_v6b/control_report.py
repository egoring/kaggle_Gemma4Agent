"""POST-HOC measurement control for C3 (added after C3 = FAIL for both forms; not part of the 8 pre-registered runs, not a gate).
Runs C0 on CTRL (= submissions/v10_temp10 as it is: ONE LlmAgent, no adapter) and prints what the same measuring code (metrics.analyze) sees in
its 11th request (after 10 tool calls): the expected shape is native (10 assistant tool_calls, 10 tool messages, 0 'For context:').
usage (repo root): .venv_h0211/bin/python analysis/lora_v6b/control_report.py   -> results/lora_v6b/control.txt"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "results" / "lora_v6b" / "control"

r = subprocess.run([str(ROOT / ".venv_h0211/bin/python"), str(HERE / "probe_run.py"), "CTRL", "C0", str(OUT)], capture_output=True, text=True, cwd=HERE)
d = json.loads((OUT / "runs" / "CTRL_C0.json").read_text())
q = next(x for x in d["requests"] if x["agent_call_idx"] == 10)   # 11th request of the single agent
lines = [
    "C3 measurement control (post-hoc): single LlmAgent v10_temp10, script = the same 10 calls as S1's explore stage, then edit_file + submit_patch",
    f"probe_run rc={r.returncode}; requests={d['n_requests']}; harness patch bytes={d['agent_patch_bytes']}; ctx={d['ctx']}; agent_error={d['agent_error']}",
    f"11th request: native tool_calls={q['n_assistant_tool_calls']} role=tool messages={q['n_tool_msgs']} 'For context:'={q['n_for_context']} "
    f"issue full text present={q.get('has_problem_full')} roles={q['roles']}",
    "reading: the same measuring code returns the native shape (10 / 10 / 0) for a single agent -> a 0 / 0 / 21 result for B1 is the request shape, not a counting failure"
    if (q["n_assistant_tool_calls"], q["n_tool_msgs"], q["n_for_context"]) == (10, 10, 0) else
    "reading: control did NOT return the native shape -> the C3 measurement is suspect",
]
(ROOT / "results" / "lora_v6b" / "control.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(r.returncode)
