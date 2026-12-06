import json, tarfile, glob, sys
R = '~/kaggle/gemma4-agent/'
def load(d):
    out = {}
    for c in ('empty', 'gold'):
        for l in open(R + d + f'/{c}.jsonl'):
            r = json.loads(l); out[(r['instance_id'], c)] = (r['resolved'], r['test_exit_code'])
    return out
for new, ref in (('results/_check_tmpkey_v1', 'results/controls_v1_gate'), ('results/_check_tmpkey_v2', 'results/controls_v2')):
    n, r = load(new), load(ref)
    same = sum(1 for k in n if k in r and n[k] == r[k])
    print(new, 'vs', ref, f'identical {same}/{len(n)}')
for p in sorted(glob.glob(R + '.cache/swegemma_tmp/*/swegemma_sp_cache_v8/sp_base.tar')):
    with tarfile.open(p) as t:
        tops = {m.name.split('/')[1] for m in t.getmembers() if m.name.count('/') >= 1 and m.name.split('/')[1]}
    print(p.split('swegemma_tmp/')[1], 'typing_inspection' , sorted(x for x in tops if x.startswith('typing_inspection')), 'inline_snapshot', sorted(x for x in tops if x.startswith('inline_snapshot'))[:2], 'n_top', len(tops))
for d in ('results/_check_tmpkey_v1', 'results/_check_tmpkey_v2'):
    print(d, json.load(open(R + d + '/progress.json')).get('wheels_key'), json.load(open(R + d + '/progress.json')).get('wheels_count'))
