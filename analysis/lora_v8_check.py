#!/usr/bin/env python3
"""analysis/lora_v8_check.py — LoRA v8 사전 확인 (kanban t_582015dc). CPU만. GPU·TPU·제출·업로드 0.

물음: v78(LoRA v7 어댑터)은 편집 전에 더 오래 탐색했나, 그리고 학습 데이터(v7)의 풀이 기록이 우리 예산(28회·8분)보다 긴가?
이 스크립트는 **숫자만** 낸다. G1~G3 판정은 reviewer가 한다(문턱은 카드 본문에 고정, 여기서 바꾸지 않는다).

지표(D·B·A·N 모두 같은 함수 `traj_metrics` / `ended_by` 를 쓴다)
  calls_total        도구 호출 수 전체(submit_patch·get_status 포함, 예산 초과로 거절된 호출·인자 검증 실패 호출 포함)
  calls_submit / calls_get_status / calls_rejected(BudgetExceeded) / calls_invalid(인자 검증 실패, 도구 미실행)  따로 센 값
  calls_counted      = calls_total - submit - get_status - rejected - invalid  (하네스가 예산에 세는 호출. 하네스 records.tool_calls 와 대조)
  calls_before_edit_counted  (보충) 첫 성공 편집 앞의 '예산에 세는' 호출 수
  calls_before_edit  첫 *성공* edit_file 또는 write_file 앞의 호출 수(편집 호출 자신은 세지 않는다). 편집 없음 -> None
  calls_before_edit_file  (보충) 첫 성공 edit_file 앞의 호출 수. write_file(재현 스크립트 등)은 편집으로 보지 않는다. 판정 문턱에는 안 쓴다.
  ended_by           submit / 도구 상한 / 시간 / 기타
성공 = 관측 JSON 의 status == "ok". 호출은 있는데 관측이 없거나(마지막 호출이 잘림) 파싱 불가면 성공 아님.

입력(모두 읽기 전용)
  D  data/lora_v3_kit/lora_external_B.part*.jsonl (교사 593 = analysis/lora_v7/instances_train.txt) · data/lora_v3_kit/lora_native_resolved.jsonl (native 103)
     편집 단계 672 = analysis/lora_v7/trained_steps.tsv (uid, k=호출 순번 0부터)
  B/A data/v4full_v78_gpu/k{1,2}/harness_records.jsonl + harness/{base,v78}/traces/trace_<id>.json (base 팔 = v10)
  N  data/compare_*_gpu/compare/{records.jsonl, v10_temp10/traces/} 중 V4 과제(과거 v10 GPU 실행). results/*_local 은 GPU 실행이 아니라 제외.
  채점 results/v4full_v78/v4_grade_{base,v78}.jsonl (로컬 Docker 채점; Kaggle resolved 는 쓰지 않는다)
출력  results/lora_v8_check/{per_traj_D.jsonl, per_task_AB.jsonl, noise_N.jsonl, summary.txt}  (재실행하면 byte 동일)
사용  python3 analysis/lora_v8_check.py          # 단위 시험 후 전체 계산
      python3 analysis/lora_v8_check.py --selftest   # 단위 시험만 (pytest analysis/lora_v8_check.py 도 됨)
"""
import glob
import json
import math
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "results", "lora_v8_check")
EDIT_TOOLS = ("edit_file", "write_file")
UNBUDGETED = ("submit_patch", "get_status")
BUDGET = 28                      # 카드: 도구 28회·8분
E_SUBMIT, E_TOOL, E_TIME, E_OTHER = "submit", "도구 상한", "시간", "기타"


# ------------------------------------------------------------------------------------------------ 지표 함수 (D·B·A·N 공통)
# call = (name, ok, rejected, invalid)   ok: True/False/None(관측 없음·파싱 불가)   rejected: BudgetExceeded 로 거절됨
#        invalid: 도구 인자 검증 실패(`Invoking `edit_file()` failed ...`, 도구가 실행되지 않음; 하네스 예산에는 안 세인다)
def traj_metrics(calls):
    total = len(calls)
    n_sub = sum(1 for c in calls if c[0] == "submit_patch")
    n_gs = sum(1 for c in calls if c[0] == "get_status")
    n_rej = sum(1 for c in calls if c[2])
    n_inv = sum(1 for c in calls if c[3])
    before_edit = before_edit_file = before_edit_counted = None
    counted_so_far = 0
    for i, (name, ok, _rej, _inv) in enumerate(calls):
        if ok is True and name in EDIT_TOOLS and before_edit is None:
            before_edit, before_edit_counted = i, counted_so_far
        if ok is True and name == "edit_file" and before_edit_file is None:
            before_edit_file = i
        if name not in UNBUDGETED and not _rej and not _inv:
            counted_so_far += 1
    return {"calls_total": total, "calls_submit": n_sub, "calls_get_status": n_gs, "calls_rejected": n_rej, "calls_invalid": n_inv,
            "calls_counted": total - n_sub - n_gs - n_rej - n_inv, "calls_before_edit": before_edit, "calls_before_edit_file": before_edit_file,
            "calls_before_edit_counted": before_edit_counted}


