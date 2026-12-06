"""v16 스모크 커널 재생성이 커밋본과 다른 이유가 내장된 smoke_summary.py 확장분(ec384e3, t_0cde1731) 하나뿐임을 확인한다 (t_c2e16052).
커밋 e113e5e 시점의 smoke_summary.py 를 내장하면 커밋된 커널 바이트와 같아야 한다. 사용: python3 tests/compare/check_v16_regen.py"""
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
import make_smoke_kernel as M  # noqa: E402

old = subprocess.run(["git", "show", "e113e5e:analysis/smoke_summary.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
M.BUNDLE, M.EXPECTED = "v16_navskill", "63728405b19161bdcd0fbd19b7ea89d0b6ffb04f34fa0da9112b7f4a3b23270c"
new_summary = (ROOT / "analysis" / "smoke_summary.py").read_text(encoding="utf-8")
src, _meta, _tasks = M.build()
assert repr(new_summary) in src
src_old = src.replace(repr(new_summary), repr(old))
committed = (ROOT / "kernels/smoke_v16_navskill/smoke_v16_navskill.py").read_text(encoding="utf-8")
print("committed sha", hashlib.sha256(committed.encode()).hexdigest())
print("regen(current smoke_summary) sha", hashlib.sha256(src.encode()).hexdigest(), "same" if src == committed else "DIFFERENT")
print("regen(smoke_summary@e113e5e) sha", hashlib.sha256(src_old.encode()).hexdigest(), "same" if src_old == committed else "DIFFERENT")
