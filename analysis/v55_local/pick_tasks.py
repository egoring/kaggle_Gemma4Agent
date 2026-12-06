"""공개 과제 중 이슈 길이·hints 유무 조사 (렌더 확인용 과제 선택)."""
import json
rows = [json.loads(l) for l in open('data/raw/tasks.jsonl')]
print('keys', sorted(rows[0].keys()))
L = sorted(rows, key=lambda r: -len(r['problem_statement']))
print('longest', [(r['instance_id'], len(r['problem_statement']), bool((r.get('hints_text') or '').strip())) for r in L[:3]])
for iid in ('rich_3535', 'rich_3772'):
    r = next(x for x in rows if x['instance_id'] == iid)
    print(iid, len(r['problem_statement']), 'hints', len((r.get('hints_text') or '').strip()))
nh = [r['instance_id'] for r in rows if not (r.get('hints_text') or '').strip()]
wh = [r['instance_id'] for r in rows if (r.get('hints_text') or '').strip()]
print('no hints', len(nh), nh[:3], 'with hints', len(wh), wh[:3])
import os
for r in L[:1]:
    print(r['instance_id'], 'snapshot exists', [f for f in os.listdir('data/raw/snapshots') if r['instance_id'] in f])
print([ (i, i in set(nh)) for i in ('rich_3535','rich_3772')])
