"""analysis/v4ab12/quota_estimate_ab12.py : 같은 커널 A/B 커널 2개(v4ab12_k1/k2)의 벽시계·쿼터 추정 (카드 t_149d4ef8). CPU 만, 추정이다(실측 아님).

근거(실측): data/v4full_v78_gpu/k1, k2 = v10(base) 팔을 같은 L4x4 에서 돌린 기존 기록(과제 54개씩; 커널마다 팔 2개: v10 과 v78).
  - 서버 기동 = run_meta.json 의 S?_server_base 단계(start~end)  - 과제 시간 = harness_records.jsonl 의 base 행 task_wall_s 합  - 커널 실제 경과 = v4sub_kernel_summary.json 의 total_elapsed_s (v78 팔 포함)
  추정(전형) = setup 6 분 + 서버 기동 × 2(두 서버; v10 서버 기동 실측을 두 번) + v10 과제 시간 합 × (1 + 배율) + final 4 분.   배율 = v12 팔 시간 / v10 팔 시간: 1.0(같음) 과 1.10(AGENTS §1-6 관문 한도). v12 가 v10 과 같은 8분 번들이라 1.0 이 기준이고 시간 차이는 모른다.
  상한 = 단계 한도 합(setup 6 + server 15 × 2 + harness 315 × 2 + final 4 = 670 분); TOTAL 한도는 690 분.
  참고 = v4full_v78 커널의 실제 경과(v10 팔 + v78 팔, v78 은 어댑터 때문에 더 느렸다). 카드의 9.5~10.9 h 범위는 이 값에서 나왔다.
쿼터 = 2 × 벽시계 (L4x4 는 쿼터를 2배 차감, AGENTS §2). 주간 쿼터 30 h(11/28 09:00 KST 초기화) 와 남은 양은 이 스크립트가 모른다: 사용자가 Kaggle 화면에서 확인한다.
사용: python3 analysis/v4ab12/quota_estimate_ab12.py
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
from make_v4sub_v78_kernel import AB12, ab12_kernels  # noqa: E402

_spec = importlib.util.spec_from_file_location("v4one_quota_estimate", os.path.join(ROOT, "analysis", "v4one", "quota_estimate.py"))   # v10 팔 실측 읽기(같은 이름 모듈과 부딪치지 않게 경로로 불러온다)
_v4one = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_v4one)
base_reference = _v4one.base_reference

SETUP_MIN, FINAL_MIN = 6.0, 4.0
RATIOS = (1.0, 1.10)


def estimate(ref_dirs=None):
    ref_dirs = ref_dirs or [os.path.join(ROOT, "data", "v4full_v78_gpu", "k1"), os.path.join(ROOT, "data", "v4full_v78_gpu", "k2")]
    ref = base_reference(ref_dirs)
    actual = [json.load(open(os.path.join(d, "v4sub_kernel_summary.json"), encoding="utf-8"))["total_elapsed_s"] / 60 for d in ref_dirs]
    cap = sum(AB12["limits"].values())
    rows = []
    for i, key in enumerate(("k1", "k2")):
        r = ref[i]                                              # k1 = 순서 0..53, k2 = 54..107 (v4ab12 와 같은 과제 구성)
        row = {"kernel": ab12_kernels()[key]["notebook"], "cap_min": cap, "total_limit_min": AB12["total"], "task_ref_min": round(r["task_min"], 1),
               "server_ref_min": round(r["server_min"], 1), "v4full_v78_actual_min": round(actual[i], 1)}
        for ratio in RATIOS:
            row[f"typical_min_x{ratio}"] = round(SETUP_MIN + 2 * r["server_min"] + r["task_min"] * (1 + ratio) + FINAL_MIN, 1)
        rows.append(row)
    return ref, rows


def main():
    ref, rows = estimate()
    print("# 쿼터 추정 — v4ab12_k1/k2 (추정이다; L4x4 는 2배 차감)")
    for r in ref:
        print(f"기준(v10 실측) {os.path.relpath(r['dir'], ROOT)}: 완료 과제 {r['n']}, 과제 시간 합 {r['task_min']:.1f} 분, 평균 {r['mean_task_s']:.0f} s, 서버 기동 {r['server_min']:.1f} 분")
    print("| 커널 | 벽시계 전형 v12=1.0×v10 (분) | 전형 v12=1.10×v10 (분) | 상한=단계 한도 합 (분) | TOTAL 한도 (분) | 참고: v4full_v78 실제 경과 (분) |\n|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['kernel']} | {r['typical_min_x1.0']} (= 6 + 2×서버 {r['server_ref_min']} + 과제 {r['task_ref_min']}×2 + 4) | {r['typical_min_x1.1']} | {r['cap_min']} | {r['total_limit_min']} | {r['v4full_v78_actual_min']} |")
    for ratio in RATIOS:
        tot = sum(r[f"typical_min_x{ratio}"] for r in rows)
        per = ", ".join(f"{r[f'typical_min_x{ratio}'] / 60:.1f}" for r in rows)
        print(f"합계(2개) 전형 v12={ratio}×v10: 벽시계 {tot:.0f} 분 = {tot / 60:.1f} h  →  쿼터(×2, 추정) {2 * tot / 60:.1f} h  (커널별 벽시계 {per} h)")
    cap = sum(r["cap_min"] for r in rows)
    tot_lim = sum(r["total_limit_min"] for r in rows)
    print(f"합계(2개) 상한(단계 한도 합 {cap} 분 = {cap / 60:.1f} h): 쿼터(×2, 추정) {2 * cap / 60:.1f} h  (TOTAL 한도 {tot_lim} 분 기준 최대 {2 * tot_lim / 60:.1f} h)")
    act = sum(r["v4full_v78_actual_min"] for r in rows)
    per_k = ", ".join(f"{r['v4full_v78_actual_min'] / 60:.2f}" for r in rows)
    print(f"참고: v4full_v78 실제 경과 합 {act:.0f} 분 = {act / 60:.1f} h (커널별 {per_k} h) → 쿼터(×2) {2 * act / 60:.1f} h")
    print("주간 쿼터 30 h(11/28 09:00 KST 초기화): 위 어느 값도 30 h 를 넘는다. 사용자는 초과를 감수하기로 했다(11/26). 남은 양은 사용자가 화면에서 확인한다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
