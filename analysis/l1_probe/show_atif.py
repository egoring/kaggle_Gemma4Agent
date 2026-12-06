"""show_atif.py <x.atif.json> : steps of a saved (ATIF) trace -> source / extra / tool calls (is the reviewer's author kept?)"""
import json
import sys

d = json.load(open(sys.argv[1]))
print("keys", list(d.keys()))
for s in d["steps"]:
    tcs = [(t.get("function_name"), json.dumps(t.get("arguments"))[:50]) for t in (s.get("tool_calls") or [])]
    print(s.get("step_id"), s.get("source"), json.dumps(s.get("extra"))[:90], tcs, json.dumps(s.get("observation"))[:70])
