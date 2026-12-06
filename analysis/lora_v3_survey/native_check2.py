# List files of candidate Kaggle datasets and search for lora_native_resolved.jsonl / lora_build_notes.md
import subprocess, json, os
D = os.path.dirname(os.path.abspath(__file__))
K = '/opt/anaconda3/bin/kaggle'
REFS = ['scottweeden/gemma-4-developer-agent-tool-lora-kit', 'dmitriigluzdov/gemma-4-serving-and-lora-verification-kit',
        'dmitriigluzdov/gemma-4-task-soundness-and-local-results', 'adesolanke/gemma4-swe-agent-trajectories', 'banwait13/gemmafinetuning',
        'verracodeguacas/gemma-4-31b-agent-lora-r16', 'rajrajak99/gemma-4-tfd-agentic-trajectories', 'muhammedidris28/gemma4-agent-runs']
out = {}
for ref in REFS:
    r = subprocess.run([K, 'datasets', 'files', ref, '--page-size', '200'], capture_output=True, text=True, timeout=120)
    lines = [l for l in r.stdout.splitlines() if l.strip() and not l.startswith(('Warning', 'name', '---', 'Next Page'))]
    out[ref] = lines[:60] if lines else r.stdout[-300:] + r.stderr[-300:]
hits = {k: [l for l in v if isinstance(v, list) and ('native' in l.lower() or 'build_notes' in l.lower())] for k, v in out.items()}
out['_hits_native_or_build_notes'] = hits
# also competition code/discussion are not reachable via CLI; kernels search
for q in ['lora_native_resolved', 'lora_build_notes']:
    r = subprocess.run([K, 'kernels', 'list', '--competition', 'gemma-4-developer-agent', '-s', q, '--page-size', '20'], capture_output=True, text=True, timeout=120)
    out['kernels:' + q] = r.stdout.splitlines()[:12]
json.dump(out, open(D + '/native_check_datasets.json', 'w'), indent=1)
print(json.dumps(out, indent=1)[:7000])
