#!/usr/bin/env python3
import json, os
p = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey', 'toolcall_sample.json')
r = json.load(open(p))
for k, v in r.items():
    c = sorted(x['n_tool_calls'] for x in v['rows'])
    n = len(c)
    print(k, 'total', v['total_rows'], 'n', n, 'offsets_ok', len(v['offsets']))
    if n:
        print('   calls min', c[0], 'p10', c[int(0.1*(n-1))], 'med', c[n//2], 'p90', c[int(0.9*(n-1))], 'max', c[-1])
