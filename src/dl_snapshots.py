"""Phase1: download snapshots/<id>.tgz (129) one by one into data/raw/snapshots/. Skips existing, 3 retries."""
import json, os, subprocess, sys, time, zipfile

K = "/opt/anaconda3/bin/kaggle"
COMP = "gemma-4-developer-agent"
OUT = "data/raw/snapshots"
os.makedirs(OUT, exist_ok=True)
rows = json.load(open("data/raw_filelist.json"))
want = sorted(r["name"] for r in rows if r["name"].startswith("snapshots/"))
print("snapshots in filelist:", len(want), flush=True)
fails = []
for i, n in enumerate(want, 1):
    dest = os.path.join("data/raw", n)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        continue
    ok = False
    for attempt in range(3):
        r = subprocess.run([K, "competitions", "download", COMP, "-f", n, "-p", OUT, "-q"],
                           capture_output=True, text=True)
        z = dest + ".zip"
        if os.path.exists(z) and not os.path.exists(dest):
            zipfile.ZipFile(z).extractall(OUT); os.remove(z)
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            ok = True
            break
        time.sleep(3)
    print(f"[{i}/{len(want)}] {n} {'ok' if ok else 'FAIL ' + r.stderr[-200:] + r.stdout[-200:]}", flush=True)
    if not ok:
        fails.append(n)
print("FAILS:", fails)