def ended_by(calls, budget_hit=None, status=None):
    """도구 상한(budget_hit==tool) > 시간(budget_hit==time) > 13분 컷 등 하네스 컷(기타) > submit_patch 성공 > 기타.
    V78 실행에서 budget_hit==tool 인 78건은 모두 상한 뒤에 submit_patch 가 성공했다(submit 은 예산 밖이라서). 그래서 도구 상한을 먼저 본다."""
    if budget_hit == "tool":
        return E_TOOL
    if budget_hit == "time":
        return E_TIME
    if status and status != "done":
        return E_OTHER
    if any(c[0] == "submit_patch" and c[1] is True for c in calls):
        return E_SUBMIT
    return E_OTHER


def _obs_flags(content):
    """관측 문자열 -> (ok, rejected, invalid)."""
    try:
        j = json.loads(content) if isinstance(content, str) else content
    except ValueError:
        return None, False, False
    if not isinstance(j, dict):
        return None, False, False
    invalid = "status" not in j and isinstance(j.get("error"), str) and j["error"].startswith("Invoking `")
    return j.get("status") == "ok", j.get("error_type") == "BudgetExceeded", invalid


# ------------------------------------------------------------------------------------------------ 통계
def pctl(xs, q):
    """선형 보간 백분위(numpy 기본과 같음)."""
    s = sorted(xs)
    if not s:
        return None
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def dist(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "median": pctl(xs, .5), "mean": round(sum(xs) / len(xs), 3), "p75": pctl(xs, .75), "p90": pctl(xs, .9), "max": max(xs)}


def fmt_dist(d):
    if not d.get("n"):
        return "n=0"
    return f"n={d['n']} 중앙값 {d['median']:g} 평균 {d['mean']:.2f} p75 {d['p75']:g} p90 {d['p90']:g} 최대 {d['max']:g}"


def binom_tail(k, n):
    """P(X >= k), X ~ Bin(n, 0.5) (정확 계산)."""
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def paired(rows, key, a, b):
    """같은 과제 짝. diff = b - a. '늘어남' = b > a. 단측 부호검정 p = P(늘어난 수 >= 관측 | 같은 값 제외 n, 0.5)."""
    ups = downs = ties = 0
    for r in rows:
        x, y = r[a].get(key), r[b].get(key)
        if x is None or y is None:
            continue
        ups += y > x
        downs += y < x
        ties += y == x
    n = ups + downs
    return {"pairs": ups + downs + ties, "up": ups, "down": downs, "same": ties,
            "p_one_sided_up": round(binom_tail(ups, n), 4), "p_one_sided_down": round(binom_tail(downs, n), 4),
            "p_two_sided": round(min(1.0, 2 * binom_tail(max(ups, downs), n)), 4)}


def fmt_pair(d):
    return (f"짝 {d['pairs']} | 늘어남 {d['up']} 줄어듦 {d['down']} 같음 {d['same']} | 단측 p(늘어난 쪽) {d['p_one_sided_up']:.4f}"
            f" (줄어든 쪽 {d['p_one_sided_down']:.4f}, 양측 {d['p_two_sided']:.4f})")


# ------------------------------------------------------------------------------------------------ 단위 시험 (손으로 만든 궤적 3개 + 경계)
def _c(name, ok=True, rej=False, inv=False):
    return (name, ok, rej, inv)


def test_traj_metrics_no_edit():
    calls = [_c("read_file"), _c("run_command"), _c("run_command", False), _c("submit_patch")]
    m = traj_metrics(calls)
    assert m["calls_total"] == 4 and m["calls_submit"] == 1 and m["calls_counted"] == 3 and m["calls_invalid"] == 0
    assert m["calls_before_edit"] is None and m["calls_before_edit_file"] is None
    assert ended_by(calls, "none", "done") == E_SUBMIT


def test_traj_metrics_first_call_is_edit():
    calls = [_c("edit_file"), _c("run_command"), _c("submit_patch")]
    m = traj_metrics(calls)
    assert m["calls_before_edit"] == 0 and m["calls_before_edit_file"] == 0 and m["calls_total"] == 3
    assert ended_by(calls, "none", "done") == E_SUBMIT


