import subprocess, hashlib, json, pathlib, zipfile
root = pathlib.Path('~/kaggle/gemma4-agent')
A = root / 'analysis/v37_43_prep_local'
names = ["v37_penalty", "v38_contract", "v39_donestop", "v40_edit9", "v41_gitstatus", "v42_testsel", "v43_altcause"]
res = {}
for n in names:
    kid = 'weense/gemma4-agent-submit-' + n.replace('_', '-')
    out = A / 'nb_out' / n
    out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(['/opt/anaconda3/bin/kaggle', 'kernels', 'output', kid, '-p', str(out), '-o'], capture_output=True, text=True)
    st = subprocess.run(['/opt/anaconda3/bin/kaggle', 'kernels', 'status', kid], capture_output=True, text=True).stdout.strip().splitlines()[-1]
    z = out / 'submission.zip'
    sha = hashlib.sha256(z.read_bytes()).hexdigest() if z.exists() else None
    loc = hashlib.sha256((root / 'submissions' / (n + '.zip')).read_bytes()).hexdigest()
    logs = list(out.glob('*.log'))
    ok = 0
    for l in logs:
        ok += l.read_text().count('sha256 OK')
    res[n] = dict(kernel=kid, version=1, status=st.split('"')[-2], out_sha256=sha, local_sha256=loc, match=sha == loc, size=z.stat().st_size if z.exists() else None, log_sha256_OK_count=ok, files=sorted(p.name for p in out.iterdir()))
json.dump(res, open(A / 'notebook_log.json', 'w'), ensure_ascii=False, indent=1)
for n, v in res.items():
    print(n, v['status'], v['match'], v['size'], v['log_sha256_OK_count'], v['files'])
