"""로깅 프록시 jsonl + records.jsonl 로 요청 본문의 top_p/top_k 를 번들별로 센다 (t_b19b73c0).
사용: python3 req_check.py <proxy.jsonl> <records.jsonl>
번들 배정: records 의 start_utc 는 실제 요청 시각과 약 2.5분 어긋나(기록 시점이 늦음) 시각 창을 쓰지 않는다.
대신 실행이 순차이므로 프록시 요청을 '첫 턴(messages 2개)' 마다 끊어 records 의 start 순서(번들 순서)로 배정한다."""
import json, sys, collections
px = [json.loads(l) for l in open(sys.argv[1])]
recs = sorted([json.loads(l) for l in open(sys.argv[2])], key=lambda r: r['start_utc'])
for r in recs:
    print(r['bundle'], r['instance_id'], 'status', r['status'], 'parse_err', r['parse_error_hits'], 'tools', r['tool_calls'],
          'budget_hit', r['budget_hit'], 'error', r['error'], 'wall', r['task_wall_s'])
print('requests', len(px))
segs = []
for p in px:
    if p['n_msgs'] == 2:
        segs.append([])
    segs[-1].append(p)
assert len(segs) == len(recs), (len(segs), len(recs))
for r, sel in zip(recs, segs):
    c = lambda k: dict(collections.Counter(str(p['keys'].get(k)) for p in sel))
    print(r['bundle'], 'requests', len(sel), 'top_p', c('top_p'), 'top_k', c('top_k'), 'temperature', c('temperature'))
    print('  first body (no messages/tools):', json.dumps(sel[0]['body_nomsg']))
    for p in sel:
        if p['n_msgs'] == 1:
            print('  1-message request body_keys', p['body_keys'])
