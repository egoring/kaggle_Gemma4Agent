"""변이 시험 (kanban t_bddacadc): 판정 기준값 4개(0.80, +0.10, 1.10, 5)를 위·아래로 바꾼 복사본에서 tests/reviewtool_summary 가 실패해야 한다.
원본은 건드리지 않는다(analysis/ 와 tests/ 를 임시 폴더에 복사해 거기서만 바꾼다). 실행: python3 tests/reviewtool_summary/mutation_check.py
종료코드 0 = 기준값마다 (위/아래 변이 모두) 테스트가 실패했고 원본은 통과."""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_REL = os.path.join("analysis", "reviewtool_summary.py")
# (기준값 이름, 원문, [변이 원문...])
MUTATIONS = [
    ("① 0.80", "CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.10, 60", ["CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.75, 0.10, 60", "CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.85, 0.10, 60"]),
    ("② +0.10", "CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.10, 60", ["CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.05, 60", "CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.15, 60"]),
    ("③ 1.10", "T_MAX, HITS_SLACK, CONTROL_SLACK = 1.10, 1, 1", ["T_MAX, HITS_SLACK, CONTROL_SLACK = 1.05, 1, 1", "T_MAX, HITS_SLACK, CONTROL_SLACK = 1.15, 1, 1"]),
    ("① 분모 5", "MIN_DENOM = 5 ", ["MIN_DENOM = 4 ", "MIN_DENOM = 6 "]),
]
# 설계 보완 1a 규칙 변이 (기준값이 아닌 정의): 되돌리면 테스트가 실패해야 한다
RULE_MUTATIONS = [
    ("예산 집계: 'not found' 부분 문자열 규칙", "or (text.startswith(\"Tool '\") and \"' not found\" in text)", ["or \"not found\" in text.lower()"]),
    ("예산 집계: 필수 인자 누락을 센다", "or (text.startswith(\"Invoking `\") and \"mandatory input parameters are not present\" in text)", ["or False"]),
    ("① 분모 제외: budget_hit 무시", "str(rec.get(\"budget_hit\") or \"\").lower() in (\"tool\", \"time\") or", ["False or"]),
    ("R2: 앞선 reviewer 내부 호출 미반영", "out[\"internal_counted\"] += int(counted)\n                shared += int(counted)", ["out[\"internal_counted\"] += int(counted)"]),
]


def run_tests(workdir):
    p = subprocess.run([sys.executable, "-m", "pytest", "tests/reviewtool_summary", "-q", "-x", "-p", "no:cacheprovider"], cwd=workdir, capture_output=True, text=True)
    return p.returncode, (p.stdout.strip().splitlines() or [""])[-1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for d in ("analysis", "tests"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d), ignore=shutil.ignore_patterns("__pycache__", "l1_probe", "*.pyc"))
        src = os.path.join(tmp, SRC_REL)
        orig = open(src, encoding="utf-8").read()
        rc, last = run_tests(tmp)
        print(f"원본(변이 없음): 종료코드 {rc} — {last}")
        ok = rc == 0
        caught = 0
        for name, old, news in MUTATIONS:
            assert orig.count(old) == 1, (name, old)
            res = []
            for new in news:
                open(src, "w", encoding="utf-8").write(orig.replace(old, new))
                rc, last = run_tests(tmp)
                res.append(rc != 0)
                print(f"  변이 {name}: {new.split('= ', 1)[1]!r:34} -> {'잡힘' if rc else '못 잡음'} ({last})")
            caught += all(res)
            ok = ok and all(res)
        rcaught = 0
        for name, old, news in RULE_MUTATIONS:
            assert orig.count(old) == 1, (name, old)
            open(src, "w", encoding="utf-8").write(orig.replace(old, news[0]))
            rc, last = run_tests(tmp)
            print(f"  규칙 변이 {name}: -> {'잡힘' if rc else '못 잡음'} ({last})")
            rcaught += bool(rc)
            ok = ok and bool(rc)
        open(src, "w", encoding="utf-8").write(orig)
    print(f"기준값 {caught}/{len(MUTATIONS)} 잡힘(위·아래 변이 모두 실패해야 잡힘); 규칙 변이 {rcaught}/{len(RULE_MUTATIONS)} 잡힘")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
