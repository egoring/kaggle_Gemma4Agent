"""변이 시험 (kanban t_0f1f0767): 판정 기준값 0.5, 0.8, 0.90(v31 ④·v32 ③ 각각), 0.20, 0.85 와 참고 상수(1.3, 2000, 60, 대조 슬랙 1)를 위·아래로 바꾼 복사본에서
tests/actbatch_summary 가 실패해야 한다. 원본은 건드리지 않는다(analysis/ 와 tests/ 를 임시 폴더에 복사해 거기서만 바꾼다).
실행: python3 tests/actbatch_summary/mutation_check.py     종료코드 0 = 기준값마다 (위/아래 변이 모두) 테스트가 실패했고 원본은 통과.
테스트는 pytest(.cache/pytest_shim 이 있으면 PYTHONPATH 에 추가; tests/run_tests.sh 와 같은 방식)로 돌린다. pytest 가 없으면 파일을 직접 실행한다."""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_REL = os.path.join("analysis", "actbatch_summary.py")
# (이름, 원문, [변이 원문...])  — 원문은 소스에서 정확히 한 번 나와야 한다
MUTATIONS = [
    ("v31 ① 0.5", "V31_HEAVY_RATIO = 0.5 ", ["V31_HEAVY_RATIO = 0.45 ", "V31_HEAVY_RATIO = 0.55 "]),
    ("v31 ② 0.8", "V31_TOKEN_RATIO = 0.8 ", ["V31_TOKEN_RATIO = 0.75 ", "V31_TOKEN_RATIO = 0.85 "]),
    ("v31 ④ 0.90", "V31_TIME_RATIO = 0.90 ", ["V31_TIME_RATIO = 0.85 ", "V31_TIME_RATIO = 0.95 "]),
    ("v32 ③ 0.90", "V32_TIME_RATIO = 0.90 ", ["V32_TIME_RATIO = 0.85 ", "V32_TIME_RATIO = 0.95 "]),
    ("v32 ① 0.20", "V32_MULTI_MIN = 0.20 ", ["V32_MULTI_MIN = 0.15 ", "V32_MULTI_MIN = 0.25 "]),
    ("v32 ② 0.85", "V32_TURN_RATIO = 0.85 ", ["V32_TURN_RATIO = 0.80 ", "V32_TURN_RATIO = 0.90 "]),
    ("참고 1.3x (v31 ③)", "V31_PY_NOTE_RATIO = 1.3 ", ["V31_PY_NOTE_RATIO = 1.2 ", "V31_PY_NOTE_RATIO = 1.4 "]),
    ("heavy 하한 2000", "HEAVY_TOKENS = 2000 ", ["HEAVY_TOKENS = 1999 ", "HEAVY_TOKENS = 2001 "]),
    ("60초 스텝", "STEP60_S = 60 ", ["STEP60_S = 59 ", "STEP60_S = 61 "]),
    ("대조 슬랙 1", "RESOLVED_SLACK = 1 ", ["RESOLVED_SLACK = 0 ", "RESOLVED_SLACK = 2 "]),
    # 개정 1 (t_edb49838)
    ("완주 하한 8", "MIN_COMPLETE = 8 ", ["MIN_COMPLETE = 7 ", "MIN_COMPLETE = 9 "]),
    ("v32 ④(b) 파서 슬랙 1", "V32_PARSE_SLACK = 1 ", ["V32_PARSE_SLACK = 0 ", "V32_PARSE_SLACK = 2 "]),
    ("v32 ④(c) 발생 과제 슬랙 2", "V32_MAL_TASK_SLACK = 2 ", ["V32_MAL_TASK_SLACK = 1 ", "V32_MAL_TASK_SLACK = 3 "]),
]
# 정의 변이: 되돌리면 테스트가 실패해야 한다
RULE_MUTATIONS = [
    ("v31 지시 불이행: ①②가 둘 다 미달", "not_followed = s[1] == FAIL and s[2] == FAIL", ["not_followed = s[1] == FAIL or s[2] == FAIL"]),
    ("v32 지시 불이행: ① 미달", "_final(conds, s[1] == FAIL, (2, 3, 4))", ["_final(conds, False, (2, 3, 4))"]),
    ("v31 최종에 ③(참고) 제외", "_final(conds, not_followed, (4, 5))", ["_final(conds, not_followed, (1, 2, 4, 5))"]),
    # 개정 1: 옛 ④ 규칙 변이 2개(깨진 인수 합계 <= v10 / 파서+하네스 오류 0)는 그 코드가 사라져서 새 ④ 의 같은 자리 규칙으로 옮겼다.
    ("v32 ④(c) 발생 과제 수 <= v10 + 2 (경계 포함)", 'ma_ok = c["mal_tasks"] <= ml', ['ma_ok = c["mal_tasks"] < ml']),
    ("v32 ④(b) 파서 오류 판정 포함", 'pa_ok = c["parse_err"] <= pl', ["pa_ok = True"]),
    ("v32 ④(a) 하네스 오류는 v10 쪽도 본다", 'ha_ok = not b["harness"] and not c["harness"]', ['ha_ok = not c["harness"]']),
    ("다중 호출 턴 = 호출 2개 이상", "if len(tcs) >= 2:", ["if len(tcs) >= 3:"]),
    # 개정 1 신규 규칙 변이: (c)를 발생 과제 수 대신 깨진 인수 합계로 바꾸면 잡혀야 한다
    ("[신규] v32 ④(c) 발생 과제 수 대신 합계", 'ma_ok = c["mal_tasks"] <= ml', ['ma_ok = c["malformed"] <= b["malformed"] + V32_MAL_TASK_SLACK']),
    ("[신규] 완주 하한 적용 제거(v31)", "final = _min_complete(_final(conds, not_followed, (4, 5)), n)", ["final = _final(conds, not_followed, (4, 5))"]),
]


