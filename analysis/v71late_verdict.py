"""analysis/v71late_verdict.py : compare_v71late (kanban t_3edebc7a) 판정. 표준 라이브러리만.

질문: 과제당 상한을 8분->12분으로 늘리면 480초가 지난 뒤에 실제로 해결이 나오는가. v71_nog_time12 한쪽만 21실행(대조 rich_3718 1회 + 5과제 x 4바퀴).
입력은 실행 단위다(runs/<NN>_<iid>/ 와 records.jsonl 의 run_index).
  --bundle-dir  pull 한 compare/v71_nog_time12 (안에 runs/<NN>_<iid>/traces|logs|patches)
  --records     pull 한 compare/records.jsonl
  --grades      V4 로컬 채점 jsonl (행마다 run_index. analysis/v71late_grade.py 가 만든다)
사전 등록 판정(결과 보기 전에 고정):
  대조 rich_3718 미해결 또는 하네스 오류 > 0 -> INVALID / M < 4 -> 미검증 / L >= 2 -> MECH PASS / L == 1 -> 보류 / L == 0 -> MECH FAIL
용어:
  이기는 편집 시각 = 해결된 실행에서 마지막으로 성공한 소스 편집(edit_file, write_file, 셸 쓰기 sed -i / 리다이렉트 / heredoc / tee)의 경과 초. 첫 스텝(첫 elapsed_s)을 0으로 둔다.
    테스트 파일, test_ 로 시작하는 파일, 이름에 repro / reproduce / verify / check_ 가 들어간 스크래치 파일은 제외한다.
  L = 해결 실행 중 이기는 편집이 480초 이후인 수.  M = agent_wall_s > 480 인 실행 수(끝난 방식: 12분 상한 time / 도구 상한 tool / 제출 none).
"""
import argparse
import json
import os
import re
import shlex

CUT_S = 480.0
CONTROL = "rich_3718"
PATH_KEYS = ("filepath", "file_path", "path", "filename")
SCRATCH_RE = re.compile(r"(repro|reproduce|verify|check_)", re.I)
HARNESS_STATUS = ("exception", "cut_by_task_wall_cap", "cut_by_time_guard")
BASELINES = ("data/compare_v58_gpu/compare/records.jsonl", "data/compare_v67_gpu/compare/records.jsonl")


def is_excluded(path):
    """테스트 파일·스크래치 파일이면 True (소스 편집으로 세지 않는다)."""
    p = str(path or "").replace("\\", "/").strip().strip("'\"")
    p = p[2:] if p.startswith("./") else p
    parts = [x for x in p.split("/") if x]
    if not parts or p.startswith(("/tmp/", "/var/tmp/", "/dev/")) or p.endswith((".log", ".out")):   # 임시·출력 파일은 소스가 아니다
        return True
    base = parts[-1]
    if "tests" in parts[:-1] or "test" in parts[:-1] or "docs_src" in parts[:-1]:
        return True
    if base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py":
        return True
    return bool(SCRATCH_RE.search(base))


def _tokens(cmd):
    try:
        return shlex.split(cmd, posix=True)
    except ValueError:
        return cmd.split()


def shell_write_targets(cmd):
    """셸 명령이 쓰는 파일 경로 목록. 쓰기 명령이 아니면 None, 쓰기인데 대상을 못 찾으면 [] (보수적으로 소스 편집으로 센다)."""
    cmd = str(cmd or "")
    targets, is_write = [], False
    # 리다이렉트(>, >>) 와 heredoc 앞의 `cat > file <<EOF`. fd 복제(2>&1)·/dev/null 은 제외
    for m in re.finditer(r"(?<![<>&\d])\d?>>?(?!&)\s*([^\s|&;<>()]+)", cmd):
        t = m.group(1)
        if t.startswith("/dev/"):
            continue
        is_write = True
        targets.append(t)
    for m in re.finditer(r"\btee\s+(?:-a\s+)?([^\s|&;<>()]+)", cmd):
        is_write = True
        targets.append(m.group(1))
    if re.search(r"\bsed\b[^|;&]*\s-[a-zA-Z]*i", cmd) or re.search(r"\bsed\s+--in-place", cmd):
        is_write = True
        for seg in re.split(r"[;&|]+", cmd):
            if re.search(r"\bsed\b", seg):
                tk = [t for t in _tokens(seg) if not t.startswith("-")]
                if len(tk) >= 3:   # sed SCRIPT FILE...
                    targets += [t for t in tk[2:] if "." in os.path.basename(t) or "/" in t]
    return targets if is_write else None


