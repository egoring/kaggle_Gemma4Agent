"""항목 2: 가짜 LLM 렌더 확인(40 표기, 28 시스템 문구 유지, 40회 수용·41번째 거부). 사용: python3 -B analysis/v72_local/chk.py"""
import json, re
from pathlib import Path
d = Path('~/kaggle/gemma4-agent/analysis/v72_local/runs/a_v72')
req = [json.loads(l) for l in open(d / 'requests.jsonl')]
ag = [r for r in req if r['kind'] == 'agent']


def txt(m):
    c = m.get('content')
    return c if isinstance(c, str) else ''.join(p.get('text', '') for p in c if isinstance(p, dict)) if isinstance(c, list) else ''


first = ag[0]['body']['messages']
u = '\n'.join(txt(m) for m in first if m['role'] != 'system')
s = '\n'.join(txt(m) for m in first if m['role'] == 'system')
out = [f"agent 요청 {len(ag)}건 (전체 {len(req)})"]
out.append("첫 요청 user: " + ', '.join(re.findall(r'Tool calls allowance: \d+ calls', u)))
out.append("첫 요청 user 시간: " + ', '.join(re.findall(r'Time allowance: [\d.]+ minutes', u)) + "; system '8 minutes' " + str(s.count('8 minutes')) + "회, '10 minutes' " + str(s.count('10 minutes')) + "회")
out.append("첫 요청 system 문구 'at most 28 tool calls': " + str(s.count('at most 28 tool calls')) + "회, system에 '40' 포함: " + str('40' in s))
rec = [json.loads(l) for l in open(d / 'work/compare/records.jsonl')][0]
out.append("record: " + json.dumps({k: rec.get(k) for k in ('tool_calls', 'total_llm_calls', 'budget_hit', 'error', 'status', 'parse_error_hits')}))
cnt = [sum(1 for m in r['body']['messages'] if m['role'] == 'tool') for r in ag]
out.append("요청별 tool 결과 메시지 수 최대: %d; 마지막 5개 요청: %s" % (max(cnt), cnt[-5:]))
for m in [m for m in ag[-1]['body']['messages'] if m['role'] == 'tool'][-2:]:
    out.append("마지막 tool 메시지: " + txt(m)[:200].replace('\n', ' '))
# 29~40번째 호출이 실제 실행됐는지: tool 결과 메시지에 'budget' 류 거부 문구가 있는지
rej = [i for i, m in enumerate(m for m in ag[-1]['body']['messages'] if m['role'] == 'tool') if 'budget' in txt(m).lower() or 'exceed' in txt(m).lower()]
out.append("거부 문구 포함 tool 메시지 index(0부터): " + str(rej))
log = (d / 'local.log').read_text()
out.append(f"KeyError={log.count('KeyError')} Traceback={log.count('Traceback')}")
Path('~/kaggle/gemma4-agent/analysis/v72_local/chk_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
