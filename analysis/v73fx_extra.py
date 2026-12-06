"""analysis/v73fx_extra.py : compare_v73fx 보조표 (kanban t_e4cd2af5). 사후 분석이다 — 사전 등록 판정(v73fx_verdict.py)을 바꾸지 않는다.

판정 스크립트가 쓰는 measure()를 그대로 불러 실행별 값을 다시 계산하고, 판정표에 없는 것을 덧붙인다.
 1) tail_submit 분포(실행별, 정렬) — 평균이 중앙값보다 훨씬 큰 이유(긴 꼬리 실행)를 보기 위한 것
 2) 실행당 평균 꼬리 초(submit 로 끝나지 않은 실행은 0으로 센다) — 총 시간에 효과가 있는지는 평균이 정한다
 3) 마지막 도구 응답 -> 세션 종료 초(마지막 도구가 무엇이든, 모든 실행) — submit 이 마지막이 아닌 실행(get_status 등)도 포함
 4) BudgetExceeded 를 받은 실행별 값
 5) 마지막 LLM 호출의 prompt_tokens 가 직전 호출의 70% 미만인 submit 종료 실행(컨텍스트 압축이 끼어든 흔적)과 그 꼬리 — 긴 꼬리의 원인 가설을 보기 위한 것
사용: .venv/bin/python analysis/v73fx_extra.py --new-raw results/compare_v73fx/raw/compare --base-raw results/compare_v72never/raw/compare
"""
import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v71late_verdict import read_jsonl  # noqa: E402
from v73fx_verdict import _ts, measure  # noqa: E402


def last_tool_tail(trace_path):
    """마지막 도구 응답 시각 -> 세션 종료 시각(마지막 step 시각). 도구 호출이 없거나 시각이 없으면 None."""
    d = json.load(open(trace_path, encoding="utf-8"))
    steps = d.get("steps", [])
    t_end = _ts(steps[-1]) if steps else None
    if t_end is None:
        return None
    last = max((i for i, s in enumerate(steps) if s.get("tool_calls")), default=None)
    if last is None:
        return None
    t = _ts(steps[last].get("observation")) or _ts(steps[last])
    return None if t is None else max(0.0, t_end - t)


def prompt_drop(trace_path):
    """마지막 LLM 호출의 prompt_tokens 가 직전 LLM 호출의 70% 미만이면 True(컨텍스트 압축이 끼어든 흔적, token_threshold 14,336). LLM 호출이 2개 미만이면 None."""
    st = json.load(open(trace_path, encoding="utf-8")).get("steps", [])
    llm = [s["metrics"]["prompt_tokens"] for s in st if (s.get("metrics") or {}).get("prompt_tokens") is not None]
    if len(llm) < 2:
        return None
    return llm[-1] < 0.7 * llm[-2]


def load(raw_dir, tasks=None):
    recs = [r for r in read_jsonl(os.path.join(raw_dir, "records.jsonl")) if r.get("status") != "skipped_time_guard" and (tasks is None or r["instance_id"] in tasks)]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    bdir = os.path.join(raw_dir, recs[0]["bundle"])
    out = []
    for r in recs:
        tp = os.path.join(bdir, "runs", f"{int(r['run_index']):02d}_{r['instance_id']}", "traces", f"trace_{r['instance_id']}.json")
        m = measure(tp)
        m.update({"run_index": r["run_index"], "iid": r["instance_id"], "budget_hit": r.get("budget_hit"), "agent_wall_s": r.get("agent_wall_s"),
                  "tools": r.get("tool_calls"), "lt_tail": last_tool_tail(tp), "drop": prompt_drop(tp)})
        out.append(m)
    return out


def table(name, rows):
    sub = sorted(x["tail_submit"] for x in rows if x["ended_submit"])
    n = len(rows)
    tot = sum(sub)
    lt = [x["lt_tail"] for x in rows if x["lt_tail"] is not None]
    o = [f"[{name}] 실행 {n}, submit 로 끝난 실행 {len(sub)}"]
    o.append("  tail_submit 정렬(초): " + " ".join(f"{v:.1f}" for v in sub))
    if sub:
        o.append(f"  중앙값 {statistics.median(sub):.2f} / 평균 {statistics.mean(sub):.2f} / 10초 넘는 실행 {sum(v > 10 for v in sub)} / 20초 넘는 실행 {sum(v > 20 for v in sub)} / 합 {tot:.1f}초")
        o.append(f"  10초 넘는 실행을 뺀 평균 {statistics.mean([v for v in sub if v <= 10]):.2f}초 (n={sum(v <= 10 for v in sub)})")
    o.append(f"  실행당 평균 꼬리(submit 로 끝나지 않은 실행은 0): {tot / n:.2f}초  (합 {tot:.1f}초 / {n}실행)")
    if lt:
        o.append(f"  마지막 도구 응답->종료(모든 실행 {len(lt)}): 중앙값 {statistics.median(lt):.2f} 평균 {statistics.mean(lt):.2f} 최대 {max(lt):.1f} / 합 {sum(lt):.1f}초 / 실행당 {sum(lt) / n:.2f}초")
    dr = [x["tail_submit"] for x in rows if x["ended_submit"] and x["drop"]]
    nd = [x["tail_submit"] for x in rows if x["ended_submit"] and x["drop"] is False]
    o.append(f"  마지막 LLM 호출 prompt_tokens 가 직전의 70% 미만(압축 의심)인 submit 종료 실행 {len(dr)}: tail " + (" ".join(f"{v:.1f}" for v in dr) or "-")
             + f" / 그렇지 않은 {len(nd)}실행: 중앙값 {statistics.median(nd) if nd else float('nan'):.2f} 평균 {statistics.mean(nd) if nd else float('nan'):.2f} 최대 {max(nd) if nd else float('nan'):.1f}")
    bud = [x for x in rows if x["got_budget"]]
    o.append(f"  BudgetExceeded 받은 실행 {len(bud)}: " + "; ".join(f"run{x['run_index']}({x['iid']}) tail {x['tail_budget']:.1f}s calls_after {x['calls_after_budget']}" for x in bud))
    return "\n".join(o)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-raw", required=True)
    ap.add_argument("--base-raw", required=True)
    a = ap.parse_args()
    new = load(a.new_raw)
    base = load(a.base_raw, tasks={x["iid"] for x in new})
    print(table("v73fx(new)", new))
    print()
    print(table("v72never(base, 같은 과제)", base))
    tn = sum(x["tail_submit"] for x in new if x["ended_submit"]) / len(new)
    tb = sum(x["tail_submit"] for x in base if x["ended_submit"]) / len(base)
    wn = statistics.mean(x["agent_wall_s"] for x in new)
    wb = statistics.mean(x["agent_wall_s"] for x in base)
    print()
    print(f"실행당 평균 꼬리 차이(new-base) {tn - tb:+.2f}초 (과제당 평균 agent_wall: new {wn:.1f}s, base {wb:.1f}s) -> 평균 agent_wall 의 {(tn - tb) / wb * 100:+.2f}%")
    print("주의: 표본이 작고(new 16 / base 26) 꼬리 평균이 몇 개의 긴 실행에 좌우되므로 위 차이는 오차 안이다. 판정에 쓰지 않는다.")


if __name__ == "__main__":
    main()
