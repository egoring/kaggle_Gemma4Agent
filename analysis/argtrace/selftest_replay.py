import json, sys
sys.path.insert(0, '~/kaggle/gemma4-agent/analysis/argtrace')
import replay_plan as rp
sites = rp.select_sites('~/kaggle/gemma4-agent/data/argtrace/cases.jsonl', 10)
print(len(sites))
for s in sites:
    m = rp.restore_messages(s['trace'], s['step'])
    print(s['bundle'], s['task'], s['step'], s['tool'], s['kind'], 'msgs', len(m), [x['role'] for x in m][:4], '...', m[-1]['role'])
print('est minutes', round(rp.estimate_minutes(), 1), 'worst(4096 tok)', round(rp.estimate_minutes(completion_tokens=4096), 1))
D = '<|"|>'
print(rp.classify_raw('<|channel>thought\nx<channel|><|tool_call>call:edit_file{a:%sv`,b:%sw%s}<tool_call|>' % (D, D, D)))
print(rp.classify_raw('<|channel>thought\nx<channel|><|tool_call>call:edit_file{a:%sv%s,b:%sw%s}<tool_call|>' % (D, D, D, D)))
print(rp.classify_raw('<|channel>thought\nx<|tool_call>call:edit_file{a:%sv%s}<tool_call|>' % (D, D)))
