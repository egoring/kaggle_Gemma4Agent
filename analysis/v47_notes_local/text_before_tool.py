"""text_before_tool.py <compare dir>: e4b 트레이스에서 '도구 호출 앞에 일반 텍스트(사고 제외)가 있는 에이전트 스텝' 비율을 번들별로 센다.

트레이스(ATIF) 구조: 에이전트 스텝의 extra.event_type 이 'thinking'(사고, 도구 호출이 같이 붙음) / 'text'(일반 텍스트) / 'final' / None(도구 호출만).
정의: 도구 호출이 있는 에이전트 스텝(분모) 중
  (i) 그 스텝 자신이 event_type != 'thinking' 이면서 message 가 비어 있지 않거나,
  (ii) 바로 앞 에이전트 스텝이 event_type == 'text' (도구 호출 없는 일반 텍스트 이벤트)
이면 '텍스트 동반'으로 센다. 사고(event_type 'thinking')의 message 는 텍스트로 세지 않는다.
"""
import json, sys, collections
W = sys.argv[1]
recs = [json.loads(l) for l in open(W + '/records.jsonl')]
agg = collections.defaultdict(lambda: [0, 0, 0])  # with_text, steps_with_calls, text_events
for r in sorted(recs, key=lambda r: (r['bundle'], r['instance_id'])):
    t = json.load(open(r['trace_path']))
    ag = [s for s in t['steps'] if s['source'] == 'agent']
    n = k = te = 0
    for i, s in enumerate(ag):
        et = (s.get('extra') or {}).get('event_type')
        if et == 'text':
            te += 1
        if not s.get('tool_calls'):
            continue
        n += 1
        own = et not in ('thinking',) and bool((s.get('message') or '').strip())
        prev = i > 0 and (ag[i - 1].get('extra') or {}).get('event_type') == 'text'
        if own or prev:
            k += 1
    a = agg[r['bundle']]
    a[0] += k; a[1] += n; a[2] += te
    print(r['bundle'], r['instance_id'], 'status', r['status'], 'parse_err', r['parse_error_hits'], 'tool_calls', r['tool_calls'],
          'submit_patch', sum(1 for s in ag for c in (s.get('tool_calls') or []) if c['function_name'] == 'submit_patch'),
          'steps_with_calls', n, 'with_text', k, 'text_events', te, 'agent_wall_s', r['agent_wall_s'], 'error', r['error'])
for b, (k, n, te) in agg.items():
    print('TOTAL', b, f'{k}/{n} = {k / n:.1%}' if n else 'n/a', 'text_events', te)
