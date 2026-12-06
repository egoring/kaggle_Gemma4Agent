"""analysis/compare_summary.py : 편집 경로 비교(v10 / v14 / v18 x V4 과제 8개) 지표 M1·M1x·M2·M3·M4·T 와 판정 1~6 (kanban t_c2e16052).

입력 = 번들 결과 폴더(traces/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl). 표준 라이브러리 + 같은 폴더의 smoke_summary·malformed_args 만 쓴다
(비교 커널이 세 파일을 내장해 그대로 실행한다).

지표(번들별, 모든 번들이 기록을 가진 과제=짝 집합 기준):
  M1   깨진 인수 호출 수 (모든 도구). malformed_args.count 와 같은 정의: 인수 키가 식별자가 아님, 또는 단일 호출 관찰이
       INVALID_ARGUMENTS / mandatory / missing required 거부. (v16 스모크 17, v17 6 재현이 검증 기준)
  M1x  없는 도구 호출 수: 그 번들의 도구 목록에 없는 이름을 부른 호출. 번들별 없는 도구(ABSENT_TOOLS, v18 = edit_file·write_file)를 부른 호출,
       또는 단일 호출 관찰이 ADK 의 "Tool '<name>' not found" 인 호출.
  M2   거부된 뒤 같은 인수로 바로 다시 부른 수. 거부 = 관찰이 JSON 오류(smoke_summary.obs_rejected) / M1 거부 문구 / 도구 없음. 단일 호출 단계만.
  M3   budget_hit=tool 인 과제 수.
  M4   빈 패치 수 (agent_patch_size 가 없거나 0).
  M5   해결 수: V4 채점기 결과를 --m5 로 받는다(번들별 jsonl {instance_id, resolved}). 없으면 판정 3·4 는 "보류"이고, 커널이 낸 resolved 는 참고용으로만 표시한다.
  T    과제당 평균 agent 시간(agent_s).
판정(후보 X = v14·v18, 기준 v10; 사전 등록 — 수치 변경 금지):
  1 하네스 오류 0 (v10·X 모두)   2 M1(v10) >= 4 그리고 M1(X) <= 0.5*M1(v10) (M1(v10) < 4 면 '측정 불가')   3 대조 과제 해결 수 X >= v10 - 1
  4 M5(X) >= M5(v10) - 1   5 T(X) <= 1.15*T(v10)   6 (v18 만) M1x / 전체 도구 호출 수 <= 0.10
보완(t_cef7039b 0번 (c)(c'), 데이터 보기 전에 고정):
  (c)  판정 2~6 은 '완주 과제'(번들 3개 모두 status=done)로만 계산한다. 완주 과제 < 6 이거나 완주한 대조 과제 < 2 이면 판정 3 은 '측정 불가'(그 후보는 올리지 않음).
  (c') 판정 1 의 하네스 오류는 짝 집합이 아니라 records.jsonl 의 모든 실행으로 센다(v10 과 후보 X): status==exception, status==cut_by_task_wall_cap,
       또는 그 밖의 status(skipped_time_guard·cut_by_time_guard 제외)에서 smoke_summary.harness_error 가 참. cut_by_time_guard 는 하네스 오류가 아니라 '미완주'(완주 집합에서 빠짐).
  판정 밖 참고 지표(규칙 아님): v18 run_command 편집 시도·관찰 오류 수, v10·v14 edit_file/write_file 거부 수(edit_ref_metrics).
둘 다 통과하면 M5 가 높은 쪽, 같으면 M1 이 낮은 쪽을 LB 반복에 올린다. 둘 다 미달이면 v10 유지.
사용: python3 analysis/compare_summary.py --folder v10_temp10=<dir> --folder v14_editfallback=<dir> ... [--m5 v10_temp10=grade.jsonl ...] [--json out.json]
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import malformed_args as MA  # noqa: E402
import smoke_summary as SS  # noqa: E402

CORE_TASKS = ["rich_3063", "rich_3934", "rich_3454", "rich_3882", "rich_4077"]
CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]
ABSENT_TOOLS = {"v18_cmdedit": ("edit_file", "write_file")}   # 번들 이름 -> 도구 목록에 없는 도구
TOOL_NOT_FOUND_RE = re.compile(r"Tool '([^']+)' not found", re.I)
# 사전 등록 상수
MIN_COMPLETE, MIN_COMPLETE_CONTROLS = 6, 2          # (c)
NOT_HARNESS_ERROR_STATUS = ("cut_by_time_guard", "skipped_time_guard")   # (c') 이 둘은 하네스 오류가 아니다
ALWAYS_HARNESS_ERROR_STATUS = ("exception", "cut_by_task_wall_cap")
M1_V10_MIN, M1_RATIO_MAX, CONTROL_SLACK, M5_SLACK, T_RATIO_MAX, M1X_FRAC_MAX = 4, 0.5, 1, 1, 1.15, 0.10


def _obs_str(obs):
    return obs if isinstance(obs, str) else json.dumps(obs, default=str)


def scan_trace(path, absent):
    """trace 하나 -> {n_calls, m1x, m2, by_tool_m1x}. M1 은 malformed_args 가 센다."""
    d = json.load(open(path, encoding="utf-8"))
    n_calls, m1x, m2, by = 0, 0, 0, {}
    prev = None   # (도구명, 인수 JSON, 거부됐는지)
    for step in d.get("steps", []):
        tcs = step.get("tool_calls") or []
        o = _obs_str((step.get("observation") or {}).get("content"))
        for tc in tcs:
            name = tc.get("function_name")
            n_calls += 1
            single = len(tcs) == 1
            missing = (name in absent) or (single and bool(TOOL_NOT_FOUND_RE.search(o)))
            if missing:
                m1x += 1
                by[name] = by.get(name, 0) + 1
            akey = json.dumps(tc.get("arguments"), sort_keys=True, default=str)
            rejected = single and (missing or SS.obs_rejected(o) or bool(MA.REJ.search(o)))
            if prev and prev[2] and prev[0] == name and prev[1] == akey:
                m2 += 1
            prev = (name, akey, rejected)
    return {"n_calls": n_calls, "m1x": m1x, "m2": m2, "by_tool_m1x": by}


EDIT_CMD_RE = re.compile(r"<<-?\s*['\"\\]?\w+|\bsed\s+(?:-\S+\s+)*-\w*i|\bperl\s+-\w*i|\btee\b|(?<![0-9&>])>{1,2}\s*(?!/dev/null|&)[\w./\"'$~-]|open\([^)]*['\"][wa]\+?b?['\"]")
CMD_ERR_RE = re.compile(r"SyntaxError|IndentationError|Traceback \(most recent|here-document .{0,80}delimited by end-of-file|unexpected EOF|unexpected end of file", re.I)
REF_KEYS = ("cmd_edit_attempts", "cmd_edit_errors", "cmd_edit_unclassified", "file_tool_calls", "file_tool_rejected", "file_tool_unclassified")


def _cmd_obs_error(o):
    """run_command 관찰이 오류인지: status!=ok, exit_code!=0(details 안 포함), 또는 문법·heredoc 오류 문구."""
    try:
        d = json.loads(o)
    except (ValueError, TypeError):
        d = None
    d = d if isinstance(d, dict) else {}
    det = d.get("details") if isinstance(d.get("details"), dict) else {}
    ec = d.get("exit_code", det.get("exit_code"))
    if str(d.get("status", "ok")).lower() not in ("ok", "success"):
        return True
    if isinstance(ec, int) and ec != 0:
        return True
    return bool(CMD_ERR_RE.search(o or ""))


def edit_ref_metrics(path):
    """판정 밖 참고 지표(trace 하나). run_command 편집 시도(heredoc·sed -i·리다이렉트…)와 그 관찰 오류, edit_file/write_file 호출과 거부.
    병렬 호출 단계는 관찰을 호출별로 나눌 수 없어 시도만 세고 오류 판정에서는 뺀다(unclassified)."""
    d = json.load(open(path, encoding="utf-8"))
    m = dict.fromkeys(REF_KEYS, 0)
    for step in d.get("steps", []):
        tcs = step.get("tool_calls") or []
        o = _obs_str((step.get("observation") or {}).get("content"))
        for tc in tcs:
            name, a = tc.get("function_name"), tc.get("arguments")
            if name == "run_command":
                cmd = a.get("command", "") if isinstance(a, dict) else str(a)
                if EDIT_CMD_RE.search(str(cmd)):
                    m["cmd_edit_attempts"] += 1
                    if len(tcs) == 1:
                        m["cmd_edit_errors"] += int(_cmd_obs_error(o))
                    else:
                        m["cmd_edit_unclassified"] += 1
            elif name in ("edit_file", "write_file"):
                m["file_tool_calls"] += 1
                if len(tcs) == 1:
                    m["file_tool_rejected"] += int(SS.obs_rejected(o) or bool(MA.REJ.search(o)) or bool(TOOL_NOT_FOUND_RE.search(o)))
                else:
                    m["file_tool_unclassified"] += 1
    return m


def run_is_harness_error(status, smoke_harness_error):
    """(c') 실행 1건이 하네스 오류인가. cut_by_time_guard·skipped_time_guard 는 아니다(미완주로 따로 보고)."""
    if status in ALWAYS_HARNESS_ERROR_STATUS:
        return True
    if status in NOT_HARNESS_ERROR_STATUS:
        return False
    return bool(smoke_harness_error)


def load_m5(path):
    out = {}
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            r = json.loads(ln)
            out[r["instance_id"]] = bool(r.get("resolved"))
    return out


def per_bundle(name, folder, absent=None):
    folder = os.path.abspath(os.path.expanduser(folder))
    absent = ABSENT_TOOLS.get(name, ()) if absent is None else absent
    summ = SS.summarize(folder)
    mal = MA.count(folder)
    tasks = {}
    for r in summ["tasks"]:
        iid = r["instance_id"]
        tp = os.path.join(folder, "traces", f"trace_{iid}.json")
        sc = scan_trace(tp, absent) if os.path.exists(tp) else {"n_calls": 0, "m1x": 0, "m2": 0, "by_tool_m1x": {}}
        ref = edit_ref_metrics(tp) if os.path.exists(tp) else dict.fromkeys(REF_KEYS, 0)
        tasks[iid] = {
            "harness_error_c": run_is_harness_error(r["status"], r["harness_error"]), "ref": ref,
            "total_tools": r["total_tools"], "n_calls": sc["n_calls"], "m1": sum(mal["by_task"].get(iid, {}).values()), "m1_by_tool": mal["by_task"].get(iid, {}),
            "m1x": sc["m1x"], "m1x_by_tool": sc["by_tool_m1x"], "m2": sc["m2"], "budget_hit": r["budget_hit"], "empty_patch": not (r.get("agent_patch_size") or 0),
            "agent_s": r["agent_s"], "harness_error": r["harness_error"], "kernel_resolved": r["resolved"], "status": r["status"], "error": r["error"],
        }
    return {"name": name, "folder": folder, "tasks": tasks, "mal_total": mal["total"], "mal_by_tool": mal["by_tool"]}


def aggregate(pb, ids, m5=None, controls=()):
    rows = [pb["tasks"][i] for i in ids if i in pb["tasks"]]
    times = [r["agent_s"] for r in rows if r["agent_s"] is not None]
    agg = {
        "n": len(rows), "M1": sum(r["m1"] for r in rows), "M1x": sum(r["m1x"] for r in rows), "M2": sum(r["m2"] for r in rows),
        "M3": sum(r["budget_hit"] == "tool" for r in rows), "M4": sum(r["empty_patch"] for r in rows),
        "T": round(sum(times) / len(times), 1) if times else None, "n_calls": sum(r["n_calls"] for r in rows),
        "harness_errors": sum(r["harness_error"] for r in rows),
        "ref": {k: sum(r["ref"][k] for r in rows) for k in REF_KEYS},
        "M1_by_tool": {}, "M1x_by_tool": {},
    }
    for r in rows:
        for k, v in r["m1_by_tool"].items():
            agg["M1_by_tool"][k] = agg["M1_by_tool"].get(k, 0) + v
        for k, v in r["m1x_by_tool"].items():
            agg["M1x_by_tool"][k] = agg["M1x_by_tool"].get(k, 0) + v
    agg["M1x_frac"] = round(agg["M1x"] / agg["n_calls"], 4) if agg["n_calls"] else None
    agg["kernel_resolved_ref"] = sum(bool(pb["tasks"][i]["kernel_resolved"]) for i in ids if i in pb["tasks"])
    if m5 is not None:
        agg["M5"] = sum(bool(m5.get(i)) for i in ids)
        agg["M5_control"] = sum(bool(m5.get(i)) for i in ids if i in controls)
    else:
        agg["M5"] = agg["M5_control"] = None
    return agg


def _prefix(names, p):
    return next((n for n in names if n.startswith(p)), None)


def judge(agg, base, cands, n_complete=None, n_complete_controls=None):
    """agg: 번들 이름 -> aggregate. 반환: 후보별 조건 1~6 + 선택.
    n_complete / n_complete_controls: (c) 완주 과제 수·그 중 대조 과제 수. 주어지고 기준 미달이면 판정 3 은 '측정 불가'(na)."""
    res = {"baseline": base, "candidates": {}, "pick": None, "action": None}
    if base is None or base not in agg:
        res["action"] = "기준 번들(v10) 결과 없음 — 판정 불가"
        return res
    b = agg[base]
    ctrl_na = n_complete is not None and (n_complete < MIN_COMPLETE or (n_complete_controls or 0) < MIN_COMPLETE_CONTROLS)
    for c in cands:
        x, cond = agg[c], []

        def add(i, name, ok, detail, na=False):
            cond.append({"id": i, "name": name, "pass": ok, "detail": detail, "na": na})
        add(1, "하네스 오류 0 (v10·X)", b["harness_errors"] == 0 and x["harness_errors"] == 0, f"v10={b['harness_errors']} X={x['harness_errors']}")
        if b["M1"] < M1_V10_MIN:
            add(2, "M1(v10)>=4 & M1(X)<=0.5·M1(v10)", None, f"M1(v10)={b['M1']} < {M1_V10_MIN} -> 대상 현상이 재현되지 않음, 측정 불가", na=True)
        else:
            add(2, "M1(v10)>=4 & M1(X)<=0.5·M1(v10)", x["M1"] <= M1_RATIO_MAX * b["M1"], f"M1(v10)={b['M1']} M1(X)={x['M1']} 한도 {M1_RATIO_MAX * b['M1']:g}")
        if x["M5_control"] is None or b["M5_control"] is None:
            add(3, "대조 3과제 해결 수 X>=v10-1", None, "M5 입력(V4 채점) 없음 — 보류")
            add(4, "M5(X)>=M5(v10)-1", None, "M5 입력(V4 채점) 없음 — 보류")
        else:
            if ctrl_na:
                add(3, "대조 3과제 해결 수 X>=v10-1", None, f"완주 과제 {n_complete}(<{MIN_COMPLETE}?) / 완주 대조 {n_complete_controls}(<{MIN_COMPLETE_CONTROLS}?) -> 측정 불가 (v10={b['M5_control']} X={x['M5_control']} 참고)", na=True)
            else:
                add(3, "대조 3과제 해결 수 X>=v10-1", x["M5_control"] >= b["M5_control"] - CONTROL_SLACK, f"v10={b['M5_control']} X={x['M5_control']} (완주 {n_complete} 대조 {n_complete_controls})")
            add(4, "M5(X)>=M5(v10)-1", x["M5"] >= b["M5"] - M5_SLACK, f"v10={b['M5']} X={x['M5']}")
        if x["T"] is None or b["T"] is None:
            add(5, "T(X)<=1.15·T(v10)", None, "T 없음")
        else:
            add(5, "T(X)<=1.15·T(v10)", x["T"] <= T_RATIO_MAX * b["T"], f"T(v10)={b['T']} T(X)={x['T']} 한도 {T_RATIO_MAX * b['T']:.1f}")
        if c.startswith("v18"):
            add(6, "M1x/전체 도구 호출 <=0.10 (v18만)", None if x["M1x_frac"] is None else x["M1x_frac"] <= M1X_FRAC_MAX, f"M1x={x['M1x']} / {x['n_calls']} = {x['M1x_frac']}")
        passes = [k["pass"] for k in cond]
        if False in passes:
            verdict = "FAIL"
        elif any(k["na"] for k in cond):
            verdict = "측정 불가"
        else:
            verdict = "보류" if None in passes else "PASS"
        res["candidates"][c] = {"conditions": cond, "verdict": verdict}
    ok = [c for c, r in res["candidates"].items() if r["verdict"] == "PASS"]
    if ok:
        ok.sort(key=lambda c: (-(agg[c]["M5"] or 0), agg[c]["M1"]))
        res["pick"], res["action"] = ok[0], f"{ok[0]} 를 v10 과 번갈아 LB 반복 제출(M5 높은 쪽, 같으면 M1 낮은 쪽)"
    elif any(r["verdict"] == "측정 불가" for r in res["candidates"].values()):
        res["action"] = "측정 불가(대상 현상 미재현) — 어떤 후보도 올리지 않음, v10 반복 유지"
    elif any(r["verdict"] == "보류" for r in res["candidates"].values()):
        res["action"] = "보류 — M5(V4 채점) 입력 후 다시 판정"
    else:
        res["action"] = "둘 다 미달 — v10 반복 유지"
    return res


def compare(folders, control_tasks=CONTROL_TASKS, m5=None):
    """folders: {번들 이름: 결과 폴더}. m5: {번들 이름: {instance_id: resolved}} 또는 None."""
    pbs = {n: per_bundle(n, f) for n, f in folders.items()}
    all_ids = sorted(set().union(*[set(p["tasks"]) for p in pbs.values()]))
    # (c) 완주 과제 = 번들 3개 모두 status=done. 판정 2~6 은 이 집합으로만 계산한다.
    complete = [i for i in all_ids if all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())]
    incomplete = {i: {n: p["tasks"][i]["status"] if i in p["tasks"] else "absent" for n, p in pbs.items()} for i in all_ids if i not in complete}
    paired = complete
    agg = {n: aggregate(p, complete, None if m5 is None else m5.get(n, {}), control_tasks) for n, p in pbs.items()}
    # (c') 판정 1 의 하네스 오류: 완주 여부와 무관하게 그 번들의 모든 실행
    harness_runs = {}
    for n, p in pbs.items():
        harness_runs[n] = sorted(i for i, r in p["tasks"].items() if r["harness_error_c"])
        agg[n]["harness_errors"] = len(harness_runs[n])
        agg[n]["harness_error_tasks"] = harness_runs[n]
    n_ctrl = sum(1 for i in complete if i in control_tasks)
    names = list(pbs)
    base = _prefix(names, "v10")
    cands = [c for c in (_prefix(names, "v14"), _prefix(names, "v18")) if c]
    return {"bundles": names, "tasks_all": all_ids, "tasks_paired": paired, "tasks_complete": complete, "n_complete_controls": n_ctrl,
            "tasks_excluded_unpaired": [i for i in all_ids if i not in paired], "tasks_incomplete_status": incomplete,
            "m5_source": "V4 채점기 입력" if m5 is not None else "없음(커널 resolved 는 참고용)", "control_tasks": list(control_tasks),
            "aggregate": agg, "per_task": {n: p["tasks"] for n, p in pbs.items()},
            "judgment": judge(agg, base, cands, len(complete), n_ctrl) if base else judge(agg, None, [])}


