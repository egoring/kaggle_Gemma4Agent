"""서버 점검(선별용, 비교 불가 §1-2): /props 기본 생성 설정을 props.json 에 저장·출력하고, 사고 예산 시험 요청 1건의 사고 길이/속도를 출력한다."""
import json, sys, urllib.request

B = "http://localhost:18080"
props = json.load(urllib.request.urlopen(B + "/props"))
json.dump(props, open(sys.argv[1] + "/props.json", "w"), indent=1)
print("default_generation_settings:", json.dumps(props.get("default_generation_settings"))[:1800])
print("n_ctx/modalities:", props.get("modalities"), props.get("total_slots"))
req = {"model": "x", "max_tokens": 8000, "temperature": 1.0, "top_p": 0.95,
       "messages": [{"role": "user", "content": sys.argv[2]}]}
r = urllib.request.Request(B + "/v1/chat/completions", json.dumps(req).encode(), {"Content-Type": "application/json"})
d = json.load(urllib.request.urlopen(r, timeout=900))
m = d["choices"][0]["message"]
print("reasoning chars", len(m.get("reasoning_content") or ""), "content chars", len(m.get("content") or ""))
print("usage", d["usage"])
print({k: v for k, v in d["timings"].items() if "per" in k or k.endswith("_n")})
json.dump(d, open(sys.argv[1] + "/probe_resp.json", "w"), indent=1, ensure_ascii=False)
# 사고 토큰 수: 서버 /tokenize 로 reasoning_content 를 센다
t = json.load(urllib.request.urlopen(urllib.request.Request(B + "/tokenize", json.dumps({"content": m.get("reasoning_content") or ""}).encode(), {"Content-Type": "application/json"})))
print("reasoning tokens ~", len(t["tokens"]))
