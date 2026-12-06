import sys, json, collections
sys.path.insert(0, '~/kaggle/gemma4-agent/src/lora_v6')
import kit_build as K
RT = K.RT
recs = {r['instance']: r for r in map(json.loads, open(K.RESTORED))}
cands, _ = RT.candidate_ids()
kit = RT.load_kit_rows(set(cands))
patches = K.load_model_patches({recs[i]['id'] for i in cands})
cnt = collections.Counter(); eps = collections.Counter()
for inst in cands:
    c = K.conv_from_b(kit[inst]); r = recs[inst]
    pi = K.patch_files(patches[r['id']], r['root'])
    hit = set()
    for m in c['msgs']:
        if m['role'] != 'assistant':
            continue
        fn = m['tool_calls'][0]['function']
        if fn['name'] in K.SELECT_TOOLS:
            q = K.norm_path(fn['arguments'].get('filepath') or '', r['root'])
            if q in pi['files']:
                hit.add(q)
    miss = [q for q in pi['files'] if q not in hit]
    for q in miss:
        cnt[(pi['files'][q], K.path_kind(q))] += 1
    # episodes where NO non-test nested patch file got an edit/write call (the 'real' fix was made some other way)
    real_files = [q for q in pi['files'] if K.path_kind(q) == 'other_nested']
    eps['episodes'] += 1
    eps['has_other_nested_patch_file'] += bool(real_files)
    eps['other_nested_all_missed'] += bool(real_files) and all(q not in hit for q in real_files)
    eps['no_other_nested_patch_file'] += not real_files
print('unmatched patch files by (status, kind):', dict(cnt))
print(dict(eps))
