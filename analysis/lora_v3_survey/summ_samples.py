# compact print of all sample_stats*.json + joint_counts.json
import json, glob, os
D = os.path.dirname(os.path.abspath(__file__))
for f in sorted(glob.glob(D + '/sample_stats*.json')):
    for k, v in json.load(open(f)).items():
        if 'sampled' not in v:
            print(k, 'ERR', str(v.get('error'))[:80]); continue
        c = v['chars_per4_tokens']
        print(f"{k}: total={v['total_rows']} n={v['sampled']} tok_med={c['median']:.0f} p90={c['p90']:.0f} le32k={v['frac_le_32k_tokens']:.3f} le16k={v['frac_le_16k_tokens']:.3f} "
              f"msgs_med={v['msgs']['median']} roles={v['roles']} tools={v['tool_names']} res={v['resolved_counts']} "
              f"comp_rows={v['sample_comp_repo_rows']} valpairs={v['grep_valset_pairs_rows']} idstr={v['grep_valset_idstr_rows']} repohit={v['grep_comp_repo_name_rows']}{v['grep_comp_repo_names']} trunc={v['truncated_cell_rows']}")
print('---- joint')
for k, v in json.load(open(D + '/joint_counts.json')).items():
    print(k, {x: v[x] for x in ('rows', 'unique_instances', 'resolved', 'comp_rows', 'comp_by_resolved', 'comp_unique_instances', 'comp_names', 'valset_instance_hits', 'unconfirmed', 'source_dataset')})
