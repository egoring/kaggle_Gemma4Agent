"""analysis/v73fx_verdict.py : compare_v73fx (kanban t_e4cd2af5) 판정. 표준 라이브러리만. 결과를 보기 전에 커밋한다(사전 등록).

질문: v73_nog_tools40_fx 의 프롬프트 두 줄("Done" 한 단어로 끝내기 / 예산 소진 뒤 submit_patch 1회)이 세션 종료 꼬리 시간을 줄이는가.
비교 대상은 compare_v72never 의 같은 과제 실행(v72_nog_tools40, 26실행). v73fx 는 16실행(대조 rich_3718 1회 + 5과제 x 3바퀴).
입력(실행 단위, compare_v71late 와 같은 배치):
  --new-raw   pull 한 compare 폴더(안에 records.jsonl, <bundle>/runs/<NN>_<iid>/traces|logs)   --new-grades  V4 로컬 채점 jsonl(analysis/v71late_grade.py)
  --base-raw  v72never 의 같은 폴더                                                             --base-grades v72never 채점 jsonl
측정(실행마다, trace 의 step extra.timestamp / observation.extra.timestamp 로 센다. 초):
  tail_submit   = 마지막 submit_patch 응답 시각 -> 세션 종료(마지막 step 시각). 마지막 도구 호출이 submit_patch 이고 그 뒤에 글 step 이 있는 실행만 센다.
  final_words   = 그 실행의 마지막 글(event_type=final)에서 생각(<|channel>thought ... <channel|>)을 뺀 단어 수. final step 이 없으면 0.
  tail_budget   = 첫 "Tool call budget exhausted" BudgetExceeded 응답 시각 -> 세션 종료. 그 응답을 받은 실행만 센다.
  calls_after_budget = 그 응답이 나온 step 뒤 step 들의 도구 호출 중 submit_patch 가 아닌 것의 수(step 단위로 센다).
안전 지표: 하네스 오류(v71late_verdict.harness_error), 대조 해결, "completed execution without calling submit_patch" 오류 실행 수, continuation_nudge 수,
  빈 패치 실행 수(records agent_patch_chars == 0), 과제별 해결 수(참고, 판정에 쓰지 않는다: 검정력 없음).
사전 등록 판정(결과 보기 전에 고정):
  INVALID : 대조 rich_3718 미해결(채점 행 없음 포함) 또는 하네스 오류 > 0. 하네스 오류는 v71late_verdict.harness_error 와 같은 정의(status 예외·시간 guard, 예산 도달이 아닌 error, 로그 Traceback, exception 파일)이되
            "Agent completed execution without calling submit_patch."(모델이 submit 없이 끝냄)는 뺀다 — 그것은 HARM 지표로 센다.
  표본 부족: submit_patch 로 끝난 실행 < 4 이면 SUBMIT 경로 "미검증", BudgetExceeded 를 받은 실행 < 3 이면 BUDGET 경로 "미검증"
  SUBMIT 경로 PASS: tail_submit 중앙값 <= 3.0초 이고 final_words <= 3 인 실행이 90% 이상
  BUDGET 경로 PASS: tail_budget 중앙값 <= 8.0초 이고 calls_after_budget == 0 인 실행이 80% 이상
  HARM    : 실행당 비율로 비교해 (빈 패치 또는 submit 없이 종료) 실행 수가 v72never 보다 16실행 기준 +2건 넘게 많다. 즉 (비율_new - 비율_base) * 16 > 2.
  FX PASS : 미검증이 아닌 경로가 모두 PASS 이고 PASS 가 하나 이상이며 HARM 이 아니다.
  판정 순서: INVALID -> HARM -> FX PASS -> (미검증이 아닌 경로가 없으면) 미검증 -> FAIL.
"""
import argparse
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v71late_verdict import harness_error, read_jsonl  # noqa: E402

CONTROL = "rich_3718"
N_REF = 16
MIN_SUBMIT, MIN_BUDGET = 4, 3
SUBMIT_MED_MAX, SUBMIT_SHARE_MIN, WORDS_MAX = 3.0, 0.90, 3
BUDGET_MED_MAX, BUDGET_SHARE_MIN = 8.0, 0.80
HARM_MARGIN = 2
THOUGHT_RE = re.compile(r"<\|channel>thought.*?<channel\|>", re.S)
BUDGET_MSG = "Tool call budget exhausted"
NO_SUBMIT_ERR = "without calling submit_patch"


def _obs_text(obs):
    c = (obs or {}).get("content") if isinstance(obs, dict) else None
    return c if isinstance(c, str) else json.dumps(c or "", ensure_ascii=False)


