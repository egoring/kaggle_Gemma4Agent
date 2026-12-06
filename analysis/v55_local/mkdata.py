# 변형 tasks.jsonl 데이터 폴더 생성 (스냅샷은 data/raw/snapshots 심볼릭 링크)
# 사용: python3 mkdata.py   -> analysis/v55_local/data_{brace,hints}/
import json, os
from pathlib import Path
root = Path('~/kaggle/gemma4-agent')
rows = [json.loads(l) for l in open(root / 'data/raw/tasks.jsonl')]
base = next(r for r in rows if r['instance_id'] == 'rich_3535')
BRACE = base['problem_statement'] + "\n\nExtra notes: use {foo} in the format string, and a literal {{x}} pair, plus a dict like {'a': {'b': 1}} and a lone { brace.\n"
HINTS = "Hint: look at the wrapping code.\n{hint_brace}"
cases = {
    'brace': dict(base, problem_statement=BRACE),                              # (c) 중괄호가 든 이슈, hints 없음
    'hints': dict(base, problem_statement=base['problem_statement'], hints_text=HINTS),   # (d) hints 있음
}
for k, r in cases.items():
    d = root / 'analysis/v55_local' / f'data_{k}'
    d.mkdir(parents=True, exist_ok=True)
    with open(d / 'tasks.jsonl', 'w') as f:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
    link = d / 'snapshots'
    if not link.exists():
        os.symlink(root / 'data/raw/snapshots', link)
    print(k, len(r['problem_statement']), repr(r.get('hints_text'))[:60])
