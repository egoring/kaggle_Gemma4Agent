"""독립 재집계 (t_cef7039b): compare_summary/malformed_args/smoke_summary 를 import 하지 않고 trace 에서 M1·M1x·M2 와 실패 분류 자료를 다시 센다."""
import glob
import json
import os
import re

D = '~/kaggle/gemma4-agent/data/compare_editpath_gpu'
B = ['v10_temp10', 'v14_editfallback', 'v18_cmdedit']
IDENT = re.compile(r'^[A-Za-z_]\w*$')
REJ = re.compile(r'invalid_arguments|mandatory|missing (required|mandatory)|required (argument|parameter)', re.I)
NF = re.compile(r"Tool '[^']+' not found", re.I)
ABSENT = {'v18_cmdedit': {'edit_file', 'write_file'}}
tot = {}
for b in B:
    m1 = m1x = ncalls = m2 = 0
    per = {}
    for p in sorted(glob.glob(f'{D}/compare/{b}/traces/trace_*.json')):
        iid = os.path.basename(p)[6:-5]
        a1 = a1x = a2 = n = 0
        prev = None
        for s in json.load(open(p))['steps']:
            tcs = s.get('tool_calls') or []
            c = (s.get('observation') or {}).get('content')
            o = c if isinstance(c, str) else json.dumps(c)
            for tc in tcs:
                n += 1
                nm, ar = tc['function_name'], tc.get('arguments')
                bad_key = isinstance(ar, dict) and any(not IDENT.match(str(k)) for k in ar)
                rej = len(tcs) == 1 and bool(REJ.search(o))
                if bad_key or rej:
                    a1 += 1
                nf = nm in ABSENT.get(b, ()) or (len(tcs) == 1 and bool(NF.search(o)))
                a1x += int(nf)
                key = (nm, json.dumps(ar, sort_keys=True))
                rejected_any = len(tcs) == 1 and (rej or nf or bool(re.search(r'"(error|error_code)"\s*:\s*"?[^n"\s]|"status":\s*"error"', o)))
                if prev and prev[1] and prev[0] == key:
                    a2 += 1
                prev = (key, rejected_any)
        per[iid] = (n, a1, a1x, a2)
        m1 += a1; m1x += a1x; ncalls += n; m2 += a2
    tot[b] = (ncalls, m1, m1x, m2)
    print(b, 'calls', ncalls, 'M1', m1, 'M1x', m1x, 'M2', m2, {k: v for k, v in per.items() if v[1] or v[2] or v[3]})
# M1 without rich_3063 (sensitivity)
print()
G = {}
for b in B:
    G[b] = {json.loads(l)['instance_id']: json.loads(l) for l in open(f'{D}/v4_grade_{b}.jsonl')}
    print(b, 'V4 graded', len(G[b]), 'resolved', sorted(i for i, r in G[b].items() if r['resolved']))
    for i, r in sorted(G[b].items()):
        if not r['resolved']:
            print('   unresolved', i, 'exit', r['test_exit_code'], 'err', r.get('error'), 'patch_chars', r.get('patch_chars'))
