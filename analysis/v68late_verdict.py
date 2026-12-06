"""analysis/v68late_verdict.py : compare_v68late (kanban t_dfb92c2a) 판정. 표준 라이브러리만. v71late_verdict.py 의 소스 편집 판정 함수를 그대로 가져다 쓴다.

질문: 도구 상한을 28->34 로 늘리면 29번째 이후 호출에서 실제로 해결이 나오는가. 기준선(28회)은 29번째 호출이 거부되므로 정의상 0이라 v68_nog_tools34 한쪽만 21실행(대조 rich_3718 1회 + 5과제 x 4바퀴).
입력은 실행 단위다(runs/<NN>_<iid>/ 와 records.jsonl 의 run_index).
  --bundle-dir  pull 한 compare/v68_nog_tools34 (안에 runs/<NN>_<iid>/traces|logs|patches)
  --records     pull 한 compare/records.jsonl
  --grades      V4 로컬 채점 jsonl (행마다 run_index. analysis/v71late_grade.py 를 그대로 쓴다: 번들 이름에 의존하지 않는다)
사전 등록 판정(결과 보기 전에 고정):
  대조 rich_3718 미해결 또는 하네스 오류 > 0 -> INVALID / M' < 4 -> 미검증 / L' >= 2 -> MECH PASS / L' == 1 -> 보류 / L' == 0 -> MECH FAIL

과금 호출 번호(정의):
  trace 의 도구 호출을 스텝 순서대로 본다. 호출의 observation(content JSON) 에 budget_warning "(k/34 used)" 가 있으면 그 k 가 그 호출의 번호다.
  없으면 앞 호출의 번호 + 1 이다(처음부터 없으면 0 에서 시작: 첫 과금 호출 = 1).
  예외: (a) observation 에 BudgetExceeded 가 있는 호출(거부)은 번호를 받지 않고 카운터도 올리지 않는다. (b) submit_patch 는 번호를 받지 않고 카운터도 올리지 않는다.
        (c) 한 스텝에 호출이 여럿이면 observation 은 마지막 호출의 것으로 보고, 앞 호출은 +1 씩, 마지막 호출만 k 를 쓴다.
이기는 편집 = 해결된 실행에서 마지막으로 성공한 소스 편집(edit_file, write_file, 셸 쓰기 sed -i / 리다이렉트 / heredoc / tee; 테스트 파일·test_ 시작·이름에 repro/reproduce/verify/check_ 가 든 스크래치 제외 — v71late 와 같다).
L' = 해결 실행 중 이기는 편집의 과금 호출 번호 > 28 인 수.  M' = 과금 호출 번호 최대값 > 28 인 실행 수(조작 확인). 끝난 방식: 도구 상한(budget_hit=tool) / 시간 상한(time) / 제출(none) / 턴(turns).
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v71late_verdict import (HARNESS_STATUS, PATH_KEYS, _obs_ok, is_excluded, harness_error, read_jsonl, run_dir, shell_write_targets)  # noqa: E402,F401

OLD_CAP = 28
NEW_CAP = 34
CONTROL = "rich_3718"
USED_RE = re.compile(r"\((\d+)\s*/\s*(\d+)\s+used\)")
BASELINES = ("data/compare_v58_gpu/compare/records.jsonl", "data/compare_v67_gpu/compare/records.jsonl")
V71_RECORDS = "results/compare_v71late/raw/compare/records.jsonl"


def _obs_text(obs):
    c = (obs or {}).get("content") if isinstance(obs, dict) else None
    return c if isinstance(c, str) else json.dumps(c or "", ensure_ascii=False)


def billed_calls(trace):
    """trace(dict 또는 경로) -> [{n, name, rejected, src_edit}] 도구 호출 목록(스텝 순). n 은 과금 호출 번호(거부·submit 은 None)."""
    d = json.load(open(trace, encoding="utf-8")) if isinstance(trace, str) else trace
    out, prev = [], 0
    for st in d.get("steps", []):
        tcs = st.get("tool_calls") or []
        obs = st.get("observation")
        txt = _obs_text(obs) if obs else ""
        rejected = "BudgetExceeded" in txt
        ok = _obs_ok(obs)
        m = USED_RE.search(txt)
        for j, tc in enumerate(tcs):
            name, a = tc.get("function_name"), tc.get("arguments")
            row = {"n": None, "name": name, "rejected": rejected, "src_edit": False}
            if not rejected and name != "submit_patch":
                last = j == len(tcs) - 1
                prev = int(m.group(1)) if (m and last) else prev + 1
                row["n"] = prev
                if ok:
                    if name in ("edit_file", "write_file") and isinstance(a, dict):
                        row["src_edit"] = not is_excluded(next((a[k] for k in PATH_KEYS if k in a), ""))
                    elif name == "run_command":
                        tg = shell_write_targets(a.get("command", "") if isinstance(a, dict) else a)
                        row["src_edit"] = tg is not None and (not tg or any(not is_excluded(t) for t in tg))
            out.append(row)
    return out


def winning_call_n(calls):
    """이기는 편집(마지막 성공 소스 편집)의 과금 호출 번호. 없으면 None."""
    ns = [c["n"] for c in calls if c["src_edit"] and c["n"] is not None]
    return max(ns) if ns else None


def max_billed(calls):
    ns = [c["n"] for c in calls if c["n"] is not None]
    return max(ns) if ns else 0


def avg_times(paths, bundle, tasks):
    """paths 의 records 에서 bundle 의 status=done 실행 평균 agent_wall_s: {iid: (평균, n)}."""
    acc = {t: [] for t in tasks}
    for p in paths:
        for r in read_jsonl(p):
            if r.get("bundle") == bundle and r.get("instance_id") in acc and r.get("agent_wall_s") is not None and r.get("status") == "done":
                acc[r["instance_id"]].append(r["agent_wall_s"])
    return {t: (((sum(v) / len(v)), len(v)) if v else (None, 0)) for t, v in acc.items()}


def verdict(bundle_dir, records_path, grades_path, baseline_paths=BASELINES, v71_paths=(V71_RECORDS,)):
    recs = [r for r in read_jsonl(records_path) if r.get("status") != "skipped_time_guard"]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    grades = {int(g["run_index"]): g for g in read_jsonl(grades_path)}
    res = {r["run_index"]: bool(grades.get(r["run_index"], {}).get("resolved")) and not grades.get(r["run_index"], {}).get("harness_error") for r in recs}
    grade_errors = [i for i, g in grades.items() if g.get("harness_error")]
    rows, Lp, M, herr = [], 0, {"tool": 0, "time": 0, "none": 0, "turns": 0}, []
    for r in recs:
        i = r["run_index"]
        tp = os.path.join(run_dir(bundle_dir, r), "traces", f"trace_{r['instance_id']}.json")
        calls = billed_calls(tp) if os.path.exists(tp) else []
        win_n = winning_call_n(calls)
        late = bool(res[i] and win_n is not None and win_n > OLD_CAP)
        Lp += late
        mx = max_billed(calls)
        over = mx > OLD_CAP
        if over:
            M[r.get("budget_hit") if r.get("budget_hit") in M else "none"] += 1
        he = harness_error(r, bundle_dir)
        if he:
            herr.append((i, r["instance_id"], he))
        rows.append({"run_index": i, "iid": r["instance_id"], "resolved": res[i], "agent_wall_s": r.get("agent_wall_s"), "budget_hit": r.get("budget_hit"),
                     "win_call_n": win_n, "max_billed": mx, "n_rejected": sum(c["rejected"] for c in calls), "late_win": late, "over28": over,
                     "has_trace": os.path.exists(tp), "harness": he})
    tasks = sorted({r["instance_id"] for r in recs})
    per_task = {}
    for t in tasks:
        tr = [x for x in rows if x["iid"] == t]
        ws = [x["agent_wall_s"] for x in tr if x["agent_wall_s"] is not None]
        per_task[t] = {"n": len(tr), "resolved": sum(x["resolved"] for x in tr), "late_wins": sum(x["late_win"] for x in tr), "avg_agent_s": (sum(ws) / len(ws)) if ws else None}
    ctrl = [x for x in rows if x["iid"] == CONTROL]
    ctrl_ok = bool(ctrl) and all(x["resolved"] for x in ctrl)
    Mtot = sum(M.values())
    if not ctrl_ok or herr:
        final = "INVALID"
    elif Mtot < 4:
        final = "미검증"
    elif Lp >= 2:
        final = "MECH PASS"
    elif Lp == 1:
        final = "보류"
    else:
        final = "MECH FAIL"
    return {"final": final, "Lp": Lp, "Mp": Mtot, "Mp_by_end": M, "n_runs": len(rows), "n_time_cap_runs": sum(1 for x in rows if x["budget_hit"] == "time"),
            "per_task": per_task, "v71late_times": avg_times(v71_paths, "v71_nog_time12", tasks), "v36_times": avg_times(baseline_paths, "v36_nograph", tasks),
            "control_resolved": ctrl_ok, "harness_errors": herr, "n_harness_errors": len(herr), "grade_errors": grade_errors, "rows": rows,
            "missing_grades": [r["run_index"] for r in recs if r["run_index"] not in grades], "missing_traces": [x["run_index"] for x in rows if not x["has_trace"]]}


def report(v):
    m = v["Mp_by_end"]
    o = [f"판정: {v['final']}",
         f"실행 수 {v['n_runs']} / L'={v['Lp']} (해결 실행 중 이기는 편집의 과금 호출 번호 > {OLD_CAP}) / M'={v['Mp']} (과금 호출 > {OLD_CAP}회 쓴 실행) 끝난 방식: 도구 상한={m['tool']} 시간 상한={m['time']} 제출={m['none']} 턴 상한={m['turns']}",
         f"8분 상한에서 끝난 실행 수(budget_hit=time): {v['n_time_cap_runs']}",
         f"대조 {CONTROL} 해결: {v['control_resolved']} / 하네스 오류 {v['n_harness_errors']} {v['harness_errors']} / 채점 harness_error 행 {v['grade_errors']} / 채점 행 없음 {v['missing_grades']} / trace 없음 {v['missing_traces']}",
         "", "과제별 (해결 수/실행 수, 늦은 이김, v68 평균 agent_s | v71late 평균 | v36 평균 (n))"]
    r1 = lambda x: None if x is None else round(x, 1)
    for t, p in v["per_task"].items():
        a, b = v["v71late_times"].get(t, (None, 0)), v["v36_times"].get(t, (None, 0))
        o.append(f"  {t:12s} {p['resolved']}/{p['n']}  late={p['late_wins']}  v68={r1(p['avg_agent_s'])}  | v71late={r1(a[0])} (n={a[1]})  | v36={r1(b[0])} (n={b[1]})")
    o += ["", "실행별: run_index iid resolved agent_s budget_hit win_call_n max_billed rejected"]
    for x in v["rows"]:
        o.append(f"  {x['run_index']:2d} {x['iid']:10s} {int(x['resolved'])} {x['agent_wall_s']} {x['budget_hit']} {x['win_call_n']} {x['max_billed']} {x['n_rejected']}{'  <-LATE' if x['late_win'] else ''}")
    return "\n".join(o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--records", required=True)
    ap.add_argument("--grades", required=True)
    ap.add_argument("--baseline", nargs="*", default=list(BASELINES))
    ap.add_argument("--v71-records", nargs="*", default=[V71_RECORDS])
    a = ap.parse_args()
    v = verdict(a.bundle_dir, a.records, a.grades, a.baseline, a.v71_records)
    print(report(v))
    json.dump(v, open(os.path.join(os.path.dirname(os.path.abspath(a.grades)), "v68late_verdict.json"), "w"), ensure_ascii=False, indent=1, default=str)
