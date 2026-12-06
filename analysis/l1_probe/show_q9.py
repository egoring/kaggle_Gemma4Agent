"""Q9 detail: python show_q9.py logs/<x>.json  -> per-request message roles/lengths + helper system render + COPY_TO cmds"""
import json
import sys

d = json.load(open(sys.argv[1]))
print(d["scenario"], "| patch_bytes", d["agent_patch_bytes"], "| error", d["agent_error"])
for r in d["requests"]:
    print(f"#{r['n']} {r['agent']}#{r['agent_call_idx']} sys_len={r['system_len']} end_sentinel={r['system_has_end_sentinel']}")
    print("    roles/lens:", [(m.split(':')[0], l) for m, l in zip(r["messages"], r["msg_lens"])])
    if r["agent"] == "helper" and r["agent_call_idx"] == 0:
        print("    helper system[:500]:", repr(r["system_first500"]))
        print("    helper system tail :", repr(r["system_last300"][-160:]))
print("write cmds:", [c for c in d["docker_cmds"] if c.startswith("COPY_TO") or "mkdir" in c])
