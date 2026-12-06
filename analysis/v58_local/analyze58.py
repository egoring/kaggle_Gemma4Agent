"""v58 가짜 LLM 확인 요약: python3 analyze58.py <runs/라벨> [이슈 조각]  -> 요청별 에이전트·temperature·tools·messages 수, 기록, 패치"""
import json, sys, glob
from pathlib import Path
d = Path(sys.argv[1]); snip = sys.argv[2] if len(sys.argv) > 2 else "fast path for strings"
reqs = [json.loads(l) for l in open(d / "requests.jsonl")]
print(f"== {d.name}: 요청 {len(reqs)}건")
def txt(m):
    c = m.get("content")
    if isinstance(c, list):
        c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c or ""
for i, r in enumerate(reqs):
    b = r["body"]; msgs = b.get("messages", [])
    roles = [m.get("role") for m in msgs]
    alltext = "\n".join(txt(m) for m in msgs)
    sysm = "\n".join(txt(m) for m in msgs if m.get("role") == "system")
    print(f"#{i} {r['agent']:10s} idx={r['idx']} T={b.get('temperature')} top_p={b.get('top_p')} max={b.get('max_completion_tokens') or b.get('max_tokens')} "
          f"tools={r['tools']} n_msgs={len(msgs)} issue_in_msgs={snip in alltext} issue_in_system={snip in sysm} step={r['step'][:2]}")
recs = [json.loads(l) for l in open(next(d.glob("work/compare/records.jsonl")))]
for x in recs:
    print({k: x.get(k) for k in ("instance_id", "status", "error", "tool_calls", "total_llm_calls", "budget_hit", "agent_patch_chars", "parse_error_hits")})
    tr = json.load(open(x["trace_path"]))
    steps = tr.get("steps", [])
    names = [t.get("function_name") for s in steps for t in (s.get("tool_calls") or [])]
    print("trace tool calls:", names)
    for s in steps:
        for o in ((s.get("observation") or {}).get("results") or []):
            c = str(o.get("content"))
            if "Budget" in c or "budget" in c or "not found" in c:
                print("  OBS:", c[:200])
for p in glob.glob(str(d / "work/compare/*/patches/*")):
    print("PATCH", p); print(Path(p).read_text()[:600])
