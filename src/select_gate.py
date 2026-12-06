"""Select gate tasks (fastapi 2, rich 2, requests 1; random.Random(0)) and download their snapshots."""
import json, random, subprocess, os

rows = [json.loads(l) for l in open("data/raw/tasks.jsonl")]
by = {}
for r in rows:
    by.setdefault(r["repo"], []).append(r["instance_id"])
rng = random.Random(0)
ids = []
for repo, n in (("fastapi/fastapi", 2), ("Textualize/rich", 2), ("psf/requests", 1)):
    ids += rng.sample(sorted(by[repo]), n)
open("data/valset/gate_ids.txt", "w").write("\n".join(ids) + "\n") if os.makedirs("data/valset", exist_ok=True) is None else None
print(ids)
for i in ids:
    dest = f"data/raw/snapshots/{i}.tgz"
    if os.path.exists(dest) and os.path.getsize(dest) > 0 and not os.path.exists(dest + ".kaggle-partial"):
        continue
    subprocess.run(["/opt/anaconda3/bin/kaggle", "competitions", "download", "gemma-4-developer-agent",
                    "-f", f"snapshots/{i}.tgz", "-p", "data/raw/snapshots", "-q"])
    print(i, os.path.exists(dest))
