"""reviewtool_noise_ref.py : 참고값 — v23·v24 비교의 v10_temp10 실행 두 번에서 reviewtool_summary 의 CORE 8 전체 정답 hunk 커버리지(실행 간 잡음).
새 판정 정의(분모 = 모든 정답 소스 hunk, ±60행, 같은 파일)를 그대로 쓴다. 판정에는 쓰지 않는다.
사용: python3 analysis/reviewtool_noise_ref.py [--json out.json]"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reviewtool_summary as R  # noqa: E402
import sibling_summary as S  # noqa: E402

ROOT = os.path.dirname(HERE)
RUNS = {"v23 비교의 v10": "data/compare_v23_gpu/compare/v10_temp10", "v24 비교의 v10": "data/compare_v24_gpu/compare/v10_temp10"}


def main(argv):
    tasks = S.load_tasks(os.path.join(ROOT, "data", "raw", "tasks.jsonl"))
    out = {}
    for label, rel in RUNS.items():
        folder = os.path.join(ROOT, rel)
        rows = {i: R.task_row(folder, i, tasks[i]["patch"]) for i in R.CORE_TASKS}
        per = {i: [r["cov_hit"], r["cov_tot"]] for i, r in rows.items()}
        # 두 실행에서 모두 완주한 과제만 합산하려면 status 가 필요하다 -> 아래 완주 판정은 records 로 한다
        recs = {}
        rp = os.path.join(os.path.dirname(folder), "records.jsonl")
        if os.path.exists(rp):
            for ln in open(rp, encoding="utf-8"):
                if ln.strip():
                    r = json.loads(ln)
                    if r.get("bundle") == "v10_temp10":
                        recs[r["instance_id"]] = r.get("status")
        out[label] = {"folder": rel, "per_task": per, "status": {i: recs.get(i) for i in R.CORE_TASKS},
                      "all_core": [sum(v[0] for v in per.values()), sum(v[1] for v in per.values())],
                      "done_only": [sum(per[i][0] for i in per if recs.get(i) == "done"), sum(per[i][1] for i in per if recs.get(i) == "done")],
                      "oos": [sum(per[i][0] for i in R.OOS_TASKS), sum(per[i][1] for i in R.OOS_TASKS)]}
    for label, v in out.items():
        a, b = v["all_core"], v["done_only"]
        print(f"{label}: CORE 8 전체 hunk 커버리지 {a[0]}/{a[1]} = {a[0] / a[1]:.3f}  (완주분만 {b[0]}/{b[1]} = {b[0] / b[1]:.3f}; OOS 4과제 {v['oos'][0]}/{v['oos'][1]})  status={v['status']}")
        print("   과제별 hit/tot:", v["per_task"])
    x, y = (v["done_only"] for v in out.values())
    print(f"두 실행 차(완주분 비율): {abs(x[0] / x[1] - y[0] / y[1]):.3f}")
    if "--json" in argv:
        json.dump(out, open(argv[argv.index("--json") + 1], "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv)
