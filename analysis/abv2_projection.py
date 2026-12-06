"""abv2_projection.py : 5h15m(LOOP_DEADLINE) 안에 끝낼 수 있는 짝 수 추정 범위 (kanban t_a91556d8). 로컬 CPU.

근거: traj12 3차 실측(results/lora_p1_cpu/baseline_traj12_v5_task_results.jsonl, v5 번들, 12과제 duration_seconds 평균 136.1초, thinking off 조건).
v9 조건은 thinking on + max_time 8분이라 과제당 시간이 더 길 수 있다. 시나리오: 하한(traj12 평균), 중간, 상한(모든 과제가 8분 상한까지 쓰는 최악).
짝 하나 = 두 번들 연달아 = 과제당 시간 x2. 기동 몫(wheel 설치 + 모델 적재 + vLLM 기동)은 traj12 3차 실측 서버 기동 13.5분+ 에 설치·S0·sha 몫을 더해 20~30분으로 둔다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "abv2"))
import abv2_lib as L  # noqa: E402

BASE = ROOT / "results" / "lora_p1_cpu" / "baseline_traj12_v5_task_results.jsonl"
LOOP_S = L.LOOP_DEADLINE


def traj12_mean():
    d = [json.loads(ln)["duration_seconds"] for ln in BASE.read_text().splitlines() if ln.strip()]
    return sum(d) / len(d), min(d), max(d), len(d)


def scenarios(per_task_s_list, startup_s_list=(20 * 60, 30 * 60), n_pairs=47):
    rows = []
    for t in per_task_s_list:
        for su in startup_s_list:
            started, finished = L.project_pairs(LOOP_S - su, t, n_pairs)
            rows.append({"per_task_s": t, "startup_s": su, "pairs_started_by_deadline": started, "pairs_finished_by_deadline": finished,
                         "total_time_for_47_pairs_h": 2 * t * n_pairs / 3600})
    return rows


if __name__ == "__main__":
    mean, lo, hi, n = traj12_mean()
    # 하한 = traj12 평균, 중간 = 하한과 상한의 중간, 상한 = 8분 에이전트 상한 + 검증 약 1분 (모든 과제가 한도까지 쓰는 최악)
    per = [round(mean, 1), round((mean + 540) / 2, 1), 540.0]
    print(f"traj12 3차: n={n} 과제당 평균 {mean:.1f}s (min {lo:.1f}, max {hi:.1f})")
    for r in scenarios(per):
        print(r)
