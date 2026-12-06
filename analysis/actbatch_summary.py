"""analysis/actbatch_summary.py : 비교 1(v10_temp10 / v31_act / v32_batch x 과제 11개)의 사전 등록 판정 (kanban t_0f1f0767, 설계 t_15c48e1d).

입력 = 번들 결과 폴더(traces/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl) + 해결 수 입력 `--m5 <번들>=<jsonl>`
(V4 채점기 결과 {instance_id, resolved}). 커널 자체의 resolved 는 참고용으로만 쓴다(AGENTS §1-4).
표준 라이브러리 + 같은 폴더의 compare_summary(smoke_summary·malformed_args 포함)만 필수다(비교 커널이 그대로 내장해 실행한다).

공통 정의 (설계 그대로, 수치 변경 금지)
  heavy 스텝   = metrics.completion_tokens >= 2,000 인 에이전트 스텝
  60초 스텝    = 직전 스텝의 timestamp(extra.timestamp)와의 간격이 60초를 넘는 에이전트 스텝 (보조 지표; v10 71실행에서 53개로 재현됨)
  python 실행  = run_command 중 python/python3(-c 포함)이나 .py 스크립트를 실행한 호출 (명령 조각의 첫 낱말이 python* 이거나 *.py)
  다중 호출 턴 = tool_calls 가 2개 이상인 에이전트 스텝
  시간         = task_results 의 에이전트 시간(agent_s) 평균. 완주 과제만(번들 모두 status=done).
  완주 과제    = 주어진 번들 모두에서 status=done 인 과제. 하나라도 cut_by_time_guard·exception·없음이면 미완주.
  LLM 턴       = records 의 total_llm_calls (없으면 trace 의 completion_tokens 가 있는 에이전트 스텝 수)
  하네스 오류  = records 의 모든 실행 중 status 가 exception 또는 cut_by_task_wall_cap
  파서 오류    = records 의 parse_error_hits 합 (그 번들의 모든 실행)
  깨진 인수    = analysis/malformed_args.py 정의(완주 과제 합 = 참고), 깨진 인수 발생 과제 수 = 완주 과제 중 m1 >= 1 인 과제 수(v32 ④(c) 판정에 쓴다)
  cross_call_absorb = 인수 값 안에 호출 경계 표지(`<|tool_call>`, `<tool_call|>`, `call:이름{`)가 들어 있는 호출 수 (참고, 판정 밖)
  대조 해결    = 완주한 대조 3과제(rich_3905, rich_3006, rich_3718) 중 해결 수 (M5 입력 필요)
v31_act
  ① heavy 스텝 수 합 <= 0.5 x v10   ② 스텝당 평균 completion 토큰 <= 0.8 x v10   ③ 실행당 python 실행 수: 참고(>= 1.3 x v10 이면 지시 이행의 증거로 기록)
  ④ 평균 시간 <= 0.90 x v10   ⑤ 하네스 오류 0 / 대조 해결 >= v10 - 1
  ①②가 둘 다 미달이면 `DISCARD: 지시 불이행`. 아니고 ④나 ⑤가 미달이면 `DISCARD: <항목>`. 그 밖이면 `PASS`.
v32_batch
  ① 도구 호출이 있는 턴 중 다중 호출 턴의 비율 >= 0.20   ② 실행당 LLM 턴 <= 0.85 x v10   ③ 평균 시간 <= 0.90 x v10
  ④ (개정 1) 네 부분이 모두 참이어야 한다:
       (a) 하네스 오류: v10·v32 모두 0
       (b) v32 파서 오류 합 <= v10 파서 오류 합 + 1   (records 의 모든 실행)
       (c) 깨진 인수 발생 과제 수(완주 과제 중 깨진 인수 m1 >= 1) v32 <= v10 + 2
       (d) 대조 해결 >= v10 - 1
  ①이 미달이면 `DISCARD: 지시 불이행`. ①은 충족했지만 ②③④ 중 하나라도 미달이면 `DISCARD: <항목>`. 모두 충족하면 `PASS`.
  참고: 해결 수, 한 턴에 묶인 편집 호출 수(0이어야 함), 같은 턴 호출의 평균 개수, 깨진 인수 합계, cross_call_absorb.
개정 1 (2026-11-04, 설계 §개정 1, kanban t_edb49838): ① 완주 과제 < MIN_COMPLETE(8)이면 v31·v32 둘 다 최종을 `측정 불가(완주 N/11 < 8) → LB에 올리지 않음`으로 한다
  (항목별 계산값은 그대로 출력). ② v32 ④ 를 위처럼 재보정(파서 +1, 깨진 인수는 합계 대신 발생 과제 수 +2; 깨진 인수 합계는 참고).
  ③ 참고 지표 cross_call_absorb = 도구 호출 인수 값(문자열, 중첩 포함) 안에 `<|tool_call>`, `<tool_call|>`, 또는 정규식 `call:[A-Za-z_]\\w*\\{` 가 있는 호출 수
     (완주 과제 합, 번들별·과제별 출력). 판정에는 쓰지 않는다. v31 규칙과 다른 상수는 바뀌지 않았다.
설계가 정하지 않은 상태만 추가했다(수치·규칙은 불변): 해결 수 입력(M5)이 없거나 행이 빠졌으면 그 항목은 "보류"이고, FAIL 이 하나도 없으면 최종은
  "보류 → M5(V4 채점) 입력 후 다시 판정"; 완주 과제가 0이면 시간·비율 항목은 "측정 불가". 완주 과제 수 하한은 개정 1 의 MIN_COMPLETE(8) (보고서가 N을 항상 함께 찍는다).
잡음 참고: --noise-ref 가 v23·v24·v28 비교의 v10 세 번 실행(같은 11과제)에 같은 지표를 계산한다. 과제 집합이 다르므로 판정에는 쓰지 않는다.
사용: python3 analysis/actbatch_summary.py --folder v10_temp10=<dir> --folder v31_act=<dir> --folder v32_batch=<dir> [--m5 v10_temp10=g.jsonl ...] [--json out.json]
      python3 analysis/actbatch_summary.py --noise-ref [--json out.json]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_summary as CS  # noqa: E402

BASE = "v10_temp10"
CANDS = ("v31_act", "v32_batch")
CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]
HEAVY_TOKENS = 2000            # heavy 스텝 하한 (completion_tokens >=)
STEP60_S = 60                  # 60초 스텝: 간격 > 60초
# ---- v31_act 사전 등록 기준 ----
V31_HEAVY_RATIO = 0.5          # ① heavy 스텝 수 합 <= 0.5 x v10
V31_TOKEN_RATIO = 0.8          # ② 스텝당 평균 completion 토큰 <= 0.8 x v10
V31_PY_NOTE_RATIO = 1.3        # ③ 참고: 실행당 python 실행 수 >= 1.3 x v10 이면 지시 이행의 증거
V31_TIME_RATIO = 0.90          # ④ 평균 시간 <= 0.90 x v10
# ---- v32_batch 사전 등록 기준 ----
V32_MULTI_MIN = 0.20           # ① 다중 호출 턴 / 도구 호출이 있는 턴 >= 0.20
V32_TURN_RATIO = 0.85          # ② 실행당 LLM 턴 <= 0.85 x v10
V32_TIME_RATIO = 0.90          # ③ 평균 시간 <= 0.90 x v10
RESOLVED_SLACK = 1             # 대조 해결 >= v10 - 1
# ---- 개정 1 ----
MIN_COMPLETE = 8               # 완주 과제 < 8 이면 v31·v32 모두 측정 불가 (compare_summary 의 6/8 과 같은 비율)
N_TASKS = 11                   # 측정 불가 문구의 분모 (CORE 8 + 대조 3)
V32_PARSE_SLACK = 1            # ④(b) v32 파서 오류 합 <= v10 파서 오류 합 + 1
V32_MAL_TASK_SLACK = 2         # ④(c) 깨진 인수 발생 과제 수: v32 <= v10 + 2
ABSORB_RE = re.compile(r"<\|tool_call>|<tool_call\|>|call:[A-Za-z_]\w*\{")   # cross_call_absorb 표지 (참고 지표)
HARNESS_STATUS = ("exception", "cut_by_task_wall_cap")
EDIT_TOOLS = ("edit_file", "write_file")
NA, PASS, FAIL, PENDING, REF = "측정 불가", "PASS", "FAIL", "보류", "참고"
SYM = "①②③④⑤"
FINAL_PASS = "PASS"
FINAL_NOT_FOLLOWED = "DISCARD: 지시 불이행"
FINAL_PENDING = "보류 → M5(V4 채점) 입력 후 다시 판정"
EPS = 1e-9

# ------------------------------------------------------------------ 실행 단위 지표 (trace)
_SEG_SPLIT = re.compile(r"&&|\|\||[;|\n(){}]")
_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=\S*$")
_PY_WORD = re.compile(r"^(?:\S*/)?python(?:\d+(?:\.\d+)*)?$")
_WRAP = {"sudo", "time", "env", "nohup", "exec", "command", "timeout"}


def is_python_exec(cmd):
    """run_command 의 명령이 python/python3(-c 포함)이나 .py 스크립트를 실행하는가. 명령을 &&, ||, ;, |, 줄바꿈으로 쪼개 조각마다 첫 낱말을 본다
    (VAR=값, sudo/time/env 접두는 건너뜀). 첫 낱말이 python*, 또는 *.py 이면 실행으로 센다. `cat > x.py <<EOF` 같은 파일 쓰기는 아니다."""
    for seg in _SEG_SPLIT.split(cmd or ""):
        toks = seg.strip().split()
        while toks and (_ENV_ASSIGN.match(toks[0]) or toks[0] in _WRAP):
            toks = toks[1:]
        if not toks:
            continue
        t = toks[0].strip("'\"")
        if _PY_WORD.match(t) or t.endswith(".py"):
            return True
    return False


def _ts(step):
    return (step.get("extra") or {}).get("timestamp")


def _strings(v):
    """인수 값 안의 모든 문자열(중첩 dict/list 포함)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)


