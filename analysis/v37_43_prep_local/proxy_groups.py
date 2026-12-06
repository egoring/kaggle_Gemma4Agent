import json, sys, datetime as dt
W, P = sys.argv[1], sys.argv[2]
recs = [json.loads(l) for l in open(W + '/records.jsonl')]
px = [json.loads(l) for l in open(P)]
print('records (file order): bundle task start_utc agent_wall task_wall llm_calls')
for r in recs:
    print(' ', r['bundle'], r['instance_id'], r['start_utc'][11:19], r['agent_wall_s'], r['task_wall_s'], r['total_llm_calls'])
groups = []
for p in px:
    v = p['keys'].get('presence_penalty')
    if groups and groups[-1][0] == v and p['t'] - groups[-1][2] < 400:
        groups[-1][2] = p['t']; groups[-1][3] += 1
    else:
        groups.append([v, p['t'], p['t'], 1])
print('proxy groups: pp, start, end(UTC), n')
for g in groups:
    print(' ', g[0], dt.datetime.utcfromtimestamp(g[1]).strftime('%H:%M:%S'), dt.datetime.utcfromtimestamp(g[2]).strftime('%H:%M:%S'), g[3])