def _ts(x):
    v = ((x or {}).get("extra") or {}).get("timestamp")
    return float(v) if isinstance(v, (int, float)) else None


def answer_text(msg):
    """마지막 글에서 생각 부분을 뺀 텍스트. 닫는 표지 없이 시작만 있으면 전부 생각으로 본다."""
    t = THOUGHT_RE.sub("", msg or "")
    if "<|channel>thought" in t:
        t = t.split("<|channel>thought", 1)[0]
    return t.strip()


def measure(trace):
    """trace(dict|경로) -> {tail_submit, final_words, tail_budget, calls_after_budget, ended_submit, got_budget, n_nudges, ok_ts}. 값이 정의되지 않으면 None."""
    d = json.load(open(trace, encoding="utf-8")) if isinstance(trace, str) else trace
    steps = d.get("steps", [])
    stamps = [t for s in steps for t in (_ts(s), _ts(s.get("observation"))) if t is not None]
    t_end = _ts(steps[-1]) if steps and _ts(steps[-1]) is not None else (max(stamps) if stamps else None)
    last_call = max((i for i, s in enumerate(steps) if s.get("tool_calls")), default=None)
    out = {"tail_submit": None, "final_words": None, "tail_budget": None, "calls_after_budget": None, "ended_submit": False, "got_budget": False,
           "n_nudges": sum(1 for s in steps if (s.get("extra") or {}).get("event_type") == "continuation_nudge"), "ok_ts": t_end is not None}
    if last_call is not None and last_call < len(steps) - 1 and t_end is not None:
        names = [tc.get("function_name") for tc in steps[last_call]["tool_calls"]]
        if names and names[-1] == "submit_patch":
            t_sub = _ts(steps[last_call].get("observation")) or _ts(steps[last_call])
            if t_sub is not None:
                out["ended_submit"], out["tail_submit"] = True, max(0.0, t_end - t_sub)
                fin = [s for s in steps[last_call + 1:] if (s.get("extra") or {}).get("event_type") == "final"]
                out["final_words"] = len(answer_text(fin[-1].get("message")).split()) if fin else 0
    for i, s in enumerate(steps):
        txt = _obs_text(s.get("observation")) if s.get("observation") else ""
        if "BudgetExceeded" in txt and BUDGET_MSG in txt:
            t_b = _ts(s.get("observation")) or _ts(s)
            out["got_budget"] = True
            out["calls_after_budget"] = sum(1 for s2 in steps[i + 1:] for tc in (s2.get("tool_calls") or []) if tc.get("function_name") != "submit_patch")
            if t_b is not None and t_end is not None:
                out["tail_budget"] = max(0.0, t_end - t_b)
            break
    return out


def _med(v):
    return statistics.median(v) if v else None


def _share(v, f):
    return (sum(1 for x in v if f(x)) / len(v)) if v else None


def summarize(raw_dir, grades_path, tasks=None):
    recs = [r for r in read_jsonl(os.path.join(raw_dir, "records.jsonl")) if r.get("status") != "skipped_time_guard" and (tasks is None or r.get("instance_id") in tasks)]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    bundle = recs[0]["bundle"] if recs else ""
    bdir = os.path.join(raw_dir, bundle)
    grades = {int(g["run_index"]): g for g in read_jsonl(grades_path)} if grades_path and os.path.exists(grades_path) else {}
    rows, herr = [], []
    for r in recs:
        i = r["run_index"]
        tp = os.path.join(bdir, "runs", f"{int(i):02d}_{r['instance_id']}", "traces", f"trace_{r['instance_id']}.json")
        m = measure(tp) if os.path.exists(tp) else {"tail_submit": None, "final_words": None, "tail_budget": None, "calls_after_budget": None, "ended_submit": False,
                                                    "got_budget": False, "n_nudges": 0, "ok_ts": False}
        he = [w for w in harness_error(r, bdir) if not (w.startswith("error=") and NO_SUBMIT_ERR in w)]   # submit 없이 종료는 모델 쪽 결과(HARM 지표). 하네스 오류가 아니다.
        if he:
            herr.append((i, r["instance_id"], he))
        g = grades.get(i)
        res = bool(g and g.get("resolved") and not g.get("harness_error"))
        empty = not r.get("agent_patch_chars")
        nosub = NO_SUBMIT_ERR in str(r.get("error") or "")
        rows.append({"run_index": i, "iid": r["instance_id"], "resolved": res, "graded": g is not None, "agent_wall_s": r.get("agent_wall_s"), "budget_hit": r.get("budget_hit"),
                     "empty_patch": empty, "no_submit_end": nosub, "bad": empty or nosub, "has_trace": os.path.exists(tp), **m})
    sub = [x for x in rows if x["ended_submit"]]
    bud = [x for x in rows if x["got_budget"]]
    ctrl = [x for x in rows if x["iid"] == CONTROL]
    n = len(rows)
    s = {"bundle": bundle, "n_runs": n, "n_submit": len(sub), "n_budget": len(bud),
         "tail_submit_median": _med([x["tail_submit"] for x in sub]), "tail_submit_mean": (statistics.mean([x["tail_submit"] for x in sub]) if sub else None),
         "words_le3_share": _share(sub, lambda x: x["final_words"] <= WORDS_MAX), "final_words_median": _med([x["final_words"] for x in sub]),
         "tail_budget_median": _med([x["tail_budget"] for x in bud if x["tail_budget"] is not None]),
         "no_calls_after_share": _share(bud, lambda x: x["calls_after_budget"] == 0), "calls_after_median": _med([x["calls_after_budget"] for x in bud]),
         "harness_errors": herr, "control_resolved": bool(ctrl) and all(x["resolved"] for x in ctrl), "control_n": len(ctrl),
         "n_no_submit_end": sum(x["no_submit_end"] for x in rows), "n_nudges": sum(x["n_nudges"] for x in rows), "n_empty_patch": sum(x["empty_patch"] for x in rows),
         "n_bad": sum(x["bad"] for x in rows), "bad_rate": (sum(x["bad"] for x in rows) / n) if n else None,
         "agent_wall_mean": (statistics.mean([x["agent_wall_s"] for x in rows if x["agent_wall_s"] is not None]) if rows else None),
         "missing_grades": [x["run_index"] for x in rows if not x["graded"]], "missing_traces": [x["run_index"] for x in rows if not x["has_trace"]], "rows": rows}
    per = {}
    for x in rows:
        p = per.setdefault(x["iid"], [0, 0])
        p[0] += x["resolved"]
        p[1] += 1
    s["per_task"] = per
    return s


