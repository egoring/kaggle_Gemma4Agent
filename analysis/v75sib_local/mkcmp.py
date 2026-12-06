# v75sib 가짜 LLM 확인용 커널 생성: 실제 compare_v75sib 설정(번들 v75_nog_sibling)을 만들고 TASK_IDS 만 시험 과제로 바꾼다 — 로컬 전용, 번들·kernels/ 는 건드리지 않는다.
# 사용: python3 mkcmp.py <번들이름(v75_nog_sibling)> <출력 폴더> TASK_ID[,TASK_ID...]
import sys, re
sys.path.insert(0, '~/kaggle/gemma4-agent/src')
import make_compare2_kernel as m
from pathlib import Path
name = sys.argv[1]
assert name == 'v75_nog_sibling', name
src, meta, tasks = m.build(m.CONFIGS['v75sib'])
ids = sys.argv[3].split(',')
src, n = re.subn(r'^TASK_IDS = \[.*?\]', 'TASK_IDS = ' + repr(ids), src, count=1, flags=re.M)
assert n == 1
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
(out / 'compare_v75sib.py').write_text(src, encoding='utf-8')
print('ok', name, len(src))
