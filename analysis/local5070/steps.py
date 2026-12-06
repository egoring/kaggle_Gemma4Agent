import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l); t = r.get("timings") or {}
    print(r["n_msgs"], "dur", r["dur"], "prompt_tok", (r.get("usage") or {}).get("prompt_tokens"), "cache_n", t.get("cache_n"), "prompt_n", t.get("prompt_n"), "prefill_s", round((t.get("prompt_ms") or 0)/1000,1), "gen_n", t.get("predicted_n"), "gen_s", round((t.get("predicted_ms") or 0)/1000,1))