def has_absorb(args):
    """호출 인수 값에 호출 경계 표지가 들어 있는가 (cross_call_absorb 의 한 건)."""
    return any(ABSORB_RE.search(s) for s in _strings(args))


def run_metrics(trace_path):
    """trace 하나(ATIF) -> 지표 dict. 에이전트 스텝 = source=='agent'."""
    steps = json.load(open(trace_path, encoding="utf-8")).get("steps", [])
    m = {"llm_steps": 0, "comp_tokens": 0, "heavy": 0, "heavy_time_s": 0.0, "step60": 0, "step60_time_s": 0.0, "call_turns": 0, "multi_turns": 0,
         "calls_in_multi": 0, "edit_in_multi": 0, "tool_calls": 0, "py_exec": 0, "step_time_s": 0.0, "absorb": 0}
    for i, s in enumerate(steps):
        if s.get("source") != "agent":
            continue
        cur, prev = _ts(s), (_ts(steps[i - 1]) if i > 0 else None)
        gap = (cur - prev) if (cur is not None and prev is not None) else None
        ct = (s.get("metrics") or {}).get("completion_tokens")
        if ct is not None:
            m["llm_steps"] += 1
            m["comp_tokens"] += ct
            if ct >= HEAVY_TOKENS:
                m["heavy"] += 1
                m["heavy_time_s"] += gap or 0.0
        if gap is not None:
            m["step_time_s"] += gap
            if gap > STEP60_S:
                m["step60"] += 1
                m["step60_time_s"] += gap
        tcs = s.get("tool_calls") or []
        if tcs:
            m["call_turns"] += 1
            m["tool_calls"] += len(tcs)
            if len(tcs) >= 2:
                m["multi_turns"] += 1
                m["calls_in_multi"] += len(tcs)
                m["edit_in_multi"] += sum(1 for t in tcs if t.get("function_name") in EDIT_TOOLS)
        for t in tcs:
            if has_absorb(t.get("arguments")):
                m["absorb"] += 1
            if t.get("function_name") == "run_command" and is_python_exec((t.get("arguments") or {}).get("command")):
                m["py_exec"] += 1
    return m


