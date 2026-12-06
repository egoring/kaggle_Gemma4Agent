"""항목 6 보조: e4b 실행에서 모델이 변경-동시 명령을 쳤는지·종료 코드. 판정에 안 씀(참고)."""
import json, glob
base = '~/kaggle/gemma4-agent/analysis/v67_local/e4b_v67_nog_cochange/run/work/compare'
out = []
for f in sorted(glob.glob(base + '/**/trace_*.json', recursive=True)):
    d = json.load(open(f))
    steps = d.get('steps', [])
    typed = 0
    lines = []
    for s in steps:
        if s.get('source') != 'agent':
            continue
        for c in s.get('tool_calls') or []:
            if c.get('function_name') == 'run_command':
                cmd = str((c.get('arguments') or {}).get('command', ''))
                if 'git log' in cmd and '--name-only' in cmd:
                    typed += 1
                    o = s.get('observation') or {}
                    content = (o.get('content') if isinstance(o, dict) else '') or ''
                    try:
                        dd = json.loads(content)
                    except Exception:
                        dd = {}
                    if not isinstance(dd, dict):
                        dd = {}
                    lines.append('   cmd: ' + cmd[:220])
                    lines.append(f'   exit_code={dd.get("exit_code")} stdout[:200]={str(dd.get("stdout", ""))[:200]!r}')
    out.append(f'{f.split("/")[-1]}: steps={len(steps)} typed={typed}')
    out += lines
open('~/kaggle/gemma4-agent/analysis/v67_local/e4b_cmd_use.txt', 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
