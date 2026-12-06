"""Compact view of one probe run JSON: per request agent / model / native tool_calls / tool msgs / 'For context:' counts, harness facts.
usage: show_run.py <runs/B1_S1.json>"""
import json
import sys

d = json.load(open(sys.argv[1]))
print({k: d[k] for k in ("form", "scenario", "task", "agent_patch_bytes", "agent_error", "runner_exception", "ctx", "n_requests", "requests_by_agent", "fingerprint")})
print("harness_logs:", d["harness_logs"])
print("session:", d["session"])
print(f"{'n':>3} {'agent':8} {'idx':>3} {'model':30} {'msgs':>4} {'tc':>3} {'tool':>4} {'fctx':>4} {'err':>3} {'budX':>4} prob_full/in_sys/in_msgs final  step")
for q in d["requests"]:
    print(f"{q['n']:>3} {q['agent']:8} {q['agent_call_idx']:>3} {str(q['model']):30} {q['n_messages']:>4} {q['n_assistant_tool_calls']:>3} {q['n_tool_msgs']:>4} "
          f"{q['n_for_context']:>4} {q['n_error_tool_msgs']:>3} {q['n_budget_exceeded_in_tool_msgs']:>4} "
          f"{q.get('has_problem_full')}/{q.get('has_problem_in_system')}/{q.get('has_problem_in_messages')} {q.get('has_explore_final')}  {q['step'][:2]}")
print("docker_cmds:", d["docker_cmds"])
tr = [(e.get("type"), e.get("author"), e.get("tool"), (e.get("result") or "")[:90]) for e in d["trace_entries"] if e.get("type") not in ("system_instruction", "task_prompt")]
print("trace entries:", len(tr))
for t in tr:
    print("  ", t)
