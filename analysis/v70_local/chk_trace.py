"""항목 2 보조: trace에서 도구 호출별 결과(실행됨/BudgetExceeded)를 번호별로 센다. 사용: python3 -B analysis/v70_local/chk_trace.py"""
import json
from pathlib import Path
p = Path('~/kaggle/gemma4-agent/analysis/v70_local/runs/a_v70/work/compare/v70_nog_time10_tools34/traces/trace_rich_3535.json')
t = json.load(open(p))
res = []  # (번호, 명령, 거부 여부)
for s in t['steps']:
    tcs = s.get('tool_calls') or []
    obs = s.get('observation') or {}
    for i, tc in enumerate(tcs):
        c = json.dumps(obs, ensure_ascii=False)  # 스텝당 도구 호출 1개(관측 content 에 BudgetExceeded 가 실린다)
        res.append((tc.get('function_name') or tc.get('name'), json.dumps(tc.get('arguments'), ensure_ascii=False), 'BudgetExceeded' in c))
out = [f"trace 도구 호출 {len(res)}건"]
for n, (f, a, rej) in enumerate(res, 1):
    if n in (1, 27, 28, 29, 30, 33, 34, 35, 36, 40) or n == len(res):
        out.append(f"#{n} {f} {a[:60]} 거부={rej}")
first_rej = next((n for n, r in enumerate(res, 1) if r[2]), None)
out.append(f"첫 거부 번호: {first_rej}; 거부 아닌 호출 수: {sum(1 for r in res if not r[2])}; 28번째 이후 34번째까지 거부된 수: {sum(1 for n, r in enumerate(res, 1) if 29 <= n <= 34 and r[2])}")
Path('~/kaggle/gemma4-agent/analysis/v70_local/chk_trace_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
