"""항목 5: 가짜 LLM 렌더링 확인. 사용: python3 -B analysis/v67_local/c5_check.py"""
import json
from pathlib import Path
d = Path('~/kaggle/gemma4-agent/analysis/v67_local/runs/a_v67')
KEY = "git log --first-parent -m --full-diff -n 30 --name-only --format= -- PATH | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10"
LINE2 = "- After your edit: the changed-together check above (one call), then one compile check"
LINE1 = "- Right after your first successful source edit, run this once, with PATH replaced by the file you edited:"


def text_of(m):
    c = m.get('content')
    return c if isinstance(c, str) else ''.join(p.get('text', '') for p in c if isinstance(p, dict)) if isinstance(c, list) else ''


out = []
log = (d / 'local.log').read_text()
req = [json.loads(l) for l in open(d / 'requests.jsonl')]
agents = [r for r in req if r['kind'] == 'agent']
rec = [json.loads(l) for l in open(d / 'work/compare/records.jsonl')]
sysm = lambda r: '\n'.join(text_of(m) for m in r['body']['messages'] if m['role'] == 'system')
s0 = sysm(agents[0])
out.append(f"requests={len(req)} agent={len(agents)} KeyError={log.count('KeyError')} Traceback={log.count('Traceback')}")
out.append('record: ' + json.dumps({k: rec[0].get(k) for k in ('bundle', 'instance_id', 'status', 'error', 'parse_error_hits', 'tool_calls', 'total_llm_calls')}))
out.append(f"첫 요청 system: 명령 줄 {s0.count(KEY)}회, 도입 줄 {s0.count(LINE1)}회, 예산 줄 {s0.count(LINE2)}회, 옛 예산 줄 {s0.count('- After your edit: one compile check')}회, 길이 {len(s0)}자")
out.append('모든 agent 요청 system의 명령 줄 횟수 집합: ' + str(sorted({sysm(r).count(KEY) for r in agents})))
(d / 'first_system.txt').write_text(s0)
Path('~/kaggle/gemma4-agent/analysis/v67_local/c5_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