# ------------------------------------------------------------------ 입력 읽기
def load_m5_strict(path):
    """V4 채점기 jsonl -> {id: resolved}. 행이 없거나 harness_error 가 참인 과제는 '결과 없음'이라 dict 에 넣지 않는다."""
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
    """번들 폴더의 상위 records.jsonl 중 그 번들 행 -> [행]."""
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


def harness_runs(pb, recs):
    if recs:
        return sorted(r["instance_id"] for r in recs if r.get("status") in HARNESS_STATUS)
    return sorted(i for i, r in pb["tasks"].items() if r["status"] in HARNESS_STATUS)


def aggregate(name, folder, pb, recs, complete):
    """번들 하나의 판정용 집계. complete = 완주 과제 id 목록."""
    rec_of = {r["instance_id"]: r for r in recs}
    tot = {k: 0 for k in ("llm_steps", "comp_tokens", "heavy", "heavy_time_s", "step60", "step60_time_s", "call_turns", "multi_turns", "calls_in_multi",
                          "edit_in_multi", "tool_calls", "py_exec", "absorb")}
    llm_turns = malformed = mal_tasks = 0
    per_task = {}
    for i in complete:
        tp = os.path.join(folder, "traces", f"trace_{i}.json")
        rm = run_metrics(tp) if os.path.exists(tp) else dict.fromkeys(tot, 0)
        for k in tot:
            tot[k] += rm.get(k, 0)
        lt = (rec_of.get(i) or {}).get("total_llm_calls")
        lt = rm["llm_steps"] if lt is None else lt
        llm_turns += lt
        malformed += pb["tasks"][i]["m1"]
        mal_tasks += 1 if pb["tasks"][i]["m1"] >= 1 else 0
        per_task[i] = dict(rm, llm_turns=lt, agent_s=pb["tasks"][i]["agent_s"], malformed=pb["tasks"][i]["m1"])
    ts = [pb["tasks"][i]["agent_s"] for i in complete if pb["tasks"][i]["agent_s"] is not None]
    n = len(complete)
    return dict(tot, name=name, complete=list(complete), n_runs=n, llm_turns=llm_turns, malformed=malformed, mal_tasks=mal_tasks, per_task=per_task,
                absorb_by_task={i: p["absorb"] for i, p in per_task.items() if p.get("absorb")},
                T=round(sum(ts) / len(ts), 1) if ts else None,
                harness=harness_runs(pb, recs), parse_err=sum(int(r.get("parse_error_hits") or 0) for r in recs))