def print_report(res):
    names = res["bundles"]
    print(f"완주 과제(번들 3개 모두 done) n={len(res['tasks_paired'])} 대조 {res.get('n_complete_controls')} / 미완주(판정 2~6 제외)={json.dumps(res.get('tasks_incomplete_status', {}), ensure_ascii=False)} M5 출처={res['m5_source']}")
    print("\n[과제 x 번들]  tools / M1 / M1x / M2 / budget_hit / empty / agent_s / kernel_resolved(참고)")
    for i in res["tasks_paired"]:
        for n in names:
            r = res["per_task"][n][i]
            print(f"  {i:14s} {n:18s} tools={r['n_calls']:>3} M1={r['m1']:>2} M1x={r['m1x']:>2} M2={r['m2']:>2} hit={r['budget_hit']:5s} empty={'Y' if r['empty_patch'] else '-'} agent_s={r['agent_s']} res={r['kernel_resolved']}")
    print("\n[번들별 합계]")
    for n in names:
        a = res["aggregate"][n]
        print(f"  {n:18s} n={a['n']} M1={a['M1']} {json.dumps(a['M1_by_tool'], sort_keys=True)} M1x={a['M1x']} ({a['M1x_frac']}) M2={a['M2']} M3={a['M3']} M4={a['M4']} "
              f"T={a['T']} M5={a['M5']} 대조M5={a['M5_control']} harness_err={a['harness_errors']}{a.get('harness_error_tasks', '')} tools_total={a['n_calls']} (커널 resolved 참고 {a['kernel_resolved_ref']})")
    print("\n[참고 지표(판정 밖): 편집 시도·거부]  run_command 편집 시도 / 그 관찰 오류 / 미분류(병렬) | edit_file·write_file 호출 / 거부 / 미분류")
    for n in names:
        rf = res["aggregate"][n]["ref"]
        print(f"  {n:18s} cmd_edit={rf['cmd_edit_attempts']} err={rf['cmd_edit_errors']} unclassified={rf['cmd_edit_unclassified']} | file_tool={rf['file_tool_calls']} rejected={rf['file_tool_rejected']} unclassified={rf['file_tool_unclassified']}")
    j = res["judgment"]
    print(f"\n[판정] 기준={j['baseline']}")
    for c, r in j["candidates"].items():
        print(f"  {c}: {r['verdict']}")
        for k in r["conditions"]:
            print(f"    {k['id']} {k['name']}: {'PASS' if k['pass'] else ('측정불가' if k.get('na') else ('보류' if k['pass'] is None else 'FAIL'))}  ({k['detail']})")
    print(f"  => {j['action']}")


def main(argv):
    folders, m5, out = {}, {}, None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--folder":
            k, v = argv[i + 1].split("=", 1)
            folders[k] = v
            i += 2
        elif a == "--m5":
            k, v = argv[i + 1].split("=", 1)
            m5[k] = load_m5(v)
            i += 2
        elif a == "--json":
            out = argv[i + 1]
            i += 2
        else:
            print(__doc__)
            return 2
    if not folders:
        print(__doc__)
        return 2
    res = compare(folders, CONTROL_TASKS, m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