def test_traj_metrics_limit_ended():
    # 읽기 27회 -> 실패한 edit(오류) 1회 -> 상한 뒤 거절된 edit 2회 -> get_status -> submit  (합 32, 하네스가 세는 것 28)
    calls = [_c("read_file")] * 27 + [_c("edit_file", False)] + [_c("edit_file", False, True)] * 2 + [_c("get_status"), _c("submit_patch")]
    m = traj_metrics(calls)
    assert m["calls_total"] == 32 and m["calls_rejected"] == 2 and m["calls_get_status"] == 1 and m["calls_submit"] == 1
    assert m["calls_counted"] == 28                                   # 하네스가 세는 28 = 읽기 27 + 실패한 edit 1
    assert m["calls_before_edit"] is None                             # 성공한 편집이 없다
    assert ended_by(calls, "tool", "done") == E_TOOL                  # 상한 뒤에 submit 이 있어도 도구 상한
    calls2 = [_c("read_file"), _c("write_file", False), _c("write_file"), _c("edit_file")]
    m2 = traj_metrics(calls2)
    assert m2["calls_before_edit"] == 2 and m2["calls_before_edit_file"] == 3   # 실패한 write 는 편집이 아니다; write 는 edit_file 지표에선 무시
    assert ended_by(calls2, "time", "done") == E_TIME and ended_by(calls2, "none", "cut_by_task_wall_cap") == E_OTHER


def test_invalid_args_calls():
    # 인자 검증 실패(도구 미실행) 호출은 calls_total 에는 들어가고 예산 계상(calls_counted)에서는 빠진다. 실패한 호출이라 편집이 아니다.
    calls = [_c("read_file"), _c("edit_file", None, False, True), _c("edit_file", None, False, True), _c("edit_file")]
    m = traj_metrics(calls)
    assert m["calls_total"] == 4 and m["calls_invalid"] == 2 and m["calls_counted"] == 2
    assert m["calls_before_edit"] == 3 and m["calls_before_edit_counted"] == 1
    assert _obs_flags('{"error": "Invoking `edit_file()` failed as the following mandatory input parameters are not present"}') == (False, False, True)
    assert _obs_flags('{"status": "error", "error_type": "BudgetExceeded"}') == (False, True, False)
    assert _obs_flags('{"status": "ok", "stdout": ""}') == (True, False, False)
    assert _obs_flags("not json") == (None, False, False)


def test_stats():
    assert pctl([1, 2, 3, 4], .5) == 2.5 and pctl([1, 2, 3, 4, 5], .9) == 4.6
    assert abs(binom_tail(8, 10) - 56 / 1024) < 1e-12
    r = paired([{"a": {"k": 1}, "b": {"k": 2}}, {"a": {"k": 3}, "b": {"k": 3}}, {"a": {"k": None}, "b": {"k": 2}}], "k", "a", "b")
    assert (r["pairs"], r["up"], r["down"], r["same"]) == (2, 1, 0, 1)


def selftest():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    return sorted(n for n in globals() if n.startswith("test_"))


# ------------------------------------------------------------------------------------------------ 로더
def rel(p):
    return os.path.relpath(p, ROOT)


def jl(path):
    return [json.loads(ln) for ln in open(path, encoding="utf-8") if ln.strip()]


def calls_from_kit_messages(msgs):
    """키트 B 의 messages (system, user, (assistant call, tool result)* ) -> calls. assistant 하나에 호출 하나(검증)."""
    out = []
    for k, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        tcs = m.get("tool_calls") or []
        assert len(tcs) == 1, "B: assistant 하나에 호출 하나여야 한다"
        res = msgs[k + 1] if k + 1 < len(msgs) and msgs[k + 1]["role"] == "tool" else None
        ok, rej, inv = _obs_flags(res["content"]) if res else (None, False, False)
        out.append((tcs[0]["function"]["name"], ok, rej, inv))
    return out


def calls_from_native(rec):
    """native: main 요청(첫 메시지가 system) 순서대로, 응답의 tool_calls + 다음 main 요청 마지막 tool 메시지가 결과(src/lora_v3/kit_build.py conv_from_native 와 같은 연결)."""
    main = [e for e in rec["sft_examples"] if e["request"]["messages"] and e["request"]["messages"][0]["role"] == "system"]
    out = []
    for i, e in enumerate(main):
        for tc in e["response_message"].get("tool_calls") or []:
            ok, rej, inv = None, False, False
            if i + 1 < len(main):
                nxt = main[i + 1]["request"]["messages"][-1]
                if nxt["role"] == "tool" and nxt["tool_call_id"] == tc["id"]:
                    ok, rej, inv = _obs_flags(nxt["content"])
            out.append((tc["function"]["name"], ok, rej, inv))
    return out, len(rec["sft_examples"]) - len(main)


