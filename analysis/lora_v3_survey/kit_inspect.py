# Inspect lora_external_A.jsonl (18.5 MB, 14 episodes) from the Kaggle kit: keys, tool declaration names, tool-call names
import json, sys, collections
f = sys.argv[1]
rows = [json.loads(l) for l in open(f)]
print('n', len(rows)); r = rows[0]; print('keys', list(r.keys()))
def walk(o, d=0, maxd=2):
    if isinstance(o, dict): return {k: (walk(v, d+1) if d < maxd else type(v).__name__) for k, v in list(o.items())[:20]}
    if isinstance(o, list): return [walk(o[0], d+1)] + ['...%d' % len(o)] if o and d < maxd else 'list%d' % len(o)
    if isinstance(o, str): return o[:60]
    return o
print(json.dumps(walk(r), ensure_ascii=False)[:2500])
names = collections.Counter(); decl = set()
def find(o):
    if isinstance(o, dict):
        if 'tools' in o and isinstance(o['tools'], list):
            for t in o['tools']:
                n = (t.get('function') or t).get('name') if isinstance(t, dict) else None
                if n: decl.add(n)
        for v in o.values(): find(v)
    elif isinstance(o, list):
        for v in o: find(v)
find(r)
print('declared tools', sorted(decl))
s = json.dumps(r)
import re
print('tool_call names', collections.Counter(re.findall(r'"name": "([a-z_]+)"', s)).most_common(15))
