# 모든 제출 노트북 재생성 (기존 것은 git 변화 0이어야 함)
import hashlib, subprocess, sys, pathlib
root = pathlib.Path('~/kaggle/gemma4-agent')
old = sorted(p.name[len('submit_'):] for p in (root / 'kernels').glob('submit_*') if p.is_dir())
new = ["v37_penalty", "v38_contract", "v39_donestop", "v40_edit9", "v41_gitstatus", "v42_testsel", "v43_altcause"]
for n in dict.fromkeys([n for n in old if n != 'v1_public_top'] + new):
    z = root / 'submissions' / (n + '.zip')
    if not z.exists():
        print('nozip', n); continue
    r = subprocess.run([sys.executable, '-B', str(root / 'src/make_submit_kernel.py'), n, hashlib.sha256(z.read_bytes()).hexdigest()], capture_output=True, text=True)
    if r.returncode:
        print(n, 'ERR', r.stderr[-300:])
r = subprocess.run([sys.executable, '-B', str(root / 'src/make_submit_kernel.py')], capture_output=True, text=True)
print('v1', r.returncode)
