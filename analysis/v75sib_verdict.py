"""analysis/v75sib_verdict.py : compare_v75sib (kanban t_d520dce4) 판정. 표준 라이브러리 + analysis/sibling_check.py·v71late_verdict.py. 결과를 보기 전에 커밋한다(사전 등록).

질문: v75_nog_sibling 프롬프트 1줄(고친 뒤 같은 패키지에서 `git grep -n` 1회, 같은 패턴이 있으면 같게 고치기)이 정답 소스 파일 안의 형제 위치 cov 를 올리는가.
입력(--new-raw, --new-grades): pull 한 compare 폴더(records.jsonl, <bundle>/runs/<NN>_<iid>/{patches,traces,logs}) + V4 로컬 채점 jsonl(analysis/v71late_grade.py, 행마다 run_index).
실행: 대조 rich_3718 1회 + 5과제(rich_3052, rich_3675, fastapi_14986, rich_3535, rich_3480) x 3바퀴 = 16실행. 지표는 5과제 x 3 = 핵심 15실행(CORE)으로 낸다. 대조는 INVALID 확인에만 쓴다.

기준 실행(BASE): results/indeprepro/summary_runs.json 의 같은 5과제 기존 실행 중 번들이 v10_temp10 또는 v36_nograph 인 것. **다른 세션·다른 GPU 실행이다**(같은 실행 조건이 아님; 출력에 적는다).
  v36_nograph = v75 에서 프롬프트 1줄만 뺀 번들, v10_temp10 = 그래프 도구 3개 선언만 다른 번들. 다른 번들(v9·v20~v28·v58·v67·v68·v71 …)은 쓰지 않는다.

지표(실행마다):
  cov  : sibling_check.analyze(정답 패치, 에이전트 최종 패치).cov. 정답 소스 파일(.py, tests·docs 제외)을 하나 이상 고친(landed) 실행만 센다. v75 중앙값과 BASE 중앙값(풀링)을 낸다. Δ = v75 - BASE.
  C    : 조작 확인. 첫 소스 편집(edit_file 또는 write_file, 인자 filepath 가 소스 .py, 관측 status 가 error 가 아님) **뒤에** run_command 의 명령에 단어 `grep`(git grep 포함)이 있고,
         그 명령에서 뽑은 식별자(4자 이상 [A-Za-z_]\\w*, 키워드·내장 제외)가 에이전트 최종 패치의 소스 변경 줄(+/-)에서 뽑은 식별자와 하나라도 겹치는 실행의 비율. 분모 = CORE 15실행 전부(편집이 없거나 패치가 비면 불충족).
         (참고: 분모를 소스 편집이 있는 실행으로 한 값도 같이 출력한다. 판정에는 쓰지 않는다.) run_command 로 한 sed -i 편집은 첫 편집으로 세지 않는다(한계).
  해결 : V4 Docker 채점(--new-grades). 채점 행이 없으면 미해결. 해결 수는 판정에 쓰지 않는다(검정력 없음, 참고용).
  시간 : 실행의 trace 마지막 extra.elapsed_s(에이전트 시간, 초). 비 = v75 평균 / (v75 실행마다 같은 과제 BASE 평균을 붙인 평균). 보고만 하고 > 1.10 이면 경고 문구를 붙인다.
  하네스 오류 : v71late_verdict.harness_error 와 같은 정의("completed execution without calling submit_patch" 는 뺀다, v73fx_verdict 와 같음).
사전 등록 판정(순서대로, 먼저 맞는 것):
  INVALID : 대조 rich_3718 미해결(채점 행 없음 포함) 또는 하네스 오류 > 0 → "INVALID"
  미검증  : v75 landed 실행 < 5 또는 BASE landed 실행 < 5 (사전 등록 때 정하지 않은 상태를 막는 보조 규칙: 중앙값 비교가 의미 없다) → "미검증"
  DISCARD : C < 50% → "지시 무시 → DISCARD"
  MECH PASS : Δ >= +0.20 ;  보류 : 0 < Δ < 0.20 ;  MECH FAIL : Δ <= 0
쓰임: MECH PASS → v75 를 11/27 시리즈 후보로 올린다. 그 밖 → 이 기법을 닫는다.
"""
import argparse
import json
import os
import re
import shlex
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sibling_check import analyze, ids_of, is_src, src_hunks  # noqa: E402
from v71late_verdict import harness_error, read_jsonl  # noqa: E402

