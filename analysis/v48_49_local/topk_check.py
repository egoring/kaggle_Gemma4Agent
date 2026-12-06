"""logproxy jsonl 에서 요청 본문의 top_k 값을 센다 (t_39ac01b5). 사용: python3 topk_check.py <proxy jsonl>
top_k 가 없는 요청은 어떤 요청인지(메시지 수·본문 키)도 낸다. 번들별 배정은 하지 않는다(시각 배정이 어긋났다)."""
import json, sys, collections
px = [json.loads(l) for l in open(sys.argv[1])]
print('requests', len(px))
print('top_k values:', dict(collections.Counter(str(p['keys'].get('top_k')) for p in px)))
print('top_k in body_keys:', sum('top_k' in p['body_keys'] for p in px), '/', len(px))
print('first body (no messages/tools):', json.dumps(px[0]['body_nomsg']))
for i, p in enumerate(px):
    if 'top_k' not in p['body_keys']:
        print('no top_k: request', i, 'n_msgs', p['n_msgs'], 'body_keys', p['body_keys'])