def calls_from_trace(path):
    """ATIF 트레이스 -> calls. 한 step 에 호출이 여럿이면(전체 중 1건) 관측은 첫 호출에만 붙이고 나머지는 ok=None."""
    d = json.load(open(path, encoding="utf-8"))
    out, multi = [], 0
    for s in d["steps"]:
        if s.get("source") != "agent":
            continue
        tcs = s.get("tool_calls") or []
        if len(tcs) > 1:
            multi += 1
        ob = s.get("observation")
        for j, tc in enumerate(tcs):
            ok, rej, inv = (_obs_flags(ob.get("content")) if (ob and j == 0) else (None, False, False))
            out.append((tc["function_name"], ok, rej, inv))
    return out, multi


def load_trained_steps():
    n = Counter()
    for ln in open(os.path.join(ROOT, "analysis/lora_v7/trained_steps.tsv"), encoding="utf-8"):
        if ln.strip():
            n[ln.split("\t")[0]] += 1
    return n


def build_D():
    rows = []
    trained = load_trained_steps()
    ids = [ln.split("\t")[0] for ln in open(os.path.join(ROOT, "analysis/lora_v7/instances_train.txt"), encoding="utf-8") if ln.strip()]
    kit = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data/lora_v3_kit/lora_external_B.part*.jsonl"))):
        for r in jl(f):
            kit[r["instance"]] = (r, os.path.basename(f))
    for uid in sorted(ids):
        r, fname = kit[uid]
        calls = calls_from_kit_messages(r["messages"])
        m = traj_metrics(calls)
        assert m["calls_counted"] == int(r["tool_calls"]), (uid, m["calls_counted"], r["tool_calls"])   # 키트 자체의 tool_calls 필드와 일치
        rows.append({"group": "teacher", "uid": uid, "source_file": "data/lora_v3_kit/" + fname, "ended_by": ended_by(calls, None, "done"),
                     "n_edit_steps_trained": trained.get(uid, 0), "in_train_windows": True, **m})
    assert sum(trained.values()) == 672 and set(trained) <= set(ids)
    train_ids = {ln.split("\t")[0] for ln in open(os.path.join(ROOT, "analysis/lora_v4/instances_train.txt"), encoding="utf-8") if ln.strip()}
    for r in jl(os.path.join(ROOT, "data/lora_v3_kit/lora_native_resolved.jsonl")):
        uid = f"{r['task_id']}#{r['id'][:8]}"
        calls, n_comp = calls_from_native(r)
        m = traj_metrics(calls)
        assert m["calls_total"] == int(r["tool_calls"]) and m["calls_total"] - m["calls_submit"] - m["calls_get_status"] == int(r["counted_actions"]), (uid, m, r["tool_calls"], r["counted_actions"])   # 키트의 counted_actions 는 인자 검증 실패 호출도 센다
        rows.append({"group": "native", "uid": uid, "source_file": "data/lora_v3_kit/lora_native_resolved.jsonl", "ended_by": ended_by(calls, None, "done"),
                     "n_edit_steps_trained": 0, "n_compaction_turns": n_comp, "in_train_windows": uid in train_ids, **m})
    return rows


def load_arm(kernels_dir, kernels, bundle):
    """하네스 records + 트레이스 -> {instance_id: row}."""
    out = {}
    for k in kernels:
        for r in jl(os.path.join(kernels_dir, k, "harness_records.jsonl")):
            if r["bundle"] != bundle:
                continue
            out[r["instance_id"]] = (r, os.path.join(kernels_dir, k, "harness", bundle, "traces", f"trace_{r['instance_id']}.json"), k)
    return out


def arm_row(rec, tpath, kern=None):
    row = {"ended_detail": f"budget_hit={rec['budget_hit']} status={rec['status']}", "record_tool_calls": rec["tool_calls"], "agent_wall_s": rec["agent_wall_s"],
           "trace_path": rel(tpath), "trace_missing": not os.path.exists(tpath)}
    if kern:
        row["kernel"] = kern
    if row["trace_missing"]:
        row.update({"calls_total": None, "calls_submit": None, "calls_get_status": None, "calls_rejected": None, "calls_invalid": None, "calls_counted": None,
                    "calls_before_edit": None, "calls_before_edit_file": None, "calls_before_edit_counted": None, "ended_by": ended_by([], rec["budget_hit"], rec["status"]), "multi_call_steps": 0})
        return row
    calls, multi = calls_from_trace(tpath)
    row.update(traj_metrics(calls))
    row["ended_by"] = ended_by(calls, rec["budget_hit"], rec["status"])
    row["multi_call_steps"] = multi
    return row


def load_grades():
    g = {}
    for arm in ("base", "v78"):
        g[arm] = {r["instance_id"]: bool(r["resolved"]) for r in jl(os.path.join(ROOT, f"results/v4full_v78/v4_grade_{arm}.jsonl")) if not r.get("harness_error")}
    return g


