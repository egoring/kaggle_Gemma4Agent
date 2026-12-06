import subprocess, os, sys, time
base = 'analysis/pub_ideas'
log = open('analysis/pub_ideas/_output_pull.log', 'w')
for d in sorted(os.listdir(base)):
    p = os.path.join(base, d)
    if not os.path.isdir(p): continue
    meta = os.path.join(p, 'kernel-metadata.json')
    if not os.path.exists(meta): continue
    import json
    ref = json.load(open(meta))['id']
    out = os.path.join(p, 'output')
    os.makedirs(out, exist_ok=True)
    try:
        r = subprocess.run(['/opt/anaconda3/bin/kaggle', 'kernels', 'output', ref, '-p', out], capture_output=True, text=True, timeout=240)
        msg = (r.stdout + r.stderr).strip().replace('\n', ' | ')[-300:]
    except subprocess.TimeoutExpired:
        msg = 'TIMEOUT'
    files = []
    for root, _, fs in os.walk(out):
        for f in fs: files.append(f'{os.path.relpath(os.path.join(root,f),out)}:{os.path.getsize(os.path.join(root,f))}')
    print(ref, '|', msg[:150], '|', files[:8], file=log, flush=True)
print('DONE', file=log, flush=True)