def path_status(s):
    """경로별 (상태, 사유). 상태: 미검증 / PASS / FAIL."""
    if s["n_submit"] < MIN_SUBMIT:
        sub = ("미검증", f"submit_patch 로 끝난 실행 {s['n_submit']} < {MIN_SUBMIT}")
    elif s["tail_submit_median"] <= SUBMIT_MED_MAX and s["words_le3_share"] >= SUBMIT_SHARE_MIN:
        sub = ("PASS", f"중앙값 {s['tail_submit_median']:.2f}s <= {SUBMIT_MED_MAX}, 단어<={WORDS_MAX} 비율 {s['words_le3_share']:.0%} >= {SUBMIT_SHARE_MIN:.0%}")
    else:
        sub = ("FAIL", f"중앙값 {s['tail_submit_median']:.2f}s (<= {SUBMIT_MED_MAX}?), 단어<={WORDS_MAX} 비율 {s['words_le3_share']:.0%} (>= {SUBMIT_SHARE_MIN:.0%}?)")
    if s["n_budget"] < MIN_BUDGET:
        bud = ("미검증", f"BudgetExceeded 받은 실행 {s['n_budget']} < {MIN_BUDGET}")
    elif s["tail_budget_median"] is None:
        bud = ("미검증", "시각 없음")
    elif s["tail_budget_median"] <= BUDGET_MED_MAX and s["no_calls_after_share"] >= BUDGET_SHARE_MIN:
        bud = ("PASS", f"중앙값 {s['tail_budget_median']:.2f}s <= {BUDGET_MED_MAX}, 호출 0 비율 {s['no_calls_after_share']:.0%} >= {BUDGET_SHARE_MIN:.0%}")
    else:
        bud = ("FAIL", f"중앙값 {s['tail_budget_median']:.2f}s (<= {BUDGET_MED_MAX}?), 호출 0 비율 {s['no_calls_after_share']:.0%} (>= {BUDGET_SHARE_MIN:.0%}?)")
    return {"SUBMIT": sub, "BUDGET": bud}


def decide(new, base):
    ps = path_status(new)
    harm_delta = (new["bad_rate"] - base["bad_rate"]) * N_REF if new["n_runs"] and base["n_runs"] else None
    harm = harm_delta is not None and harm_delta > HARM_MARGIN
    invalid = (not new["control_resolved"]) or bool(new["harness_errors"])
    verified = [v[0] for v in ps.values() if v[0] != "미검증"]
    if invalid:
        final = "INVALID"
    elif harm:
        final = "HARM"
    elif verified and all(v == "PASS" for v in verified):
        final = "FX PASS"
    elif not verified:
        final = "미검증"
    else:
        final = "FAIL"
    return {"final": final, "paths": ps, "harm": harm, "harm_delta_per16": harm_delta, "invalid": invalid}


