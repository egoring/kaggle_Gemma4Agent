"""C6: 가짜 LLM 렌더링 확인. 사용: python3 -B analysis/v59_local/c6_check.py"""
import json, re, urllib.request
from pathlib import Path
b = Path('~/kaggle/gemma4-agent/analysis/v59_local/runs')
TITLE = '## Worked example (from an unrelated repository — copy the workflow, not the content)'
out = []


def text_of(m):
    c = m.get('content')
    return c if isinstance(c, str) else ''.join(p.get('text', '') for p in c if isinstance(p, dict)) if isinstance(c, list) else ''


res = {}
for run in ('a_v36', 'a_v59'):
    d = b / run
    log = (d / 'local.log').read_text()
    req = [json.loads(l) for l in open(d / 'requests.jsonl')]
    agents = [r for r in req if r['kind'] == 'agent']
    rec = [json.loads(l) for l in open(d / 'work/compare/records.jsonl')]
    r0 = agents[0]['body']
    sysm = '\n'.join(text_of(m) for m in r0['messages'] if m['role'] == 'system')
    out.append(f"== {run}: requests={len(req)} agent={len(agents)} KeyError={log.count('KeyError')} Traceback={log.count('Traceback')}")
    out.append('  record: ' + json.dumps({k: rec[0].get(k) for k in ('bundle', 'instance_id', 'status', 'error', 'parse_error_hits', 'tool_calls', 'total_llm_calls')}))
    out.append(f"  첫 요청 system: 제목 {sysm.count(TITLE)}회, 길이 {len(sysm)}자, '{{' {sysm.count('{')}개")
    # 모든 agent 요청 system 에서 제목 횟수
    out.append('  agent 요청별 system 제목 횟수: ' + str(sorted({text_of_m.count(TITLE) for r in agents for text_of_m in ['\n'.join(text_of(m) for m in r['body']['messages'] if m['role'] == 'system')]})))
    b2 = {k: v for k, v in r0.items() if k in ('model', 'messages', 'tools')}
    b2['max_tokens'] = 1
    b2['stream'] = False
    try:
        rq = urllib.request.Request('http://localhost:11434/v1/chat/completions', json.dumps(b2).encode(), {'Content-Type': 'application/json'})
        res[run] = json.load(urllib.request.urlopen(rq, timeout=900))['usage']['prompt_tokens']
        out.append(f'  첫 요청 prompt_tokens(ollama gemma e4b 별칭) = {res[run]}')
    except Exception as e:
        out.append(f'  ollama 토큰 측정 실패: {e!r}')
    (d / 'first_system.txt').write_text(sysm)
if len(res) == 2:
    out.append(f"토큰 증가(첫 요청 전체): v36 {res['a_v36']} -> v59 {res['a_v59']} (+{res['a_v59'] - res['a_v36']}, {(res['a_v59'] - res['a_v36']) / res['a_v36'] * 100:.1f}%)")
a = (b / 'a_v36/first_system.txt').read_text()
c = (b / 'a_v59/first_system.txt').read_text()
out.append(f"system 길이(자): v36 {len(a)} -> v59 {len(c)} (+{len(c) - len(a)}); v59 system 이 v36 system 으로 시작: {c.startswith(a.rstrip())}")
Path(b.parent / 'c6_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
