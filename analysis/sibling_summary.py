"""analysis/sibling_summary.py : v10_temp10 대 v23_sibling 비교(과제 11개)의 사전 등록 기전 판정 ①~④ (kanban t_c74ccba7; 설계 t_acbbc4c1).

입력 = 번들 결과 폴더 2개(traces/, patches/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl; 비교 커널 출력 구조)
     + 정답 patch 가 있는 tasks.jsonl(기본 data/raw/tasks.jsonl) + 해결 수 입력 `--m5 <번들>=<jsonl>`
     (로컬 V4 채점기 src/grade_patches_v3.py --v4-envs 결과 {instance_id, resolved}; compare2_summary 와 같은 형식·로더).
커널 자체의 resolved 는 쓰지 않는다. m5 가 없으면 ④의 대조 해결 부분은 "보류"다. 표준 라이브러리 + 같은 폴더의
compare_summary·compare2_summary·ctx_summary 만 쓴다.

정의 (고정; 설계 그대로):
  소스 편집   : (11/03 개정 2) 성공한 edit_file/write_file 호출 중 경로가 `.py`이고 tests/·docs 가 아니며, 그 실행의 최종 패치(patches/<id>.patch)에
                "기존 파일 수정"으로 나오는 경로인 것. 그 파일의 diff 블록에 `new file mode`·`--- /dev/null` 이 있으면(새 파일: repro.py 같은 재현 스크립트) 또는
                최종 패치에 없으면 소스 편집이 아니다. 성공 = 관찰 content 가 JSON 이고 status == "ok". (거부·BudgetExceeded·인수 누락 오류는 성공이 아니다.)
                첫 소스 편집 = trace 의 호출 순서상 첫 번째 것, 그 파일을 "편집 파일"이라 한다. 경로는 앞의 `/workspace/`·`./` 를 떼어 비교한다.
                해석(문서에 명시): 이런 편집만 있는 실행은 ① 분모에서 빠진다. 따라서 분모는 최종 패치에 기존 소스 수정이 있는 v23 실행(두 번들 모두 완주한 과제)이다.
  이행        : (11/03 개정, 결과 전 확정) 첫 소스 편집 바로 다음 4개 도구 호출 안에 (a) `git diff` 와 `-U0` 를 모두 포함한 run_command 1회 이상,
                (b) 편집 파일과 같은 파일 대상 범위 read_file 2회 이상 이 모두 있는 실행. 범위 read_file = start_line·end_line 이 둘 다 int(bool 제외)이고
                범위(end-start+1)가 100행 이상이거나 start_line == 1. 소스 편집이 없는 실행은 ① 분모에서 뺀다.
  hunk 커버   : 정답 소스 hunk(정답 patch 의 `.py`, tests/·docs 아님; 원본(-) 줄 범위 s..e)가 같은 파일의 에이전트 hunk(as..ae)와
                as-60 <= e 그리고 ae+60 >= s 이면 커버(기존 missed_seen.py 정의와 같다). 에이전트 hunk 는 최종 패치(patches/<id>.patch) 전체에서 읽는다.
  같은 파일 커버리지 : CORE 실행에서 에이전트 패치가 건드린 정답 소스 파일들에 대해 (커버된 정답 hunk 수) / (그 파일들의 정답 hunk 수), 전체 합산.
  완주 과제   : 두 번들 모두 status=done 인 과제(compare2/ctx 와 같은 규칙; 아래 ①②③과 해결 수는 완주 과제로만 계산, 하네스 오류는 records 전체).
                완주 과제 < 7 이면 최종 문구는 "보류 -> 완주 부족"이다(ctx_summary 의 MIN_COMPLETE 를 그대로 가져온 해석이며 설계에 없는 숫자는 이것 하나다).

사전 등록 판정 (수치 변경 금지):
  ① 이행률 = 이행 실행 / 소스 편집이 있는 v23 실행                                  >= 0.80
  ② 같은 파일 커버리지 v23 - v10 (CORE 8, 완주분 합산)                                >= +0.20
       같은 지표의 out-of-sample 4과제(fastapi_14463·14616, rich_3468·3935) 값도 따로 보고. v23 < v10 이면 결과에 "OOS 하락" 표시(판정에는 영향 없음).
  ③ 과제당 평균 에이전트 시간 T(v23) <= 1.10 x T(v10), 그리고 도구 상한 도달(budget_hit=tool) 과제 수 v23 <= v10 + 1
  ④ 하네스 오류 0 (v10·v23 각각, records 전체) 그리고 대조 3 해결 v23 >= v10 - 1
  참고(판정 밖): 전체 해결 수(로컬 V4 채점), 압축 횟수, 실행당 read_file 관찰 문자, 과제별 표.
최종 문구 (하나):
  "PASS → LB 2회 후보(제출은 사용자 지시)" : ①~④ 모두 통과
  "DISCARD: 지시 무시(①)"                 : ① 실패 (다른 항목이 같이 실패해도 이 문구)
  "DISCARD: <실패 항목>"                  : ① 이외 실패 (예: "DISCARD: ②, ③")
  "보류 -> ..."                           : 폐기 사유 없음, 해결 수(--m5) 입력이 없거나 완주 부족
사용: python3 analysis/sibling_summary.py --folder v10_temp10=<dir> --folder v23_sibling=<dir> [--cand v24_2bfit(기본 v23_sibling; 이때 --folder·--m5 의 이름도 같게)] [--tasks data/raw/tasks.jsonl] [--m5 v10_temp10=g.jsonl --m5 v23_sibling=g.jsonl] [--json out.json]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare2_summary as C2  # noqa: E402
import compare_summary as CS  # noqa: E402
import ctx_summary as X  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE, CAND = "v10_temp10", "v23_sibling"   # CAND 는 --cand 로 바꾼다(기본 v23_sibling). 표시용 짧은 이름 LABEL 은 CAND 의 앞 "v<숫자>"(v23, v24).
LABEL = "v23"


def set_cand(name):
    """후보 번들 이름을 바꾼다. 기준·과제·상수는 그대로(사전 등록 기준 동일). 기본값(v23_sibling)이면 아무것도 바뀌지 않는다."""
    global CAND, LABEL
    m = re.match(r"v\d+", name)
    assert m, f"번들 이름은 v<숫자>로 시작해야 한다: {name}"
    CAND, LABEL = name, m.group(0)
CORE_TASKS = ["fastapi_14463", "fastapi_14616", "fastapi_14986", "rich_3052", "rich_3468", "rich_3675", "rich_3772", "rich_3935"]
OOS_TASKS = ["fastapi_14463", "fastapi_14616", "rich_3468", "rich_3935"]      # abv2 밖 다중 hunk 4
CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]
# 사전 등록 상수
MIN_READS, WINDOW, MIN_SPAN = 2, 4, 100
IN_SAMPLE_TASKS = ["fastapi_14986", "rich_3052", "rich_3675", "rich_3772"]   # 설계 표본 4과제: ② 는 참고(in-sample) 로만 표시
COMPLY_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.20, 60
T_MAX, HITS_SLACK, CONTROL_SLACK = 1.10, 1, 1
MIN_COMPLETE = 7
PASS, FAIL, NA, PENDING = "PASS", "FAIL", "n/a", "보류"
SYM = "①②③④"
FINAL_PASS = "PASS → LB 2회 후보(제출은 사용자 지시)"
FINAL_IGNORED = "DISCARD: 지시 무시(①)"
OOS_DROP = "OOS 하락"
EPS = 1e-9


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def norm_path(p):
    p = str(p or "").replace("\\", "/")
    if p.startswith("/workspace/"):
        p = p[len("/workspace/"):]
    while p.startswith("./"):
        p = p[2:]
    return p


def is_source_py(path):
    """.py 이고 tests/·docs 가 아니다(테스트 파일 이름 규칙 포함)."""
    p = norm_path(path)
    if not p.endswith(".py"):
        return False
    parts = p.split("/")
    if {"tests", "test", "docs", "docs_src"} & set(parts[:-1]):
        return False
    b = parts[-1]
    return not (b.startswith("test_") or b.endswith("_test.py") or b == "conftest.py")


def hunks(patch, src_only=True):
    """unified diff -> [(파일, 원본 시작줄, 원본 끝줄)]. missed_seen.py 와 같은 정의(count 0 은 1줄로 센다)."""
    out, f = [], None
    for line in (patch or "").splitlines():
        if line.startswith("--- "):
            continue
        if line.startswith("+++ "):
            p = line[4:].strip()
            f = p[2:] if p.startswith("b/") else p
            continue
        m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if m and f:
            s, n = int(m.group(1)), int(m.group(2) or 1)
            out.append((f, s, s + max(n, 1) - 1))
    if src_only:
        out = [h for h in out if is_source_py(h[0])]
    return out


def same_file_coverage(gold_patch, agent_patch):
    """(커버된 정답 hunk 수, 에이전트가 건드린 정답 소스 파일의 정답 hunk 수)."""
    g = hunks(gold_patch)
    a = hunks(agent_patch, src_only=False)
    a_files = {f for f, _, _ in a}
    hit = tot = 0
    for f, s, e in g:
        if f not in a_files:
            continue
        tot += 1
        hit += any(af == f and as_ - HUNK_NEAR <= e and ae + HUNK_NEAR >= s for af, as_, ae in a)
    return hit, tot


def call_list(trace_path):
    """trace -> 호출 순서 목록 [(이름, 인수 dict, 성공 여부)]. 성공 = 관찰 content 가 JSON 이고 status == ok (단일 호출 단계 가정)."""
    steps = json.load(open(trace_path, encoding="utf-8")).get("steps", [])
    out = []
    for s in steps:
        tcs = s.get("tool_calls") or []
        obs = s.get("observation")
        ok = False
        if isinstance(obs, dict):
            try:
                ok = json.loads(obs.get("content")).get("status") == "ok"
            except (ValueError, TypeError, AttributeError):
                ok = False
        for tc in tcs:
            a = tc.get("arguments") if isinstance(tc.get("arguments"), dict) else {}
            out.append((tc.get("function_name"), a, ok and len(tcs) == 1))
    return out


def arg_path(a):
    for k in ("filepath", "file_path", "path", "filename"):
        if k in a:
            return norm_path(a[k])
    return ""


def union_len(ranges):
    tot, cur_s, cur_e = 0, None, None
    for s, e in sorted(ranges):
        if cur_e is None or s > cur_e + 1:
            if cur_e is not None:
                tot += cur_e - cur_s + 1
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    return tot + (cur_e - cur_s + 1 if cur_e is not None else 0)


def existing_file_paths(patch):
    """최종 패치에서 '기존 파일 수정'으로 나오는 경로 집합. 새 파일(new file mode / --- /dev/null)·삭제 블록은 뺀다."""
    blocks, cur = [], None
    has_git = "diff --git " in (patch or "")
    for line in (patch or "").splitlines():
        # 블록 시작: `diff --git` 헤더. 헤더가 아예 없는 diff 만 `--- ` 줄(앞 블록의 hunk 가 시작된 뒤)로 나눈다.
        if line.startswith("diff --git ") or (not has_git and line.startswith("--- ") and (cur is None or cur["hunk"])):
            cur = {"head": [], "hunk": False, "path": None}
            blocks.append(cur)
        if cur is None:
            continue
        if line.startswith("@@"):
            cur["hunk"] = True
        elif not cur["hunk"]:
            cur["head"].append(line)
            if line.startswith("+++ ") and line.strip() != "+++ /dev/null":
                p = line[4:].strip().split("\t")[0]
                cur["path"] = norm_path(p[2:] if p.startswith("b/") else p)
            elif line.startswith("diff --git "):
                m = re.match(r"diff --git a/(.+?) b/(.+)$", line)
                if m:
                    cur["path"] = norm_path(m.group(2))
    out = set()
    for b in blocks:
        if b["path"] and not any(l.startswith("new file mode") or l.strip() == "--- /dev/null" for l in b["head"]):
            out.add(b["path"])
    return out


def compliance(calls, patch=None):
    """호출 목록 + 최종 패치 -> {edited, file, git_diff, reads, complied}.
    patch=None 이면 패치 조건을 적용하지 않는다(단위 시험용). 실행(task_row)에서는 항상 문자열(없으면 "")을 넘긴다.
    소스 편집(11/03 개정 2) = 성공한 edit_file/write_file 중 .py(tests/docs 아님)이고 최종 패치에 기존 파일 수정으로 나오는 경로. 새 파일·패치에 없는 파일은 아니다.
    이행(11/03 개정) = 첫 소스 편집 바로 다음 4개 도구 호출 안에 (a) git diff 와 -U0 를 모두 포함한 run_command 1회 이상,
    (b) 편집 파일과 같은 파일 대상 범위 read_file 2회 이상(start_line·end_line 모두 int 이고, 범위가 100행 이상이거나 start_line == 1)."""
    existing = None if patch is None else existing_file_paths(patch)
    first = next((i for i, (n, a, ok) in enumerate(calls) if n in ("edit_file", "write_file") and ok and is_source_py(arg_path(a))
                  and (existing is None or arg_path(a) in existing)), None)
    if first is None:
        return {"edited": False, "file": None, "git_diff": False, "reads": 0, "complied": False}
    f = arg_path(calls[first][1])
    win = calls[first + 1:first + 1 + WINDOW]
    gd = any(n == "run_command" and "git diff" in str(a.get("command", "")) and "-U0" in str(a.get("command", "")) for n, a, _ in win)
    rd = sum(1 for n, a, _ in win if n == "read_file" and arg_path(a) == f and is_int(a.get("start_line")) and is_int(a.get("end_line"))
             and (a["end_line"] - a["start_line"] + 1 >= MIN_SPAN or a["start_line"] == 1))
    return {"edited": True, "file": f, "git_diff": gd, "reads": rd, "complied": gd and rd >= MIN_READS}


def load_tasks(path):
    return {r["instance_id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def read_patch(folder, iid):
    p = os.path.join(folder, "patches", f"{iid}.patch")
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""


def task_row(folder, iid, gold_patch):
    """한 번들·한 과제의 ①② 재료."""
    tp = os.path.join(folder, "traces", f"trace_{iid}.json")
    agent_patch = read_patch(folder, iid)
    c = compliance(call_list(tp), agent_patch) if os.path.exists(tp) else {"edited": False, "file": None, "git_diff": False, "reads": 0, "complied": False}
    hit, tot = same_file_coverage(gold_patch, agent_patch)
    c.update({"cov_hit": hit, "cov_tot": tot})
    return c


def ratio(h, t):
    return None if not t else h / t


def aggregate(rows, pb, ids, m5, controls=CONTROL_TASKS, core=CORE_TASKS, oos=OOS_TASKS):
    """rows = {id: task_row}, pb = compare_summary.per_bundle, ids = 완주 과제."""
    ids = [i for i in ids if i in rows]
    edited = [i for i in ids if rows[i]["edited"]]
    cs = lambda sel: (sum(rows[i]["cov_hit"] for i in ids if i in sel), sum(rows[i]["cov_tot"] for i in ids if i in sel))
    ch, ct = cs(set(core))
    oh, ot = cs(set(oos))
    ih, it = cs(set(IN_SAMPLE_TASKS))
    times = [pb["tasks"][i]["agent_s"] for i in ids if i in pb["tasks"] and pb["tasks"][i]["agent_s"] is not None]
    agg = {
        "n_runs": len(ids), "edited_runs": len(edited), "complied_runs": sum(rows[i]["complied"] for i in edited),
        "cov_core": [ch, ct], "cov_oos": [oh, ot], "cov_in": [ih, it],
        "T": (sum(times) / len(times)) if times else None,
        "tool_hits": sum(pb["tasks"][i]["budget_hit"] == "tool" for i in ids if i in pb["tasks"]),
        "solved": None, "solved_controls": None,
    }
    if m5 is not None:
        agg["solved"] = sum(bool(m5.get(i)) for i in ids)
        agg["solved_controls"] = sum(bool(m5.get(i)) for i in ids if i in controls)
    return agg


def judge(a, b, harness_base, harness_cand, n_complete, m5_missing=""):
    """a = v10 집계, b = v23 집계. 반환 {conditions, flags, final}."""
    conds = []

    def add(i, name, v10, cand, rule, status):
        conds.append({"id": i, "name": name, "v10": v10, LABEL: cand, "rule": rule, "status": status})
    f = lambda x, nd=3: "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
    # ① 이행률 (v23 만)
    r1 = ratio(b["complied_runs"], b["edited_runs"])
    add(1, f"이행률 (이행 / 소스 편집 있는 {LABEL} 실행)", f(ratio(a["complied_runs"], a["edited_runs"])) + f" ({a['complied_runs']}/{a['edited_runs']}) 참고",
        f"{f(r1)} ({b['complied_runs']}/{b['edited_runs']})", f">= {COMPLY_MIN:.2f}", FAIL if r1 is None or r1 < COMPLY_MIN - EPS else PASS)
    # ② 같은 파일 커버리지
    ra, rb = ratio(*a["cov_core"]), ratio(*b["cov_core"])
    delta = None if ra is None or rb is None else rb - ra
    add(2, f"같은 파일 커버리지 (CORE 8, {LABEL}-v10)", f"{f(ra)} ({a['cov_core'][0]}/{a['cov_core'][1]})", f"{f(rb)} ({b['cov_core'][0]}/{b['cov_core'][1]})",
        f"{LABEL} - v10 >= +{COVER_MARGIN:.2f}" + ("" if delta is None else f" (차 {delta:+.3f})"), FAIL if delta is None or delta < COVER_MARGIN - EPS else PASS)
    # OOS 값 (판정 밖, 표시만)
    oa, ob = ratio(*a["cov_oos"]), ratio(*b["cov_oos"])
    ia, ib = ratio(*a.get("cov_in", [0, 0])), ratio(*b.get("cov_in", [0, 0]))
    in_note = f"참고(in-sample 4과제 ②, 근거 아님): v10 {f(ia)} → {LABEL} {f(ib)}"
    flags = []
    if oa is not None and (ob is None or ob < oa - EPS):
        flags.append(OOS_DROP)
    # ③ 시간 + 도구 상한
    if a["T"] is None or b["T"] is None:
        add(3, "과제당 평균 에이전트 시간 + 도구 상한 도달", "-", "-", f"T <= {T_MAX} x v10 그리고 상한 도달 <= v10+{HITS_SLACK}", FAIL)
        t_ok = h_ok = False
    else:
        t_ok, h_ok = b["T"] <= T_MAX * a["T"] + EPS, b["tool_hits"] <= a["tool_hits"] + HITS_SLACK
        add(3, "과제당 평균 에이전트 시간 + 도구 상한 도달", f"{a['T']:.1f}s / {a['tool_hits']}", f"{b['T']:.1f}s / {b['tool_hits']}",
            f"T <= {T_MAX} x v10 그리고 상한 도달 <= v10+{HITS_SLACK}", PASS if t_ok and h_ok else FAIL)
    # ④ 하네스 오류 + 대조
    harness_ok = not harness_base and not harness_cand
    pend = a["solved_controls"] is None or b["solved_controls"] is None or bool(m5_missing)
    ctrl_ok = None if pend else b["solved_controls"] >= a["solved_controls"] - CONTROL_SLACK
    if not harness_ok or ctrl_ok is False:
        s4 = FAIL
    else:
        s4 = PENDING if pend else PASS
    add(4, "하네스 오류 0 + 대조 해결", f"오류 {len(harness_base)}; 대조 {f(a['solved_controls'])}", f"오류 {len(harness_cand)}; 대조 {f(b['solved_controls'])}" + (f" ({m5_missing})" if m5_missing else ""),
        f"오류 0, 대조 {LABEL} >= v10-{CONTROL_SLACK}", s4)
    st = {c["id"]: c["status"] for c in conds}
    failed = [i for i in (1, 2, 3, 4) if st[i] == FAIL]
    if n_complete < MIN_COMPLETE:
        final = f"보류 -> 완주 부족: 완주 과제 {n_complete} < {MIN_COMPLETE}, 판정하지 않음"
    elif 1 in failed:
        final = FINAL_IGNORED
    elif failed:
        final = "DISCARD: " + ", ".join(SYM[i - 1] for i in failed)
    elif PENDING in st.values():
        final = "보류 -> 해결 수(--m5 로컬 V4 채점) 입력 후 다시 판정"
    else:
        final = FINAL_PASS
    return {"conditions": conds, "flags": flags, "oos": {"v10": oa, LABEL: ob}, "in_sample_note": in_note, "final": final}


def sibling_compare(folders, tasks, m5=None, core=CORE_TASKS, controls=CONTROL_TASKS):
    """folders: {BASE: dir, CAND: dir}; tasks: load_tasks 결과; m5: {번들: {id: resolved}} 또는 None."""
    assert set(folders) == {BASE, CAND}, sorted(folders)
    folders = {n: os.path.abspath(os.path.expanduser(f)) for n, f in folders.items()}
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    h = {n: C2.harness_runs(pbs[n], folders[n]) for n in pbs}
    done = lambda i: all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())
    every = list(core) + list(controls)
    complete = [i for i in every if done(i)]
    rows = {n: {i: task_row(folders[n], i, tasks[i]["patch"]) for i in complete} for n in folders}
    have_m5 = bool(m5) and BASE in m5 and CAND in m5
    missing = ""
    if have_m5:
        missing = "; ".join(f"{b}={[i for i in complete if i not in m5[b]]}" for b in (BASE, CAND) if [i for i in complete if i not in m5[b]])
    ag = {n: aggregate(rows[n], pbs[n], complete, m5.get(n) if have_m5 else None, controls, core) for n in folders}
    j = judge(ag[BASE], ag[CAND], h[BASE], h[CAND], len(complete), missing)
    tm = {n: X.folder_trace_metrics(folders[n], set(complete)) for n in folders}
    ref = {n: {"compressions": sum(t["compressions"] for t in tm[n].values()), "read_chars_mean": (sum(t["read_chars"] for t in tm[n].values()) / len(tm[n])) if tm[n] else None,
               "solved": ag[n]["solved"]} for n in folders}
    return {
        "bundles": [BASE, CAND], "complete": complete, "n_complete": len(complete),
        "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in every if not done(i)},
        "harness_runs": h, "aggregate": ag, "per_task": rows, "reference": ref, "judgment": j,
    }


def print_report(res):
    print(f"완주 {res['n_complete']}/11  미완주={json.dumps(res['incomplete'], ensure_ascii=False)}")
    print(f"\n| 지표 | v10 | {LABEL} | 기준 | 판정 |\n|---|---|---|---|---|")
    for c in res["judgment"]["conditions"]:
        print(f"| {SYM[c['id'] - 1]} {c['name']} | {c['v10']} | {c[LABEL]} | {c['rule']} | {c['status']} |")
    o = res["judgment"]["oos"]
    print(f"\nOOS 4과제 같은 파일 커버리지: v10 {o['v10']} / {LABEL} {o[LABEL]}" + (f"  ** {OOS_DROP} **" if OOS_DROP in res["judgment"]["flags"] else ""))
    print("\n참고(판정 밖): " + json.dumps(res["reference"], ensure_ascii=False))
    print("\n| 과제 | 번들 | 편집 파일 | 이행 | git diff -U0(창 안) / 범위 읽기 수 | 커버 hit/전체 |\n|---|---|---|---|---|---|")
    for n in res["bundles"]:
        for i, r in res["per_task"][n].items():
            print(f"| {i} | {n} | {r['file']} | {'Y' if r['complied'] else 'N'} | {'Y' if r['git_diff'] else 'N'} / {r['reads']} | {r['cov_hit']}/{r['cov_tot']} |")
    print(f"\n최종: {res['judgment']['final']}" + (f"  [{', '.join(res['judgment']['flags'])}]" if res["judgment"]["flags"] else "") + f"  {res['judgment']['in_sample_note']}")


def main(argv):
    folders, m5, out, tasks_path = {}, {}, None, os.path.join(ROOT, "data", "raw", "tasks.jsonl")
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("--folder", "--m5"):
            k, v = argv[i + 1].split("=", 1)
            if a == "--folder":
                folders[k] = v
            else:
                m5[k] = C2.load_m5_strict(v)
            i += 2
        elif a == "--json":
            out = argv[i + 1]
            i += 2
        elif a == "--tasks":
            tasks_path = argv[i + 1]
            i += 2
        elif a == "--cand":
            set_cand(argv[i + 1])
            i += 2
        else:
            print(__doc__)
            return 2
    if set(folders) != {BASE, CAND}:
        print(__doc__)
        return 2
    res = sibling_compare(folders, load_tasks(tasks_path), m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