def _obs_ok(obs):
    """observation 의 status 가 ok 면 True (content 는 JSON 문자열). 없거나 error 면 False."""
    try:
        c = (obs or {}).get("content")
        d = json.loads(c) if isinstance(c, str) else c
        return isinstance(d, dict) and d.get("status") == "ok" and (d.get("details") or {}).get("exit_code", 0) in (0, None)
    except (ValueError, AttributeError):
        return False


def _elapsed(tc, step):
    for src in ((tc or {}).get("extra"), (step or {}).get("extra")):
        if isinstance(src, dict) and src.get("elapsed_s") is not None:
            return float(src["elapsed_s"])
    return None


def successful_source_edits(trace):
    """trace(dict 또는 경로) -> [(경과 초, 도구, 대상)] 성공한 소스 편집 목록(스텝 순). 첫 elapsed_s 를 0으로 둔다."""
    d = json.load(open(trace, encoding="utf-8")) if isinstance(trace, str) else trace
    steps = d.get("steps", [])
    base = None
    for st in steps:   # 첫 스텝의 경과 초 = 0
        for tc in (st.get("tool_calls") or [None]):
            e = _elapsed(tc, st)
            if e is not None:
                base = e
                break
        if base is not None:
            break
    out = []
    for st in steps:
        ok = _obs_ok(st.get("observation"))
        for tc in st.get("tool_calls") or []:
            name, a = tc.get("function_name"), tc.get("arguments")
            e = _elapsed(tc, st)
            if e is None or base is None or not ok:
                continue
            if name in ("edit_file", "write_file") and isinstance(a, dict):
                p = next((a[k] for k in PATH_KEYS if k in a), "")
                if not is_excluded(p):
                    out.append((round(e - base, 1), name, p))
            elif name == "run_command":
                tg = shell_write_targets(a.get("command", "") if isinstance(a, dict) else a)
                if tg is None:
                    continue
                if not tg or any(not is_excluded(t) for t in tg):
                    out.append((round(e - base, 1), "shell", ",".join(tg) or "?"))
    return out


def winning_edit_s(trace):
    """이기는 편집 시각(마지막 성공한 소스 편집의 경과 초). 없으면 None."""
    return max((e[0] for e in successful_source_edits(trace)), default=None)


def read_jsonl(path):
    out = []
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def run_dir(bundle_dir, r):
    return os.path.join(bundle_dir, "runs", f"{int(r['run_index']):02d}_{r['instance_id']}")


def harness_error(r, bundle_dir):
    """records 의 error·status 와 실행 로그로 센 하네스 오류 사유 목록 (예산 도달 error 는 오류가 아니다)."""
    why = []
    if r.get("status") in HARNESS_STATUS:
        why.append(f"status={r.get('status')}")
    if r.get("error") and r.get("budget_hit") not in ("time", "tool", "turns"):
        why.append(f"error={str(r.get('error'))[:80]}")
    lp = os.path.join(run_dir(bundle_dir, r), "logs", f"{r['instance_id']}.log")
    if os.path.exists(lp) and "Traceback (most recent call last)" in open(lp, errors="replace").read():
        why.append("log_traceback")
    if os.path.exists(os.path.join(run_dir(bundle_dir, r), f"{r['instance_id']}.exception.txt")):
        why.append("exception_file")
    return why


def baseline_times(paths, tasks):
    """같은 과제의 기존 v36_nograph 실행 평균 agent_wall_s: {iid: (평균, n)}."""
    acc = {t: [] for t in tasks}
    for p in paths:
        for r in read_jsonl(p):
            if r.get("bundle") == "v36_nograph" and r.get("instance_id") in acc and r.get("agent_wall_s") is not None and r.get("status") == "done":
                acc[r["instance_id"]].append(r["agent_wall_s"])
    return {t: (((sum(v) / len(v)), len(v)) if v else (None, 0)) for t, v in acc.items()}