def _f(v, p=2):
    return "-" if v is None else (f"{v:.{p}f}" if isinstance(v, float) else str(v))


def _pct(v):
    return "-" if v is None else f"{v:.0%}"


def report(new, base, dec):
    o = [f"판정: {dec['final']}", f"  SUBMIT 경로: {dec['paths']['SUBMIT'][0]} ({dec['paths']['SUBMIT'][1]})", f"  BUDGET 경로: {dec['paths']['BUDGET'][0]} ({dec['paths']['BUDGET'][1]})",
         f"  HARM: {dec['harm']} (빈 패치·submit 없이 종료 실행 비율 차 x16 = {_f(dec['harm_delta_per16'])}, 기준 > {HARM_MARGIN})",
         f"  INVALID 사유: 대조 해결={new['control_resolved']} (대조 실행 {new['control_n']}) / 하네스 오류 {len(new['harness_errors'])} {new['harness_errors']}", "",
         f"{'지표':44s} {'v73fx(new)':>14s} {'v72never(base)':>16s}"]
    rows = [("실행 수", "n_runs", str), ("submit_patch 로 끝난 실행", "n_submit", str), ("tail_submit 중앙값(초)", "tail_submit_median", _f), ("tail_submit 평균(초)", "tail_submit_mean", _f),
            ("final_words 중앙값", "final_words_median", _f), ("final_words<=3 비율", "words_le3_share", _pct), ("BudgetExceeded 받은 실행", "n_budget", str),
            ("tail_budget 중앙값(초)", "tail_budget_median", _f), ("calls_after_budget 중앙값", "calls_after_median", _f), ("calls_after_budget==0 비율", "no_calls_after_share", _pct),
            ("하네스 오류 수", None, None), ("대조 해결", "control_resolved", str), ("'completed without calling submit_patch' 오류 실행", "n_no_submit_end", str),
            ("continuation_nudge 수", "n_nudges", str), ("빈 패치 실행", "n_empty_patch", str), ("빈 패치 또는 submit 없이 종료 실행", "n_bad", str),
            ("agent_wall_s 평균(초)", "agent_wall_mean", lambda v: _f(v, 1))]
    for lab, key, fn in rows:
        if key is None:
            o.append(f"{lab:44s} {len(new['harness_errors']):>14d} {len(base['harness_errors']):>16d}")
        else:
            o.append(f"{lab:44s} {fn(new[key]):>14s} {fn(base[key]):>16s}")
    o += ["", "과제별 해결/실행 (참고용, 판정에 쓰지 않는다 — 검정력 없음)"]
    for t in sorted(set(new["per_task"]) | set(base["per_task"])):
        a, b = new["per_task"].get(t, [0, 0]), base["per_task"].get(t, [0, 0])
        o.append(f"  {t:14s} new {a[0]}/{a[1]}   base {b[0]}/{b[1]}")
    o += ["", f"채점 행 없음(new) {new['missing_grades']} / trace 없음(new) {new['missing_traces']} / 채점 행 없음(base) {base['missing_grades']} / trace 없음(base) {base['missing_traces']}",
          "", "실행별(new): run_index iid resolved agent_s budget_hit ended_submit tail_submit words got_budget tail_budget calls_after nudges bad"]
    for x in new["rows"]:
        o.append(f"  {x['run_index']:2d} {x['iid']:14s} {int(x['resolved'])} {x['agent_wall_s']} {x['budget_hit']} {int(x['ended_submit'])} {_f(x['tail_submit'])} {x['final_words']} "
                 f"{int(x['got_budget'])} {_f(x['tail_budget'])} {x['calls_after_budget']} {x['n_nudges']} {int(x['bad'])}")
    return "\n".join(o)


def run(new_raw, new_grades, base_raw, base_grades):
    new = summarize(new_raw, new_grades)
    base = summarize(base_raw, base_grades, tasks={x["iid"] for x in new["rows"]})   # 비교군은 new 와 같은 과제 실행만(v72never 는 같은 6과제 26실행)
    return new, base, decide(new, base)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-raw", required=True)
    ap.add_argument("--new-grades", required=True)
    ap.add_argument("--base-raw", required=True)
    ap.add_argument("--base-grades", required=True)
    ap.add_argument("--out", default=None, help="판정 json 경로(기본: new-grades 와 같은 폴더의 v73fx_verdict.json)")
    a = ap.parse_args()
    new, base, dec = run(a.new_raw, a.new_grades, a.base_raw, a.base_grades)
    print(report(new, base, dec))
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.new_grades)), "v73fx_verdict.json")
    json.dump({"decision": dec, "new": new, "base": base}, open(out, "w"), ensure_ascii=False, indent=1, default=str)