# ------------------------------------------------------------------ 판정
def _per_run(a, key):
    return a[key] / a["n_runs"] if a["n_runs"] else None


def _controls(b, c, m5):
    """대조 해결 항목 -> (status, detail). 완주 대조 과제 기준, v10 대비 (>= v10 - 1)."""
    ctl = [i for i in b["complete"] if i in CONTROL_TASKS]
    have = bool(m5) and BASE in m5 and c["name"] in m5
    if not b["complete"]:
        return NA, "완주 과제 0"
    if not have:
        return PENDING, "M5(V4 채점) 입력 없음"
    miss = [f"{x}={[i for i in ctl if i not in m5[x]]}" for x in (BASE, c["name"]) if [i for i in ctl if i not in m5[x]]]
    if miss:
        return PENDING, "채점 결과 없음(행 누락 또는 harness_error): " + "; ".join(miss)
    a, x = sum(bool(m5[BASE].get(i)) for i in ctl), sum(bool(m5[c["name"]].get(i)) for i in ctl)
    return (PASS if x >= a - RESOLVED_SLACK else FAIL), f"v10={a} {c['name'].split('_')[0]}={x} (완주 대조 {len(ctl)})"


def _resolved_ref(b, c, m5):
    if not (m5 and BASE in m5 and c["name"] in m5):
        return None
    f = lambda a, nm: sum(bool(m5[nm].get(i)) for i in a["complete"])   # noqa: E731
    return {BASE: f(b, BASE), c["name"]: f(c, c["name"]), "n_complete": len(b["complete"])}


