import json, sys, collections
W = sys.argv[1]  # .../work/compare
P = sys.argv[2]  # proxy jsonl
recs = [json.loads(l) for l in open(W + '/records.jsonl')]
out = []
for r in recs:
    tr = json.load(open(r['trace_path']))
    steps = tr.get('steps', [])
    calls = []  # (step_idx, name)
    for i, s in enumerate(steps):
        for t in (s.get('tool_calls') or []):
            calls.append((i, t.get('function_name')))
    sub = [c for c in calls if c[1] == 'submit_patch']
    after = 0
    if sub:
        first_i = sub[0][0]
        after = sum(1 for c in calls if c[0] > first_i or (c[0] == first_i and c[1] != 'submit_patch'))
        # 같은 단계 안의 다른 호출은 병렬 호출이므로 별도 표기하지 않고 포함
    out.append(dict(bundle=r['bundle'], task=r['instance_id'], status=r['status'], parse_err=r['parse_error_hits'], tool_calls=r['tool_calls'], submit_patch_calls=len(sub),
                    calls_after_first_submit=after if sub else None, budget_hit=r['budget_hit'], agent_wall_s=r['agent_wall_s'], patch_chars=r['agent_patch_chars'], error=r['error'], start_utc=r['start_utc']))
json.dump(out, open(W + '/../../e4b_summary.json', 'w'), ensure_ascii=False, indent=1)
for o in sorted(out, key=lambda o: (o['bundle'], o['task'])):
    print(o['bundle'], o['task'], o['status'], 'parse', o['parse_err'], 'submit', o['submit_patch_calls'], 'after', o['calls_after_first_submit'], 'tools', o['tool_calls'], o['budget_hit'], o['agent_wall_s'], o['error'])
# proxy: presence_penalty by time window per bundle record
import datetime as dt
px = [json.loads(l) for l in open(P)]
print('proxy total', len(px))
cnt = collections.Counter(str(p['keys'].get('presence_penalty')) for p in px)
print('presence_penalty values over all requests:', dict(cnt))
rs = sorted(recs, key=lambda r: r['start_utc'])
for r in rs:
    t0 = dt.datetime.fromisoformat(r['start_utc']).timestamp()
    t1 = t0 + (r['task_wall_s'] or 0) + 3
    sel = [p for p in px if t0 <= p['t'] <= t1]
    print(r['bundle'], r['instance_id'], 'requests', len(sel), 'presence_penalty', dict(collections.Counter(str(p['keys'].get('presence_penalty')) for p in sel)))
