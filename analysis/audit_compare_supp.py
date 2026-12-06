"""audit_compare_supp.py : 사후(exploratory) 보조 비교 — 판정 규칙(D)에 쓰지 않는다 (t_621917c8).

audit_compare.py 의 D 는 규칙대로 로컬 V3b(on_startup 과제는 starlette 구버전 휠 환경)와 비교한다. 이 보조 표는 Kaggle 1회차(r1)를
같은 대회 기본 계열 휠로 채점한 로컬 Docker 대조군(controls_v1 = data/raw/wheels, controls_v3_r1/r2)과 비교해
"휠 차이로 생기는 불일치"와 "샌드박스 차이로 생기는 불일치"를 가르는 데 쓴다.
사용: .venv/bin/python analysis/audit_compare_supp.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import audit_compare as C  # noqa: E402

k = C.load_rounds(ROOT / "results/audit_sandbox/audit")
for name, d in (("controls_v1 (대회 기본 wheels, Docker, 1회)", "controls_v1"), ("controls_v3_r1 (wheels_v2+inline_snapshot, Docker)", "controls_v3_r1"),
                ("controls_v3_r2", "controls_v3_r2")):
    loc = {c: C.load_jsonl(ROOT / f"results/{d}/{c}.jsonl") for c in C.CONDS}
    ids = sorted(set(loc["empty"]) & set(loc["gold"]) & set(k["r1"]["empty"]) & set(k["r1"]["gold"]))
    ke, kg = k["r1"]["empty"], k["r1"]["gold"]
    fp = [i for i in ids if ke[i]["resolved"] and not loc["empty"][i]["resolved"]]
    fn = [i for i in ids if not kg[i]["resolved"] and loc["gold"][i]["resolved"]]
    rev_e = [i for i in ids if not ke[i]["resolved"] and loc["empty"][i]["resolved"]]
    rev_g = [i for i in ids if kg[i]["resolved"] and not loc["gold"][i]["resolved"]]
    print(f"## Kaggle r1 vs {name}: n={len(ids)}  FP={len(fp)} {fp}  FN={len(fn)} {fn}")
    print(f"   반대 방향(Kaggle FAIL & 로컬 PASS, empty) {len(rev_e)} {rev_e}")
    print(f"   반대 방향(Kaggle PASS & 로컬 FAIL, gold) {len(rev_g)}")