def _final(conds, not_followed, judged):
    """judged = 최종에 반영하는 항목 번호들(③ 참고 항목은 제외)."""
    if not_followed:
        return FINAL_NOT_FOLLOWED
    fails = [f"{SYM[x['id'] - 1]} {x['name']}" for x in conds if x["id"] in judged and x["status"] == FAIL]
    if fails:
        return "DISCARD: " + "; ".join(fails)
    nas = [SYM[x["id"] - 1] for x in conds if x["id"] in judged and x["status"] == NA]
    if nas:
        return "측정 불가(" + ",".join(nas) + ") → LB에 올리지 않음"
    if any(x["status"] == PENDING for x in conds if x["id"] in judged):
        return FINAL_PENDING
    return FINAL_PASS


def _min_complete(final, n):
    """개정 1: 완주 과제 < MIN_COMPLETE 이면 어떤 최종이든 측정 불가로 덮는다(항목별 계산값은 그대로 출력된다)."""
    if n < MIN_COMPLETE:
        return f"측정 불가(완주 {n}/{N_TASKS} < {MIN_COMPLETE}) → LB에 올리지 않음"
    return final


def judge_v31(agg, m5=None):
    """agg = {번들: aggregate()} (BASE, v31_act). 반환 {conditions, ref, final}."""
    b, c = agg[BASE], agg["v31_act"]
    conds = []

    def add(i, name, status, detail):
        conds.append({"id": i, "name": name, "status": status, "detail": detail})
    n = len(b["complete"])
    empty = n == 0
    # ① heavy 스텝 수 합
    nm = f"heavy 스텝 수 합 <= {V31_HEAVY_RATIO} x v10"
    if empty:
        add(1, nm, NA, "완주 과제 0")
    else:
        add(1, nm, PASS if c["heavy"] <= V31_HEAVY_RATIO * b["heavy"] + EPS else FAIL, f"v10={b['heavy']} v31={c['heavy']} 한도 {V31_HEAVY_RATIO * b['heavy']:.1f} (완주 {n})")
    # ② 스텝당 평균 completion 토큰
    nm = f"스텝당 평균 completion 토큰 <= {V31_TOKEN_RATIO} x v10"
    if empty or not b["llm_steps"] or not c["llm_steps"]:
        add(2, nm, NA, f"완주 {n}, LLM 스텝 v10={b['llm_steps']} v31={c['llm_steps']}")
    else:
        mb, mc = b["comp_tokens"] / b["llm_steps"], c["comp_tokens"] / c["llm_steps"]
        add(2, nm, PASS if mc <= V31_TOKEN_RATIO * mb + EPS else FAIL, f"v10={mb:.1f} v31={mc:.1f} 한도 {V31_TOKEN_RATIO * mb:.1f} (완주 {n})")
    # ③ 참고: python 실행
    pb_, pc_ = _per_run(b, "py_exec"), _per_run(c, "py_exec")
    if pb_ is None:
        add(3, "실행당 python 실행 수 (참고)", NA, "완주 과제 0")
    else:
        if pb_ > 0:
            ev, txt = pc_ >= V31_PY_NOTE_RATIO * pb_ - EPS, f"v10={pb_:.2f} v31={pc_:.2f} ({pc_ / pb_:.2f}x)"
        else:
            ev, txt = pc_ > 0, f"v10=0 v31={pc_:.2f}"
        add(3, "실행당 python 실행 수 (참고)", REF, txt + (f" -> 지시 이행의 증거(>= {V31_PY_NOTE_RATIO}x)" if ev else " -> 증거 아님"))
    # ④ 평균 시간
    nm = f"평균 시간 <= {V31_TIME_RATIO:.2f} x v10"
    if empty or b["T"] is None or c["T"] is None:
        add(4, nm, NA, f"완주 {n}, T 없음")
    else:
        lim = V31_TIME_RATIO * b["T"]
        add(4, nm, PASS if c["T"] <= lim + EPS else FAIL, f"T(v10)={b['T']} T(v31)={c['T']} 한도 {lim:.1f} (완주 {n})")
    # ⑤ 하네스 오류 0 / 대조 해결
    nm = f"하네스 오류 0 / 대조 해결 >= v10 - {RESOLVED_SLACK}"
    h_ok = not b["harness"] and not c["harness"]
    cs, cd = _controls(b, c, m5)
    htxt = f"하네스 오류 v10={len(b['harness'])}{b['harness'] or ''} v31={len(c['harness'])}{c['harness'] or ''}"
    add(5, nm, FAIL if not h_ok else cs, f"{htxt}; 대조: {cd}")
    s = {x["id"]: x["status"] for x in conds}
    not_followed = s[1] == FAIL and s[2] == FAIL
    final = _min_complete(_final(conds, not_followed, (4, 5)), n)
    note = "①② 중 하나만 미달 — 설계상 DISCARD 사유가 아니다(④⑤ 로 판정)" if (not not_followed and (s[1] == FAIL) != (s[2] == FAIL)) else None
    ref = {"해결 수": _resolved_ref(b, c, m5), "60초 스텝 수": {BASE: b["step60"], "v31_act": c["step60"]}, "note": note,
           "python 실행 수(합)": {BASE: b["py_exec"], "v31_act": c["py_exec"]},
           "cross_call_absorb": {BASE: b["absorb"], "v31_act": c["absorb"]}}
    return {"conditions": conds, "ref": ref, "final": final}


