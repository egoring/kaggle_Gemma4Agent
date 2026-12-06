"""analysis/ctx_summary.py : v10_temp10 대 v22_ctx 비교(과제 11개)의 사전 등록 기전 판정 ①~⑥ (kanban t_216ff420; 설계 t_d0d8065b).

입력 = 번들 결과 폴더 2개(traces/, task_results.jsonl 이 있는 곳; 상위에 records.jsonl; 비교 커널 출력 구조) + 해결 수 입력
`--m5 <번들>=<jsonl>` (로컬 V4 채점기 src/grade_patches_v3.py --v4-envs 결과 {instance_id, resolved}; compare2_summary 와 같은 형식·로더).
커널 자체의 resolved 는 쓰지 않는다. m5 가 없으면 해결 수 조건(⑥의 일부)은 "보류"다.
표준 라이브러리 + 같은 폴더의 compare_summary·compare2_summary·malformed_args·smoke_summary 만 쓴다.

정의 (고정):
  범위 읽기   : read_file 호출 중 start_line 과 end_line 이 둘 다 int(bool 제외)인 것.
  압축        : 한 trace 의 LLM 호출 순서(metrics.prompt_tokens 가 있는 agent 단계)에서 "직전 프롬프트 >= 14,000 이고 다음 프롬프트 < 0.7 x 직전" 인 지점.
  재읽기      : 첫 압축 이전(그 압축 단계 앞)에 read_file 한 filepath 를, 첫 압축 단계부터(그 단계 포함) 다시 read_file 한 호출. 호출 수로 센다.
                압축이 없는 실행은 0.
  깨진 호출   : malformed_args(= argtrace 분류와 같은 기준)의 호출: (a) 인수 키 중 식별자가 아닌 것(따옴표 등: `start_line"`), 또는
                (b) 단일 호출 단계의 관찰이 INVALID_ARGUMENTS / mandatory / missing required 로 거부된 호출(관찰 status 가 error 인 하네스 거부).
  read 관찰 문자: 도구가 read_file 인 단계의 observation.content 문자열 길이(JSON 문자열 전체).
  완주 과제   : 두 번들 모두 status=done 인 과제. 아래 ①~⑤ 와 해결 수는 완주 과제로만 계산한다(compare2_summary 와 같은 규칙).
                완주 과제 < 7 이면 판정 불가 -> "보류(완주 부족)". 하네스 오류는 records 의 모든 실행으로 센다.

사전 등록 판정 (수치 변경 금지; v10 은 이번 실행에서 잰 값):
  ① 범위 읽기 비율(v22) >= 80%
  ② 실행당 read_file 관찰 문자 수 합(평균)  v22 <= 0.7 x v10
  ③ 첫 압축 뒤 재읽기 합  v22 <= 0.5 x v10.  v10 재읽기가 5회 미만이면 n/a(판정 제외)
  ④ 압축 횟수 합  v22 <= 0.75 x v10   (보조 지표)
  ⑤ 과제당 평균 에이전트 시간 v22 <= 1.0 x v10  그리고  도구 상한 도달(budget_hit=tool) 과제 수 v22 <= v10
  ⑥ 하네스 오류 0(v10·v22 각각, records 전체), 대조 해결 v22 >= v10 - 1, 전체 해결 v22 >= v10, 깨진 호출 수 v22 <= v10 + 3
폐기 규칙: ①·⑤·⑥ 중 하나라도 FAIL 이면 폐기. ②·③·④ 중 둘 이상 FAIL 이면 폐기. (n/a 는 FAIL 이 아니다)
최종 문구 (하나):
  "PASS -> LB 2회 후보"                       : 폐기 사유 없음, 보류 없음
  "⑤만 실패 -> thinking 2048 변형을 사용자에게 문의" : 실패한 항목이 ⑤ 하나뿐(①~④·⑥ 전부 통과 또는 n/a)
  "DISCARD: <사유>"                           : 그 밖의 폐기 사유(예: ①·⑥ 실패, ⑤와 다른 항목 동반 실패, ②③④ 중 둘 이상 실패)
  "보류 -> ..."                               : 폐기 사유는 없으나 해결 수(m5) 입력이 없거나 완주 부족
사용: python3 analysis/ctx_summary.py --folder v10_temp10=<dir> --folder v22_ctx=<dir> [--m5 v10_temp10=g.jsonl --m5 v22_ctx=g.jsonl] [--json out.json]
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare2_summary as C2  # noqa: E402
import compare_summary as CS  # noqa: E402

BASE, CAND = "v10_temp10", "v22_ctx"
CORE_TASKS = ["rich_3105", "rich_3454", "rich_3480", "rich_3777", "rich_3882", "rich_3934", "rich_3944", "rich_4077"]
CONTROL_TASKS = ["rich_3905", "rich_3006", "rich_3718"]
# 사전 등록 상수
COMP_MIN_PROMPT, COMP_RATIO = 14000, 0.7
RANGED_MIN = 0.80
READCHARS_MAX, REREAD_MAX, REREAD_V10_MIN, COMP_MAX = 0.7, 0.5, 5, 0.75
T_MAX = 1.0
CONTROL_SLACK, BROKEN_SLACK = 1, 3
MIN_COMPLETE = 7
PASS, FAIL, NA, PENDING = "PASS", "FAIL", "n/a", "보류"
SYM = "①②③④⑤⑥"
FINAL_PASS = "PASS -> LB 2회 후보"
FINAL_T_ONLY = "⑤만 실패 -> thinking 2048 변형을 사용자에게 문의"


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def prompt_series(steps):
    """LLM 호출 순서대로 (steps 안 인덱스, prompt_tokens)."""
    out = []
    for i, s in enumerate(steps):
        pt = (s.get("metrics") or {}).get("prompt_tokens")
        if s.get("source") == "agent" and is_int(pt):
            out.append((i, pt))
    return out


def compression_steps(steps):
    """압축 지점의 steps 인덱스 목록 (직전 프롬프트 >= 14,000 이고 다음 < 0.7 x 직전)."""
    ps = prompt_series(steps)
    return [ps[k][0] for k in range(1, len(ps)) if ps[k - 1][1] >= COMP_MIN_PROMPT and ps[k][1] < COMP_RATIO * ps[k - 1][1]]


def obs_len(step):
    c = (step.get("observation") or {}).get("content")
    return len(c if isinstance(c, str) else json.dumps(c, default=str))


def trace_metrics(path):
    """trace 하나 -> {reads, ranged, read_chars, compressions, rereads, first_comp}."""
    steps = json.load(open(path, encoding="utf-8")).get("steps", [])
    comps = compression_steps(steps)
    first = comps[0] if comps else None
    reads = ranged = chars = rereads = 0
    seen_before = set()
    for i, s in enumerate(steps):
        for tc in s.get("tool_calls") or []:
            if tc.get("function_name") != "read_file":
                continue
            a = tc.get("arguments") if isinstance(tc.get("arguments"), dict) else {}
            reads += 1
            ranged += is_int(a.get("start_line")) and is_int(a.get("end_line"))
            fp = a.get("filepath")
            if first is None or i < first:
                if fp is not None:
                    seen_before.add(fp)
            elif fp in seen_before:
                rereads += 1
        if any(tc.get("function_name") == "read_file" for tc in s.get("tool_calls") or []):
            chars += obs_len(s)
    return {"reads": reads, "ranged": ranged, "read_chars": chars, "compressions": len(comps), "rereads": rereads, "first_comp": first}


def folder_trace_metrics(folder, ids=None):
    """폴더의 traces/ -> {id: trace_metrics}. ids 가 있으면 그 과제만."""
    tdir = os.path.join(folder, "traces") if os.path.isdir(os.path.join(folder, "traces")) else folder
    out = {}
    for p in sorted(glob.glob(os.path.join(tdir, "trace_*.json"))):
        tid = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
        if ids is None or tid in ids:
            out[tid] = trace_metrics(p)
    return out


def aggregate(tm, pb, ids, m5=None, controls=CONTROL_TASKS):
    """한 번들의 지표 집계. tm = trace 지표, pb = compare_summary.per_bundle 결과, ids = 대상(완주) 과제."""
    rows = [tm[i] for i in ids if i in tm]
    reads = sum(r["reads"] for r in rows)
    times = [pb["tasks"][i]["agent_s"] for i in ids if i in pb["tasks"] and pb["tasks"][i]["agent_s"] is not None]
    agg = {
        "n_runs": len(rows), "reads": reads, "ranged": sum(r["ranged"] for r in rows),
        "ranged_ratio": (sum(r["ranged"] for r in rows) / reads) if reads else None,
        "read_chars_total": sum(r["read_chars"] for r in rows),
        "read_chars_mean": (sum(r["read_chars"] for r in rows) / len(rows)) if rows else None,
        "rereads": sum(r["rereads"] for r in rows), "compressions": sum(r["compressions"] for r in rows),
        "runs_with_compression": sum(r["compressions"] > 0 for r in rows),
        "T": (sum(times) / len(times)) if times else None,
        "tool_hits": sum(pb["tasks"][i]["budget_hit"] == "tool" for i in ids if i in pb["tasks"]),
        "broken": sum(pb["tasks"][i]["m1"] for i in ids if i in pb["tasks"]),
    }
    if m5 is not None:
        agg["solved"] = sum(bool(m5.get(i)) for i in ids)
        agg["solved_controls"] = sum(bool(m5.get(i)) for i in ids if i in controls)
    else:
        agg["solved"] = agg["solved_controls"] = None
    return agg


def judge(a, b, harness_base, harness_cand, n_complete, m5_missing=""):
    """a = v10 집계, b = v22 집계. 반환 {conditions, final}. 조건: id, name, v10, v22, rule, status."""
    conds = []

    def add(i, name, v10, v22, rule, status):
        conds.append({"id": i, "name": name, "v10": v10, "v22": v22, "rule": rule, "status": status})

    f = lambda x, nd=3: "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
    r = b["ranged_ratio"]
    add(1, "범위 읽기 비율", f(a["ranged_ratio"]), f(r), f">= {RANGED_MIN:.2f}", FAIL if r is None or r < RANGED_MIN else PASS)
    cm = lambda x: x["read_chars_mean"]
    add(2, "실행당 read 관찰 문자(평균)", f(cm(a), 0), f(cm(b), 0), f"<= {READCHARS_MAX} x v10",
        FAIL if cm(a) is None or cm(b) is None or cm(b) > READCHARS_MAX * cm(a) + 1e-9 else PASS)
    if a["rereads"] < REREAD_V10_MIN:
        add(3, "첫 압축 뒤 재읽기", f(a["rereads"]), f(b["rereads"]), f"<= {REREAD_MAX} x v10 (v10 < {REREAD_V10_MIN}회면 제외)", NA)
    else:
        add(3, "첫 압축 뒤 재읽기", f(a["rereads"]), f(b["rereads"]), f"<= {REREAD_MAX} x v10", PASS if b["rereads"] <= REREAD_MAX * a["rereads"] + 1e-9 else FAIL)
    add(4, "압축 횟수", f(a["compressions"]), f(b["compressions"]), f"<= {COMP_MAX} x v10", PASS if b["compressions"] <= COMP_MAX * a["compressions"] + 1e-9 else FAIL)
    if a["T"] is None or b["T"] is None:
        add(5, "과제당 평균 에이전트 시간 + 도구 상한 도달", "-", "-", f"T <= {T_MAX} x v10 그리고 상한 도달 <= v10", FAIL)
    else:
        t_ok, h_ok = b["T"] <= T_MAX * a["T"] + 1e-9, b["tool_hits"] <= a["tool_hits"]
        add(5, "과제당 평균 에이전트 시간 + 도구 상한 도달", f"{a['T']:.1f}s / {a['tool_hits']}", f"{b['T']:.1f}s / {b['tool_hits']}",
            f"T <= {T_MAX} x v10 그리고 상한 도달 <= v10", PASS if t_ok and h_ok else FAIL)
    # ⑥ 부분 조건
    parts, pend = [], False
    harness_ok = not harness_base and not harness_cand
    parts.append(("하네스 오류 0", harness_ok, f"v10={len(harness_base)} v22={len(harness_cand)}"))
    broken_ok = b["broken"] <= a["broken"] + BROKEN_SLACK
    parts.append((f"깨진 호출 <= v10+{BROKEN_SLACK}", broken_ok, f"v10={a['broken']} v22={b['broken']}"))
    if a["solved"] is None or b["solved"] is None or m5_missing:
        pend = True
        parts.append(("대조·전체 해결", None, "채점 입력 없음" + (f" ({m5_missing})" if m5_missing else "")))
    else:
        parts.append((f"대조 해결 >= v10-{CONTROL_SLACK}", b["solved_controls"] >= a["solved_controls"] - CONTROL_SLACK, f"v10={a['solved_controls']} v22={b['solved_controls']}"))
        parts.append(("전체 해결 >= v10", b["solved"] >= a["solved"], f"v10={a['solved']} v22={b['solved']}"))
    any_fail = any(ok is False for _, ok, _ in parts)
    s6 = FAIL if any_fail else (PENDING if pend else PASS)
    add(6, "하네스 오류·대조·전체 해결·깨진 호출", "; ".join(f"{n}:{d}" for n, _, d in parts[:1]), "; ".join(f"{n}:{'OK' if ok else ('FAIL' if ok is False else '?')}({d})" for n, ok, d in parts),
        "오류 0, 대조 >= v10-1, 전체 >= v10, 깨진 <= v10+3", s6)
    st = {c["id"]: c["status"] for c in conds}
    # 폐기 규칙
    reasons = [f"{SYM[i - 1]} 실패" for i in (1, 5, 6) if st[i] == FAIL]
    soft = [i for i in (2, 3, 4) if st[i] == FAIL]
    if len(soft) >= 2:
        reasons.append("".join(SYM[i - 1] for i in soft) + " 중 둘 이상 실패")
    failed = [i for i in range(1, 7) if st[i] == FAIL]
    if n_complete < MIN_COMPLETE:
        final = f"보류 -> 완주 과제 {n_complete} < {MIN_COMPLETE}, 판정하지 않음"
    elif failed == [5]:
        final = FINAL_T_ONLY
    elif reasons:
        final = "DISCARD: " + ", ".join(reasons)
    elif PENDING in st.values():
        final = "보류 -> 해결 수(--m5 로컬 V4 채점) 입력 후 다시 판정"
    else:
        final = FINAL_PASS
    return {"conditions": conds, "final": final}


def ctx_compare(folders, m5=None, core=CORE_TASKS, controls=CONTROL_TASKS):
    """folders: {BASE: dir, CAND: dir}. m5: {번들: {id: resolved}} 또는 None."""
    assert set(folders) == {BASE, CAND}, sorted(folders)
    folders = {n: os.path.abspath(os.path.expanduser(f)) for n, f in folders.items()}
    pbs = {n: CS.per_bundle(n, f) for n, f in folders.items()}
    h = {n: C2.harness_runs(pbs[n], folders[n]) for n in pbs}
    done = lambda i: all(i in p["tasks"] and p["tasks"][i]["status"] == "done" for p in pbs.values())
    complete = [i for i in list(core) + list(controls) if done(i)]
    tms = {n: folder_trace_metrics(folders[n], set(complete)) for n in folders}
    have_m5 = bool(m5) and BASE in m5 and CAND in m5
    missing = ""
    if have_m5:
        missing = "; ".join(f"{b}={[i for i in complete if i not in m5[b]]}" for b in (BASE, CAND) if [i for i in complete if i not in m5[b]])
    ag = {n: aggregate(tms[n], pbs[n], complete, m5.get(n) if have_m5 else None, controls) for n in folders}
    j = judge(ag[BASE], ag[CAND], h[BASE], h[CAND], len(complete), missing)
    return {
        "bundles": [BASE, CAND], "complete": complete, "n_complete": len(complete),
        "incomplete": {i: {n: (p["tasks"][i]["status"] if i in p["tasks"] else "absent") for n, p in pbs.items()} for i in list(core) + list(controls) if not done(i)},
        "harness_runs": h, "aggregate": ag, "per_task": {n: tms[n] for n in tms}, "judgment": j,
    }


def print_report(res):
    print(f"완주 {res['n_complete']}/11  미완주={json.dumps(res['incomplete'], ensure_ascii=False)}")
    print("\n| 지표 | v10 | v22 | 기준 | 판정 |\n|---|---|---|---|---|")
    for c in res["judgment"]["conditions"]:
        print(f"| {SYM[c['id'] - 1]} {c['name']} | {c['v10']} | {c['v22']} | {c['rule']} | {c['status']} |")
    print(f"\n최종: {res['judgment']['final']}")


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
                m5[k] = C2.load_m5_strict(v)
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
    res = ctx_compare(folders, m5 or None)
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
