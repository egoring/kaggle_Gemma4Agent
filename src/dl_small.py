"""Phase0: download only small competition files + 5 wheelhouse wheels. Skips snapshots/graphs/embeddings."""
import subprocess, json, os, sys, zipfile
K = "/opt/anaconda3/bin/kaggle"
rows = json.load(open("data/raw_filelist.json"))
want = [r["name"] for r in rows if not r["name"].startswith(("snapshots/", "graphs/", "embeddings/"))]
print("want", len(want))
for n in want:
    d = os.path.dirname(n)
    out = os.path.join("data/raw", d)
    os.makedirs(out, exist_ok=True)
    dest = os.path.join("data/raw", n)
    if os.path.exists(dest): continue
    r = subprocess.run([K, "competitions", "download", "gemma-4-developer-agent", "-f", n, "-p", out, "-q"], capture_output=True, text=True)
    if not os.path.exists(dest):
        z = dest + ".zip"
        if os.path.exists(z):
            zipfile.ZipFile(z).extractall(out); os.remove(z)
    if not os.path.exists(dest): print("FAIL", n, r.stdout[-200:], r.stderr[-200:])
print("done")
