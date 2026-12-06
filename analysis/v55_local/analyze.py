# 가짜 LLM 요청 기록 분석: python3 analyze.py <requests.jsonl> <tasks.jsonl> <task_id> [--excerpt]
import json, sys

req = [json.loads(l) for l in open(sys.argv[1])]
rows = [json.loads(l) for l in open(sys.argv[2])]
task = next(r for r in rows if r['instance_id'] == sys.argv[3])
issue = task['problem_statement']
PH = '{problem_description}'


def text_of(m):
    c = m.get('content')
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return ''.join(p.get('text', '') for p in c if isinstance(p, dict))
    return ''


print(f'issue chars={len(issue)} bytes={len(issue.encode())}')
first_agent = True
for i, r in enumerate(req, 1):
    msgs = r['body']['messages']
    sysm = [text_of(m) for m in msgs if m['role'] == 'system']
    user = [text_of(m) for m in msgs if m['role'] == 'user']
    sys_txt = '\n'.join(sysm)
    other = '\n'.join(text_of(m) for m in msgs if m['role'] != 'system')
    summ_user = [u for u in user if 'For context' in u or 'FAKE-SUMMARY' in u]
    print(f"#{i} {r['kind']:10s} turn={r['tool_turn']} msgs={len(msgs)} roles={''.join(m['role'][0] for m in msgs)} "
          f"sys_has_issue={issue in sys_txt} sys_placeholder={PH in sys_txt} sys_issue_last_block={(issue + chr(10) * 2 + 'You are an agent') in sys_txt} "
          f"nonsys_has_issue={issue in other} summary_in_user={len(summ_user)} stream={r['stream']}")
if '--excerpt' in sys.argv:
    def show(i):
        r = req[i - 1]
        msgs = r['body']['messages']
        print(f'\n===== request #{i} ({r["kind"]}) =====')
        for m in msgs:
            t = text_of(m)
            if m['role'] == 'system':
                print(f"[system {len(t)} chars] ...{t[-(len(issue) + 450):]}")
            else:
                print(f"[{m['role']}] {t[:260]!r}{' ...' if len(t) > 260 else ''}" + (f" tool_calls={[c['function']['name'] for c in m.get('tool_calls', [])]}" if m.get('tool_calls') else ''))
    first_a = next(i for i, r in enumerate(req, 1) if r['kind'] == 'agent')
    show(first_a)
    summ = [i for i, r in enumerate(req, 1) if r['kind'] == 'summarizer']
    if summ:
        post = next((i for i, r in enumerate(req, 1) if r['kind'] == 'agent' and i > summ[0]), None)
        print('\nsummarizer requests:', summ)
        if post:
            show(post)