def build_AB():
    d = os.path.join(ROOT, "data/v4full_v78_gpu")
    base, v78 = load_arm(d, ("k1", "k2"), "base"), load_arm(d, ("k1", "k2"), "v78")
    v4 = [ln.strip() for ln in open(os.path.join(ROOT, "data/valset/valset_v4.txt"), encoding="utf-8") if ln.strip()]
    assert len(v4) == 108 and set(base) == set(v4) == set(v78)
    grades = load_grades()      # 채점 행이 없는 과제 = 빈 패치(미해결)
    rows = []
    for iid in sorted(v4):
        rec_b, tp_b, kb = base[iid]
        rec_v, tp_v, kv = v78[iid]
        b, v = arm_row(rec_b, tp_b, kb), arm_row(rec_v, tp_v, kv)
        b["resolved_local"] = grades["base"].get(iid, False)
        v["resolved_local"] = grades["v78"].get(iid, False)
        rows.append({"instance_id": iid, "repo": rec_b["repo"], "base": b, "v78": v})
    return rows


def build_N(ab_rows):
    base = {r["instance_id"]: r["base"] for r in ab_rows}
    rows = []
    for rec_path in sorted(glob.glob(os.path.join(ROOT, "data/compare_*_gpu/compare/records.jsonl"))):
        run = os.path.basename(os.path.dirname(os.path.dirname(rec_path)))        # compare_v28_gpu
        for rec in jl(rec_path):
            if rec["bundle"] != "v10_temp10" or rec["instance_id"] not in base:
                continue
            tp = os.path.join(os.path.dirname(rec_path), "v10_temp10", "traces", f"trace_{rec['instance_id']}.json")
            rows.append({"run": run, "instance_id": rec["instance_id"], "past_v10": arm_row(rec, tp), "base": base[rec["instance_id"]]})
    rows.sort(key=lambda r: (r["run"], r["instance_id"]))
    return rows


