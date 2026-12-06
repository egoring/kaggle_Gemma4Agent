"""nav_leak_check.py: skills/nav/** 토큰(>=5자 식별자, 경로:줄)이 V2∪V3b∪V4 과제 본문(problem_statement+patch+test_patch)에
1~5개 과제에만 나오는지(과제 특이 토큰) 센다. 본문은 출력하지 않는다. 실행: python3 -B analysis/nav_leak_check.py [bundle]"""
import glob
import json
import re
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
bundle = sys.argv[1] if len(sys.argv) > 1 else "v16_navskill"
vs = set()
for f in ["valset_v2.txt", "valset_v3b.txt", "valset_v4.txt"]:
    vs |= {l.strip() for l in open(R / "data/valset" / f) if l.strip()}
T = {}
for l in open(R / "data/raw/tasks.jsonl"):
    r = json.loads(l)
    if r["instance_id"] in vs:
        T[r["instance_id"]] = r["problem_statement"] + (r.get("patch") or "") + (r.get("test_patch") or "")
print("union", len(vs), "with text", len(T))
cnt = 0
for fp in sorted(glob.glob(str(R / "submissions" / bundle / "skills/nav/**/*"), recursive=True)):
    if not fp.endswith((".md", ".py")):
        continue
    txt = open(fp).read()
    toks = set(re.findall(r"[A-Za-z_][\w.]{4,}", txt)) | set(re.findall(r"[\w/]+\.py:\d+(?:-\d+)?", txt))
    for t in sorted(toks):
        n = sum(1 for i in T if t in T[i])
        if 0 < n <= 5:
            print(fp.split("nav/")[-1], repr(t), "tasks:", n)
            cnt += 1
print("task_specific_tokens", cnt)
