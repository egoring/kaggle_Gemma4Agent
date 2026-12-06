"""actbatch_pick.py : compare_actbatch 커널의 과제 선택 규칙 (kanban t_0f1f0767, 설계 t_15c48e1d §과제). 파일을 읽기만 한다.

규칙(결과 전 고정): 지금까지의 v10_temp10 실행 전체(비교 7개: editpath, v20, v22, v23, v24, v28, budget)에서
  과제별 "completion >= 2,000 토큰 스텝 수"의 실행당 평균이 높은 순으로 8개 = CORE 8.
  동률이면 그 heavy 스텝들의 시간 합(실행당 평균)이 큰 순서. 그래도 같으면 과제 id 순.
  대조 3(rich_3905, rich_3006, rich_3718)은 CORE 에서 뺀다. v10 실행이 1회뿐인 과제도 후보. 후보 = V4 목록 + V4 환경이 있는 과제.
  heavy 스텝·스텝 시간 정의는 analysis/actbatch_summary.py (run_metrics) 와 같다.
순서: CORE 8 을 정렬해 compare_v23 과 같은 자리(0,2,3,5,6,8,9,10)에 두고 대조 3 을 자리 1,4,7 에 둔다 (order()).
사용: python3 src/actbatch_pick.py   (계산표·선택·순서를 출력)
"""
import glob
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import actbatch_summary as AS  # noqa: E402

BASE = "v10_temp10"
COMPARES = ("editpath", "v20", "v22", "v23", "v24", "v28", "budget")   # 비교 7개
CONTROLS = ["rich_3905", "rich_3006", "rich_3718"]
N_CORE = 8


def trace_files():
    out = []
    for c in COMPARES:
        out += [(c, p) for p in sorted(glob.glob(str(ROOT / "data" / f"compare_{c}_gpu" / "compare" / BASE / "traces" / "trace_*.json")))]
    return out


def table():
    """-> {과제: {runs, heavy_sum, heavy_per_run, heavy_time_per_run, per_run: [(비교, heavy, heavy_time_s)]}}"""
    t = {}
    for c, p in trace_files():
        iid = os.path.basename(p)[len("trace_"):-len(".json")]
        m = AS.run_metrics(p)
        r = t.setdefault(iid, {"runs": 0, "heavy_sum": 0, "heavy_time_sum": 0.0, "per_run": []})
        r["runs"] += 1
        r["heavy_sum"] += m["heavy"]
        r["heavy_time_sum"] += m["heavy_time_s"]
        r["per_run"].append((c, m["heavy"], round(m["heavy_time_s"], 1)))
    for r in t.values():
        r["heavy_per_run"] = r["heavy_sum"] / r["runs"]
        r["heavy_time_per_run"] = r["heavy_time_sum"] / r["runs"]
    return t


def candidates(t):
    v4 = set((ROOT / "data" / "valset" / "valset_v4.txt").read_text().split())
    envs = json.loads((ROOT / "configs" / "valset_v4_envs.json").read_text())["tasks"]
    return sorted(i for i in t if i not in CONTROLS and i in v4 and i in envs)


def ranking(t=None):
    t = t or table()
    cand = candidates(t)
    return sorted(cand, key=lambda i: (-round(t[i]["heavy_per_run"], 9), -round(t[i]["heavy_time_per_run"], 9), i)), t


def pick(t=None):
    rk, t = ranking(t)
    return rk[:N_CORE], rk, t


def order(core=None):
    core = sorted(core or pick()[0])
    assert len(core) == N_CORE
    it = iter(core)
    return [CONTROLS[(1, 4, 7).index(k)] if k in (1, 4, 7) else next(it) for k in range(11)]


if __name__ == "__main__":
    core, rk, t = pick()
    n_runs = sum(r["runs"] for r in t.values())
    print(f"v10 실행 {n_runs}개(트레이스), 과제 {len(t)}개, 후보(대조·V4 밖 제외) {len(rk)}개")
    print(f"{'순위':>3} {'과제':14s} {'실행':>4} {'heavy합':>7} {'heavy/실행':>10} {'heavy시간/실행(s)':>16}  선택")
    for k, i in enumerate(rk[:20], 1):
        r = t[i]
        print(f"{k:>3} {i:14s} {r['runs']:>4} {r['heavy_sum']:>7} {r['heavy_per_run']:>10.3f} {r['heavy_time_per_run']:>16.1f}  {'CORE' if i in core else ''}")
    print("대조(CORE 제외):", {i: (t[i]['runs'], round(t[i]['heavy_per_run'], 3)) for i in CONTROLS if i in t})
    print("CORE 8 (정렬):", sorted(core))
    print("과제 순서(11):", order(core))
