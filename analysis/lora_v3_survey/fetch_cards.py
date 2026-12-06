# Fetch HF hub metadata + README + file list (sizes) for candidate datasets. Metadata only; no data files.
import requests, json, os
D = os.path.dirname(os.path.abspath(__file__))
os.makedirs(D + '/readme', exist_ok=True)
CANDS = """SWE-Gym/OpenHands-SFT-Trajectories SWE-Gym/OpenHands-Sampled-Trajectories SWE-bench/SWE-smith-trajectories
nebius/SWE-rebench-openhands-trajectories nebius/SWE-agent-trajectories R2E-Gym/R2EGym-SFT-Trajectories zai-org/SWE-Dev-train
NovaSky-AI/SkyRL-v0-293-data nvidia/SWE-Hero-openhands-trajectories nvidia/SWE-Zero-openhands-trajectories nvidia/Nemotron-SWE-v1
nvidia/Nemotron-SFT-SWE-v2 nvidia/Nemotron-Cascade-SFT-SWE Lego-X/SWE-Lego-Real-Data Lego-X/SWE-Lego-Synthetic-Data
togethercomputer/CoderForge-Preview Kwai-Klear/SWE-smith-mini_swe_agent_plus-trajectories-66k
SWE-Factory/DeepSWE-Agent-Kimi-K2-Trajectories-2.8K SWE-Factory/DeepSWE-Agent-Kimi-K2-Trajectories-Rejection-Sampling
ByteDance-Seed/Multi-SWE-bench_trajs OpenHandsCommunity/SWE-bench-devin-passed SWE-Gym/OpenHands-Verifier-Trajectories
internlm/SWE-Fixer-Train-110K""".split()
out = {}
for c in CANDS:
    r = requests.get(f'https://huggingface.co/api/datasets/{c}?blobs=true', timeout=60)
    if r.status_code != 200:
        out[c] = {'error': r.status_code}; continue
    j = r.json()
    files = [(s['rfilename'], s.get('size')) for s in j.get('siblings', [])]
    out[c] = {'license': (j.get('cardData') or {}).get('license'), 'gated': j.get('gated'), 'lastModified': j.get('lastModified'),
              'tags': j.get('tags', [])[:25], 'nfiles': len(files), 'total_bytes': sum(s or 0 for _, s in files),
              'files_head': files[:12]}
    rd = requests.get(f'https://huggingface.co/datasets/{c}/raw/main/README.md', timeout=60)
    if rd.status_code == 200:
        open(f'{D}/readme/{c.replace("/", "__")}.README.md', 'w').write(rd.text)
        out[c]['readme_chars'] = len(rd.text)
json.dump(out, open(D + '/cards_meta.json', 'w'), indent=1)
for c, v in out.items():
    print(c, v.get('license'), v.get('gated'), v.get('nfiles'), v.get('total_bytes'), v.get('readme_chars'), v.get('error', ''))
