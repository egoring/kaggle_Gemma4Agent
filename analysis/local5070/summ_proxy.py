"""프록시 jsonl + GPU 모니터 요약(선별용, 비교 불가 §1-2). 사용: python3 summ_proxy.py <runs/라벨> [gpumon.log]"""
import json, sys, statistics as st
d = sys.argv[1]
rows = [json.loads(l) for l in open(d + "/proxy.jsonl")]
main = [r for r in rows if r["tools"]]
summ = [r for r in rows if not r["tools"]]
print(f"requests {len(rows)} (with tools {len(main)}, summarizer/no-tools {len(summ)})")
print("request keys seen:", sorted({json.dumps(r['req_keys'], sort_keys=True) for r in rows})[:3], "extra:", sorted({tuple(r['extra_keys']) for r in rows}))
def tm(r, k):
    return (r.get("timings") or {}).get(k)
for name, g in (("main", main), ("summ", summ)):
    if not g: continue
    pn = [tm(r, "prompt_n") for r in g if tm(r, "prompt_n") is not None]
    pps = [tm(r, "prompt_per_second") for r in g if tm(r, "prompt_per_second")]
    gps = [tm(r, "predicted_per_second") for r in g if tm(r, "predicted_per_second")]
    comp = [(r.get("usage") or {}).get("completion_tokens", 0) for r in g]
    prm = [(r.get("usage") or {}).get("prompt_tokens", 0) for r in g]
    print(f"{name}: n={len(g)} dur median {st.median(r['dur'] for r in g):.1f}s mean {st.mean(r['dur'] for r in g):.1f}s max {max(r['dur'] for r in g):.1f}s; "
          f"gen tok/s median {st.median(gps):.1f}; prefill tok/s median {st.median(pps) if pps else 0:.0f}; prompt_tokens max {max(prm)}; completion tokens mean {st.mean(comp):.0f} max {max(comp)}; >=2500: {sum(c>=2500 for c in comp)}")
tc = [r for r in main if r["n_tool_calls"]]
print(f"tool-call responses {len(tc)}; with reasoning text {sum(r['reasoning_chars']>0 for r in tc)}; responses with reasoning overall {sum(r['reasoning_chars']>0 for r in main)}/{len(main)}")
print("finish reasons:", {f: sum(r['finish']==f for r in rows) for f in {r['finish'] for r in rows}})
if len(sys.argv) > 2:
    t0, t1 = min(r["t0"] for r in rows), max(r["t1"] for r in rows)
    v = [tuple(map(int, l.split())) for l in (x.replace(",", " ") for x in open(sys.argv[2])) if len(l.split()) == 3]
    v = [x for x in v if t0 - 4 <= x[0] <= t1 + 4]
    if v: print(f"GPU mem MiB during run: max {max(x[1] for x in v)}, util% mean {st.mean(x[2] for x in v):.0f} (n={len(v)})")