CONTROL = "rich_3718"
CORE_TASKS = ["rich_3052", "rich_3675", "fastapi_14986", "rich_3535", "rich_3480"]
BASE_BUNDLES = ("v10_temp10", "v36_nograph")
C_MIN = 0.50
DELTA_PASS = 0.20
MIN_LANDED = 5
TIME_WARN = 1.10
NO_SUBMIT_ERR = "without calling submit_patch"
GREP_RE = re.compile(r"(^|[\s;&|(])grep(\s|$)")   # `grep` 단어(git grep 포함: 앞 단어가 git 이어도 grep 이 단어로 있다)
EDIT_FUNCS = ("edit_file", "write_file")


def load_gold(tasks_path=None):
    p = tasks_path or os.path.join(ROOT, "data", "raw", "tasks.jsonl")
    out = {}
    for line in open(p, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            out[r["instance_id"]] = r["patch"]
    return out


def _read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def _obs_error(obs):
    c = (obs or {}).get("content") if isinstance(obs, dict) else None
    c = c if isinstance(c, str) else json.dumps(c or "", ensure_ascii=False)
    return '"status": "error"' in c


def agent_ids_of_patch(patch_txt):
    """에이전트 최종 패치의 소스 변경 줄(+/-)에서 뽑은 식별자 집합."""
    return ids_of([ln for hs in src_hunks(patch_txt).values() for h in hs for ln in h["changed_lines"]])


def first_src_edit_index(steps):
    """첫 소스 편집 step 인덱스(없으면 None). edit_file/write_file + filepath 가 소스 .py + 관측이 error 아님."""
    for i, s in enumerate(steps):
        for tc in s.get("tool_calls") or []:
            a = tc.get("arguments") or {}
            fp = a.get("filepath") if isinstance(a, dict) else None
            if tc.get("function_name") in EDIT_FUNCS and isinstance(fp, str) and is_src(fp.lstrip("./")) and not _obs_error(s.get("observation")):
                return i
    return None


def grep_after_edit(trace, patch_txt):
    """-> dict(edited, grep_after, hit). hit = 첫 편집 뒤 grep 명령의 식별자가 에이전트 패치 변경 줄 식별자와 겹침."""
    steps = trace.get("steps", [])
    k = first_src_edit_index(steps)
    ids = agent_ids_of_patch(patch_txt)
    out = {"edited": k is not None, "grep_after": False, "hit": False, "n_ids": len(ids)}
    if k is None:
        return out
    for s in steps[k + 1:]:
        for tc in s.get("tool_calls") or []:
            if tc.get("function_name") != "run_command":
                continue
            a = tc.get("arguments") or {}
            cmd = a.get("command") if isinstance(a, dict) else None
            if isinstance(cmd, str) and GREP_RE.search(cmd):
                out["grep_after"] = True
                if ids_of(grep_patterns(cmd)) & ids:
                    out["hit"] = True
    return out


_OPT_ARG = {"-m", "-A", "-B", "-C", "-f", "--max-count", "--include", "--exclude", "--exclude-dir", "--include-dir", "--max-depth"}


def grep_patterns(cmd):
    """명령에서 grep 의 검색어(패턴)만 뽑는다(경로·옵션 제외): -e/--regexp 의 인자 또는 첫 위치 인자. 파이프·; · && 로 나뉜 각 grep 마다."""
    pats = []
    for seg in re.split(r"[;&|]+", cmd):
        try:
            toks = shlex.split(seg)
        except ValueError:
            toks = seg.split()
        if "grep" not in toks:
            continue
        j = toks.index("grep") + 1
        got = False   # 이 grep 에서 패턴을 읽었는지(-e 를 썼으면 위치 인자는 파일이다)
        while j < len(toks):
            t = toks[j]
            if t in ("-e", "--regexp"):
                if j + 1 < len(toks):
                    pats.append(toks[j + 1])
                    got = True
                j += 2
                continue
            if t == "--":
                if not got and j + 1 < len(toks):   # `grep -- PAT file` 의 PAT. (`git grep PAT -- 경로` 는 이미 PAT 를 읽은 뒤라 무시)
                    pats.append(toks[j + 1])
                break
            if t.startswith("-"):
                j += 2 if t in _OPT_ARG else 1
                continue
            if not got:
                pats.append(t)
            break
    return pats


def trace_wall(trace):
    el = [(s.get("extra") or {}).get("elapsed_s") for s in trace.get("steps", [])]
    el = [x for x in el if isinstance(x, (int, float))]
    return float(el[-1]) if el else None


def cov_of(gold_txt, patch_txt):
    """landed 실행이면 cov, 아니면 None."""
    if not patch_txt.strip():
        return None
    an = analyze(gold_txt, patch_txt)
    return an["cov"] if an["landed"] and an["cov"] is not None else None


def summarize_new(raw_dir, grades_path, gold, core=CORE_TASKS):
    recs = [r for r in read_jsonl(os.path.join(raw_dir, "records.jsonl")) if r.get("status") != "skipped_time_guard"]
    for r in recs:
        r.setdefault("run_index", r.get("order_index"))
    recs.sort(key=lambda r: r["run_index"])
    bundle = recs[0]["bundle"] if recs else ""
    bdir = os.path.join(raw_dir, bundle)
    grades = {int(g["run_index"]): g for g in read_jsonl(grades_path)} if grades_path and os.path.exists(grades_path) else {}
    rows, herr = [], []
    for r in recs:
        i, iid = int(r["run_index"]), r["instance_id"]
        rd = os.path.join(bdir, "runs", f"{i:02d}_{iid}")
        ptxt = _read(os.path.join(rd, "patches", f"{iid}.patch"))
        tp = os.path.join(rd, "traces", f"trace_{iid}.json")
        tr = json.load(open(tp, encoding="utf-8")) if os.path.exists(tp) else {"steps": []}
        he = [w for w in harness_error(r, bdir) if not (w.startswith("error=") and NO_SUBMIT_ERR in w)]
        if he:
            herr.append((i, iid, he))
        g = grades.get(i)
        c = grep_after_edit(tr, ptxt)
        rows.append({"run_index": i, "iid": iid, "core": iid in core, "resolved": bool(g and g.get("resolved") and not g.get("harness_error")), "graded": g is not None,
                     "cov": cov_of(gold[iid], ptxt) if iid in gold else None, "wall": trace_wall(tr) if tr["steps"] else r.get("agent_wall_s"),
                     "has_trace": bool(tr["steps"]), "empty_patch": not ptxt.strip(), **c})
    return {"bundle": bundle, "rows": rows, "harness_errors": herr, "missing_grades": [x["run_index"] for x in rows if not x["graded"]],
            "control_resolved": any(x["iid"] == CONTROL for x in rows) and all(x["resolved"] for x in rows if x["iid"] == CONTROL),
            "control_n": sum(1 for x in rows if x["iid"] == CONTROL)}


def load_base(gold, runs=None, tasks=CORE_TASKS):
    """BASE 실행(results/indeprepro/summary_runs.json 의 list_runs: 같은 과제, 번들 v10_temp10·v36_nograph). runs 를 주면 그것을 쓴다(시험용)."""
    if runs is None:
        import indeprepro as I
        runs = I.list_runs()
    out = []
    for r in runs:
        if r["iid"] not in tasks or r.get("bundle") not in BASE_BUNDLES:
            continue
        ptxt = _read(r["patch"])
        try:
            tr = json.load(open(r["trace"], encoding="utf-8"))
        except (OSError, ValueError):
            tr = {"steps": []}
        out.append({"source": r["source"], "bundle": r["bundle"], "iid": r["iid"], "resolved": bool(r["resolved"]), "cov": cov_of(gold[r["iid"]], ptxt),
                    "wall": trace_wall(tr) if tr["steps"] else None})
    return out


def _med(v):
    return statistics.median(v) if v else None


def _mean(v):
    return statistics.mean(v) if v else None


def metrics(new, base):
    core = [x for x in new["rows"] if x["core"]]
    n = len(core)
    c_hit = sum(1 for x in core if x["hit"])
    edited = [x for x in core if x["edited"]]
    cov_new = [x["cov"] for x in core if x["cov"] is not None]
    cov_base = [x["cov"] for x in base if x["cov"] is not None]
    mn, mb = _med(cov_new), _med(cov_base)
    # 시간 비: v75 실행마다 같은 과제 BASE 평균을 붙인다.
    bt = {}
    for b in base:
        if b["wall"] is not None:
            bt.setdefault(b["iid"], []).append(b["wall"])
    pairs = [(x["wall"], _mean(bt[x["iid"]])) for x in core if x["wall"] is not None and x["iid"] in bt]
    tr = (_mean([p[0] for p in pairs]) / _mean([p[1] for p in pairs])) if pairs else None
    per = {}
    for t in CORE_TASKS:
        nr = [x for x in core if x["iid"] == t]
        br = [b for b in base if b["iid"] == t]
        per[t] = {"new_resolved": sum(x["resolved"] for x in nr), "new_n": len(nr), "new_cov_med": _med([x["cov"] for x in nr if x["cov"] is not None]), "new_landed": sum(1 for x in nr if x["cov"] is not None),
                  "base_resolved": sum(b["resolved"] for b in br), "base_n": len(br), "base_cov_med": _med([b["cov"] for b in br if b["cov"] is not None]),
                  "base_landed": sum(1 for b in br if b["cov"] is not None),
                  "new_wall_mean": _mean([x["wall"] for x in nr if x["wall"] is not None]), "base_wall_mean": _mean(bt.get(t, []))}
    return {"n_core": n, "n_edited": len(edited), "c_hit": c_hit, "C": (c_hit / n) if n else None, "C_edited_denominator": (sum(1 for x in edited if x["hit"]) / len(edited)) if edited else None,
            "n_grep_after": sum(1 for x in core if x["grep_after"]), "cov_new_med": mn, "cov_base_med": mb, "n_landed_new": len(cov_new), "n_landed_base": len(cov_base),
            "delta": (mn - mb) if mn is not None and mb is not None else None, "resolved_new": sum(x["resolved"] for x in core), "resolved_base": sum(b["resolved"] for b in base), "n_base": len(base),
            "time_ratio": tr, "time_new_mean": _mean([p[0] for p in pairs]), "time_base_mean": _mean([p[1] for p in pairs]), "per_task": per}


def decide(new, m):
    if (not new["control_resolved"]) or new["harness_errors"]:
        return "INVALID"
    if m["n_landed_new"] < MIN_LANDED or m["n_landed_base"] < MIN_LANDED or m["delta"] is None:
        return "미검증"
    if m["C"] is None or m["C"] < C_MIN:
        return "지시 무시 → DISCARD"
    if m["delta"] >= DELTA_PASS - 1e-9:
        return "MECH PASS"
    if m["delta"] > 0:
        return "보류"
    return "MECH FAIL"


def _f(v, p=3):
    return "-" if v is None else (f"{v:.{p}f}" if isinstance(v, float) else str(v))


def report(new, m, final):
    o = [f"판정: {final}",
         "기준 실행(BASE)은 results/indeprepro/summary_runs.json 의 같은 5과제 기존 실행(번들 v10_temp10·v36_nograph)이다. 다른 세션·다른 GPU 실행이라 같은 조건 비교가 아니다.",
         f"  INVALID 사유: 대조 해결={new['control_resolved']}(대조 실행 {new['control_n']}) / 하네스 오류 {len(new['harness_errors'])} {new['harness_errors']}",
         f"  C(조작 확인) = {m['c_hit']}/{m['n_core']} = {_f(m['C'])} (기준 >= {C_MIN}; 첫 소스 편집 뒤 grep 명령이 있는 실행 {m['n_grep_after']}/{m['n_core']}, 소스 편집 있는 실행 {m['n_edited']}; 분모를 편집 있는 실행으로 한 참고값 {_f(m['C_edited_denominator'])})",
         f"  cov 중앙값(landed 실행만): v75 {_f(m['cov_new_med'])} (n={m['n_landed_new']}) vs BASE {_f(m['cov_base_med'])} (n={m['n_landed_base']}); Δ = {_f(m['delta'])} (PASS >= +{DELTA_PASS:.2f}, 보류 0<Δ<{DELTA_PASS:.2f}, FAIL Δ<=0; 최소 landed {MIN_LANDED})",
         f"  해결(참고용, 판정에 쓰지 않음): v75 {m['resolved_new']}/{m['n_core']} vs BASE {m['resolved_base']}/{m['n_base']}",
         f"  평균 에이전트 시간 비(v75 ÷ 같은 과제 BASE): {_f(m['time_ratio'], 3)} (v75 {_f(m['time_new_mean'], 1)}s / BASE {_f(m['time_base_mean'], 1)}s)"
         + ("  ⚠ 경고: > 1.10 (런타임 관문 초과)" if m["time_ratio"] is not None and m["time_ratio"] > TIME_WARN else ""),
         "", "과제별 (해결 v75 | BASE, cov 중앙값 v75 | BASE (landed 수), 평균 시간 v75 | BASE)"]
    for t, p in m["per_task"].items():
        o.append(f"  {t:14s} 해결 {p['new_resolved']}/{p['new_n']} | {p['base_resolved']}/{p['base_n']}   cov {_f(p['new_cov_med'])} ({p['new_landed']}) | {_f(p['base_cov_med'])} ({p['base_landed']})   시간 {_f(p['new_wall_mean'], 1)} | {_f(p['base_wall_mean'], 1)}")
    o += ["", f"채점 행 없음 {new['missing_grades']}", "", "실행별(v75): run_index iid resolved cov edited grep_after hit wall_s empty_patch"]
    for x in new["rows"]:
        o.append(f"  {x['run_index']:2d} {x['iid']:14s} {int(x['resolved'])} {_f(x['cov'])} {int(x['edited'])} {int(x['grep_after'])} {int(x['hit'])} {_f(x['wall'], 1)} {int(x['empty_patch'])}")
    return "\n".join(o)


def run(new_raw, new_grades, tasks_path=None, base_runs=None):
    gold = load_gold(tasks_path)
    new = summarize_new(new_raw, new_grades, gold)
    base = load_base(gold, base_runs)
    m = metrics(new, base)
    return new, base, m, decide(new, m)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-raw", required=True)
    ap.add_argument("--new-grades", required=True)
    ap.add_argument("--out", default=None, help="판정 json 경로(기본: new-grades 와 같은 폴더의 v75sib_verdict.json)")
    a = ap.parse_args()
    new, base, m, final = run(a.new_raw, a.new_grades)
    print(report(new, m, final))
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.new_grades)), "v75sib_verdict.json")
    json.dump({"final": final, "metrics": m, "new": new, "base": base}, open(out, "w"), ensure_ascii=False, indent=1, default=str)