def verdict(bundle_dir, records_path, grades_path, baseline_paths=BASELINES):
    recs = [r for r in read_jsonl(records_path) if r.get("status") != "skipped_time_guard"]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    grades = {int(g["run_index"]): g for g in read_jsonl(grades_path)}   # 행 = 실행 단위
    res = {r["run_index"]: bool(grades.get(r["run_index"], {}).get("resolved")) and not grades.get(r["run_index"], {}).get("harness_error") for r in recs}
    grade_errors = [i for i, g in grades.items() if g.get("harness_error")]
    rows, L, M, herr = [], 0, {"time": 0, "tool": 0, "none": 0, "turns": 0}, []
    for r in recs:
        i = r["run_index"]
        tp = os.path.join(run_dir(bundle_dir, r), "traces", f"trace_{r['instance_id']}.json")
        win = winning_edit_s(tp) if os.path.exists(tp) else None
        late = bool(res[i] and win is not None and win > CUT_S)
        L += late
        over = (r.get("agent_wall_s") or 0) > CUT_S
        if over:
            M[r.get("budget_hit") if r.get("budget_hit") in M else "none"] += 1
        he = harness_error(r, bundle_dir)
        if he:
            herr.append((i, r["instance_id"], he))
        rows.append({"run_index": i, "iid": r["instance_id"], "resolved": res[i], "agent_wall_s": r.get("agent_wall_s"), "budget_hit": r.get("budget_hit"),
                     "win_edit_s": win, "late_win": late, "over480": over, "has_trace": os.path.exists(tp), "harness": he})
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
    elif L >= 2:
        final = "MECH PASS"
    elif L == 1:
        final = "보류"
    else:
        final = "MECH FAIL"
    return {"final": final, "L": L, "M": Mtot, "M_by_end": M, "n_runs": len(rows), "per_task": per_task, "baseline_v36": baseline_times(baseline_paths, tasks),
            "control_resolved": ctrl_ok, "harness_errors": herr, "n_harness_errors": len(herr), "grade_errors": grade_errors, "rows": rows,
            "missing_grades": [r["run_index"] for r in recs if r["run_index"] not in grades], "missing_traces": [x["run_index"] for x in rows if not x["has_trace"]]}


def report(v):
    m = v["M_by_end"]
    o = [f"판정: {v['final']}",
         f"실행 수 {v['n_runs']} / L={v['L']} (해결 실행 중 이기는 편집이 {CUT_S:.0f}초 이후) / M={v['M']} (480초 넘겨 실행) 끝난 방식: 12분 상한={m['time']} 도구 상한={m['tool']} 제출={m['none']} 턴 상한={m['turns']}",
         f"대조 {CONTROL} 해결: {v['control_resolved']} / 하네스 오류 {v['n_harness_errors']} {v['harness_errors']} / 채점 harness_error 행 {v['grade_errors']} / 채점 행 없음 {v['missing_grades']} / trace 없음 {v['missing_traces']}",
         "", "과제별 (해결 수/실행 수, 늦은 이김, v71 평균 agent_s | v36 평균 agent_s (n))"]
    r1 = lambda x: None if x is None else round(x, 1)
    for t, p in v["per_task"].items():
        b = v["baseline_v36"].get(t, (None, 0))
        o.append(f"  {t:12s} {p['resolved']}/{p['n']}  late={p['late_wins']}  v71={r1(p['avg_agent_s'])}  | v36={r1(b[0])} (n={b[1]})")
    o += ["", "실행별: run_index iid resolved agent_s budget_hit win_edit_s"]
    for x in v["rows"]:
        o.append(f"  {x['run_index']:2d} {x['iid']:10s} {int(x['resolved'])} {x['agent_wall_s']} {x['budget_hit']} {x['win_edit_s']}{'  <-LATE' if x['late_win'] else ''}")
    return "\n".join(o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--records", required=True)
    ap.add_argument("--grades", required=True)
    ap.add_argument("--baseline", nargs="*", default=list(BASELINES))
    a = ap.parse_args()
    v = verdict(a.bundle_dir, a.records, a.grades, a.baseline)
    print(report(v))
    json.dump(v, open(os.path.join(os.path.dirname(os.path.abspath(a.grades)), "v71late_verdict.json"), "w"), ensure_ascii=False, indent=1, default=str)
