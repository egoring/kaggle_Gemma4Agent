"""항목 2: 가짜 LLM(도구 응답마다 55초 지연) 렌더·시간 게이트 확인. 사용: python3 -B analysis/v69_local/chk_time.py"""
import json, re
from pathlib import Path
root = Path('~/kaggle/gemma4-agent/analysis/v69_local')
d = root / 'runs/a_v69'
req = [json.loads(l) for l in open(d / 'requests.jsonl')]
ag = [r for r in req if r['kind'] == 'agent']


def txt(m):
    c = m.get('content')
    return c if isinstance(c, str) else ''.join(p.get('text', '') for p in c if isinstance(p, dict)) if isinstance(c, list) else ''


first = ag[0]['body']['messages']
u = '\n'.join(txt(m) for m in first if m['role'] != 'system')
s = '\n'.join(txt(m) for m in first if m['role'] == 'system')
out = [f"agent 요청 {len(ag)}건 (전체 {len(req)})"]
out.append("첫 요청 user의 시간 표기: " + str(re.findall(r'[^\n]*\b\d+(?:\.\d+)? minutes?[^\n]*', u)[:4]))
out.append("첫 요청 user에 'Time allowance: 10.0 minutes': " + str('Time allowance: 10.0 minutes' in u) + ", '8.0 minutes': " + str('8.0 minutes' in u))
out.append("첫 요청 system '8 minutes' 횟수: %d, '10 minutes': %d" % (s.count('8 minutes'), s.count('10 minutes')))
rec = [json.loads(l) for l in open(d / 'work/compare/records.jsonl')][0]
out.append("record: " + json.dumps({k: rec.get(k) for k in ('tool_calls', 'total_llm_calls', 'budget_hit', 'error', 'status', 'wall_seconds', 'agent_duration')}))
t0 = req[0]['t']
out.append("도구 요청 도착 시각(첫 요청 기준 초): " + ', '.join('%d:%.0f' % (r['tool_turn'], r['t'] - t0) for r in ag))
log = (d / 'local.log').read_text()
ex = re.findall(r'\[\s*([\d.]+)s\] 🔧 run_command echo turn (\d+)', log)
out.append("실행된 도구 호출(로그 시각s:번호): " + ', '.join(f"{a}:{b}" for a, b in ex))
out.append("TimeoutExceeded 언급: %d, KeyError=%d Traceback=%d" % (log.count('TimeoutExceeded'), log.count('KeyError'), log.count('Traceback')))
(root / 'chk_time_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
