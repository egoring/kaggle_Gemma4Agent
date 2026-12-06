"""analysis/v72never_verdict.py : compare_v72never (kanban t_ce94029d) 판정. 표준 라이브러리만. v68late_verdict.py 의 과금 호출 번호·이기는 편집 함수를 그대로 쓴다.

질문: 못 푸는 과제(5개)에 도구 상한을 28->40 으로 풀면 29번째 이후 호출에서 해결이 나오는가. v72_nog_tools40 한쪽만 26실행(대조 rich_3718 1회 + 5과제 x 5바퀴).
입력은 실행 단위(runs/<NN>_<iid>/, records.jsonl 의 run_index). 채점은 analysis/v71late_grade.py(번들 이름에 의존하지 않음)로 낸 jsonl.
  --bundle-dir  pull 한 compare/v72_nog_tools40   --records pull 한 compare/records.jsonl   --grades V4 로컬 채점 jsonl   --tasks data/raw/tasks.jsonl(정답 경로만 읽는다)
사전 등록 판정(결과 보기 전에 고정):
  대조 rich_3718 미해결 또는 하네스 오류 > 0 -> INVALID / M' < 6 -> 미검증 / L' >= 2 -> MECH PASS / L' == 1 -> 보류 / L' == 0 -> MECH FAIL
  L' = 해결 실행 중 이기는 편집의 과금 호출 번호 > 28 인 수. M' = 과금 호출 번호 최대값 > 28 인 실행 수(끝난 방식별).
  정답 파일 = 정답 patch 가 고치는 소스 경로(테스트 제외). 닿음 = read_file/edit_file/write_file 의 대상이거나 run_command 출력(observation)에 그 경로가 나온 경우(거부 호출 제외).
  실행마다 처음 닿은 과금 호출 번호를 28 이하 / 29~40 / 닿지 않음으로 나눈다. patch 본문은 읽지만 출력하지 않는다(경로 목록만).
검정력(참고): 25실행 포아송 근사 전환율 10% -> PASS 71%, 5% -> 34%. L'=0 확률 10% -> 8%, 5% -> 29%. FAIL 은 "전환율 10% 이상은 아니다"까지만 말한다.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v68late_verdict import (OLD_CAP, USED_RE, _obs_text, billed_calls as _billed_v68)  # noqa: E402
from v71late_verdict import PATH_KEYS, harness_error, read_jsonl, run_dir  # noqa: E402


def _adk_rejected(txt):
    return "Invoking `" in txt and "failed" in txt


def billed_calls(trace):
    """v72never 사전 등록 번호 규칙(reviewer 2026-11-18 보정). 도구 호출을 스텝 순으로 보고, 과금 호출 = name not in {submit_patch, get_status} 이고 observation 에
    BudgetExceeded 도 ADK 사전 거부("Invoking `" + failed)도 없는 호출. 번호 = 그때까지 센 과금 호출의 누적 수(명시적 k 로 다시 맞추지 않는다).
    k = budget_warning 의 k(스텝의 마지막 호출에만 붙는다), 검증용. src_edit 판정은 v68late 와 같다(v68late 함수는 수정하지 않고 src_edit 만 빌려 온다)."""
    d = json.load(open(trace, encoding="utf-8")) if isinstance(trace, str) else trace
    base = _billed_v68(d)
    out, cnt, idx = [], 0, 0
    for st in d.get("steps", []):
        tcs = st.get("tool_calls") or []
        obs = st.get("observation")
        txt = _obs_text(obs) if obs else ""
        m = USED_RE.search(txt)
        bad = "BudgetExceeded" in txt or _adk_rejected(txt)
        for j, tc in enumerate(tcs):
            b = base[idx]
            idx += 1
            name = tc.get("function_name")
            billed = name not in ("submit_patch", "get_status") and not bad
            row = {"n": None, "name": name, "rejected": bad, "src_edit": False, "k": int(m.group(1)) if (m and j == len(tcs) - 1) else None}
            if billed:
                cnt += 1
                row["n"] = cnt
                row["src_edit"] = b["src_edit"]
            out.append(row)
    assert idx == len(base)
    return out


def winning_call_n(calls):
    """이기는 편집 = 순서상 마지막 성공 소스 편집(과금 호출만)의 번호. 없으면 None."""
    ns = [c["n"] for c in calls if c["src_edit"] and c["n"] is not None]
    return ns[-1] if ns else None


def max_billed(calls):
    ns = [c["n"] for c in calls if c["n"] is not None]
    return max(ns) if ns else 0


def num_mismatch(calls, tool_calls):
    """검증: 최대 번호 == records tool_calls, budget_warning 이 있는 호출은 번호 == k. 어긋나면 사유 목록(없으면 [])."""
    bad = [f"k={c['k']} n={c['n']}" for c in calls if c["k"] is not None and c["n"] is not None and c["n"] != c["k"]]
    if tool_calls is not None and max_billed(calls) != tool_calls:
        bad.append(f"max={max_billed(calls)} records_tool_calls={tool_calls}")
    return bad


CONTROL = "rich_3718"
MIN_M = 6
TOOLS_TOUCH = ("read_file", "edit_file", "write_file")


def is_test_path(p):
    return bool(re.search(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$", p))


def gold_src_paths(patch):
    """정답 patch 가 고치는 소스 경로(테스트 제외). 본문은 돌려주지 않는다."""
    return sorted({f for f in re.findall(r"^(?:\+\+\+ b|--- a)/(\S+)", patch or "", flags=re.M) if f != "/dev/null" and not is_test_path(f)})


def load_gold(tasks_path, iids):
    out = {}
    for line in open(tasks_path, encoding="utf-8"):
        if not line.strip():
            continue
        d = json.loads(line)
        if d["instance_id"] in iids:
            out[d["instance_id"]] = gold_src_paths(d.get("patch", ""))
    return out


def _path_hit(p, gold):
    p = str(p or "").replace("\\", "/").strip().strip("'\"")
    p = p[2:] if p.startswith("./") else p
    return bool(p) and any(p == g or p.endswith("/" + g) or g.endswith("/" + p) for g in gold)


def first_reach(trace, gold):
    """trace(dict|경로), 정답 경로 목록 -> 처음 닿은 과금 호출 번호(없으면 None). 번호 정의는 billed_calls 와 같다(거부·submit 은 번호 없음 = 닿음으로 세지 않는다)."""
    d = json.load(open(trace, encoding="utf-8")) if isinstance(trace, str) else trace
    calls = billed_calls(d)
    flat = []
    for st in d.get("steps", []):
        tcs = st.get("tool_calls") or []
        obs = st.get("observation")
        txt = _obs_text(obs) if obs else ""
        for j, tc in enumerate(tcs):
            flat.append((tc, txt, j == len(tcs) - 1))
    assert len(flat) == len(calls)
    for (tc, txt, last), c in zip(flat, calls):
        if c["n"] is None:
            continue
        a = tc.get("arguments")
        if tc.get("function_name") in TOOLS_TOUCH and isinstance(a, dict):
            if _path_hit(next((a[k] for k in PATH_KEYS if k in a), ""), gold):
                return c["n"]
        if tc.get("function_name") == "run_command" and last and any(g in txt for g in gold):
            return c["n"]
    return None


def bucket(n):
    return "none" if n is None else ("le28" if n <= OLD_CAP else "29-40")


def verdict(bundle_dir, records_path, grades_path, tasks_path):
    recs = [r for r in read_jsonl(records_path) if r.get("status") != "skipped_time_guard"]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    grades = {int(g["run_index"]): g for g in read_jsonl(grades_path)}
    res = {r["run_index"]: bool(grades.get(r["run_index"], {}).get("resolved")) and not grades.get(r["run_index"], {}).get("harness_error") for r in recs}
    grade_errors = [i for i, g in grades.items() if g.get("harness_error")]
    gold = load_gold(tasks_path, {r["instance_id"] for r in recs})
    rows, Lp, M, herr, mismatch = [], 0, {"tool": 0, "time": 0, "none": 0, "turns": 0}, [], []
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
        reach = first_reach(tp, gold.get(r["instance_id"], [])) if os.path.exists(tp) and gold.get(r["instance_id"]) else None
        mm = num_mismatch(calls, r.get("tool_calls")) if os.path.exists(tp) else []
        if mm:
            mismatch.append((i, r["instance_id"], mm))
        he = harness_error(r, bundle_dir)
        if he:
            herr.append((i, r["instance_id"], he))
        rows.append({"run_index": i, "iid": r["instance_id"], "resolved": res[i], "agent_wall_s": r.get("agent_wall_s"), "budget_hit": r.get("budget_hit"),
                     "win_call_n": win_n, "max_billed": mx, "n_rejected": sum(c["rejected"] for c in calls), "late_win": late, "over28": over,
                     "first_reach": reach, "reach_bucket": bucket(reach), "has_trace": os.path.exists(tp), "harness": he})
    tasks = sorted({r["instance_id"] for r in recs})
    per_task = {}
    for t in tasks:
        tr = [x for x in rows if x["iid"] == t]
        ws = [x["agent_wall_s"] for x in tr if x["agent_wall_s"] is not None]
        per_task[t] = {"n": len(tr), "resolved": sum(x["resolved"] for x in tr), "late_wins": sum(x["late_win"] for x in tr), "avg_agent_s": (sum(ws) / len(ws)) if ws else None,
                       "time_cap_runs": sum(1 for x in tr if x["budget_hit"] == "time"), "reach": {b: sum(1 for x in tr if x["reach_bucket"] == b) for b in ("le28", "29-40", "none")}}
    ctrl = [x for x in rows if x["iid"] == CONTROL]
    ctrl_ok = bool(ctrl) and all(x["resolved"] for x in ctrl)
    Mtot = sum(M.values())
    if not ctrl_ok or herr:
        final = "INVALID"
    elif Mtot < MIN_M:
        final = "미검증"
    elif Lp >= 2:
        final = "MECH PASS"
    elif Lp == 1:
        final = "보류"
    else:
        final = "MECH FAIL"
    return {"final": final, "Lp": Lp, "Mp": Mtot, "Mp_by_end": M, "n_runs": len(rows), "n_time_cap_runs": sum(1 for x in rows if x["budget_hit"] == "time"),
            "reach_counts": {b: sum(1 for x in rows if x["reach_bucket"] == b and x["iid"] != CONTROL) for b in ("le28", "29-40", "none")},
            "num_mismatch": mismatch, "gold_paths": gold, "per_task": per_task, "control_resolved": ctrl_ok, "harness_errors": herr, "n_harness_errors": len(herr), "grade_errors": grade_errors, "rows": rows,
            "missing_grades": [r["run_index"] for r in recs if r["run_index"] not in grades], "missing_traces": [x["run_index"] for x in rows if not x["has_trace"]]}


def report(v):
    m = v["Mp_by_end"]
    o = [f"판정: {v['final']}" + (f"  [경고: 번호 불일치 {len(v['num_mismatch'])}건 {v['num_mismatch']}]" if v["num_mismatch"] else "  (번호 불일치 0)"),
         f"실행 수 {v['n_runs']} / L'={v['Lp']} (해결 실행 중 이기는 편집의 과금 호출 번호 > {OLD_CAP}) / M'={v['Mp']} (과금 호출 > {OLD_CAP}회 쓴 실행) 끝난 방식: 도구 상한={m['tool']} 시간 상한={m['time']} 제출={m['none']} 턴 상한={m['turns']}",
         f"정답 파일에 처음 닿은 과금 호출(대조 제외 실행): 28 이하={v['reach_counts']['le28']} / 29~40={v['reach_counts']['29-40']} / 닿지 않음={v['reach_counts']['none']}",
         f"8분 상한에서 끝난 실행 수(budget_hit=time): {v['n_time_cap_runs']}",
         f"대조 {CONTROL} 해결: {v['control_resolved']} / 하네스 오류 {v['n_harness_errors']} {v['harness_errors']} / 채점 harness_error 행 {v['grade_errors']} / 채점 행 없음 {v['missing_grades']} / trace 없음 {v['missing_traces']}",
         "", "정답 파일 경로(소스, 본문 없음):"]
    o += [f"  {t}: {p}" for t, p in v["gold_paths"].items()]
    o += ["", "과제별 (해결/실행, 늦은 이김, 평균 agent_s, 8분 상한 실행 수, 닿음 분포 le28/29-40/none)"]
    for t, p in v["per_task"].items():
        a = None if p["avg_agent_s"] is None else round(p["avg_agent_s"], 1)
        o.append(f"  {t:14s} {p['resolved']}/{p['n']}  late={p['late_wins']}  avg_agent_s={a}  time_cap={p['time_cap_runs']}  reach={p['reach']['le28']}/{p['reach']['29-40']}/{p['reach']['none']}")
    o += ["", "실행별: run_index iid resolved agent_s budget_hit win_call_n max_billed rejected first_reach"]
    for x in v["rows"]:
        o.append(f"  {x['run_index']:2d} {x['iid']:14s} {int(x['resolved'])} {x['agent_wall_s']} {x['budget_hit']} {x['win_call_n']} {x['max_billed']} {x['n_rejected']} {x['first_reach']}{'  <-LATE' if x['late_win'] else ''}")
    return "\n".join(o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--records", required=True)
    ap.add_argument("--grades", required=True)
    ap.add_argument("--tasks", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "raw", "tasks.jsonl"))
    a = ap.parse_args()
    v = verdict(a.bundle_dir, a.records, a.grades, a.tasks)
    print(report(v))
    json.dump(v, open(os.path.join(os.path.dirname(os.path.abspath(a.grades)), "v72never_verdict.json"), "w"), ensure_ascii=False, indent=1, default=str)