def judge_v32(agg, m5=None):
    """agg = {번들: aggregate()} (BASE, v32_batch)."""
    b, c = agg[BASE], agg["v32_batch"]
    conds = []

    def add(i, name, status, detail):
        conds.append({"id": i, "name": name, "status": status, "detail": detail})
    n = len(b["complete"])
    empty = n == 0
    # ① 다중 호출 턴 비율
    nm = f"다중 호출 턴 / 도구 호출 턴 >= {V32_MULTI_MIN:.2f}"
    if empty:
        add(1, nm, NA, "완주 과제 0")
    else:
        fr = c["multi_turns"] / c["call_turns"] if c["call_turns"] else 0.0
        add(1, nm, PASS if fr >= V32_MULTI_MIN - EPS else FAIL, f"v32 {c['multi_turns']}/{c['call_turns']} = {fr:.3f} (v10 {b['multi_turns']}/{b['call_turns']}) (완주 {n})")
    # ② 실행당 LLM 턴
    nm = f"실행당 LLM 턴 <= {V32_TURN_RATIO} x v10"
    if empty or not b["llm_turns"]:
        add(2, nm, NA, f"완주 {n}, v10 LLM 턴 {b['llm_turns']}")
    else:
        mb, mc = _per_run(b, "llm_turns"), _per_run(c, "llm_turns")
        add(2, nm, PASS if mc <= V32_TURN_RATIO * mb + EPS else FAIL, f"v10={mb:.2f} v32={mc:.2f} 한도 {V32_TURN_RATIO * mb:.2f} (완주 {n})")
    # ③ 평균 시간
    nm = f"평균 시간 <= {V32_TIME_RATIO:.2f} x v10"
    if empty or b["T"] is None or c["T"] is None:
        add(3, nm, NA, f"완주 {n}, T 없음")
    else:
        lim = V32_TIME_RATIO * b["T"]
        add(3, nm, PASS if c["T"] <= lim + EPS else FAIL, f"T(v10)={b['T']} T(v32)={c['T']} 한도 {lim:.1f} (완주 {n})")
    # ④ 파서·하네스 오류 0 / 깨진 인수 <= v10 / 대조 해결
    nm = f"하네스 오류 0 / 파서 오류 <= v10 + {V32_PARSE_SLACK} / 깨진 인수 발생 과제 수 <= v10 + {V32_MAL_TASK_SLACK} / 대조 해결 >= v10 - {RESOLVED_SLACK}"
    ha_ok = not b["harness"] and not c["harness"]                                   # (a)
    pl = b["parse_err"] + V32_PARSE_SLACK
    pa_ok = c["parse_err"] <= pl                                                    # (b)
    ml = b["mal_tasks"] + V32_MAL_TASK_SLACK
    ma_ok = c["mal_tasks"] <= ml                                                    # (c)
    cs, cd = _controls(b, c, m5)                                                    # (d)
    ok = lambda x: "충족" if x else "미달"   # noqa: E731
    detail = (f"(a) 하네스 오류 v10={len(b['harness'])} v32={len(c['harness'])} 한도 0/0 {ok(ha_ok)}; "
              f"(b) 파서 오류 v10={b['parse_err']} v32={c['parse_err']} 한도 {pl} {ok(pa_ok)}; "
              f"(c) 깨진 인수 발생 과제 v10={b['mal_tasks']} v32={c['mal_tasks']} 한도 {ml} {ok(ma_ok)}; "
              f"(d) 대조: {cd} [{cs}]; 참고 깨진 인수 합계 v10={b['malformed']} v32={c['malformed']}")
    add(4, nm, FAIL if not (ha_ok and pa_ok and ma_ok) else cs, detail)
    s = {x["id"]: x["status"] for x in conds}
    final = _min_complete(_final(conds, s[1] == FAIL, (2, 3, 4)), n)
    ref = {"해결 수": _resolved_ref(b, c, m5),
           "한 턴에 묶인 편집 호출 수": {BASE: b["edit_in_multi"], "v32_batch": c["edit_in_multi"]},
           "같은 턴 호출 평균 개수": {"v32_batch": round(c["calls_in_multi"] / c["multi_turns"], 2) if c["multi_turns"] else None,
                              BASE: round(b["calls_in_multi"] / b["multi_turns"], 2) if b["multi_turns"] else None},
           "60초 스텝 수": {BASE: b["step60"], "v32_batch": c["step60"]},
           "깨진 인수 합계": {BASE: b["malformed"], "v32_batch": c["malformed"]},
           "cross_call_absorb": {BASE: b["absorb"], "v32_batch": c["absorb"]}}
    return {"conditions": conds, "ref": ref, "final": final}


