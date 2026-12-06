"""v58 가짜 LLM 확인 발췌: python3 excerpt58.py > render_excerpts.txt"""
import json
from pathlib import Path
base = Path(__file__).parent / "runs"
def txt(m):
    c = m.get("content")
    if isinstance(c, list):
        c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c or ""
reqs = [json.loads(l) for l in open(base / "main/requests.jsonl")]
root0 = next(r for r in reqs if r["agent"] == "root")
ed0 = next(r for r in reqs if r["agent"] == "editor")
print("## (a) 루트 첫 요청 tools:", root0["tools"])
print("## (b) temperature: root", root0["body"]["temperature"], "editor", ed0["body"]["temperature"], "| 본문 키:", sorted(ed0["body"].keys()))
print("   editor body_nomsg:", {k: v for k, v in ed0["body"].items() if k not in ("messages", "tools")})
print("   root   body_nomsg:", {k: v for k, v in root0["body"].items() if k not in ("messages", "tools")})
print("## (e) editor 첫 요청 messages:")
for m in ed0["body"]["messages"]:
    t = txt(m)
    print(f"  [{m['role']}] len={len(t)}:", t[:700].replace("\n", " ⏎ "))
print("  루트 첫 요청 user(이슈 포함) 길이:", [len(txt(m)) for m in root0["body"]["messages"]])
print("## 루트 두 번째 요청 messages 중 editor 도구 결과(tool role):")
r2 = [r for r in reqs if r["agent"] == "root" and r["idx"] == 2][0]
for m in r2["body"]["messages"][-3:]:
    print(f"  [{m['role']}]", (txt(m) or str(m.get('tool_calls')))[:300].replace("\n", " ⏎ "))
amb = [json.loads(l) for l in open(base / "ambiguous/requests.jsonl")]
a2 = [r for r in amb if r["agent"] == "root" and r["idx"] == 2][0]
print("## (f) ambiguous: editor 응답 뒤 루트 요청 마지막 메시지들:")
for m in a2["body"]["messages"][-2:]:
    print(f"  [{m['role']}]", (txt(m) or str(m.get('tool_calls')))[:300].replace("\n", " ⏎ "))
