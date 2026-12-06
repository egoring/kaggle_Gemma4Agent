#!/usr/bin/env python3
"""Sample /rows from datasets-server; keep ONLY counts (no row content). Output: results/external_survey/toolcall_sample.json"""
import json, os, re, sys, urllib.request, urllib.parse, urllib.error, time
OUT = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey')
BASE = 'https://datasets-server.huggingface.co'

def get(path, params):
    url = BASE + path + '?' + urllib.parse.urlencode(params)
    last = None
    for i in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'survey'}), timeout=180) as f:
                return f.status, json.loads(f.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(20 * (i + 1)); continue
            return e.code, {'error_body': e.read().decode()[:300]}
        except Exception as e:
            last = str(e); time.sleep(3)
    return -1, {'error': last}

def count(msgs):
    """msgs: list of dicts (role/content/tool_calls) or JSON string. returns (n_msgs, n_tool_calls, n_assistant)"""
    if isinstance(msgs, str):
        msgs = json.loads(msgs)
    n_calls = 0; n_asst = 0
    for m in msgs:
        r = m.get('role') or ''
        if r in ('assistant', 'ai'):
            n_asst += 1
            tc = m.get('tool_calls')
            if tc:
                n_calls += len(tc)
            else:
                # text-embedded calls: OpenHands XML '<function=NAME>' (Lego, SWE-Gym, SWE-smith); SWE-agent 'ai' role = one action per message
                txt = m.get('content') or m.get('text') or ''
                n_xml = len(re.findall(r'<function=', txt))
                n_calls += n_xml if n_xml else (1 if r == 'ai' else 0)
    return len(msgs), n_calls, n_asst

# (dataset, config, split, column, total rows, n_offsets)
JOBS = [(a, b, c, d) for a, b, c, d in [
    ('Lego-X/SWE-Lego-Real-Data', 'default', 'resolved', 'messages'),
    ('Lego-X/SWE-Lego-Synthetic-Data', 'default', 'resolved', 'messages'),
    ('nvidia/SWE-Hero-openhands-trajectories', 'default', 'train', 'trajectory'),
    ('nebius/SWE-rebench-openhands-trajectories', 'default', 'train', 'trajectory'),
    ('togethercomputer/CoderForge-Preview', 'trajectories', 'filtered_reward1', 'messages'),
    ('nebius/SWE-agent-trajectories', 'default', 'train', 'trajectory'),
    ('SWE-Gym/OpenHands-SFT-Trajectories', 'default', 'train.success.oss', 'messages'),
    ('SWE-bench/SWE-smith-trajectories', 'default', 'tool', 'messages'),
]]

if __name__ == '__main__':
    only = sys.argv[1] if len(sys.argv) > 1 else None
    n_off = int(os.environ.get('N_OFF', '10')); length = int(os.environ.get('LEN', '10'))
    res_path = os.path.join(OUT, 'toolcall_sample.json')
    res = json.load(open(res_path)) if os.path.exists(res_path) else {}
    for ds, cfg, sp, col in JOBS:
        if only and only not in ds:
            continue
        code, sz = get('/size', {'dataset': ds})
        total = [s['num_rows'] for s in sz['size']['splits'] if s['config'] == cfg and s['split'] == sp][0]
        # offsets spread evenly across the split (stride sampling, deterministic)
        offs = [int(i * (total - length) / max(1, n_off - 1)) for i in range(n_off)]
        rows = []
        for off in offs:
            code, r = get('/rows', {'dataset': ds, 'config': cfg, 'split': sp, 'offset': off, 'length': length})
            if code != 200:
                print(ds, 'offset', off, 'http', code, str(r)[:200]); continue
            for rr in r['rows']:
                row = rr['row']
                m = row.get(col)
                try:
                    nm, nc, na = count(m)
                except Exception as e:
                    print('parse err', ds, e); continue
                tag = {k: row.get(k) for k in ('instance_id', 'repo', 'resolved', 'target', 'reward', 'exit_status', 'model_name') if k in row}
                rows.append({'offset': rr['row_idx'], 'n_msgs': nm, 'n_tool_calls': nc, 'n_assistant': na, **tag})
        res[f'{ds}|{cfg}|{sp}'] = {'total_rows': total, 'offsets': offs, 'length': length, 'n': len(rows), 'rows': rows}
        calls = sorted(x['n_tool_calls'] for x in rows)
        print(ds, 'total', total, 'sampled', len(rows), 'calls min/med/max', calls[:1], calls[len(calls)//2:len(calls)//2+1], calls[-1:])
        json.dump(res, open(res_path, 'w'))