def run_tests(workdir):
    cmd = [sys.executable, "-B", "-m", "pytest", "tests/actbatch_summary", "-q", "-x", "-p", "no:cacheprovider"]
    env = dict(os.environ)
    shim = os.path.join(ROOT, ".cache", "pytest_shim")
    if os.path.isdir(shim):
        env["PYTHONPATH"] = shim + os.pathsep + env.get("PYTHONPATH", "")
    p = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, env=env)
    if "No module named pytest" in p.stderr:   # pytest 없음 -> 파일 직접 실행
        p = subprocess.run([sys.executable, "-B", "tests/actbatch_summary/test_actbatch_summary.py"], cwd=workdir, capture_output=True, text=True)
        return p.returncode, f"직접 실행: ok {p.stdout.count('ok  ')} / FAIL {p.stdout.count('FAIL')}"
    return p.returncode, (p.stdout.strip().splitlines() or [""])[-1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for d in ("analysis", "tests"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d), ignore=shutil.ignore_patterns("__pycache__", "l1_probe", "*.pyc", "budget_prep_local", "pub_ideas"))
        src = os.path.join(tmp, SRC_REL)
        orig = open(src, encoding="utf-8").read()
        rc, last = run_tests(tmp)
        print(f"원본(변이 없음): 종료코드 {rc} — {last}")
        ok = rc == 0
        caught = 0
        for name, old, news in MUTATIONS:
            assert orig.count(old) == 1, (name, old, orig.count(old))
            res = []
            for new in news:
                open(src, "w", encoding="utf-8").write(orig.replace(old, new))
                rc, last = run_tests(tmp)
                res.append(rc != 0)
                print(f"  변이 {name}: {new.split('= ', 1)[1].strip()!r:8} -> {'잡힘' if rc else '못 잡음'} ({last})")
            caught += all(res)
            ok = ok and all(res)
        rcaught = 0
        for name, old, news in RULE_MUTATIONS:
            assert orig.count(old) == 1, (name, old, orig.count(old))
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
