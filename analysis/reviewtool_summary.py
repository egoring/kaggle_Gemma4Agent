"""analysis/reviewtool_summary.py : v10_temp10 대 v28_reviewtool 비교(과제 11개)의 사전 등록 기전 판정 ①~④ (kanban t_e4478a4c; 설계 t_9982abfd).

입력 = 번들 결과 폴더 2개(traces/, patches/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl; 비교 커널 출력 구조)
     + 정답 patch 가 있는 tasks.jsonl(기본 data/raw/tasks.jsonl) + 해결 수 입력 `--m5 <번들>=<jsonl>`
     (로컬 V4 채점기 src/grade_patches_v3.py --v4-envs 결과 {instance_id, resolved}; sibling_summary 와 같은 형식·로더).
커널 자체의 resolved 는 쓰지 않는다. m5 가 없으면 ④의 대조 해결 부분은 "보류"(최종 UNMEASURABLE)다. 표준 라이브러리 + 같은 폴더의
sibling_summary(hunk·패치 도우미)·compare_summary·compare2_summary·ctx_summary 만 쓴다.

정의 (설계 그대로; 숫자는 바꾸지 않는다):
  reviewer 호출     : 루트(swe_agent)가 reviewer agent_tool 을 1회 이상 호출한 실행. 부모 trace 의 tool_call(function_name == "reviewer") 로 센다.
  정답 hunk 커버리지 : 모든 정답 소스 hunk(정답 patch 의 `.py`, tests/·docs 아님; 원본(-) 줄 범위 s..e) 중, 에이전트 hunk(as..ae, 최종 패치 patches/<id>.patch 전체)가
                      같은 파일에서 as-60 <= e 그리고 ae+60 >= s 로 ±60행 안에 있는 비율. 분모는 에이전트가 건드린 파일과 무관하게 모든 정답 소스 hunk 이다
                      ("파일 구분 없이 센다" = 파일별로 나누지 않고 전부 합산하며, 건드리지 않은 파일의 hunk 도 분모에 든다. 일치 판정은 같은 파일 안에서만 한다).
  소스 편집이 있는 실행 : 최종 패치에 기존 소스 .py(tests/·docs 아님)의 수정이 있는 실행(새 파일 repro.py 같은 것만 있으면 아님). reviewer 가 편집했더라도 최종 패치로 본다.
  reviewer 내부 호출 : trace(ATIF)의 각 tool_call 은 extra.author 를 가진다. author == "reviewer" 인 호출이 reviewer 안에서 일어난 호출이다
                      (부모 step 에 합쳐진 첫 내부 호출도 호출별 author 로 구분된다. 하위 Runner 이벤트가 부모 trace 에 기록되는 것은 analysis/l1_probe 로 확인).
  완주 과제         : 두 번들 모두 status=done 인 과제. ①②③과 해결 수는 완주 과제로만 계산, 하네스 오류는 records 전체 + task 별 harness_error(agent_error 포함).
                      완주 과제 < 7 이면 최종 문구는 "UNMEASURABLE: 완주 과제 n < 7"이다(sibling_summary 의 MIN_COMPLETE 를 그대로 가져온 해석이며 설계에 없는 숫자는 이것 하나다).

사전 등록 판정 (수치 변경 금지; 설계 보완 1, t_109884a3 — 사용자 결정(override): v28 GPU 비교에서 ③은 기록만, LB 후보 조건으로 유지):
  ① reviewer 호출률 = reviewer 호출 실행 / 보정 분모                                           >= 0.80   (기전 판정)
       보정 분모 = 소스 편집이 있는 v28 실행 중, reviewer 를 한 번도 안 불렀고 agent_error 에 "session timeout" 또는 "tool call budget" 이 있는 실행을 뺀 것.
       원래 정의(편집 있는 실행 전체)의 값, 뺀 실행 수·과제 이름을 함께 보고. 보정 분모 < 5 이면 "측정 불가".
  ② CORE 8 전체 정답 hunk 커버리지 v28 - v10 (완주분 합산)                                     >= +0.10   (기전 판정; OOS 4과제 값은 따로 보고)
  ③ 과제당 평균 에이전트 시간 비 T(v28)/T(v10), 도구 상한 도달(budget_hit=tool) 과제 수          기록만 (판정 밖)
       LB 후보 조건 = T <= 1.10 x T(v10) 그리고 상한 도달 v28 <= v10 + 1 (충족/미달만 표시)
  ④ 하네스 오류(agent_error 포함) 0 (v10·v28 각각)  그리고 대조 3 해결 v28 >= v10 - 1          (기전 판정)
  참고 지표(판정 밖; 실행별 표 + 합계): R1 루트 submit_patch 시도 수 + 첫 시도→첫 reviewer 호출 부모 LLM 턴 수(미호출 표기),
       R2 reviewer 호출 시점 남은 예산(28 - 예산 집계 부모 호출 수; 중앙값·분포), R3 reviewer 내부 호출 수(author == "reviewer" 호출별)·편집 수·reviewer 제출 실행 수.
       그 밖에 해결 수, reviewer 가 편집한 실행 수, reviewer 때문에 v10 은 풀고 v28 은 못 푼 과제 수, reviewer 문맥 초과 횟수, reviewer 도구 호출 분포.
최종 문구 (정확히 셋 중 하나):
  MECH PASS (①②④) — T=<x.xxx>×, 상한 <a>→<b>; LB 후보 조건(③) <충족|미달>
  DISCARD: <실패 항목 목록>      예 "DISCARD: ①", "DISCARD: ①, ②". ① 이 실패하면 "구조로도 강제되지 않음 — L1 계열 종료"를 함께 기록한다.
  UNMEASURABLE: <항목>           완주 과제 < 7, ① 분모 < 5, ④ 해결 수(--m5) 입력 없음. 실패 항목이 있으면 DISCARD 가 우선한다.
사용: python3 analysis/reviewtool_summary.py --folder v10_temp10=<dir> --folder v28_reviewtool=<dir> [--tasks data/raw/tasks.jsonl] [--m5 v10_temp10=<jsonl> --m5 v28_reviewtool=<jsonl>] [--json out.json]
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare2_summary as C2  # noqa: E402
import compare_summary as CS  # noqa: E402
import sibling_summary as S  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE, CAND = "v10_temp10", "v28_reviewtool"
LABEL = "v28"
# 과제는 compare_v23·v24 와 같다(CORE 8 = 같은 파일 미스 in-sample 4 + 다중 hunk OOS 4, 대조 3)
CORE_TASKS, OOS_TASKS, CONTROL_TASKS = S.CORE_TASKS, S.OOS_TASKS, S.CONTROL_TASKS
# 사전 등록 상수
CALL_MIN, COVER_MARGIN, HUNK_NEAR = 0.80, 0.10, 60
T_MAX, HITS_SLACK, CONTROL_SLACK = 1.10, 1, 1
MIN_DENOM = 5          # 설계 보완 1: ① 분모(보정 후)가 이보다 작으면 측정 불가
MAX_TOOL_CALLS = 28    # 도구 예산(eval_config max_tool_calls)
MIN_COMPLETE = S.MIN_COMPLETE
PASS, FAIL, PENDING, UNMEAS, RECORD = "PASS", "FAIL", "보류", "측정불가", "기록"
SYM = "①②③④"
NOTE_NOT_ENFORCED = "구조로도 강제되지 않음 — L1 계열 종료"
EPS = 1e-9
REVIEWER = "reviewer"
EDIT_TOOLS = ("edit_file", "write_file")
UNCOUNTED_TOOLS = ("submit_patch", "get_status", REVIEWER)   # 예산에 세지 않는 호출(이름 기준)
CUT_MARKERS = ("session timeout", "tool call budget")        # ① 분모 제외: 시간 상한 / 도구 예산 소진으로 끝난 실행


# ---------------------------------------------------------------- trace (ATIF)
def reviewer_trace(trace_path):
    """trace -> {called: 부모의 reviewer 호출 수, internal: {도구: 수}, internal_edits, internal_submit, ctx_exceeded}.
    트레이스가 없으면 모두 0. 호출별 author 는 tool_call.extra.author, 없으면 step.extra.author."""
    out = {"called": 0, "internal": {}, "internal_edits": 0, "internal_submit": 0, "ctx_exceeded": 0}
    if not trace_path or not os.path.exists(trace_path):
        return out
    steps = json.load(open(trace_path, encoding="utf-8")).get("steps", [])
    internal = collections.Counter()
    for s in steps:
        sa = ((s.get("extra") or {}).get("author")) or ""
        for tc in s.get("tool_calls") or []:
            name = tc.get("function_name")
            author = ((tc.get("extra") or {}).get("author")) or sa
            if name == REVIEWER and author != REVIEWER:
                out["called"] += 1
            elif author == REVIEWER:
                internal[name] += 1
        obs = s.get("observation")
        if isinstance(obs, dict) and "ContextWindowExceeded" in str(obs.get("content")) and (obs.get("extra") or {}).get("tool_name") == REVIEWER:
            out["ctx_exceeded"] += 1   # reviewer 호출이 문맥 초과 오류 dict 로 돌아온 횟수(32k 초과; 하위에는 압축이 없다)
    out["internal"] = dict(internal)
    out["internal_edits"] = sum(internal[t] for t in EDIT_TOOLS)
    out["internal_submit"] = internal.get("submit_patch", 0)
    return out


def _obs_dict(step):
    """step.observation.content -> dict 또는 None (문자열 JSON 이면 파싱)."""
    c = (step.get("observation") or {}).get("content") if isinstance(step.get("observation"), dict) else None
    if isinstance(c, str):
        try:
            c = json.loads(c)
        except ValueError:
            return None
    return c if isinstance(c, dict) else None


def _rejected_obs(step):
    """관찰이 하네스 예산에 집계되지 않는 거절인가 (설계 보완 1a). 정확히 이것만 뺀다:
    error_type == BudgetExceeded / ADK 미등록 도구 "Tool '<x>' not found" / ADK 필수 인자 누락 "Invoking `<x>()` failed as the following mandatory
    input parameters are not present" / check_budget 시간 거절 "Session time budget exhausted".
    (실행된 뒤의 오류 — old_string not found, FileReadError 등 — 는 budget_gated 안에서 카운터가 올라갔으므로 센다.)"""
    d = _obs_dict(step)
    if not d:
        return False
    text = str(d.get("error") or d.get("error_message") or "")
    return (str(d.get("error_type", "")) == "BudgetExceeded"
            or (text.startswith("Tool '") and "' not found" in text)
            or (text.startswith("Invoking `") and "mandatory input parameters are not present" in text)
            or "Session time budget exhausted" in text)


def ref_trace(trace_path):
    """참고 지표 R1~R3 의 실행 1건 값 (판정 밖).
    R1: 루트(author != reviewer)의 submit_patch 시도 수 + 첫 시도부터 첫 reviewer 호출까지의 부모 LLM 턴 수
        (같은 step 이면 0; reviewer 를 못 불렀으면 "미호출"; 시도 전에만 불렀으면 "선호출"; 시도가 없으면 None).
    R2: reviewer 호출 시점마다 남은 예산 = MAX_TOOL_CALLS - (그 시점까지 예산에 집계된 모든 호출: 부모 + 앞선 reviewer 내부 호출; 예산은 공유 — 설계 보완 1a).
        집계 제외: submit_patch·get_status·reviewer 호출, _rejected_obs 거절(비-reviewer 호출이 step 에 1개인 경우만 판별).
    R3: author == reviewer 인 호출을 호출별로 집계 — internal_all(전부), internal_counted(예산에 집계되는 것), internal_edits, submitted(reviewer 안 submit_patch)."""
    out = {"attempts": 0, "turns_to_reviewer": None, "r2": [], "counted_total": 0, "internal_all": 0, "internal_counted": 0, "internal_edits": 0, "submitted": False}
    if not trace_path or not os.path.exists(trace_path):
        return out
    steps = json.load(open(trace_path, encoding="utf-8")).get("steps", [])
    turn, attempt_turn, rev_turns, shared = -1, None, [], 0
    for s in steps:
        if s.get("source") != "agent":
            continue
        sa = ((s.get("extra") or {}).get("author")) or ""
        calls = s.get("tool_calls") or []
        if sa != REVIEWER:
            turn += 1
        non_rev = [t for t in calls if t.get("function_name") != REVIEWER]
        rejected = len(non_rev) == 1 and _rejected_obs(s)
        for tc in calls:
            name = tc.get("function_name")
            author = ((tc.get("extra") or {}).get("author")) or sa
            counted = name not in UNCOUNTED_TOOLS and not (rejected and tc is non_rev[0])
            if name == REVIEWER and author != REVIEWER:
                out["r2"].append(MAX_TOOL_CALLS - shared)
                rev_turns.append(turn)
            elif author == REVIEWER:
                out["internal_all"] += 1
                out["internal_counted"] += int(counted)
                shared += int(counted)
                out["internal_edits"] += int(name in EDIT_TOOLS)
                out["submitted"] = out["submitted"] or name == "submit_patch"
            else:
                if name == "submit_patch":
                    out["attempts"] += 1
                    attempt_turn = turn if attempt_turn is None else attempt_turn
                shared += int(counted)
    out["counted_total"] = shared
    if attempt_turn is not None:
        later = [t for t in rev_turns if t >= attempt_turn]
        out["turns_to_reviewer"] = (later[0] - attempt_turn) if later else ("선호출" if rev_turns else "미호출")
    return out


# ---------------------------------------------------------------- 패치
def has_source_edit(patch):
    """최종 패치에 기존 소스 .py(tests/·docs 아님) 수정이 있는가."""
    return any(S.is_source_py(p) for p in S.existing_file_paths(patch))


def coverage_all(gold_patch, agent_patch):
    """(커버된 정답 소스 hunk 수, 모든 정답 소스 hunk 수). 분모는 에이전트가 건드린 파일과 무관하다."""
    g = S.hunks(gold_patch)
    a = S.hunks(agent_patch, src_only=False)
    hit = sum(any(af == f and as_ - HUNK_NEAR <= e and ae + HUNK_NEAR >= s for af, as_, ae in a) for f, s, e in g)
    return hit, len(g)


def task_row(folder, iid, gold_patch):
    tp = os.path.join(folder, "traces", f"trace_{iid}.json")
    patch = S.read_patch(folder, iid)
    r = reviewer_trace(tp)
    hit, tot = coverage_all(gold_patch, patch)
    return {"edited": has_source_edit(patch), "reviewer_called": r["called"] >= 1, "reviewer_calls": r["called"],
            "internal": r["internal"], "internal_edits": r["internal_edits"], "ctx_exceeded": r["ctx_exceeded"],
            "cov_hit": hit, "cov_tot": tot, "ref": ref_trace(tp)}


def ratio(h, t):
    return None if not t else h / t


def is_cut_error(error):
    """시간 상한(session timeout) 또는 도구 예산 소진(tool call budget)으로 끝난 실행의 agent_error 인가."""
    e = str(error or "").lower()
    return any(m in e for m in CUT_MARKERS)


def is_cut_run(rec):
    """records 의 budget_hit 가 tool/time 이거나 agent_error 가 상한 문구인 실행 (커널은 tool_calls>=28 을 error 없이 tool 로 매긴다)."""
    return str(rec.get("budget_hit") or "").lower() in ("tool", "time") or is_cut_error(rec.get("error"))


def aggregate(rows, pb, ids, m5, controls=CONTROL_TASKS, core=CORE_TASKS, oos=OOS_TASKS):
    """rows = {id: task_row}, pb = compare_summary.per_bundle, ids = 완주 과제."""
    ids = [i for i in ids if i in rows]
    edited = [i for i in ids if rows[i]["edited"]]
    # ① 분모 보정(설계 보완 1): reviewer 를 부르지 않았고 시간 상한/도구 예산 소진으로 끝난 편집 실행은 분모에서 뺀다
    # 설계 보완 1a: 제외 조건 = reviewer 미호출 그리고 (records budget_hit ∈ {tool,time} 또는 agent_error 문자열)
    excluded = [i for i in edited if not rows[i]["reviewer_called"] and is_cut_run(pb["tasks"].get(i) or {})]
    cs = lambda sel: (sum(rows[i]["cov_hit"] for i in ids if i in sel), sum(rows[i]["cov_tot"] for i in ids if i in sel))
    times = [pb["tasks"][i]["agent_s"] for i in ids if i in pb["tasks"] and pb["tasks"][i]["agent_s"] is not None]
    dist = collections.Counter()
    for i in ids:
        dist.update(rows[i]["internal"])
    agg = {
        "n_runs": len(ids), "edited_runs": len(edited) - len(excluded), "edited_runs_raw": len(edited), "excluded_runs": excluded,
        "called_runs": sum(rows[i]["reviewer_called"] for i in edited),
        "called_runs_all": sum(rows[i]["reviewer_called"] for i in ids),
        "cov_core": list(cs(set(core))), "cov_oos": list(cs(set(oos))),
        "T": (sum(times) / len(times)) if times else None,
        "tool_hits": sum(pb["tasks"][i]["budget_hit"] == "tool" for i in ids if i in pb["tasks"]),
        "solved": None, "solved_controls": None,
        "reviewer_edit_runs": sum(rows[i]["internal_edits"] >= 1 for i in ids), "ctx_exceeded": sum(rows[i]["ctx_exceeded"] for i in ids),
        "reviewer_tool_dist": dict(sorted(dist.items())),
    }
    if m5 is not None:
        agg["solved"] = sum(bool(m5.get(i)) for i in ids)
        agg["solved_controls"] = sum(bool(m5.get(i)) for i in ids if i in controls)
    return agg


# ---------------------------------------------------------------- 판정
def judge(a, b, harness_base, harness_cand, n_complete, m5_missing=""):
    """a = v10 집계, b = v28 집계. 반환 {conditions, final, note, lb_ok, t_ratio, ...}.
    설계 보완 1: ①②④ = 기전 판정, ③ = 기록만(LB 후보 조건). ① 분모는 보정값(b['edited_runs']) 이고 원래 값(edited_runs_raw)을 병기한다."""
    conds = []

    def add(i, name, v10, cand, rule, status):
        conds.append({"id": i, "name": name, "v10": v10, LABEL: cand, "rule": rule, "status": status})
    f = lambda x, nd=3: "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
    # ① reviewer 호출률 (v28 만; v10 에는 reviewer 가 없다). 분모 = 보정값; 분모 < MIN_DENOM 이면 측정 불가
    den, raw = b["edited_runs"], b.get("edited_runs_raw", b["edited_runs"])
    excl = list(b.get("excluded_runs") or [])
    r1, r1_raw = ratio(b["called_runs"], den), ratio(b["called_runs"], raw)
    s1 = UNMEAS if den < MIN_DENOM else (FAIL if r1 is None or r1 < CALL_MIN - EPS else PASS)
    cand1 = f"{f(r1)} ({b['called_runs']}/{den}); 원래 정의 {f(r1_raw)} ({b['called_runs']}/{raw}); 분모 제외 {len(excl)}" + (f" {excl}" if excl else "")
    add(1, f"reviewer 호출률 (호출 / 보정 분모: 소스 편집 있는 {LABEL} 실행 - 시간상한·예산소진 미호출)", "- (reviewer 없음)", cand1,
        f">= {CALL_MIN:.2f}, 분모 >= {MIN_DENOM}", s1)
    # ② CORE 8 전체 정답 hunk 커버리지
    ra, rb = ratio(*a["cov_core"]), ratio(*b["cov_core"])
    delta = None if ra is None or rb is None else rb - ra
    add(2, f"정답 hunk 커버리지 (CORE 8, {LABEL}-v10)", f"{f(ra)} ({a['cov_core'][0]}/{a['cov_core'][1]})", f"{f(rb)} ({b['cov_core'][0]}/{b['cov_core'][1]})",
        f"{LABEL} - v10 >= +{COVER_MARGIN:.2f}" + ("" if delta is None else f" (차 {delta:+.3f})"), FAIL if delta is None or delta < COVER_MARGIN - EPS else PASS)
    oa, ob = ratio(*a["cov_oos"]), ratio(*b["cov_oos"])
    oos_note = f"OOS 4과제 정답 hunk 커버리지(판정 밖): v10 {f(oa)} ({a['cov_oos'][0]}/{a['cov_oos'][1]}) → {LABEL} {f(ob)} ({b['cov_oos'][0]}/{b['cov_oos'][1]})"
    # ③ 시간 + 도구 상한: 기록만 한다(판정 밖). LB 후보 조건(T <= 1.10 x v10 그리고 상한 도달 <= v10+1)의 충족 여부만 계산
    t_ratio = None if a["T"] is None or b["T"] is None or not a["T"] else b["T"] / a["T"]
    lb_ok = None if t_ratio is None else (b["T"] <= T_MAX * a["T"] + EPS and b["tool_hits"] <= a["tool_hits"] + HITS_SLACK)
    rule3 = f"기록만(LB 후보 조건: T <= {T_MAX} x v10 그리고 상한 도달 <= v10+{HITS_SLACK})"
    if t_ratio is None:
        add(3, "과제당 평균 에이전트 시간 + 도구 상한 도달 (기록)", "-", "-", rule3, f"{RECORD}: 미달(시간 없음)")
    else:
        add(3, "과제당 평균 에이전트 시간 + 도구 상한 도달 (기록)", f"{a['T']:.1f}s / {a['tool_hits']}", f"{b['T']:.1f}s / {b['tool_hits']} (T비 {t_ratio:.3f}x)",
            rule3, f"{RECORD}: LB 후보 조건 {'충족' if lb_ok else '미달'}")
    # ④ 하네스 오류 + 대조
    harness_ok = not harness_base and not harness_cand
    pend = a["solved_controls"] is None or b["solved_controls"] is None or bool(m5_missing)
    ctrl_ok = None if pend else b["solved_controls"] >= a["solved_controls"] - CONTROL_SLACK
    if not harness_ok or ctrl_ok is False:
        s4 = FAIL
    else:
        s4 = PENDING if pend else PASS
    add(4, "하네스 오류(agent_error 포함) 0 + 대조 해결", f"오류 {len(harness_base)}; 대조 {f(a['solved_controls'])}",
        f"오류 {len(harness_cand)}; 대조 {f(b['solved_controls'])}" + (f" ({m5_missing})" if m5_missing else ""), f"오류 0, 대조 {LABEL} >= v10-{CONTROL_SLACK}", s4)
    st = {c["id"]: c["status"] for c in conds}
    failed = [i for i in (1, 2, 4) if st[i] == FAIL]               # ③ 은 판정에 들어가지 않는다
    note = NOTE_NOT_ENFORCED if 1 in failed else ""
    unmeas = []
    if n_complete < MIN_COMPLETE:
        unmeas.append(f"완주 과제 {n_complete} < {MIN_COMPLETE}")
    if st[1] == UNMEAS:
        unmeas.append(f"① 분모 {den} < {MIN_DENOM}")
    if st[4] == PENDING:
        unmeas.append("④ 대조 해결(--m5 로컬 V4 채점 입력 필요)")
    if n_complete < MIN_COMPLETE:
        final, note = "UNMEASURABLE: " + "; ".join(unmeas), ""
    elif failed:
        final = "DISCARD: " + ", ".join(SYM[i - 1] for i in failed)
    elif unmeas:
        final = "UNMEASURABLE: " + "; ".join(unmeas)
    else:
        tx = "-" if t_ratio is None else f"{t_ratio:.3f}"
        final = f"MECH PASS (①②④) — T={tx}×, 상한 {a['tool_hits']}→{b['tool_hits']}; LB 후보 조건(③) {'충족' if lb_ok else '미달'}"
    return {"conditions": conds, "oos_note": oos_note, "oos": {"v10": oa, LABEL: ob}, "final": final, "note": note,
            "t_ratio": t_ratio, "lb_ok": lb_ok, "denominator": {"adjusted": den, "raw": raw, "excluded": excl}}



def reference(rows_base, rows_cand, ag_base, ag_cand, m5, complete):
    """판정 밖 참고 지표."""
    regress = None
    if m5 and BASE in m5 and CAND in m5:
        regress = sum(1 for i in complete if m5[BASE].get(i) and not m5[CAND].get(i) and rows_cand[i]["internal_edits"] >= 1)
    return {"solved": {BASE: ag_base["solved"], CAND: ag_cand["solved"]},
            "reviewer_edit_runs": ag_cand["reviewer_edit_runs"],
            "solved_by_v10_not_v28_with_reviewer_edit": regress,
            "reviewer_ctx_exceeded": ag_cand["ctx_exceeded"],
            "reviewer_tool_dist": ag_cand["reviewer_tool_dist"],
            "reviewer_called_runs_all": ag_cand["called_runs_all"]}


def ref_summary(rows_cand, ids):
    """R1~R3 합계(v28 실행만). rows_cand[i]['ref'] = ref_trace 결과. 판정 밖."""
    per = {i: rows_cand[i].get("ref") or ref_trace(None) for i in ids if i in rows_cand}
    r2 = sorted(v for r in per.values() for v in r["r2"])
    n = len(r2)
    med = None if not n else (r2[n // 2] if n % 2 else (r2[n // 2 - 1] + r2[n // 2]) / 2)
    att = [r for r in per.values() if r["attempts"]]
    turns = [r["turns_to_reviewer"] for r in att]
    return {"per_run": per,
            "R1": {"attempts_total": sum(r["attempts"] for r in per.values()), "runs_with_attempt": len(att),
                   "never_called_after_attempt": sum(t == "미호출" for t in turns), "turns_to_reviewer": [t for t in turns if isinstance(t, int)]},
            "R2": {"values": r2, "median": med, "dist": dict(sorted(collections.Counter(r2).items())), "basis": f"{MAX_TOOL_CALLS} - 그 시점까지 예산에 집계된 호출(부모 + 앞선 reviewer 내부; 공유 예산; 제외: submit_patch/get_status/reviewer/거절 오류)"},
            "R3": {"internal_counted": [per[i]["internal_counted"] for i in per], "internal_all": [per[i]["internal_all"] for i in per],
                   "internal_edits_total": sum(r["internal_edits"] for r in per.values()), "submitted_runs": sum(r["submitted"] for r in per.values())}}


def reviewtool_compare(folders, tasks, m5=None, core=CORE_TASKS, controls=CONTROL_TASKS):
    """folders: {BASE: dir, CAND: dir}; tasks: load_tasks 결과; m5: {번들: {id: resolved}} 또는 None."""
    assert set(folders) == {BASE, CAND}, sorted(folders)
    folders = {n: os.path.abspath(os.path.expanduser(f)) for n, f in folders.items()}
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    # 하네스 오류: records 의 exception/cut_by_task_wall_cap + task 별 harness_error(agent_error 포함; cut_by_time_guard 제외)
    h = {n: sorted(set(C2.harness_runs(pbs[n], folders[n])) | {i for i, r in pbs[n]["tasks"].items() if r["harness_error_c"]}) for n in pbs}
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
    return {
        "bundles": [BASE, CAND], "complete": complete, "n_complete": len(complete),
        "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in every if not done(i)},
        "harness_runs": h, "aggregate": ag, "per_task": rows, "reference": reference(rows[BASE], rows[CAND], ag[BASE], ag[CAND], m5 if have_m5 else None, complete),
        "judgment": j, "ref_metrics": ref_summary(rows[CAND], complete),
    }


def print_ref(rm):
    """참고 지표 R1~R3 (판정 밖): 실행별 표 + 합계."""
    print("\n참고 지표 R1~R3 (판정 밖; v28 실행)\n| 과제 | R1 루트 submit_patch 시도 | R1 첫 시도→reviewer 호출 턴 | R2 호출 시점 남은 예산 | R3 reviewer 내부 호출(예산집계/전체) | R3 편집(edit/write) | reviewer 제출 |\n|---|---|---|---|---|---|---|")
    for i, r in rm["per_run"].items():
        t = "-" if r["turns_to_reviewer"] is None else r["turns_to_reviewer"]
        print(f"| {i} | {r['attempts']} | {t} | {r['r2'] or '-'} | {r['internal_counted']}/{r['internal_all']} | {r['internal_edits']} | {'Y' if r['submitted'] else 'N'} |")
    a, b, c = rm["R1"], rm["R2"], rm["R3"]
    print(f"| 합계 | {a['attempts_total']} (시도 실행 {a['runs_with_attempt']}, 끝내 미호출 {a['never_called_after_attempt']}) | {a['turns_to_reviewer'] or '-'} | 중앙값 {b['median']}, 분포 {b['dist']} | "
          f"{sum(c['internal_counted'])}/{sum(c['internal_all'])} | {c['internal_edits_total']} | {c['submitted_runs']} |")
    print(f"R2 기준: {b['basis']}")


def print_report(res):
    print(f"완주 {res['n_complete']}/11  미완주={json.dumps(res['incomplete'], ensure_ascii=False)}")
    print(f"\n| 지표 | v10 | {LABEL} | 기준 | 판정 |\n|---|---|---|---|---|")
    for c in res["judgment"]["conditions"]:
        print(f"| {SYM[c['id'] - 1]} {c['name']} | {c['v10']} | {c[LABEL]} | {c['rule']} | {c['status']} |")
    print("\n" + res["judgment"]["oos_note"])
    print("\n참고(판정 밖): " + json.dumps(res["reference"], ensure_ascii=False))
    print("\n| 과제 | 번들 | 소스 편집 | reviewer 호출 | reviewer 내부 호출 | reviewer 편집 | 커버 hit/전체 |\n|---|---|---|---|---|---|---|")
    for n in res["bundles"]:
        for i, r in res["per_task"][n].items():
            print(f"| {i} | {n} | {'Y' if r['edited'] else 'N'} | {r['reviewer_calls']} | {sum(r['internal'].values())} | {r['internal_edits']} | {r['cov_hit']}/{r['cov_tot']} |")
    print(f"\n최종: {res['judgment']['final']}" + (f"  [{res['judgment']['note']}]" if res["judgment"]["note"] else ""))
    print_ref(res["ref_metrics"])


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
        else:
            print(__doc__)
            return 2
    if set(folders) != {BASE, CAND}:
        print(__doc__)
        return 2
    res = reviewtool_compare(folders, S.load_tasks(tasks_path), m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
