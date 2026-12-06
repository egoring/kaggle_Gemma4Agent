"""C2~C4 검사: 블록 단어·토큰, 중괄호, 오염 (a)~(c). 사용: python3 -B analysis/v59_local/check_v59.py"""
import json, re, sys
from pathlib import Path
R = Path('~/kaggle/gemma4-agent')
sel = json.load(open(R / 'analysis/v59_demo_select.json'))
block = sel['block_text']
sysmd = (R / 'submissions/v59_fewshot_demo/prompts/system.md').read_text()
base = (R / 'submissions/v36_nograph/prompts/system.md').read_text()
assert sysmd == base + '\n' + block or sysmd.endswith(block), 'system.md 끝이 블록과 다름'
print('== C2')
w = len(block.split())
print(f'블록 단어 {w} (기준 250~450):', 'PASS' if 250 <= w <= 450 else 'FAIL')
print(f'system.md 전체 단어: v36 {len(base.split())} -> v59 {len(sysmd.split())}')
from tokenizers import Tokenizer
tok = Tokenizer.from_file(str(R / 'data/lora_p1/tok/train_q4_0_unq/tokenizer.json'))
tb = len(tok.encode(block).ids)
print(f'블록 토큰(Gemma tokenizer.json 실측) {tb} (기준 ≤800):', 'PASS' if tb <= 800 else 'FAIL')
print(f'system.md 토큰: v36 {len(tok.encode(base).ids)} -> v59 {len(tok.encode(sysmd).ids)}')
print('== C3')
print('블록 { 개수', block.count('{'), '} 개수', block.count('}'), 'PASS' if block.count('{') == 0 and block.count('}') == 0 else 'FAIL')
print('== C4 오염')
ids = set()
for f in ('valset_v2.txt', 'valset_v3b.txt', 'valset_v4.txt'):
    ids |= {l.strip() for l in open(R / 'data/valset' / f) if l.strip()}
pub = {json.loads(l)['instance_id'] for l in open(R / 'data/raw/tasks.jsonl')}
print(f'V4∪V2∪V3b {len(ids)}개, 공개 과제 {len(pub)}개')
hit = [i for i in ids | pub if i in block]
hit2 = [i for i in ids | pub if re.search(r'\b' + re.escape(i.split('_')[-1]) + r'\b', block) and False]
print('(a) 블록에 포함된 id (109 ∪ 공개129):', len(hit), hit, 'PASS' if not hit else 'FAIL')
repo = sel['picked']['repository']
print('(b) 고른 궤적 repository:', repo, 'task_id:', sel['picked']['task_id'],
      'PASS' if not re.search(r'fastapi|httpx|requests|rich|starlette', repo, re.I) else 'FAIL')
m = list(re.finditer(r'fastapi|httpx|starlette', block, re.I))
print('(c) fastapi|httpx|starlette:', len(m), 'PASS' if not m else 'FAIL')
m2 = [(x.start(), block[max(0, x.start() - 30):x.end() + 30].replace('\n', ' ')) for x in re.finditer(r'\b(rich|requests?)\b', block, re.I)]
print('(c2) rich|requests 단어 위치:', len(m2), m2)
# 키트 궤적이 대회 저장소 과제를 쓰지 않았는지(스펙): 후보 전체 repository
print('후보 repository 목록:', [c['repository'] for c in sel['candidates']])
