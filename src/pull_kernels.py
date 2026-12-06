"""Pull top public notebooks (+4 required) into external_notebooks/<owner>__<slug>."""
import csv, subprocess, os
K = "/opt/anaconda3/bin/kaggle"
refs = [r["ref"] for r in csv.DictReader(open("analysis/kernels_list.csv"))][:16]
for must in ["ryanholbrook/getting-started-gemma-4-developer-agent", "romanrozen/gemma-eda-baseline-for-a-start-lb-top-1",
             "lucifer19/black-cat-swe-agent-pack-instinct", "dariushafshar/gemma-4-lb-58-tasks-bronze-is-a-124-team-tie"]:
    if must not in refs:
        refs.append(must)
refs = list(dict.fromkeys(refs))
for r in refs:
    d = "external_notebooks/" + r.replace("/", "__")
    os.makedirs(d, exist_ok=True)
    p = subprocess.run([K, "kernels", "pull", r, "-p", d, "-m"], capture_output=True, text=True)
    print(r, "->", sorted(os.listdir(d)), (p.stderr or p.stdout).strip()[-100:])
