# (e) 첫 요청 본문(가짜 LLM 이 기록한 것)을 로컬 ollama(gemma-4 e4b 별칭)에 그대로 보내 prompt_tokens 를 잰다 (max_tokens=1).
# 사용: python3 tokcount.py   -> analysis/v55_local/tokcount.txt
import json, urllib.request
from pathlib import Path
base = Path('~/kaggle/gemma4-agent/analysis/v55_local/runs')
out = []


def first_body(run):
    for l in open(base / run / 'requests.jsonl'):
        r = json.loads(l)
        if r['kind'] == 'agent':
            return r['body']


def count(body):
    b = {k: v for k, v in body.items() if k in ('model', 'messages', 'tools')}
    b['max_tokens'] = 1
    b['stream'] = False
    req = urllib.request.Request('http://localhost:11434/v1/chat/completions', json.dumps(b).encode(), {'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req, timeout=900))
    return d['usage']['prompt_tokens']


res = {}
for run in ('a_v36', 'a_v55', 'e_long_v36', 'e_long_v55'):
    b = first_body(run)
    sys_chars = sum(len(m['content']) for m in b['messages'] if m['role'] == 'system')
    tot_chars = sum(len(m['content']) if isinstance(m['content'], str) else 0 for m in b['messages'])
    res[run] = count(b)
    out.append(f'{run}: prompt_tokens={res[run]} system_chars={sys_chars} message_chars={tot_chars} tools={len(b.get("tools", []))}')
for a, b in (('a_v36', 'a_v55'), ('e_long_v36', 'e_long_v55')):
    out.append(f'{b} - {a}: +{res[b] - res[a]} tokens ({(res[b] - res[a]) / res[a] * 100:.1f}%)')
Path(base.parent / 'tokcount.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
