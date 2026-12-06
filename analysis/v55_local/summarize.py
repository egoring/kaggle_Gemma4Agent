# 각 실행의 records / 로그 / 요청 분석을 한 번에 요약해 summary 파일로 쓴다. 사용: python3 summarize.py
import json, subprocess, re
from pathlib import Path
base = Path('~/kaggle/gemma4-agent/analysis/v55_local')
RUNS = [('a_v55', 'rich_3535', 'data/raw'), ('a_v36', 'rich_3535', 'data/raw'), ('c_brace_v55', 'rich_3535', 'analysis/v55_local/data_brace'),
        ('c_brace_v36', 'rich_3535', 'analysis/v55_local/data_brace'), ('d_hints_v55', 'rich_3535', 'analysis/v55_local/data_hints'),
        ('e_long_v36', 'fastapi_14463', 'data/raw'), ('e_long_v55', 'fastapi_14463', 'data/raw')]
out = []
for name, tid, dd in RUNS:
    d = base / 'runs' / name
    log = (d / 'local.log').read_text()
    rec = [json.loads(l) for l in open(d / 'work/compare/records.jsonl')]
    out.append(f'=== {name} task={tid} data={dd}')
    out.append(f"  log: KeyError={len(re.findall('KeyError', log))} Traceback={log.count('Traceback')} exit={re.findall(r'exit (\\d+)', log)[-1:]}")
    for r in rec:
        out.append('  record: ' + json.dumps({k: r.get(k) for k in ('bundle', 'instance_id', 'status', 'error', 'parse_error_hits', 'tool_calls', 'total_llm_calls')}))
    p = subprocess.run(['python3', str(base / 'analyze.py'), str(d / 'requests.jsonl'), '~/kaggle/gemma4-agent/' + dd + '/tasks.jsonl', tid], capture_output=True, text=True, cwd='~/kaggle/gemma4-agent')
    out.append(p.stdout + p.stderr)
(base / 'render_summary.txt').write_text('\n'.join(out))
print('\n'.join(out))