# ------------------------------------------------------------------------------------------------ 보고
def jdump(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def med(xs):
    xs = [x for x in xs if x is not None]
    return pctl(xs, .5) if xs else None


def summarize(D, AB, N, tests):
    L = []
    P = L.append
    P("LoRA v8 사전 확인 — 학습 데이터 길이 vs 실제 탐색 (카드 t_582015dc, CPU만; 숫자만 보고, G1~G3 판정은 reviewer)")
    P(f"단위 시험 통과: {', '.join(tests)}")
    P("지표(판정 문턱에 쓰는 것은 calls_total·calls_before_edit; 나머지는 보충): calls_total(submit·get_status·예산 거절·인자 검증 실패 호출 모두 포함) / calls_counted(하네스 예산에 세는 호출 = total-submit-get_status-거절-인자검증실패) / calls_invalid(`Invoking edit_file() failed` 같은 인자 검증 실패, 도구 미실행) / calls_before_edit(첫 성공 edit_file·write_file 앞 호출 수) / calls_before_edit_counted(그 앞의 예산 계상 호출 수) / calls_before_edit_file(edit_file만)")
    P("")
    # ---- D
    P("== 1. D 학습 데이터 (v7: 교사 B 593 = SWE-rebench-openhands 교사 Qwen3-Coder-480B / native 103 = kit native resolved) ==")
    P("원본 궤적 경로: 교사 data/lora_v3_kit/lora_external_B.part00{0..3}.jsonl (messages, 호출 1개/assistant) · native data/lora_v3_kit/lora_native_resolved.jsonl (sft_examples 턴별 요청·응답) · 편집 단계 672 = analysis/lora_v7/trained_steps.tsv")
    P("키트 자체의 tool_calls 필드와 calls_counted 일치 검증: 교사 593개 모두 통과(assert).")
    Dt = [r for r in D if r["group"] == "teacher"]
    Dn = [r for r in D if r["group"] == "native"]
    Dn_tr = [r for r in Dn if r["in_train_windows"]]
    for label, rows in (("교사", Dt), ("native(103 전부)", Dn), ("native(학습 창에 든 87)", Dn_tr)):
        P(f"[{label}] 궤적 {len(rows)}")
        for key in ("calls_total", "calls_counted", "calls_invalid", "calls_before_edit", "calls_before_edit_counted", "calls_before_edit_file"):
            P(f"  {key:<24} {fmt_dist(dist([r[key] for r in rows]))}")
        P(f"  편집 없는 궤적(calls_before_edit=None) {sum(1 for r in rows if r['calls_before_edit'] is None)}; ended_by {dict(sorted(Counter(r['ended_by'] for r in rows).items()))}")
        P(f"  submit_patch 평균 {sum(r['calls_submit'] for r in rows)/len(rows):.2f}회/궤적, get_status {sum(r['calls_get_status'] for r in rows)}회 합계")
    for label, rows in (("교사", Dt), ("native(103)", Dn)):
        le_t = [r for r in rows if r["calls_total"] <= BUDGET]
        le_c = [r for r in rows if r["calls_counted"] <= BUDGET]
        P(f"[{label}] calls_total ≤ {BUDGET}: {len(le_t)}/{len(rows)} 궤적 (calls_counted ≤ {BUDGET} 기준: {len(le_c)}/{len(rows)})")
    n_le_t = sum(r["n_edit_steps_trained"] for r in Dt if r["calls_total"] <= BUDGET)
    n_le_c = sum(r["n_edit_steps_trained"] for r in Dt if r["calls_counted"] <= BUDGET)
    n_all = sum(r["n_edit_steps_trained"] for r in Dt)
    P(f"교사 편집 단계(학습된 edit_file 단계) 전체 {n_all}; calls_total ≤ {BUDGET} 궤적에 든 것 {n_le_t} ({n_le_t/n_all*100:.1f}%); calls_counted ≤ {BUDGET} 궤적에 든 것 {n_le_c} ({n_le_c/n_all*100:.1f}%)")
    sens = []
    for cap in (20, 24, 28, 32, 36, 40):
        sens.append(f"≤{cap}: 궤적 {sum(1 for r in Dt if r['calls_total'] <= cap)} / 편집 단계 {sum(r['n_edit_steps_trained'] for r in Dt if r['calls_total'] <= cap)}")
    P("  (참고 민감도, calls_total 기준) " + " | ".join(sens))
    P("교사 궤적의 학습 창 안에서 호출 수는 창(8192토큰)이 아니라 궤적 전체 기준이다(원본 messages에서 직접 셈; 창 단위 복원 문제 없음).")
    P("호출 수 분포 한계: 교사 B는 키트가 budget 40 으로 만든 기록이라 calls_counted ≤ 40; 학습 창의 첫 user 줄만 28로 바꿔 썼다(src/lora_v7/kit_build.py TEACHER_CALLS).")
    P("")
    # ---- B
    P("== 2. B 실제 v10 (이번 V4 108과제 base 팔, data/v4full_v78_gpu k1+k2) ==")
    Bt = [r["base"] for r in AB]
    At = [r["v78"] for r in AB]
    for label, rows in (("B v10(base 팔)", Bt), ("A v78", At)):
        P(f"[{label}] 과제 {len(rows)} (트레이스 없음 {sum(1 for r in rows if r['trace_missing'])}: 13분 컷 → calls_* None)")
        for key in ("calls_total", "calls_counted", "calls_invalid", "calls_before_edit", "calls_before_edit_counted", "calls_before_edit_file", "agent_wall_s"):
            P(f"  {key:<24} {fmt_dist(dist([r[key] for r in rows]))}")
        P(f"  편집 없는 과제(calls_before_edit=None, 트레이스 있는 것 중) {sum(1 for r in rows if r['calls_before_edit'] is None and not r['trace_missing'])}")
        P(f"  ended_by {dict(sorted(Counter(r['ended_by'] for r in rows).items()))}; 상세 {dict(sorted(Counter(r['ended_detail'] for r in rows).items()))}")
        mism = [r for r in rows if not r["trace_missing"] and r["calls_counted"] != r["record_tool_calls"]]
        P(f"  calls_counted vs records.tool_calls 불일치 {len(mism)}/{sum(1 for r in rows if not r['trace_missing'])}과제 (불일치 시 차이 {sorted(r['calls_counted']-r['record_tool_calls'] for r in mism)})")
        P(f"  한 step에 호출 여러 개 {sum(r['multi_call_steps'] for r in rows)}건")
    P(f"G1 입력: 교사 calls_before_edit 중앙값 {med([r['calls_before_edit'] for r in Dt])} vs B 중앙값 {med([r['calls_before_edit'] for r in Bt])} (비 {(med([r['calls_before_edit'] for r in Dt]) or 0)/(med([r['calls_before_edit'] for r in Bt]) or 1):.2f}; 문턱 1.5×); "
      f"교사 calls_total 중앙값 {med([r['calls_total'] for r in Dt])} (문턱 > {BUDGET})")
    P(f"  보충(edit_file만): 교사 중앙값 {med([r['calls_before_edit_file'] for r in Dt])} vs B 중앙값 {med([r['calls_before_edit_file'] for r in Bt])}; native(103) calls_before_edit 중앙값 {med([r['calls_before_edit'] for r in Dn])}")
    P("")
    # ---- A
    P("== 3. A 실제 v78 과 과제별 짝 차이 (v78 − v10, 같은 과제, 두 팔 모두 값이 있는 과제만) ==")
    for key in ("calls_before_edit", "calls_total", "calls_counted", "calls_before_edit_counted", "calls_invalid", "calls_before_edit_file"):
        P(f"[{key}] {fmt_pair(paired(AB, key, 'base', 'v78'))}")
        P(f"    v10 중앙값 {med([r['base'][key] for r in AB if r['base'][key] is not None and r['v78'][key] is not None])} / v78 중앙값 {med([r['v78'][key] for r in AB if r['base'][key] is not None and r['v78'][key] is not None])} (짝이 성립한 과제만)")
    ends = Counter((r["base"]["ended_by"], r["v78"]["ended_by"]) for r in AB)
    P("ended_by 전이(v10→v78): " + ", ".join(f"{a}→{b} {n}" for (a, b), n in sorted(ends.items())))
    P("")
    # ---- N
    P("== 4. N 잡음 대조군: 과거 v10_temp10 GPU 실행 vs 이번 base 팔 (같은 과제, diff = 이번 base − 과거 v10) ==")
    runs = sorted({r["run"] for r in N})
    P(f"과거 실행 {len(runs)}회: {', '.join(runs)}; (실행,과제) 행 {len(N)}, 서로 다른 과제 {len({r['instance_id'] for r in N})}")
    P("  제외: results/actbatch_p5_local·results/v28_p7_local 의 v10_temp10(로컬 실행, 각 2과제) — GPU 실행이 아님")
    P("  주의: 같은 과제가 과거 여러 실행에 반복되므로 (실행,과제) 짝은 서로 독립이 아니다. 과제 단위 집계를 아래에 따로 낸다.")
    for key in ("calls_before_edit", "calls_total", "calls_counted", "calls_before_edit_counted"):
        P(f"[{key}] (실행,과제) 짝: {fmt_pair(paired(N, key, 'past_v10', 'base'))}")
    by_task = defaultdict(list)
    for r in N:
        by_task[r["instance_id"]].append(r)
    task_rows = []
    for iid, rs in sorted(by_task.items()):
        t = {"past_v10": {}, "base": rs[0]["base"]}
        for key in ("calls_before_edit", "calls_total", "calls_counted", "calls_before_edit_counted"):
            t["past_v10"][key] = med([x["past_v10"][key] for x in rs])
        task_rows.append(t)
    for key in ("calls_before_edit", "calls_total", "calls_counted", "calls_before_edit_counted"):
        d = paired(task_rows, key, "past_v10", "base")
        P(f"[{key}] 과제 단위(과거 실행들의 중앙값 vs 이번 base): {fmt_pair(d)}")
    npairs = paired(N, "calls_before_edit", "past_v10", "base")["pairs"]
    ntask = paired(task_rows, "calls_before_edit", "past_v10", "base")["pairs"]
    P(f"대조군 크기(calls_before_edit): (실행,과제) 짝 {npairs} / 과제 단위 {ntask}  (문턱: 짝 15 미만이면 '대조군 부족')")
    P("  과거 실행의 ended_by: " + str(dict(sorted(Counter(r['past_v10']['ended_by'] for r in N).items()))))
    P("")
    # ---- 5
    P("== 5. 참고: v10만 푼 과제 / v78만 푼 과제 (로컬 Docker 채점 results/v4full_v78/v4_grade_*.jsonl; 채점 행 없음 = 빈 패치 미해결) ==")
    only10 = [r for r in AB if r["base"]["resolved_local"] and not r["v78"]["resolved_local"]]
    only78 = [r for r in AB if r["v78"]["resolved_local"] and not r["base"]["resolved_local"]]
    P(f"해결 수 v10 {sum(1 for r in AB if r['base']['resolved_local'])}/108, v78 {sum(1 for r in AB if r['v78']['resolved_local'])}/108; v10만 {len(only10)}, v78만 {len(only78)}")
    hdr = "과제 | 팔 | calls_total | counted | before_edit | before_edit_file | ended_by | agent_wall_s | trace"
    for title, rows in (("v10만 푼", only10), ("v78만 푼", only78)):
        P(f"[{title} {len(rows)}과제]")
        P("  " + hdr)
        for r in rows:
            for arm in ("base", "v78"):
                a = r[arm]
                P(f"  {r['instance_id']} | {arm} | {a['calls_total']} | {a['calls_counted']} | {a['calls_before_edit']} | {a['calls_before_edit_file']} | {a['ended_by']} | {a['agent_wall_s']} | {a['trace_path']}")
    sub = [r for r in only10]
    P(f"v10만 푼 과제 중 v78이 예산을 다 쓴 과제(ended_by 도구 상한·시간): {sum(1 for r in sub if r['v78']['ended_by'] in (E_TOOL, E_TIME))}/{len(sub)} (도구 상한 {sum(1 for r in sub if r['v78']['ended_by']==E_TOOL)}, 시간 {sum(1 for r in sub if r['v78']['ended_by']==E_TIME)})")
    P(f"  같은 과제에서 v10이 예산을 다 쓴 수: {sum(1 for r in sub if r['base']['ended_by'] in (E_TOOL, E_TIME))}/{len(sub)}")
    P(f"  v10만 푼 과제의 calls_before_edit 짝: {fmt_pair(paired(sub, 'calls_before_edit', 'base', 'v78'))}")
    P("")
    P("== G 입력 한눈에 (숫자만; 충족 여부 판정은 reviewer) ==")
    tm, bm = med([r["calls_before_edit"] for r in Dt]), med([r["calls_before_edit"] for r in Bt])
    P(f"G1: 교사 calls_before_edit 중앙값 {tm:g} / B 중앙값 {bm:g} = {tm/bm if bm else float('nan'):.3f}배 (문턱 1.5배); 교사 calls_total 중앙값 {med([r['calls_total'] for r in Dt]):g} (문턱 > {BUDGET})")
    pa, pn, pt = paired(AB, "calls_before_edit", "base", "v78"), paired(N, "calls_before_edit", "past_v10", "base"), paired(task_rows, "calls_before_edit", "past_v10", "base")
    P(f"G2: A calls_before_edit 짝 {pa['pairs']} 늘어남 {pa['up']} 줄어듦 {pa['down']} 같음 {pa['same']} 단측 p(v78이 더 늦게 편집) {pa['p_one_sided_up']:.4f} (문턱 < 0.10); "
      f"N (실행,과제) 짝 {pn['pairs']} p {pn['p_one_sided_up']:.4f} / N 과제 단위 짝 {pt['pairs']} p {pt['p_one_sided_up']:.4f} (문턱 N p ≥ 0.10; 짝 15 미만이면 대조군 부족)")
    P(f"G3: 교사 calls_total ≤ {BUDGET} 궤적에 든 편집 단계 {n_le_t} (문턱 ≥ 300; 672 중 {n_le_t/n_all*100:.1f}%) [보충: calls_counted ≤ {BUDGET} 기준 {n_le_c}, calls_total ≤ 36 기준 {sum(r['n_edit_steps_trained'] for r in Dt if r['calls_total'] <= 36)}]")
    P("")
    P("== 측정 불가·한계 ==")
    P(f"- 트레이스 없는 과제: base {[r['instance_id'] for r in AB if r['base']['trace_missing']]}, v78 {[r['instance_id'] for r in AB if r['v78']['trace_missing']]} (13분 컷; 호출 수 대신 records.tool_calls만 있어 calls_* 는 None으로 두고 짝에서 뺐다).")
    P("- '시간' 종료는 하네스 records.budget_hit=='time'(8분 세션 타임아웃)을 따랐다. 13분 컷(cut_by_task_wall_cap)은 '기타'로 분류했다(트레이스가 없어 원인 구분 불가).")
    P("- 교사 궤적의 원본 시간은 없다(시간 종료 지표는 D에 해당 없음). 교사 ended_by는 전부 submit 으로 끝난 해결 궤적이다.")
    inv_b = sum(r["calls_invalid"] for r in Bt if r["calls_invalid"] is not None) / sum(1 for r in Bt if r["calls_invalid"] is not None)
    inv_a = sum(r["calls_invalid"] for r in At if r["calls_invalid"] is not None) / sum(1 for r in At if r["calls_invalid"] is not None)
    n_tr = sum(1 for r in Bt + At if not r["trace_missing"])
    n_mm = sum(1 for r in Bt + At if not r["trace_missing"] and r["calls_counted"] != r["record_tool_calls"])
    P(f"- calls_total 에는 인자 검증 실패(도구 미실행) 호출이 들어간다(평균 v10 {inv_b:.2f}회/과제, v78 {inv_a:.2f}회). 카드 정의(호출 수)를 따랐고, 예산 계상 호출만 센 calls_counted·calls_before_edit_counted 를 보충으로 함께 낸다. calls_counted 가 하네스 records.tool_calls 와 다른 건: 트레이스 있는 {n_tr}건 중 {n_mm}건.")
    P("- 이 스크립트는 판정하지 않는다: G1·G2·G3 충족 여부는 위 숫자를 카드의 고정 문턱에 대 보는 reviewer 몫.")
    return "\n".join(L) + "\n"


def main():
    tests = selftest()
    if "--selftest" in sys.argv:
        print("selftest OK:", ", ".join(tests))
        return 0
    D = build_D()
    AB = build_AB()
    N = build_N(AB)
    os.makedirs(OUT_DIR, exist_ok=True)
    jdump(os.path.join(OUT_DIR, "per_traj_D.jsonl"), D)
    jdump(os.path.join(OUT_DIR, "per_task_AB.jsonl"), AB)
    jdump(os.path.join(OUT_DIR, "noise_N.jsonl"), N)
    with open(os.path.join(OUT_DIR, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(summarize(D, AB, N, tests))
    print("wrote", rel(OUT_DIR), "D", len(D), "AB", len(AB), "N", len(N))
    return 0


if __name__ == "__main__":
    sys.exit(main())
