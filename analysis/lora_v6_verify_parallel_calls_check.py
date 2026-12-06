import json, glob, os
R = '~/kaggle/gemma4-agent/results/lora_v6_verify/raw/harness'
for arm in ('base', 'lora'):
    tot_calls = 0; tot_agent_steps = 0; multi = 0
    for p in sorted(glob.glob(f'{R}/{arm}/traces/trace_*.json')):
        d = json.load(open(p))
        c = 0; a = 0; m = 0
        for st in d['steps']:
            n = len(st.get('tool_calls') or [])
            if n:
                a += 1; c += n
                if n > 1: m += 1
        tot_calls += c; tot_agent_steps += a; multi += m
        if os.path.basename(p) == 'trace_rich_3480.json':
            print(arm, 'rich_3480: tool_call entries', c, 'agent steps with calls', a, 'steps with >1 call', m)
    print(arm, 'total tool_call entries', tot_calls, 'agent steps with calls', tot_agent_steps, 'steps with >1 call', multi)