JUDGES = {"v31_act": judge_v31, "v32_batch": judge_v32}


def compare(folders, m5=None):
    """folders: {번들: dir} — BASE 필수, 나머지는 CANDS 중 주어진 것. m5: {번들: {id: resolved}} 또는 None."""
    assert BASE in folders, f"{BASE} 폴더가 필요하다: {sorted(folders)}"
    assert set(folders) <= {BASE, *CANDS}, sorted(folders)
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    recs = {n: read_records(f) for n, f in folders.items()}
    ids_all = sorted(set().union(*[set(p["tasks"]) for p in pbs.values()]))
    done = lambda i: all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())   # noqa: E731
    complete = [i for i in ids_all if done(i)]
    agg = {n: aggregate(n, folders[n], pbs[n], recs[n], complete) for n in pbs}
    judgment = {c: JUDGES[c]({BASE: agg[BASE], c: agg[c]}, m5) for c in CANDS if c in pbs}
    return {
        "bundles": list(pbs), "complete": complete, "n_complete": len(complete), "all_tasks": ids_all,
        "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in ids_all if i not in complete},
        "m5_source": "V4 채점기 입력" if m5 else "없음(커널 resolved 는 참고용)", "judgment": judgment,
        "agg": {n: {k: v for k, v in a.items() if k != "per_task"} for n, a in agg.items()},
        "per_task": {n: a["per_task"] for n, a in agg.items()},
    }


compare2 = compare   # 비교 커널(compare2_template.py)이 부르는 이름


