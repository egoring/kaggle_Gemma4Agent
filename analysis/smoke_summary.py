"""analysis/smoke_summary.py : 스모크(또는 abv2) 출력 폴더 -> 과제별 표 + smoke_summary.json  (kanban t_f3235437)

입력 폴더 = 번들 결과 폴더(traces/, task_results.jsonl, logs/ 가 있는 곳). 예:
  스모크  <out>/smoke/v16_navskill      abv2  .../abv2/v10_temp10
상위 폴더에 records.jsonl 이 있으면(abv2/스모크 커널이 씀) 경과 시간·상태를 거기서 읽고, 없으면 task_results.jsonl 의 duration_seconds 를 쓴다.
표준 라이브러리만 사용(커널이 이 파일을 그대로 내장해 실행한다).

열: 완료 여부, 하네스 오류, 총 도구 호출, run_skill_script 성공/오류, load_skill 수, read_file·run_command(grep) 수, submit_patch 호출, 경과 시간, budget_hit.
정의:
  total_tools      = task_results.tool_calls (하네스가 센 값; 예산 28회 기준). 없으면 trace 의 tool_calls 수.
  run_skill_script = trace 의 function_name=='run_skill_script'. 관찰(observation.content)이 JSON dict 이고 status 가 error/failed 이거나
                     'error' 키가 비어 있지 않거나, 문자열이 'Error'/'Traceback' 로 시작하면 오류, 그 외 성공. (실모델 첫 실행 때 형식 확인 후 보정)
  grep_cmds        = run_command 중 명령 문자열에 'grep' 이 들어간 것(git grep 포함).
  harness_error    = error 가 있는데 예산 소진(tool/time/turns)이 아닌 경우, 또는 *.exception.txt 가 있는 경우, 또는 trace/결과가 없는 경우.
  completed        = 결과 행이 있고 status 가 done(records 가 있을 때)이며 harness_error 가 아님.
"""
import glob
import json
import os
import re
import sys


def _read_jsonl(p):
    out = []
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def budget_hit(error, tool_calls, max_tool_calls=28):
    e = (error or "").lower()
    if "tool call budget" in e or "tool budget" in e:
        return "tool"
    if "session timeout" in e or "time budget" in e:
        return "time"
    if "turns budget" in e or "turn budget" in e:
        return "turns"
    if tool_calls is not None and max_tool_calls and tool_calls >= max_tool_calls:
        return "tool"
    return "none"


def obs_is_error(content):
    """run_skill_script 관찰 문자열이 오류인지."""
    s = (content or "").strip() if isinstance(content, str) else json.dumps(content, default=str)
    if not s:
        return True
    try:
        d = json.loads(s)
    except ValueError:
        d = None
    if isinstance(d, dict):
        if str(d.get("status", "")).lower() in ("error", "failed", "failure"):
            return True
        if d.get("error"):
            return True
        if isinstance(d.get("exit_code", 0), int) and d.get("exit_code", 0) != 0:
            return True
        return False
    return s.startswith(("Error", "error", "Traceback")) or s.startswith("Exception")


def obs_rejected(content):
    """도구 호출이 '거부'됐는지(모든 도구 공통, run_skill_script 의 obs_is_error 보다 엄격): JSON dict 에 error/error_code 가 있거나 status 가 error."""
    s = content if isinstance(content, str) else json.dumps(content, default=str)
    try:
        d = json.loads((s or "").strip())
    except ValueError:
        return False
    return isinstance(d, dict) and (bool(d.get("error")) or bool(d.get("error_code")) or str(d.get("status", "")).lower() in ("error", "failed", "failure"))


def skill_err_kind(content):
    """run_skill_script 오류 종류: skill_name 누락(INVALID_ARGUMENTS) / script not found / 기타."""
    s = (content if isinstance(content, str) else json.dumps(content, default=str)) or ""
    low = s.lower()
    if "invalid_arguments" in low and "skill_name" in low:
        return "skill_name_missing"
    if "not found" in low and ("script" in low or "file_path" in low):
        return "script_not_found"
    return "other"


