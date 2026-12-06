"""v15_runtime_estimate.py : v15_time10(max_time 8->10분)의 120과제 런타임 하한 추정 (kanban t_1b7d9bd1). 로컬 CPU.

입력: abv2 records.jsonl (v9·v10 각 34과제 = 68행, reviewer-bot 캐시). 필드 task_wall_s, agent_wall_s, tool_calls, budget_hit.
방법: 시간 상한(budget_hit == "time")에 걸린 과제만 10분까지 연장된다고 가정. 나머지는 v10과 같은 궤적이라고 둔다.
  A) 걸린 과제가 늘어난 2분(120 s)을 전부 쓴다.
  B) 걸린 시점의 도구 호출 수가 28 미만이면 호출당 평균 시간으로 28회까지 이어가되 최대 120 s. (도구 상한 28에서 먼저 끝나면 거기서 끝난다.)
총합 = 120 x 평균 task_wall + 시작시간 476.5 s.
하한이다: 시간 상한 과제만 늘리고, 다른 과제의 궤적 변화·숨은 세트 분포·공식 채점기 오버헤드·서버 지연은 넣지 않았다.
"""
import json
from pathlib import Path

REC = Path.home() / ".hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/records.jsonl"
N_HIDDEN = 120
START_S = 476.5  # abv2 커널 시작 시간
rows = [json.loads(l) for l in REC.read_text().splitlines() if l.strip()]
assert len(rows) == 68


def total_h(walls):
    return (sum(walls) / len(walls) * N_HIDDEN + START_S) / 3600


def report(label, sel):
    base = [r["task_wall_s"] for r in sel]
    capped = [r for r in sel if r["budget_hit"] == "time"]
    a, b = [], []
    for r in sel:
        if r["budget_hit"] != "time":
            a.append(r["task_wall_s"])
            b.append(r["task_wall_s"])
            continue
        a.append(r["task_wall_s"] + 120)
        per_call = r["agent_wall_s"] / max(r["tool_calls"], 1)
        b.append(r["task_wall_s"] + min(120.0, max(0, 28 - r["tool_calls"]) * per_call))
    print(f"{label}: n={len(sel)} time-cap 과제 {len(capped)}개 {[(r['instance_id'], r['bundle'][:3], r['tool_calls']) for r in capped]}")
    print(f"  기준선(8분) 평균 task_wall {sum(base)/len(base):.1f} s -> 120과제 {total_h(base):.2f} h")
    print(f"  A(+120 s 전부)     평균 {sum(a)/len(a):.1f} s -> {total_h(a):.2f} h")
    print(f"  B(28호출 한도 반영) 평균 {sum(b)/len(b):.1f} s -> {total_h(b):.2f} h")


if __name__ == "__main__":
    report("v9+v10 68행", rows)
    report("v10만 34행", [r for r in rows if r["bundle"] == "v10_temp10"])
