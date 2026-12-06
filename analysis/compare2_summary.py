"""analysis/compare2_summary.py : v10_temp10 대 v20_complete6 비교(과제 11개)의 사전 등록 판정 ①~④와 참고 지표 (kanban t_8f588c0f).

입력 = 번들 결과 폴더 2개(traces/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl) + 해결 수 입력 `--m5 <번들>=<jsonl>`
(V4 채점기 결과 {instance_id, resolved}, 기존 compare_summary 와 같은 형식). 커널 자체의 resolved 는 참고용으로만 표시한다.
표준 라이브러리 + 같은 폴더의 compare_summary·smoke_summary·malformed_args 만 쓴다(비교 커널이 파일들을 내장해 그대로 실행한다).

사전 등록 판정 (설계 gemma4_v20/design.md, 수치 변경 금지):
  ① records 의 모든 실행(v10·v20 각각)에서 status 가 exception 또는 cut_by_task_wall_cap 인 수 = 0
  ② CORE 해결 수: v20 >= v10 + 2
  ③ 대조 해결 수: v20 >= v10 - 1
  ④ 과제당 평균 에이전트 시간(완주 과제만): T(v20) <= 1.15 * T(v10)
완주 규칙: ②③④ 는 두 번들 모두 status=done 인 과제만 쓴다. 완주 CORE < 7 이면 ② "측정 불가", 완주 대조 < 2 이면 ③ "측정 불가".
  측정 불가가 하나라도 있으면 최종 판정 문구는 "LB에 올리지 않음"이다.
CORE 8 = rich_3052·3535·3675·4077·4006·3942, fastapi_14986·15661 (틀린 수정 과제). 대조 3 = rich_3905·3006·3718.
참고 지표(판정 밖): 도구 호출 수, 도구·시간 상한 도달 수, 첫 소스 편집 호출 번호 분포, 빈 diff 수, M1, 3b `git diff` 실행 과제 수, 테스트 `git grep` 실행 과제 수.
사용: python3 analysis/compare2_summary.py --folder v10_temp10=<dir> --folder v20_complete6=<dir> [--m5 v10_temp10=g.jsonl --m5 v20_complete6=g.jsonl] [--json out.json]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_summary as CS  # noqa: E402

BASE, CAND = "v10_temp10", "v20_complete6"
CORE_TASKS = ["rich_3052", "rich_3535", "rich_3675", "rich_4077", "rich_4006", "rich_3942", "fastapi_14986", "fastapi_15661"]
CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]
HEADLINE = "CORE 8과제는 프롬프트 설계에 쓴 과제라 ②는 낙관적이다"
# 사전 등록 상수
HARNESS_STATUS = ("exception", "cut_by_task_wall_cap")
CORE_MIN_COMPLETE, CONTROL_MIN_COMPLETE = 7, 2
CORE_MARGIN, CONTROL_SLACK, T_RATIO_MAX = 2, 1, 1.15
NA, PASS, FAIL, PENDING = "측정 불가", "PASS", "FAIL", "보류"

GIT_DIFF_RE = re.compile(r"\bgit\s+diff\b")
GIT_GREP_TEST_RE = re.compile(r"\bgit\s+grep\b.*test", re.I | re.S)
PATH_KEYS = ("filepath", "file_path", "path", "filename")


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


def is_source_py(path):
    """테스트·docs_src 를 제외한 .py 파일인가."""
    p = str(path or "").replace("\\", "/").lstrip("./")
    if not p.endswith(".py"):
        return False
    parts = p.split("/")
    if "docs_src" in parts or "tests" in parts or "test" in parts:
        return False
    base = parts[-1]
    return not (base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py")


def trace_ref(path):
    """trace 하나 -> 참고 지표. 호출 번호는 trace 전체에서 1부터 센 도구 호출 순서(병렬 호출도 각각 센다)."""
    d = json.load(open(path, encoding="utf-8"))
    n, first_edit, git_diff, git_grep_test = 0, None, False, False
    for step in d.get("steps", []):
        for tc in step.get("tool_calls") or []:
            n += 1
            name, a = tc.get("function_name"), tc.get("arguments")
            if name in ("edit_file", "write_file") and first_edit is None and isinstance(a, dict):
                if is_source_py(next((a[k] for k in PATH_KEYS if k in a), "")):
                    first_edit = n   # 시도 기준: 거부된 호출도 센다
            elif name == "run_command":
                cmd = str(a.get("command", "") if isinstance(a, dict) else a)
                git_diff = git_diff or bool(GIT_DIFF_RE.search(cmd))
                git_grep_test = git_grep_test or bool(GIT_GREP_TEST_RE.search(cmd))
    return {"n_calls": n, "first_src_edit": first_edit, "git_diff": git_diff, "git_grep_test": git_grep_test}


def read_records(folder):
    """폴더 상위의 records.jsonl 에서 그 번들의 실행 기록 목록."""
    folder = os.path.abspath(os.path.expanduser(folder))
    p = os.path.join(os.path.dirname(folder), "records.jsonl")
    out = []
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("bundle") == os.path.basename(folder):
                    out.append(r)
    return out


def harness_runs(pb, folder):
    """① 대상: records 의 모든 실행 중 status 가 HARNESS_STATUS 인 과제 id (records 가 없으면 per_bundle status)."""
    recs = read_records(folder)
    if recs:
        return sorted(r["instance_id"] for r in recs if r.get("status") in HARNESS_STATUS)
    return sorted(i for i, r in pb["tasks"].items() if r["status"] in HARNESS_STATUS)


def bundle_ref(pb, folder, ids):
    tasks = pb["tasks"]
    rows = [tasks[i] for i in ids if i in tasks]
    firsts, gd, gg = {}, 0, 0
    for i in ids:
        tp = os.path.join(pb["folder"], "traces", f"trace_{i}.json")
        if i in tasks and os.path.exists(tp):
            t = trace_ref(tp)
            firsts[i] = t["first_src_edit"]
            gd += t["git_diff"]
            gg += t["git_grep_test"]
    vals = sorted(v for v in firsts.values() if v is not None)
    return {
        "n_runs": len(rows), "tool_calls_total": sum((r["total_tools"] or r["n_calls"] or 0) for r in rows),
        "budget_hit_tool": sum(r["budget_hit"] == "tool" for r in rows), "budget_hit_time": sum(r["budget_hit"] == "time" for r in rows),
        "first_src_edit_by_task": firsts, "first_src_edit_sorted": vals, "first_src_edit_none": sum(v is None for v in firsts.values()),
        "first_src_edit_median": (vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2) if vals else None,
        "empty_diff": sum(r["empty_patch"] for r in rows), "M1": sum(r["m1"] for r in rows),
        "git_diff_tasks": gd, "git_grep_test_tasks": gg,
        "kernel_resolved_ref": sum(bool(r["kernel_resolved"]) for r in rows),
    }


def judge(h_base, h_cand, complete_core, complete_ctrl, complete_all, m5, t_base, t_cand, core=CORE_TASKS, controls=CONTROL_TASKS):
    """판정 ①~④. m5 = {번들: {id: resolved}} 또는 None. 반환: {conds: [...], final: 문구}."""
    conds = []

    def add(i, name, status, detail):
        conds.append({"id": i, "name": name, "status": status, "detail": detail})
    add(1, "하네스 오류 0 (v10·v20 각각)", PASS if not h_base and not h_cand else FAIL, f"v10={len(h_base)}{h_base or ''} v20={len(h_cand)}{h_cand or ''}")
    have_m5 = bool(m5) and BASE in m5 and CAND in m5
    missing = lambda ids: "; ".join(f"{b}={[i for i in ids if i not in m5[b]]}" for b in (BASE, CAND) if [i for i in ids if i not in m5[b]]) if have_m5 else ""
    cnt = lambda b, ids: sum(bool(m5[b].get(i)) for i in ids)
    if len(complete_core) < CORE_MIN_COMPLETE:
        add(2, "CORE 해결 수 v20 >= v10 + 2", NA, f"완주 CORE {len(complete_core)} < {CORE_MIN_COMPLETE}")
    elif not have_m5:
        add(2, "CORE 해결 수 v20 >= v10 + 2", PENDING, "M5(V4 채점) 입력 없음")
    elif missing(complete_core):
        add(2, "CORE 해결 수 v20 >= v10 + 2", PENDING, "채점 결과 없음(행 누락 또는 harness_error): " + missing(complete_core))
    else:
        a, b = cnt(BASE, complete_core), cnt(CAND, complete_core)
        add(2, "CORE 해결 수 v20 >= v10 + 2", PASS if b >= a + CORE_MARGIN else FAIL, f"v10={a} v20={b} (완주 CORE {len(complete_core)})")
    if len(complete_ctrl) < CONTROL_MIN_COMPLETE:
        add(3, "대조 해결 수 v20 >= v10 - 1", NA, f"완주 대조 {len(complete_ctrl)} < {CONTROL_MIN_COMPLETE}")
    elif not have_m5:
        add(3, "대조 해결 수 v20 >= v10 - 1", PENDING, "M5(V4 채점) 입력 없음")
    elif missing(complete_ctrl):
        add(3, "대조 해결 수 v20 >= v10 - 1", PENDING, "채점 결과 없음(행 누락 또는 harness_error): " + missing(complete_ctrl))
    else:
        a, b = cnt(BASE, complete_ctrl), cnt(CAND, complete_ctrl)
        add(3, "대조 해결 수 v20 >= v10 - 1", PASS if b >= a - CONTROL_SLACK else FAIL, f"v10={a} v20={b} (완주 대조 {len(complete_ctrl)})")
    if t_base is None or t_cand is None:
        add(4, "T(v20) <= 1.15 x T(v10)", NA if not complete_all else PENDING, f"완주 과제 {len(complete_all)}, T 없음")
    else:
        add(4, "T(v20) <= 1.15 x T(v10)", PASS if t_cand <= T_RATIO_MAX * t_base + 1e-9 else FAIL, f"T(v10)={t_base} T(v20)={t_cand} 한도 {T_RATIO_MAX * t_base:.1f} (완주 {len(complete_all)})")
    st = {c["id"]: c["status"] for c in conds}
    if NA in st.values():
        na = [f"{i}" for i, s in st.items() if s == NA]
        fails = [f"{i}" for i, s in st.items() if s == FAIL]
        final = "LB에 올리지 않음 (측정 불가: " + ",".join(na) + (f"; 미달: {','.join(fails)}" if fails else "") + ")"
    elif st[1] == FAIL:
        final = "① 실패 -> 원인을 고치기 전까지 제출하지 않음"
    elif st[2] == FAIL or st[3] == FAIL:
        final = "② 또는 ③ 실패 -> v20 폐기, v10 반복"
    elif st[4] == FAIL and PENDING in st.values():
        final = "보류 -> M5(V4 채점) 입력 후 다시 판정 (④ 미달 기록: " + [c["detail"] for c in conds if c["id"] == 4][0] + ")"
    elif st[4] == FAIL:
        final = "④만 실패 -> 3b를 뺀 v20b를 CPU로 만들고 LB에 1회 내서 12h 안에 끝나는지 본다(GPU 재비교는 쿼터가 남을 때만, 사용자 승인)"
    elif PENDING in st.values():
        final = "보류 -> M5(V4 채점) 입력 후 다시 판정"
    else:
        final = "①~④ 모두 통과 -> LB에서 v20 2회 대 v10 2회"
    return {"conditions": conds, "final": final}


def compare2(folders, m5=None, core=CORE_TASKS, controls=CONTROL_TASKS):
    """folders: {BASE: dir, CAND: dir}. m5: {번들: {id: resolved}} 또는 None."""
    assert set(folders) == {BASE, CAND}, sorted(folders)
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    h = {n: harness_runs(pbs[n], folders[n]) for n in pbs}
    done = lambda i: all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())
    complete_core = [i for i in core if done(i)]
    complete_ctrl = [i for i in controls if done(i)]
    complete_all = complete_core + complete_ctrl
    mean_t = lambda n: (lambda v: round(sum(v) / len(v), 1) if v else None)([pbs[n]["tasks"][i]["agent_s"] for i in complete_all if pbs[n]["tasks"][i]["agent_s"] is not None])
    t_base, t_cand = mean_t(BASE), mean_t(CAND)
    all_ids = sorted(set().union(*[set(p["tasks"]) for p in pbs.values()]))
    j = judge(h[BASE], h[CAND], complete_core, complete_ctrl, complete_all, m5, t_base, t_cand, core, controls)
    ref = {n: bundle_ref(pbs[n], folders[n], all_ids) for n in pbs}
    return {
        "headline": HEADLINE, "bundles": [BASE, CAND], "core_tasks": list(core), "control_tasks": list(controls),
        "complete_core": complete_core, "complete_controls": complete_ctrl, "T": {BASE: t_base, CAND: t_cand},
        "harness_runs": h, "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in list(core) + list(controls) if not done(i)},
        "m5_source": "V4 채점기 입력" if m5 else "없음(커널 resolved 는 참고용)", "judgment": j, "reference": ref,
        "per_task": {n: p["tasks"] for n, p in pbs.items()},
    }


def print_report(res):
    print(res["headline"])
    print(f"완주 CORE {len(res['complete_core'])}/{len(res['core_tasks'])} 완주 대조 {len(res['complete_controls'])}/{len(res['control_tasks'])} 미완주={json.dumps(res['incomplete'], ensure_ascii=False)} M5 출처={res['m5_source']}")
    print("\n[사전 등록 판정]")
    for c in res["judgment"]["conditions"]:
        print(f"  {'①②③④'[c['id'] - 1]} {c['name']}: {c['status']}  ({c['detail']})")
    print(f"  => 최종: {res['judgment']['final']}")
    print("\n[참고 지표(판정 밖)]  전체 실행 기준")
    for n in res["bundles"]:
        r = res["reference"][n]
        print(f"  {n:15s} 실행={r['n_runs']} 도구호출={r['tool_calls_total']} 상한도달(tool/time)={r['budget_hit_tool']}/{r['budget_hit_time']} "
              f"첫소스편집 중앙값={r['first_src_edit_median']} 분포={r['first_src_edit_sorted']} 없음={r['first_src_edit_none']} 빈diff={r['empty_diff']} M1={r['M1']} "
              f"3b git diff 실행={r['git_diff_tasks']} 테스트 git grep 실행={r['git_grep_test_tasks']} (커널 resolved 참고 {r['kernel_resolved_ref']})")
    print("\n[과제별]  agent_s / tools / status / 첫소스편집 / 커널 resolved(참고)")
    for i in res["core_tasks"] + res["control_tasks"]:
        for n in res["bundles"]:
            r = res["per_task"][n].get(i)
            if r is None:
                print(f"  {i:14s} {n:15s} (없음)")
                continue
            fe = res["reference"][n]["first_src_edit_by_task"].get(i)
            print(f"  {i:14s} {n:15s} agent_s={r['agent_s']} tools={r['total_tools'] or r['n_calls']} status={r['status']} first_edit={fe} res={r['kernel_resolved']}")


def main(argv):
    folders, m5, out = {}, {}, None
    i = 1
    while i < len(argv):
        a = argv[i]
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
    if set(folders) != {BASE, CAND}:
        print(__doc__)
        return 2
    res = compare2(folders, m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