def analyse_trace(path):
    """trace(ATIF) 하나 -> 호출 통계."""
    d = json.load(open(path, encoding="utf-8"))
    st = {"calls": {}, "skill_ok": 0, "skill_err": 0, "grep": 0, "arg_examples": [], "skill_obs_examples": [], "n_tool_calls": 0, "last_elapsed_s": None,
          "skill_err_kinds": {"skill_name_missing": 0, "script_not_found": 0, "other": 0}, "repeat_after_reject": {}}
    prev = None  # (도구명, 인수 JSON, 거부됐는지) — 바로 앞 호출
    for step in d.get("steps", []):
        ex = step.get("extra") or {}
        if ex.get("elapsed_s") is not None:
            st["last_elapsed_s"] = ex["elapsed_s"]
        tcs = step.get("tool_calls") or []
        obs = (step.get("observation") or {}).get("content")
        for k, tc in enumerate(tcs):
            name = tc.get("function_name")
            st["calls"][name] = st["calls"].get(name, 0) + 1
            st["n_tool_calls"] += 1
            args = tc.get("arguments")
            akey = json.dumps(args, sort_keys=True, default=str)
            rejected = obs_rejected(obs) if len(tcs) == 1 else False   # 병렬 호출은 관찰을 호출별로 나눌 수 없어 거부로 세지 않는다
            if prev and prev[2] and prev[0] == name and prev[1] == akey:
                st["repeat_after_reject"][name] = st["repeat_after_reject"].get(name, 0) + 1
            prev = (name, akey, rejected)
            if name == "run_command":
                cmd = args.get("command", "") if isinstance(args, dict) else str(args)
                if "grep" in str(cmd):
                    st["grep"] += 1
            if name == "run_skill_script":
                # 관찰이 호출 하나당 하나가 아닐 수 있다(병렬 호출). 호출이 1개면 그 관찰을, 여러 개면 전체 문자열로 판정(보수적).
                err = obs_is_error(obs)
                st["skill_err" if err else "skill_ok"] += 1
                if err:
                    st["skill_err_kinds"][skill_err_kind(obs)] += 1
                if len(st["arg_examples"]) < 3:
                    a = args.get("args") if isinstance(args, dict) else None
                    st["arg_examples"].append({"arguments": args, "args_type": type(a).__name__ if a is not None else None})
                if len(st["skill_obs_examples"]) < 2:
                    st["skill_obs_examples"].append(str(obs)[:300])
    return st


