"""show_v28.py logs/v28_<scn>.run1.json : request sequence, tools offered, tool results, harness logs"""
import json
import sys

d = json.load(open(sys.argv[1]))
print(d["scenario"], "| patch_bytes", d["agent_patch_bytes"], "| error", d["agent_error"], "| exc", d["runner_exception"],
      "| n_llm", d["n_llm_requests"], "| fp", d["fingerprint"][:12])
for r in d["requests"]:
    print(f"#{r['n']} {r['agent']}#{r['agent_call_idx']} sys_len={r['system_len']} sentinel={r['system_has_end_sentinel']} tools={r['tools_offered']}")
    print("    last msg:", r["messages"][-1][:150] if r["messages"] else "")
    if r["tool_msgs_full"]:
        print("    last tool result:", r["tool_msgs_full"][-1][:260])
print("harness logs:", d["harness_logs"])
print("docker cmds:", [c[:60] for c in d["docker_cmds"]])
