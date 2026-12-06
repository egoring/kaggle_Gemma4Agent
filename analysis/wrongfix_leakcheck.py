"""커밋 파일에 대회 데이터(이슈 문장, 정답/테스트 패치의 추가 줄)가 없는지 확인한다.
사용: python3 analysis/wrongfix_leakcheck.py <파일...>   (길이 30자 이상 줄만 검사, 짧은 구두점 줄은 제외)
파일 이름에 '+added:' 접두를 붙이면 git diff의 추가된 줄만 검사한다: +added:docs/x.md"""
import json, sys, os, subprocess
os.chdir('~/kaggle/gemma4-agent')
files = {}
for a in sys.argv[1:]:
    if a.startswith('+added:'):
        p = a[7:]
        d = subprocess.run(['git', 'diff', '-U0', '--', p], capture_output=True, text=True).stdout
        files[a] = '\n'.join(x[1:] for x in d.splitlines() if x.startswith('+') and not x.startswith('+++'))
    else:
        files[a] = open(a, encoding='utf-8', errors='ignore').read()
MIN = 30
hits = 0; checked = 0
for l in open('data/raw/tasks.jsonl'):
    t = json.loads(l)
    needles = [x.strip()[:200] for x in t['problem_statement'].splitlines() if len(x.strip()) >= MIN][:6]
    for k in ('patch', 'test_patch'):
        needles += [ln[1:].strip() for ln in t[k].splitlines() if ln.startswith('+') and not ln.startswith('+++') and len(ln[1:].strip()) >= MIN]
    for n in needles:
        checked += 1
        for f, txt in files.items():
            if n in txt:
                hits += 1
                if hits <= 20: print('HIT', f, t['instance_id'], repr(n[:60]))
print('files', list(files), 'needles checked', checked, 'hits', hits)
