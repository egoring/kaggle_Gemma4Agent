# 로컬 e4b 실행용 비교 커널(7번들) 생성 — 템플릿은 actbatch 설정 (kanban t_ce17846a)
import sys, hashlib
sys.path.insert(0, '~/kaggle/gemma4-agent/src')
import make_compare2_kernel as m
from pathlib import Path
names = ["v37_penalty", "v38_contract", "v39_donestop", "v40_edit9", "v41_gitstatus", "v42_testsel", "v43_altcause"]
cfg = dict(m.CONFIGS['actbatch'])
cfg['bundles'] = [(n, hashlib.sha256(open(f'~/kaggle/gemma4-agent/submissions/{n}.zip', 'rb').read()).hexdigest()) for n in names]
src, meta, tasks = m.build(cfg)
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
(out / 'compare_actbatch.py').write_text(src, encoding='utf-8')
print('ok', tasks, len(src))
