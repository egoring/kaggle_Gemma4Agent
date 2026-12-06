"""proxy.jsonl 의 요청별 tools 이름 집계: get_code_* 가 한 번이라도 있는지."""
import json, sys, collections
px = [json.loads(l) for l in open(sys.argv[1])]
c = collections.Counter()
for p in px:
    c[tuple(p.get('tool_names', []))] += 1
for k, v in c.items(): print(v, 'requests, tools =', list(k))
print('requests with get_code_*/search_similar_code:', sum(1 for p in px if any(n in ('get_code_neighbors','get_code_subgraph','search_similar_code') or n.startswith('get_code_') for n in p.get('tool_names', []))), 'of', len(px))
