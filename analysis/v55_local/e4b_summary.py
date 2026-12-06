# e4b 결과 요약: python3 e4b_summary.py -> e4b_summary.txt (파싱 오류, submit, 압축(요약기) 요청 수, 요청 수)
import json
from pathlib import Path
base = Path('~/kaggle/gemma4-agent/analysis/v55_local')
out = []
for b in ('v36_nograph', 'v55_issue_pin'):
    d = base / f'e4b_{b}'
    px = [json.loads(l) for l in open(d / 'proxy.jsonl')]
    summ = sum(1 for p in px if not p['tool_names'])
    out.append(f'== {b}: proxy requests={len(px)} (with tools={len(px) - summ}, summarizer/no-tools={summ})')
    recs = [json.loads(l) for l in open(d / 'run/work/compare/records.jsonl')]
    for r in recs:
        tp = r['trace_path']
        tr = json.load(open(tp))
        steps = tr.get('steps', [])
        subs = sum(1 for s in steps for t in (s.get('tool_calls') or []) if t.get('function_name') == 'submit_patch')
        out.append('  ' + json.dumps({k: r.get(k) for k in ('instance_id', 'status', 'error', 'parse_error_hits', 'tool_calls', 'total_llm_calls', 'agent_wall_s', 'budget_hit', 'agent_patch_chars')}) + f' submit_patch_calls={subs}')
    # 과제별 요청 수/압축 요청 수: n_msgs==2 가 첫 턴(과제 시작)
    segs = []
    for p in px:
        if p['tool_names'] and p['n_msgs'] == 2:
            segs.append([])
        if segs:
            segs[-1].append(p)
    for r, s in zip(sorted(recs, key=lambda r: r['start_utc']), segs):
        out.append(f"  {r['instance_id']}: requests(from first turn)={len(s)} summarizer={sum(1 for p in s if not p['tool_names'])}")
(base / 'e4b_summary.txt').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