def print_report(res):
    print(f"완주 과제(번들 {len(res['bundles'])}개 모두 done) {res['n_complete']}/{len(res['all_tasks'])} 미완주={json.dumps(res['incomplete'], ensure_ascii=False)} M5 출처={res['m5_source']}")
    if res.get("skipped_time_guard"):
        print(f"시간 가드로 미착수(기록 없음, 미완주로 센다): {res['skipped_time_guard']}")
    for cand, j in res["judgment"].items():
        print(f"\n[사전 등록 판정] {cand} (v10 대비)")
        for c in j["conditions"]:
            print(f"  {SYM[c['id'] - 1]} {c['name']}: {c['status']}  ({c['detail']})")
        print(f"  참고: {json.dumps(j['ref'], ensure_ascii=False)}")
        print(f"  => 최종: {j['final']}")
    print("\n[번들별 집계(완주 과제)]")
    for n, a in res["agg"].items():
        print(f"  {n:15s} 실행={a['n_runs']} T={a['T']}s heavy={a['heavy']} completion/스텝={round(a['comp_tokens'] / a['llm_steps'], 1) if a['llm_steps'] else None} "
              f"python={a['py_exec']} 도구호출턴={a['call_turns']} 다중={a['multi_turns']} LLM턴={a['llm_turns']} 60초스텝={a['step60']} 깨진인수={a['malformed']} "
              f"하네스오류={len(a['harness'])} 파서오류={a['parse_err']} 깨진인수발생과제={a['mal_tasks']} cross_call_absorb={a['absorb']}")
    print("\n[cross_call_absorb 과제별(참고, 판정 밖; 0이면 생략)]")
    for n, a in res["agg"].items():
        print(f"  {n:15s} 합={a['absorb']} 과제별={json.dumps(a['absorb_by_task'], ensure_ascii=False)}")


# ------------------------------------------------------------------ 잡음 참고 (v10 세 번 실행)
NOISE_RUNS = {"v23 비교의 v10": "data/compare_v23_gpu/compare/v10_temp10", "v24 비교의 v10": "data/compare_v24_gpu/compare/v10_temp10",
              "v28 비교의 v10": "data/compare_v28_gpu/compare/v10_temp10"}


def noise_ref(root=None):
    """v10 실행 세 번에 같은 지표를 계산한다(각 실행의 done 과제 기준). 판정 아님."""
    root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = {}
    for label, rel in NOISE_RUNS.items():
        folder = os.path.join(root, rel)
        pb = CS.per_bundle(BASE, folder)
        recs = read_records(folder)
        complete = sorted(i for i, r in pb["tasks"].items() if r["status"] == "done")
        a = aggregate(BASE, folder, pb, recs, complete)
        n = a["n_runs"]
        out[label] = {
            "n_complete": n, "T": a["T"], "heavy 합": a["heavy"], "heavy/실행": round(a["heavy"] / n, 2) if n else None,
            "스텝당 completion": round(a["comp_tokens"] / a["llm_steps"], 1) if a["llm_steps"] else None,
            "python/실행": round(a["py_exec"] / n, 2) if n else None,
            "다중호출 턴 비율": round(a["multi_turns"] / a["call_turns"], 3) if a["call_turns"] else None, "다중호출 턴": a["multi_turns"],
            "LLM턴/실행": round(a["llm_turns"] / n, 2) if n else None, "60초 스텝 합": a["step60"], "깨진 인수": a["malformed"],
            "하네스 오류": len(a["harness"]), "파서 오류": a["parse_err"],
            "깨진 인수 발생 과제 수": a["mal_tasks"], "cross_call_absorb": a["absorb"],
        }
    keys = [k for k in next(iter(out.values())) if k != "n_complete"]
    rng = {}
    for k in keys:
        vs = [v[k] for v in out.values() if v[k] is not None]
        rng[k] = {"min": min(vs), "max": max(vs), "max/min": round(max(vs) / min(vs), 3) if min(vs) else None} if vs else None
    return {"runs": out, "range": rng}


def print_noise(res):
    for label, v in res["runs"].items():
        print(f"{label}: {json.dumps(v, ensure_ascii=False)}")
    print("범위(min / max / max÷min):")
    for k, r in res["range"].items():
        print(f"  {k}: {r['min']} / {r['max']} / {r['max/min']}" if r else f"  {k}: -")


def main(argv):
    folders, m5, out, i, noise = {}, {}, None, 1, False
    while i < len(argv):
        a = argv[i]
        if a == "--noise-ref":
            noise = True
            i += 1
        elif a in ("--folder", "--m5"):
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
    if noise:
        res = noise_ref()
        if out:
            json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print_noise(res)
        return 0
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
