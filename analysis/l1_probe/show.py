"""Pretty-print a probe log: python show.py logs/<x>.json [n_system_chars]"""
import json
import sys

d = json.load(open(sys.argv[1]))
n = int(sys.argv[2]) if len(sys.argv) > 2 else 500
print("scenario:", d["scenario"], "| fp", d["fingerprint"][:12])
print("patch_bytes:", d["agent_patch_bytes"], "| agent_error:", d["agent_error"], "| exc:", d["runner_exception"])
print("n_llm_requests:", d["n_llm_requests"])
print("sequence:")
for s in d["sequence"]:
    print("   ", s)
print("session:", json.dumps(d["session"], ensure_ascii=False))
print("harness_logs:")
for l in d["harness_logs"]:
    print("   ", l)
print("docker_cmds:", d["docker_cmds"])
print("requests:")
for r in d["requests"]:
    print(f"  #{r['n']} {r['agent']} call_idx={r['agent_call_idx']} tools={r['tools_offered']} sys_len={r['system_len']} end_sentinel={r['system_has_end_sentinel']}")
    print("     msgs:", r["messages"])
    print("     step:", r["step"])
    if n:
        print("     system[:%d]:" % n, repr(r["system_first500"][:n]))
