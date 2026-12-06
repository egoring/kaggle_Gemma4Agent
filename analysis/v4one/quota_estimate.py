"""analysis/v4one/quota_estimate.py : 단독 팔 커널 6개의 벽시계·쿼터 추정 (카드 t_83f4519f). CPU 만, 추정이다(실측 아님).

근거(실측): data/v4full_v78_gpu/k1, k2 = v10(base) 팔을 같은 L4x4 에서 돌린 기존 기록 (과제 54개씩).
  - 서버 기동 시간 = run_meta.json 의 S1_server_base 단계(start~end)  - 과제 시간 = harness_records.jsonl 의 base 행 task_wall_s 합
  추정(전형) = setup 6 분 + 서버 기동(실측) + 과제 시간 합(v10 실측) × 배율 + final 4 분
    배율: v46·v12 = 1.0 (v10 과 같은 8분 번들, 프롬프트·도구만 다름 — 시간 차이는 모름)   v69 = 1.25 (번들 최대 시간 10분 / 8분; 이 배율은 상한 쪽 가정이다)
  상한 = 단계 한도 합(setup 6 + server 15 + harness H + final 4) = 커널이 한도 때문에 끝나는 최대 시간(그 안에서 TOTAL 한도가 더 큼)
쿼터 = 2 × 벽시계 (L4x4 는 쿼터를 2배 차감, AGENTS §2). 남은 주간 쿼터는 이 스크립트가 모른다: 사용자가 Kaggle 화면에서 확인한다.
사용: python3 analysis/v4one/quota_estimate.py
"""
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
from make_v4sub_v78_kernel import ONE_SETS, one_kernels, one_limits  # noqa: E402

RATIO = {"v69": 1.25, "v46": 1.0, "v12": 1.0}
SETUP_MIN, FINAL_MIN = 6.0, 4.0


def base_reference(dirs):
    """-> [{dir, n, task_min, server_min, mean_task_s, max_task_s}] (v10 base 팔 실측)"""
    out = []
    for d in dirs:
        recs = [json.loads(ln) for ln in open(os.path.join(d, "harness_records.jsonl"), encoding="utf-8") if ln.strip()]
        base = [r for r in recs if r.get("bundle") == "base" and r.get("status") == "done"]
        meta = json.load(open(os.path.join(d, "run_meta.json"), encoding="utf-8"))
        st = meta["stages"]
        s1 = next(v for k, v in st.items() if k.startswith("S") and k.endswith("_server_base"))
        t0, t1 = s1["start_utc"], s1["end_utc"]
        import datetime
        f = datetime.datetime.fromisoformat
        server_min = (f(t1) - f(t0)).total_seconds() / 60
        out.append({"dir": d, "n": len(base), "task_min": sum(r["task_wall_s"] for r in base) / 60, "server_min": server_min,
                    "mean_task_s": statistics.mean(r["task_wall_s"] for r in base), "max_task_s": max(r["task_wall_s"] for r in base)})
    return out


def estimate(ref_dirs=None):
    ref_dirs = ref_dirs or [os.path.join(ROOT, "data", "v4full_v78_gpu", "k1"), os.path.join(ROOT, "data", "v4full_v78_gpu", "k2")]
    ref = base_reference(ref_dirs)
    rows = []
    for set_name, s in ONE_SETS.items():
        lim = one_limits(set_name)
        for i, key in enumerate(("k1", "k2")):
            r = ref[i]                                          # k1 = 순서 0..53, k2 = 54..107 (같은 과제 구성)
            typ = SETUP_MIN + r["server_min"] + r["task_min"] * RATIO[s["key"]] + FINAL_MIN
            cap = sum(lim.values())
            rows.append({"kernel": one_kernels(set_name)[key]["notebook"], "typical_min": round(typ, 1), "cap_min": cap, "total_limit_min": s["total"], "task_ref_min": round(r["task_min"], 1),
                         "server_ref_min": round(r["server_min"], 1), "ratio": RATIO[s["key"]]})
    return ref, rows


def main():
    ref, rows = estimate()
    print("# 쿼터 추정 (추정이다; L4x4 는 2배 차감)")
    for r in ref:
        print(f"기준(v10 실측) {os.path.relpath(r['dir'], ROOT)}: 완료 과제 {r['n']}, 과제 시간 합 {r['task_min']:.1f} 분, 평균 {r['mean_task_s']:.0f} s, 최대 {r['max_task_s']:.0f} s, 서버 기동 {r['server_min']:.1f} 분")
    print("| 커널 | 벽시계 전형(분) | 벽시계 상한=단계 한도 합(분) | TOTAL 한도(분) | 쿼터 전형(h, ×2) | 쿼터 상한(h, ×2) |\n|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['kernel']} | {r['typical_min']} (= 6 + 서버 {r['server_ref_min']} + 과제 {r['task_ref_min']}×{r['ratio']} + 4) | {r['cap_min']} | {r['total_limit_min']} | {2 * r['typical_min'] / 60:.1f} | {2 * r['cap_min'] / 60:.1f} |")
    tt, tc = sum(r["typical_min"] for r in rows), sum(r["cap_min"] for r in rows)
    print(f"합계(6개): 벽시계 전형 {tt:.0f} 분 = {tt / 60:.1f} h, 상한 {tc} 분 = {tc / 60:.1f} h  →  쿼터(×2, 추정) 전형 {2 * tt / 60:.1f} h, 상한 {2 * tc / 60:.1f} h")
    for name in ONE_SETS:
        sub = [r for r in rows if r["kernel"].startswith(f"v4one_{ONE_SETS[name]['key']}_")]
        print(f"  {name}: 벽시계 전형 {sum(r['typical_min'] for r in sub):.0f} 분, 상한 {sum(r['cap_min'] for r in sub)} 분 → 쿼터 전형 {2 * sum(r['typical_min'] for r in sub) / 60:.1f} h, 상한 {2 * sum(r['cap_min'] for r in sub) / 60:.1f} h")
    return 0


if __name__ == "__main__":
    sys.exit(main())