def summarize(folder, max_tool_calls=28):
    folder = os.path.abspath(os.path.expanduser(folder))
    results = {r["instance_id"]: r for r in _read_jsonl(os.path.join(folder, "task_results.jsonl"))}
    parent = os.path.dirname(folder)
    bundle = os.path.basename(folder)
    recs = {r["instance_id"]: r for r in _read_jsonl(os.path.join(parent, "records.jsonl")) if r.get("bundle") == bundle}
    traces = {re.sub(r"^trace_|\.json$", "", os.path.basename(p)): p for p in glob.glob(os.path.join(folder, "traces", "trace_*.json"))}
    excs = {os.path.basename(p)[:-len(".exception.txt")] for p in glob.glob(os.path.join(folder, "*.exception.txt"))}
    ids = sorted(set(results) | set(recs) | set(traces) | excs)
    rows = []
    for iid in ids:
        r, rec = results.get(iid), recs.get(iid)
        tr = analyse_trace(traces[iid]) if iid in traces else None
        err = (r or {}).get("error") or (rec or {}).get("error")
        tool_calls = (r or {}).get("tool_calls")
        if tool_calls is None:
            tool_calls = (rec or {}).get("tool_calls")
        if tool_calls is None and tr:
            tool_calls = tr["n_tool_calls"]
        bh = (rec or {}).get("budget_hit") or budget_hit(err, tool_calls, max_tool_calls)
        harness_err = bool((err and bh == "none") or iid in excs or r is None or tr is None)
        status = (rec or {}).get("status", "done" if r else "missing")
        elapsed = (rec or {}).get("agent_wall_s")
        if elapsed is None and tr:
            elapsed = tr["last_elapsed_s"]
        wall = (rec or {}).get("task_wall_s") or (r or {}).get("duration_seconds")
        calls = tr["calls"] if tr else {}
        rows.append({
            "instance_id": iid, "completed": bool(r) and status == "done" and not harness_err, "status": status, "harness_error": harness_err,
            "error": err, "total_tools": tool_calls, "run_skill_ok": tr["skill_ok"] if tr else None, "run_skill_err": tr["skill_err"] if tr else None,
            "load_skill": calls.get("load_skill", 0), "read_file": calls.get("read_file", 0), "run_command": calls.get("run_command", 0),
            "grep_cmds": tr["grep"] if tr else None, "submit_patch": calls.get("submit_patch", 0), "agent_s": elapsed, "task_wall_s": wall,
            "budget_hit": bh, "resolved": (r or {}).get("resolved"), "agent_patch_size": (r or {}).get("agent_patch_size"),
            "tool_call_counts": calls, "skill_arg_examples": tr["arg_examples"] if tr else [], "skill_obs_examples": tr["skill_obs_examples"] if tr else [],
            "skill_err_kinds": tr["skill_err_kinds"] if tr else None, "repeat_after_reject": tr["repeat_after_reject"] if tr else None,
        })
    n = len(rows)
    tot = lambda k: sum((x[k] or 0) for x in rows)
    times = [x["agent_s"] for x in rows if x["agent_s"] is not None]
    walls = [x["task_wall_s"] for x in rows if x["task_wall_s"] is not None]
    agg = {
        "folder": folder, "n_tasks": n, "n_completed": sum(x["completed"] for x in rows), "n_harness_error": sum(x["harness_error"] for x in rows),
        "run_skill_ok": tot("run_skill_ok"), "run_skill_err": tot("run_skill_err"), "load_skill": tot("load_skill"),
        "tasks_with_skill_success": sum(1 for x in rows if (x["run_skill_ok"] or 0) >= 1),
        "tasks_with_submit_patch": sum(1 for x in rows if x["submit_patch"] >= 1),
        "mean_agent_s": round(sum(times) / len(times), 1) if times else None, "mean_task_wall_s": round(sum(walls) / len(walls), 1) if walls else None,
        "n_resolved_reference_only": sum(1 for x in rows if x["resolved"]),
        "skill_err_kinds": {k: sum(((x["skill_err_kinds"] or {}).get(k, 0)) for x in rows) for k in ("skill_name_missing", "script_not_found", "other")},
        "repeat_after_reject": {},
    }
    for x in rows:
        for t, c in (x["repeat_after_reject"] or {}).items():
            agg["repeat_after_reject"][t] = agg["repeat_after_reject"].get(t, 0) + c
    # 다음 카드(스모크 push) 판정 규칙: A 보류 / B 순서 뒤로 / C 순환
    if agg["n_harness_error"] >= 1 or agg["run_skill_err"] > agg["run_skill_ok"]:
        agg["verdict_rule"] = "A"
    elif agg["tasks_with_skill_success"] <= 2:
        agg["verdict_rule"] = "B"
    else:
        agg["verdict_rule"] = "C"
    return {"summary": agg, "tasks": rows}


def print_table(res):
    hdr = ["task", "done", "harn_err", "tools", "skill ok/err", "load_skill", "read_file", "run_cmd(grep)", "submit", "agent_s", "budget_hit"]
    lines = [hdr]
    for x in res["tasks"]:
        lines.append([x["instance_id"], "Y" if x["completed"] else "N", "Y" if x["harness_error"] else "-", str(x["total_tools"]),
                      f"{x['run_skill_ok']}/{x['run_skill_err']}", str(x["load_skill"]), str(x["read_file"]), f"{x['run_command']}({x['grep_cmds']})",
                      str(x["submit_patch"]), str(x["agent_s"] if x["agent_s"] is None else round(x["agent_s"], 1)), x["budget_hit"]])
    w = [max(len(r[i]) for r in lines) for i in range(len(hdr))]
    for r in lines:
        print(" | ".join(c.ljust(w[i]) for i, c in enumerate(r)))
    print()
    # 확장(t_0cde1731): run_skill_script 오류 종류 + 거부 직후 같은 인수 재호출 횟수(도구별)
    print("skill errors by kind / repeats right after rejection (same tool, same args)")
    for x in res["tasks"]:
        k, rr = x.get("skill_err_kinds"), x.get("repeat_after_reject")
        if k is None:
            continue
        print(f"  {x['instance_id']}: skill_name 누락(INVALID_ARGUMENTS)={k['skill_name_missing']} script not found={k['script_not_found']} 기타={k['other']} | 동일 재호출 {json.dumps(rr, ensure_ascii=False, sort_keys=True)}")
    print()
    print(json.dumps(res["summary"], ensure_ascii=False, indent=1))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    res = summarize(argv[1])
    if len(argv) > 2:
        with open(argv[2], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    print_table(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
