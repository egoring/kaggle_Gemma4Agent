"""공개 노트북 output에서 번들(zip/폴더)을 찾아 풀고, 설정을 정규식으로 뽑아 inventory_raw.json에 저장."""
import os, re, json, zipfile, glob, hashlib
BASE = 'analysis/pub_ideas'
def read(p):
    try: return open(p, errors='replace').read()
    except Exception: return ''
def find_val(txt, key):
    m = re.search(r'^\s*%s\s*:\s*([^\n#]+)' % re.escape(key), txt, re.M)
    return m.group(1).strip().strip('"\'') if m else None
out = {}
for d in sorted(os.listdir(BASE)):
    p = os.path.join(BASE, d)
    if not os.path.isdir(p): continue
    meta = json.load(open(os.path.join(p, 'kernel-metadata.json')))
    rec = {'ref': meta['id'], 'title': meta.get('title'), 'license_meta': meta.get('license'), 'bundles': []}
    od = os.path.join(p, 'output')
    # zip들을 풀기 (모델 추론 없음, 단순 압축 해제)
    for z in glob.glob(od + '/**/*.zip', recursive=True):
        if '/_x/' in z: continue
        name = os.path.relpath(z, od).replace('/', '_')
        xd = os.path.join(od, '_x', name[:-4])
        if not os.path.exists(xd):
            try:
                zf = zipfile.ZipFile(z)
                if sum(i.file_size for i in zf.infolist()) > 400e6: rec.setdefault('skipped_big_zip', []).append(name); continue
                zf.extractall(xd)
            except Exception as e:
                rec.setdefault('zip_errors', []).append(f'{name}: {e}'); continue
    cands = []
    for root, dirs, files in os.walk(od):
        if 'agent.yaml' in files: cands.append(root)
    for c in cands:
        files = []
        for r, _, fs in os.walk(c):
            for f in fs: files.append(os.path.relpath(os.path.join(r, f), c))
        samp = read(os.path.join(c, 'configs/sampling.yaml')); ev = read(os.path.join(c, 'eval_config.yaml')); ag = read(os.path.join(c, 'agent.yaml'))
        tools = sorted(set(re.findall(r'\b(run_command|read_file|edit_file|write_file|get_status|submit_patch|get_code_neighbors|search_similar_code|get_code_subgraph|agent_tool|[a-z_]+_skill|apply_patch)\b', ag)))
        prompts = sorted(f for f in files if f.startswith('prompts/'))
        bundle = {'dir': os.path.relpath(c, p), 'files': sorted(files)[:60], 'n_files': len(files),
                  'sampling': {k: find_val(samp, k) for k in ['temperature', 'top_p', 'top_k', 'max_output_tokens', 'thinking_budget', 'include_thoughts']},
                  'eval_config': {k: find_val(ev, k) for k in ['timeout_seconds', 'max_tool_calls', 'max_time_minutes', 'max_turns']},
                  'tools_in_agent_yaml': tools, 'sub_agents': sorted(f for f in files if f.startswith('sub_agents/')),
                  'skills': sorted(set(f.split('/')[1] for f in files if f.startswith('skills/') and f.count('/') >= 2)),
                  'adapters': sorted(set(f.split('/')[1] for f in files if f.startswith('adapters/') and f.count('/') >= 2)) or [f for f in files if 'adapter' in f.lower()][:3],
                  'prompts': prompts, 'prompt_chars': sum(len(read(os.path.join(c, f))) for f in prompts),
                  'model': find_val(ag, 'model') or find_val(read(os.path.join(c, 'sub_agents/code_analyzer.yaml')), 'model'),
                  'agent_yaml_sha': hashlib.sha256(ag.encode()).hexdigest()[:10]}
        rec['bundles'].append(bundle)
    # 노트북 본문 텍스트
    nb = [f for f in glob.glob(p + '/*.ipynb') + glob.glob(p + '/*.py')]
    rec['nb_file'] = os.path.basename(nb[0]) if nb else None
    out[d] = rec
json.dump(out, open('analysis/pub_ideas/_raw_bundles.json', 'w'), indent=1, ensure_ascii=False)
n_with = sum(1 for v in out.values() if v['bundles'])
print('notebooks', len(out), 'with bundle(agent.yaml found)', n_with)
for d, v in out.items():
    print(d[:62].ljust(62), len(v['bundles']), [ (b['dir'][-40:], b['sampling']['temperature'], b['eval_config']['max_time_minutes'], b['eval_config']['max_tool_calls']) for b in v['bundles'][:3]], v.get('zip_errors', ''), v.get('skipped_big_zip', ''))
