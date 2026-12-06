#!/usr/bin/env python3
"""Competition-repo / V2-overlap / license counts via strict Range reader. Usage: run_card.py <card> [max_files]
Results merged into results/external_survey/range_counts.json (stats only, no rows)."""
import json, os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import range_reader as rr

ROOT = rr.ROOT; OUT = rr.OUT
REPOS = ['fastapi/fastapi', 'Textualize/rich', 'psf/requests', 'encode/httpx']
V2_PAIRS = set()
for l in open(os.path.join(ROOT, 'data/valset/valset_v2.txt')):
    l = l.strip()
    if l:
        n, num = l.rsplit('_', 1); V2_PAIRS.add((n.lower(), int(num)))

CARDS = {
 'lego_real_resolved': ('Lego-X/SWE-Lego-Real-Data', ['data/resolved-00000-of-00001.parquet'], ['instance_id', 'repo', 'license_name']),
 'lego_real_unresolved': ('Lego-X/SWE-Lego-Real-Data', ['data/unresolved-00000-of-00001.parquet'], ['instance_id', 'repo', 'license_name']),
 'lego_synth_resolved': ('Lego-X/SWE-Lego-Synthetic-Data', ['data/resolved-00000-of-00001.parquet'], ['instance_id', 'repo']),
 'rebench_test': ('nebius/SWE-rebench', ['data/test-00000-of-00002.parquet', 'data/test-00001-of-00002.parquet'], ['instance_id', 'repo', 'license_name']),
 'rebench_filtered': ('nebius/SWE-rebench', ['data/filtered-00000-of-00001.parquet'], ['instance_id', 'repo', 'license_name']),
 'agent_traj': ('nebius/SWE-agent-trajectories', [f'data/train-{i:05d}-of-00012.parquet' for i in range(12)], ['instance_id', 'model_name', 'target']),
 'smith_tool': ('SWE-bench/SWE-smith-trajectories', [f'data/tool-{i:05d}-of-00008.parquet' for i in range(8)], ['instance_id', 'resolved', 'model']),
 'rebench_v2': ('nebius/SWE-rebench-V2', ['data/train-00000-of-00001.parquet'], ['instance_id', 'repo', 'license', 'language']),
 'hero': ('nvidia/SWE-Hero-openhands-trajectories', [f'data/train-{i:05d}-of-00014.parquet' for i in range(14)], ['instance_id', 'repo', 'license', 'dataset']),
 'openhands': ('nebius/SWE-rebench-openhands-trajectories', ['trajectories.parquet'], ['instance_id', 'repo', 'resolved', 'exit_status']),
 'coderforge_probe': ('togethercomputer/CoderForge-Preview', ['trajectories/filtered_reward1-00000-of-00224.parquet'], ['trajectory_id', 'image', 'license', 'reward', 'finish_reason']),
 'coderforge': ('togethercomputer/CoderForge-Preview', [f'trajectories/filtered_reward1-{i:05d}-of-00224.parquet' for i in range(224)], ['trajectory_id', 'image', 'license', 'reward']),
}

SHORTS = ('fastapi', 'rich', 'requests', 'httpx')

def match_short(repo, iid):
    """Name-tail match (case-insens.) on repo, or instance_id prefix '<owner>__<short>-'. Matches are listed for false-positive review."""
    if repo:
        tail = repo.rsplit('/', 1)[-1].lower()
        if tail in SHORTS: return tail
    # anchored: '<owner>__<short>-<digits>' (a bare '__requests-' substring also hits requests-hawk etc.)
    m = re.search(r'__(fastapi|rich|requests|httpx)(?:-\d+$|\.[0-9a-f]{8}\.)', (iid or '').lower())
    return m.group(1) if m else None

