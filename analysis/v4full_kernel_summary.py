"""analysis/v4full_kernel_summary.py : v4full_v10 커널 안에서 도는 단일 번들 요약 (kanban t_4236d96f). 표준 라이브러리만.

compare2 템플릿이 `C2.compare2({번들: 폴더}, None)` 와 `C2.print_report(comp)` 를 부르므로 같은 이름·시그니처를 제공한다(번들 1개).
해결 수는 커널 안에서 판정하지 않는다(V4 채점기는 로컬 Docker). 여기서는 실행 기록의 상태·시간·예산 도달만 센다.
로컬 집계는 analysis/v4full_summary.py.
"""
import json
import os
import statistics


def _quant(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else None


def compare2(folders, m5=None):
    (bname, folder), = folders.items()
    p = os.path.join(os.path.dirname(os.path.abspath(folder)), "records.jsonl")
    recs = []
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("bundle") == bname:
                    recs.append(r)
    status, hits = {}, {}
    for r in recs:
        status[r.get("status")] = status.get(r.get("status"), 0) + 1
        if r.get("status") != "skipped_time_guard":
            hits[r.get("budget_hit")] = hits.get(r.get("budget_hit"), 0) + 1
    ran = [r for r in recs if r.get("status") == "done"]
    aw = [r["agent_wall_s"] for r in ran if r.get("agent_wall_s") is not None]
    tw = [r["task_wall_s"] for r in ran if r.get("task_wall_s") is not None]
    return {"bundle": bname, "n_records": len(recs), "status": status, "budget_hit": hits,
            "kernel_resolved_ref": sum(bool(r.get("resolved")) for r in ran),
            "agent_wall_s": {"mean": round(statistics.mean(aw), 1) if aw else None, "median": _quant(aw, .5), "p90": _quant(aw, .9), "max": max(aw) if aw else None},
            "task_wall_s": {"mean": round(statistics.mean(tw), 1) if tw else None, "p90": _quant(tw, .9), "max": max(tw) if tw else None},
            "skipped_time_guard": [r["instance_id"] for r in recs if r.get("status") == "skipped_time_guard"]}


def print_report(comp):
    print("[v4full_v10 요약] (해결 수는 로컬 V4 채점기로 낸다: analysis/v4full_summary.py)")
    print(json.dumps(comp, ensure_ascii=False, indent=1, default=str))
