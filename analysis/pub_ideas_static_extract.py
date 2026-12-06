"""bundle이 output에 없는 노트북: 코드 셀에서 'agent.yaml' 키를 가진 dict 리터럴을 ast.literal_eval로 추출(셀 실행 없음)."""
import ast, json, glob, os, sys
def code_of(nb):
    if nb.endswith('.py'): return [open(nb, errors='replace').read()]
    j = json.load(open(nb)); return [''.join(c['source']) for c in j['cells'] if c['cell_type'] == 'code']
res = {}
for d in sorted(glob.glob('analysis/pub_ideas/*/')):
    if os.path.exists(d + 'output/_x') and any(os.path.exists(os.path.join(r, 'agent.yaml')) for r, _, _ in os.walk(d + 'output')): continue
    nbs = glob.glob(d + '*.ipynb') + glob.glob(d + '*.py')
    if not nbs: continue
    found = None
    for src in code_of(nbs[0]):
        # magic 줄 제거
        src = '\n'.join(l for l in src.split('\n') if not l.lstrip().startswith(('%', '!')))
        try: tree = ast.parse(src)
        except SyntaxError: continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                v = node.value
                if isinstance(v, ast.Dict):
                    try: val = ast.literal_eval(v)
                    except Exception: continue
                    if isinstance(val, dict) and any(isinstance(k, str) and k.endswith('agent.yaml') for k in val):
                        found = val
    if found:
        out = d + 'output/_x/static_extract'
        for k, t in found.items():
            if isinstance(t, str):
                p = os.path.join(out, k); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(t)
        res[d] = len(found)
    print(os.path.basename(d.rstrip('/'))[:60], 'extracted' if found else 'none', len(found) if found else '')
json.dump(res, open('analysis/pub_ideas/_static_extract.json', 'w'))
