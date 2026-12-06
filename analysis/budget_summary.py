"""analysis/budget_summary.py : 시간·예산 복권 비교(v10_temp10 / v25_think2048 / v26_tools34 x 과제 8개)의 사전 등록 판정 (kanban t_1c231bd1, 설계 t_d52951f4).

입력 = 번들 결과 폴더(traces/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl) + 해결 수 입력 `--m5 <번들>=<jsonl>`
(V4 채점기 결과 {instance_id, resolved}). 커널 자체의 resolved 는 참고용으로만 표시한다(AGENTS §1-4).
표준 라이브러리 + 같은 폴더의 compare_summary(smoke_summary·malformed_args 포함)만 필수다. 참고 지표용 ctx_summary·editfail_classify 는
없으면 그 지표만 None 이다(비교 커널이 필수 파일만 내장해 그대로 실행한다).

정의 (설계 그대로, 수치 변경 금지)
  T            = 과제당 평균 에이전트 시간(agent_s) — 같은 커널 안의 v10 기준. 완주 과제만.
  완주 과제    = 주어진 번들 모두에서 status=done 인 과제. 하나라도 cut_by_time_guard·exception·없음이면 미완주(②③④ 계산에서 빠진다).
  생각 상한 스텝 = metrics.completion_tokens >= 0.95 x thinking_budget 인 agent 스텝 (v10 4096, v25·v26 2048).
  도구 상한 도달 = 기록의 budget_hit == "tool" (그 실행의 max_tool_calls 기준: v10·v25 28, v26 34).
  편집 실패    = analysis/editfail_classify.py 의 정의(edit_file·write_file 호출 중 관찰 status != ok).
  하네스 오류  = records 의 모든 실행(v10 과 후보 각각) 중 status 가 exception 또는 cut_by_task_wall_cap.
판정 (v10 대비)
  v25_think2048 : ① 하네스 오류 0  ② T25 <= 1.00 x T10  ③ 해결 >= v10 - 1
                  참고: 생각 상한 스텝 수, completion 토큰 합, 압축 횟수
  v26_tools34   : ① 하네스 오류 0  ② T26 <= 1.10 x T10 (AGENTS §1-6 관문)  ③ 도구 상한 도달 실행 수 < v10  ④ 해결 >= v10 - 1
                  참고: 120과제 외삽 시간 = T x 120 / 3600 h, 실패 편집 호출 수와 그 소요 시간
  v26 은 v25 가 DISCARD 여도 따로 판정한다(같은 커널 안에서 v10 대비).
최종 문구(번들별): "PASS → LB 2회 후보(제출은 사용자 지시)" / "DISCARD: <실패 항목>".
  설계가 정하지 않은 상태 2가지만 추가했다(수치·규칙은 불변): 해결 수 입력(M5)이 없거나 행이 빠졌으면 그 항목은 "보류"이고 최종은
  "보류 → M5(V4 채점) 입력 후 다시 판정"(FAIL 항목이 하나라도 있으면 보류와 무관하게 DISCARD). 완주 과제가 0개이면 ②③④ 는 "측정 불가"이고
  최종은 "측정 불가(...) → LB에 올리지 않음".
교체 규칙(판정 밖, 참고 문구): LB 2회 평균이 v10 평균(0.16)보다 3과제 이상 높을 때만 최종 후보를 바꾼다.
사용: python3 analysis/budget_summary.py --folder v10_temp10=<dir> --folder v25_think2048=<dir> --folder v26_tools34=<dir>
          [--m5 v10_temp10=g.jsonl --m5 ...] [--json out.json]
      python3 analysis/budget_summary.py --abv2-ref [abv2 폴더]    # v10 트레이스 참고값(생각 상한 스텝 수, 도구 상한 도달 수)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_summary as CS  # noqa: E402

BASE = "v10_temp10"
CANDS = ("v25_think2048", "v26_tools34")
CONTROL_TASKS = ["rich_3905", "rich_3006"]
THINK_BUDGET = {"v10_temp10": 4096, "v25_think2048": 2048, "v26_tools34": 2048}
THINK_CAP_FRAC = 0.95
HARNESS_STATUS = ("exception", "cut_by_task_wall_cap")
T_RATIO_MAX = {"v25_think2048": 1.00, "v26_tools34": 1.10}
RESOLVED_SLACK = 1
# 사전 등록 보완(t_d52951f4 코멘트 1·2항, GPU 실행 전 고정; t_75164a91)
MIN_V10_TOOL_HIT = 2          # 1항: v10 도구 상한 도달 실행 수가 이보다 적으면 v26 ③ 은 측정 불가
MIN_COMPLETE, MIN_COMPLETE_BUDGET = 6, 4   # 2항: 완주 과제 < 6 또는 완주한 예산(대조 제외) 과제 < 4 이면 ②~④ 측정 불가
EXTRAP_TASKS = 120
NA, PASS, FAIL, PENDING = "측정 불가", "PASS", "FAIL", "보류"
SYM = "①②③④"
FINAL_PASS = "PASS → LB 2회 후보(제출은 사용자 지시)"
FINAL_PENDING = "보류 → M5(V4 채점) 입력 후 다시 판정"
REPLACE_RULE = "교체 규칙: LB 2회 평균이 v10 평균(0.16)보다 3과제 이상 높을 때만 최종 후보를 바꾼다"
ABV2_DEFAULT = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2")


def load_m5_strict(path):
    """V4 채점기 jsonl -> {id: resolved}. 행이 없거나 harness_error 가 참인 과제는 '결과 없음'이라 dict 에 넣지 않는다(미해결로 세지 않음)."""
    out = {}
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            r = json.loads(ln)
            if r.get("harness_error"):
                out.pop(r["instance_id"], None)
                continue
            out[r["instance_id"]] = bool(r.get("resolved"))
    return out


def read_records(folder):
    """번들 폴더의 상위 records.jsonl 중 그 번들 행."""
    p = os.path.join(os.path.dirname(os.path.abspath(folder)), "records.jsonl")
    name = os.path.basename(os.path.abspath(folder))
    out = []
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                r = json.loads(ln)
                if r.get("bundle") == name:
                    out.append(r)
    return out


def harness_runs(pb, folder):
    """① 대상: records 의 모든 실행 중 status 가 HARNESS_STATUS 인 과제 id (records 가 없으면 per_bundle status)."""
    recs = read_records(folder)
    if recs:
        return sorted(r["instance_id"] for r in recs if r.get("status") in HARNESS_STATUS)
    return sorted(i for i, r in pb["tasks"].items() if r["status"] in HARNESS_STATUS)


def trace_think(path, budget):
    """trace 하나 -> (생각 상한 스텝 수, completion 토큰 합, LLM 스텝 수). 상한 = 0.95 x budget."""
    cap = budget * THINK_CAP_FRAC
    steps = json.load(open(path, encoding="utf-8")).get("steps", [])
    n_cap = tot = n = 0
    for s in steps:
        ct = (s.get("metrics") or {}).get("completion_tokens")
        if ct is None:
            continue
        n += 1
        tot += ct
        n_cap += ct >= cap
    return n_cap, tot, n


def _optional(name):
    try:
        return __import__(name)
    except Exception:  # noqa: BLE001  (커널 안에는 없을 수 있다)
        return None


def reference(bundle, pb, ids):
    """완주 과제 ids 에 대한 번들별 참고 지표(판정 밖)."""
    rows = [pb["tasks"][i] for i in ids if i in pb["tasks"]]
    budget = THINK_BUDGET.get(bundle)
    cap_steps = comp_tokens = 0
    comps = fe_calls = 0
    fe_s = 0.0
    ctx, ef = _optional("ctx_summary"), _optional("editfail_classify")
    for i in ids:
        tp = os.path.join(pb["folder"], "traces", f"trace_{i}.json")
        if not os.path.exists(tp):
            continue
        if budget:
            c, t, _ = trace_think(tp, budget)
            cap_steps += c
            comp_tokens += t
        if ctx is not None:
            comps += ctx.trace_metrics(tp)["compressions"]
        if ef is not None:
            ev = [e for e in ef.analyze_trace(tp) if e["failed"]]
            fe_calls += len(ev)
            fe_s += sum(e["elapsed_s"] for e in ev)
    return {
        "n_runs": len(rows), "think_budget": budget, "think_cap_steps": cap_steps, "completion_tokens": comp_tokens,
        "compressions": comps if ctx is not None else None,
        "failed_edit_calls": fe_calls if ef is not None else None, "failed_edit_s": round(fe_s, 1) if ef is not None else None,
        "tool_calls_total": sum((r["total_tools"] or r["n_calls"] or 0) for r in rows),
        "budget_hit_tool": sum(r["budget_hit"] == "tool" for r in rows), "budget_hit_time": sum(r["budget_hit"] == "time" for r in rows),
        "kernel_resolved_ref": sum(bool(r["kernel_resolved"]) for r in rows),
    }


def judge_cand(cand, agg, m5=None):
    """한 후보의 판정. agg = {번들: {"harness": [ids], "n_complete": int, "T": float|None, "tool_hit": int, "complete": [ids]}}.
    m5 = {번들: {id: resolved}} 또는 None. 반환 {conditions: [{id,name,status,detail}], final}."""
    b, c = agg[BASE], agg[cand]
    conds = []

    def add(i, name, status, detail):
        conds.append({"id": i, "name": name, "status": status, "detail": detail})
    short = cand.split("_")[0]   # v25 / v26
    add(1, "하네스 오류 0 (v10·후보 각각)", PASS if not b["harness"] and not c["harness"] else FAIL,
        f"v10={len(b['harness'])}{b['harness'] or ''} {short}={len(c['harness'])}{c['harness'] or ''}")
    n = len(b["complete"])
    ratio = T_RATIO_MAX[cand]
    nm = f"T({short}) <= {ratio:.2f} x T(v10)"
    n_budget = len([i for i in b["complete"] if i not in CONTROL_TASKS])   # 보완 2항: 완주한 예산 과제(대조 제외)
    few = n < MIN_COMPLETE or n_budget < MIN_COMPLETE_BUDGET
    few_txt = f"완주 {n}/8(<{MIN_COMPLETE}?) 예산 과제 완주 {n_budget}(<{MIN_COMPLETE_BUDGET}?)"
    if few:
        add(2, nm, NA, f"{few_txt} -> 측정 불가 (T(v10)={b['T']} T({short})={c['T']} 참고)")
    elif n == 0 or b["T"] is None or c["T"] is None:
        add(2, nm, NA, f"완주 과제 {n}, T 없음")
    else:
        lim = ratio * b["T"]
        add(2, nm, PASS if c["T"] <= lim + 1e-9 else FAIL, f"T(v10)={b['T']} T({short})={c['T']} 한도 {lim:.1f} (완주 {n})")
    nxt = 3
    if cand == "v26_tools34":
        nm = "도구 상한 도달 실행 수 < v10"
        if few:
            add(nxt, nm, NA, f"{few_txt} -> 측정 불가 (v10={b['tool_hit']} {short}={c['tool_hit']} 참고)")
        elif n == 0:
            add(nxt, nm, NA, "완주 과제 0")
        elif b["tool_hit"] < MIN_V10_TOOL_HIT:   # 보완 1항: 대상 현상이 재현되지 않으면 측정 불가
            add(nxt, nm, NA, f"v10 도구 상한 도달 {b['tool_hit']} < {MIN_V10_TOOL_HIT} -> 대상 현상 미재현, 측정 불가 ({short}={c['tool_hit']} 참고)")
        else:
            add(nxt, nm, PASS if c["tool_hit"] < b["tool_hit"] else FAIL, f"v10={b['tool_hit']} {short}={c['tool_hit']} (완주 {n})")
        nxt += 1
    nm = f"해결 수 {short} >= v10 - {RESOLVED_SLACK}"
    have = bool(m5) and BASE in m5 and cand in m5
    miss = "; ".join(f"{x}={[i for i in b['complete'] if i not in m5[x]]}" for x in (BASE, cand) if [i for i in b["complete"] if i not in m5[x]]) if have else ""
    if few:
        add(nxt, nm, NA, f"{few_txt} -> 측정 불가")
    elif n == 0:
        add(nxt, nm, NA, "완주 과제 0")
    elif not have:
        add(nxt, nm, PENDING, "M5(V4 채점) 입력 없음")
    elif miss:
        add(nxt, nm, PENDING, "채점 결과 없음(행 누락 또는 harness_error): " + miss)
    else:
        a, x = sum(bool(m5[BASE].get(i)) for i in b["complete"]), sum(bool(m5[cand].get(i)) for i in b["complete"])
        add(nxt, nm, PASS if x >= a - RESOLVED_SLACK else FAIL, f"v10={a} {short}={x} (완주 {n})")
    st = [(x["id"], x["name"], x["status"]) for x in conds]
    fails = [f"{SYM[i - 1]} {nm_}" for i, nm_, s in st if s == FAIL]
    nas = [f"{SYM[i - 1]}" for i, _, s in st if s == NA]
    if fails:
        final = "DISCARD: " + "; ".join(fails)
    elif nas:
        final = "측정 불가(" + ",".join(nas) + ") → LB에 올리지 않음"
    elif any(s == PENDING for _, _, s in st):
        final = FINAL_PENDING
    else:
        final = FINAL_PASS
    return {"conditions": conds, "final": final}


def compare(folders, m5=None):
    """folders: {번들: dir} — BASE 필수, 나머지는 CANDS 중 주어진 것. m5: {번들: {id: resolved}} 또는 None."""
    assert BASE in folders, f"{BASE} 폴더가 필요하다: {sorted(folders)}"
    assert set(folders) <= {BASE, *CANDS}, sorted(folders)
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    ids_all = sorted(set().union(*[set(p["tasks"]) for p in pbs.values()]))
    done = lambda i: all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())
    complete = [i for i in ids_all if done(i)]
    agg = {}
    for n, p in pbs.items():
        ts = [p["tasks"][i]["agent_s"] for i in complete if p["tasks"][i]["agent_s"] is not None]
        agg[n] = {"harness": harness_runs(p, folders[n]), "complete": complete, "T": round(sum(ts) / len(ts), 1) if ts else None,
                  "tool_hit": sum(p["tasks"][i]["budget_hit"] == "tool" for i in complete)}
    judgment = {c: judge_cand(c, agg, m5) for c in CANDS if c in pbs}
    ref = {n: reference(n, pbs[n], complete) for n in pbs}
    for n in pbs:
        ref[n]["T"] = agg[n]["T"]
        ref[n]["extrapolated_h_120"] = round(agg[n]["T"] * EXTRAP_TASKS / 3600, 2) if agg[n]["T"] is not None else None
    return {
        "bundles": list(pbs), "complete": complete, "n_complete": len(complete), "all_tasks": ids_all,
        "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in ids_all if i not in complete},
        "T": {n: agg[n]["T"] for n in pbs}, "tool_hit": {n: agg[n]["tool_hit"] for n in pbs}, "harness_runs": {n: agg[n]["harness"] for n in pbs},
        "m5_source": "V4 채점기 입력" if m5 else "없음(커널 resolved 는 참고용)", "judgment": judgment, "reference": ref, "replace_rule": REPLACE_RULE,
        "per_task": {n: p["tasks"] for n, p in pbs.items()},
    }


compare2 = compare   # 비교 커널(compare2_template.py)이 부르는 이름


def print_report(res):
    print(f"완주 과제(번들 {len(res['bundles'])}개 모두 done) {res['n_complete']}/{len(res['all_tasks'])} 미완주={json.dumps(res['incomplete'], ensure_ascii=False)} M5 출처={res['m5_source']}")
    if res.get("skipped_time_guard"):   # 커널이 시간 가드로 아예 시작하지 않은 과제(기록 없음)
        print(f"시간 가드로 미착수(기록 없음, 미완주로 센다): {res['skipped_time_guard']}")
    for cand, j in res["judgment"].items():
        print(f"\n[사전 등록 판정] {cand} (v10 대비)")
        for c in j["conditions"]:
            print(f"  {SYM[c['id'] - 1]} {c['name']}: {c['status']}  ({c['detail']})")
        print(f"  => 최종: {j['final']}")
    print("\n[참고 지표(판정 밖)]  완주 과제 기준")
    for n in res["bundles"]:
        r = res["reference"][n]
        print(f"  {n:15s} 실행={r['n_runs']} T={r['T']}s 120과제 외삽={r['extrapolated_h_120']}h 생각상한스텝(>=0.95x{r['think_budget']})={r['think_cap_steps']} "
              f"completion합={r['completion_tokens']} 압축={r['compressions']} 실패편집={r['failed_edit_calls']}건/{r['failed_edit_s']}s "
              f"도구호출={r['tool_calls_total']} 상한도달(tool/time)={r['budget_hit_tool']}/{r['budget_hit_time']} (커널 resolved 참고 {r['kernel_resolved_ref']})")
    print("\n[과제별]  agent_s / tools / status / budget_hit / 커널 resolved(참고)")
    for i in res["all_tasks"]:
        for n in res["bundles"]:
            r = res["per_task"][n].get(i)
            if r is None:
                print(f"  {i:14s} {n:15s} (없음)")
                continue
            print(f"  {i:14s} {n:15s} agent_s={r['agent_s']} tools={r['total_tools'] or r['n_calls']} status={r['status']} hit={r['budget_hit']} res={r['kernel_resolved']}")
    print("\n" + res["replace_rule"])


def abv2_reference(folder=None):
    """abv2 v10_temp10 트레이스 참고값: 생각 상한 스텝 수(>= 0.95 x 4096)와 도구 상한 도달(budget_hit=tool) 실행 수."""
    import smoke_summary as SS
    folder = os.path.join(folder or ABV2_DEFAULT, BASE)
    traces = sorted(glob.glob(os.path.join(folder, "traces", "trace_*.json")))
    cap_steps = tot = steps = runs_with_cap = 0
    for p in traces:
        c, t, n = trace_think(p, THINK_BUDGET[BASE])
        cap_steps += c
        tot += t
        steps += n
        runs_with_cap += c > 0
    summ = SS.summarize(folder, 28)["tasks"]
    return {"folder": folder, "n_traces": len(traces), "think_cap_threshold": THINK_BUDGET[BASE] * THINK_CAP_FRAC, "llm_steps": steps,
            "think_cap_steps": cap_steps, "runs_with_think_cap": runs_with_cap, "completion_tokens": tot,
            "n_runs": len(summ), "tool_cap_runs": sum(r["budget_hit"] == "tool" for r in summ), "time_cap_runs": sum(r["budget_hit"] == "time" for r in summ)}


def main(argv):
    folders, m5, out, i = {}, {}, None, 1
    while i < len(argv):
        a = argv[i]
        if a == "--abv2-ref":
            d = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else None
            print(json.dumps(abv2_reference(d), ensure_ascii=False, indent=1))
            return 0
        if a in ("--folder", "--m5"):
            k, v = argv[i + 1].split("=", 1)
            if a == "--folder":
                folders[k] = v
            else:
                m5[k] = load_m5_strict(v)
            i += 2
        elif a == "--json":
            out = argv[i + 1]
            i += 2
        else:
            print(__doc__)
            return 2
    if BASE not in folders or len(folders) < 2:
        print(__doc__)
        return 2
    res = compare(folders, m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