def main():
    card = sys.argv[1]; maxf = int(sys.argv[2]) if len(sys.argv) > 2 else None
    ds, paths, cols = CARDS[card]
    if maxf: paths = paths[:maxf]
    b = rr.Budget(card)
    agg = dict(rows=0, files_ok=0, files_unconfirmed=[], per_file=[], comp_rows=collections.Counter(), comp_v2_overlap=collections.Counter(),
               comp_ids=collections.defaultdict(list), license=collections.Counter(), language=collections.Counter(), dataset=collections.Counter(),
               resolved=collections.Counter(), exit_status=collections.Counter(), repos=collections.Counter(), image_comp=collections.Counter(), traj_comp=collections.Counter(), matched_repo_names=collections.Counter(), uniq_traj_instances=set())
    aborted = None
    for p in paths:
        try:
            t, info = rr.plan_file(rr.hf_url(ds, p), p, cols, b)
        except rr.Abort as e:
            aborted = f'{p}: {e}'; break
        agg['per_file'].append({k: info.get(k) for k in ('file', 'status', 'num_rows', 'planned_total_bytes', 'planned_chunk_bytes', 'actual_bytes', 'file_size')})
        if t is None:
            agg['files_unconfirmed'].append({'file': p, 'status': info['status']}); continue
        agg['files_ok'] += 1
        n = len(next(iter(t.values()))); agg['rows'] += n
        for j in range(n):
            repo = t['repo'][j] if 'repo' in t else None
            iid = t['instance_id'][j] if 'instance_id' in t else None
            if 'trajectory_id' in t and iid is None:
                # CoderForge: '<owner>__<name>-<num>_run<k>' -> derive repo/instance
                mm = re.match(r'(.+?)__(.+)-(\d+)(?:_run\d+)?$', t['trajectory_id'][j] or '')
                if mm:
                    repo = f'{mm.group(1)}/{mm.group(2)}'; iid = f'{mm.group(1)}__{mm.group(2)}-{mm.group(3)}'
                agg['uniq_traj_instances'].add(iid)
            if 'repo' in t: agg['repos'][repo] += 1
            for k, c in (('license', 'license'), ('language', 'language'), ('dataset', 'dataset'), ('resolved', 'resolved'), ('exit_status', 'exit_status')):
                if k in t: agg[c][str(t[k][j])] += 1
            short = match_short(repo, iid)
            if short:
                agg['comp_rows'][short] += 1; agg['comp_ids'][short].append(iid)
                agg['matched_repo_names'][f'{short} <- {repo}'] += 1
                m = re.search(r'-(\d+)$', iid or '')
                if m and (short, int(m.group(1))) in V2_PAIRS:
                    agg['comp_v2_overlap'][short] += 1
            if 'image' in t and t['image'][j]:
                im = t['image'][j].lower()
                for r in REPOS:
                    nm = r.split('/')[1].lower(); org = r.split('/')[0].lower()
                    if f'{org}_1776_{nm}' in im or f'{org}__{nm}' in im or f'{org}_{nm}' in im or f'/{nm}:' in im:
                        agg['image_comp'][r] += 1
            if 'trajectory_id' in t and 'repo' not in t:
                tid = (t['trajectory_id'][j] or '').lower()
                for r in REPOS:
                    nm = r.split('/')[1].lower(); org = r.split('/')[0].lower()
                    if f'{org}__{nm}' in tid or f'{org}_{nm}' in tid:
                        agg['traj_comp'][r] += 1
        if card == 'coderforge_probe':
            print({c: t[c][:3] for c in t})
    out = {'card': card, 'dataset': ds, 'columns': cols, 'aborted': aborted, 'total_actual_bytes': b.total,
           'rows': agg['rows'], 'files_ok': agg['files_ok'], 'files_total': len(paths), 'files_unconfirmed': agg['files_unconfirmed'],
           'comp_rows': dict(agg['comp_rows']), 'comp_v2_overlap_rows': dict(agg['comp_v2_overlap']),
           'comp_instance_ids_sample': {k: v[:200] for k, v in agg['comp_ids'].items()},
           'license': agg['license'].most_common(60), 'language': agg['language'].most_common(30), 'dataset_field': dict(agg['dataset']),
           'resolved': dict(agg['resolved']), 'exit_status': dict(agg['exit_status'].most_common(12)), 'n_repos': len(agg['repos']), 'n_unique_instances_from_traj_id': len(agg['uniq_traj_instances']),
           'matched_repo_names': dict(agg['matched_repo_names']), 'image_comp': dict(agg['image_comp']), 'traj_comp': dict(agg['traj_comp']), 'per_file': agg['per_file']}
    path = os.path.join(OUT, 'range_counts.json')
    allr = json.load(open(path)) if os.path.exists(path) else {}
    allr[card] = out; json.dump(allr, open(path, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k not in ('per_file', 'comp_instance_ids_sample')}, ensure_ascii=False)[:3500])

main()
