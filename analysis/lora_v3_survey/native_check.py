# Check whether lora_native_resolved.jsonl / lora_build_notes.md exist in competition Data tab / Kaggle datasets / models / HF.
import subprocess, re, json, os
D = os.path.dirname(os.path.abspath(__file__))
K = '/opt/anaconda3/bin/kaggle'
out = {}
# 1) competition file listing (all pages)
names = []; tok = None; pages = 0
while pages < 200:
    cmd = [K, 'competitions', 'files', 'gemma-4-developer-agent', '--page-size', '200']
    if tok: cmd += ['--page-token', tok]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    pages += 1
    tok = None
    for l in r.stdout.splitlines():
        if l.startswith('Next Page Token'): tok = l.split('=', 1)[1].strip(); continue
        if l.startswith('name') or l.startswith('---') or l.startswith('Warning'): continue
        if l.strip(): names.append(l.split()[0])
    if not tok: break
out['comp_files_total'] = len(names)
tops = {}
for n in names:
    t = n.split('/')[0] if '/' in n else n
    tops[t] = tops.get(t, 0) + 1
out['comp_top_level'] = tops
out['comp_files_matching_lora'] = [n for n in names if re.search(r'lora|native|adapter|resolved|trajector|build_notes', n, re.I)]
# 2) kaggle datasets/models search
for q in ['lora_native_resolved', 'lora_build_notes', 'gemma 4 developer agent lora', 'gemma-4-developer-agent trajectories']:
    r = subprocess.run([K, 'datasets', 'list', '-s', q, '--max-size', '100000000000'], capture_output=True, text=True, timeout=120)
    out['datasets_list:' + q] = r.stdout.splitlines()[:12] + r.stderr.splitlines()[-2:]
for q in ['gemma 4 lora', 'gemma-4 developer agent']:
    r = subprocess.run([K, 'models', 'list', '-s', q], capture_output=True, text=True, timeout=120)
    out['models_list:' + q] = r.stdout.splitlines()[:12]
json.dump(out, open(D + '/native_check.json', 'w'), indent=1)
print(json.dumps(out, indent=1)[:5000])
