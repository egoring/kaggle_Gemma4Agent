"""show_actbatch.py logs/actbatch_<scn>.run1.json : request sequence, history of the request after the multi-call turn, trace steps, harness logs"""
import json
import sys

p = sys.argv[1]
d = json.load(open(p))
print(d["scenario"], "| patch_bytes", d["agent_patch_bytes"], "| error", d["agent_error"], "| exc", d["runner_exception"], "| n_llm", d["n_llm_requests"], "| fp", d["fingerprint"][:12])
for r in d["requests"]:
    print(f"#{r['n']} tools_in_history={r['tool_calls_in_history']} n_msgs={len(r['messages'])}")
    for m in r["raw_messages"]:
        if m["role"] == "system":
            continue
        c = m.get("content")
        if isinstance(c, list):
            c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        tc = [(t["id"], t["function"]["name"], t["function"]["arguments"]) for t in m.get("tool_calls") or []]
        print("   ", m["role"], (m.get("tool_call_id") or ""), (c or "")[:130].replace("\n", " "), tc or "")
print("harness logs:", d["harness_logs"])
print("docker cmds:", [c[:60] for c in d["docker_cmds"]])
try:
    f = json.load(open(p + ".facts.json"))
    print("CTX (tool_calls_used, llm_calls_used):", f["ctx"], "| ATIF steps with calls:", [(s["step_id"], s["calls"]) for s in f["atif_steps"] if s["calls"]])
    a = json.load(open(p + ".atif.json"))
    for s in a["steps"]:
        tcs = [(t.get("function_name"), json.dumps(t.get("arguments"))[:50]) for t in (s.get("tool_calls") or [])]
        obs = (s.get("observation") or {}).get("results") or []
        print("ATIF step", s.get("step_id"), s.get("source"), "tool_calls", tcs, "n_obs", len(obs))
    print("trace summary:", json.dumps(json.load(open(p + ".trace.json"))["summary"])[:400])
except FileNotFoundError:
    pass
