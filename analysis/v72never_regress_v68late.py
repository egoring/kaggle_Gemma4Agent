"""회귀 확인: v72never 새 번호 규칙으로 v68late(21실행)를 다시 계산. 기대: L'=1, M'=9(도구 상한 5, 제출 4), 번호 불일치 0."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v72never_verdict as V  # noqa: E402

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
d = os.path.join(R, "results/compare_v68late/raw/compare")
bd = [os.path.join(d, x) for x in sorted(os.listdir(d)) if os.path.isdir(os.path.join(d, x))][0]
v = V.verdict(bd, d + "/records.jsonl", os.path.join(R, "results/compare_v68late/v4_grade_v68_nog_tools34.jsonl"), os.path.join(R, "data/raw/tasks.jsonl"))
print("n", v["n_runs"], "L'", v["Lp"], "M'", v["Mp"], v["Mp_by_end"], "불일치", len(v["num_mismatch"]), v["num_mismatch"], "판정", v["final"])
ok = v["Lp"] == 1 and v["Mp"] == 9 and v["Mp_by_end"]["tool"] == 5 and v["Mp_by_end"]["none"] == 4 and not v["num_mismatch"]
print("REGRESSION OK" if ok else "REGRESSION DIFF")
