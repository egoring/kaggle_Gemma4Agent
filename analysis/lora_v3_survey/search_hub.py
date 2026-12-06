# HF Hub dataset search for SWE trajectory sets (metadata only)
import requests, json
qs=["SWE-Gym","SWE-smith","SWE-agent-trajectories","SWE-rebench","R2E-Gym","SWE-Dev","SkyRL","OpenHands trajectories","swe trajectories","SWE-bench trajectories","SWE-Lego","SWE-Hero","coderforge","nemotron SWE","swe-agent sft","agent trajectories swe","SWE-factory","SWE-Flow","Multi-SWE","SWE-Synth","swe-perf","SWE-Dev trajectories","SWE-fixer","kimi-dev","SWE-Master"]
seen={}
for q in qs:
    r=requests.get("https://huggingface.co/api/datasets",params={"search":q,"limit":30,"full":"true"},timeout=60).json()
    for d in r:
        seen[d["id"]]={"downloads":d.get("downloads"),"license":(d.get("cardData") or {}).get("license"),"likes":d.get("likes"),"tags":[t for t in d.get("tags",[]) if t.startswith("license")]}
json.dump(seen,open("hub_search.json","w"),indent=1)
for k,v in sorted(seen.items(),key=lambda x:-(x[1]["downloads"] or 0))[:150]: print(k,v["downloads"],v["license"])
