"""analysis/actbatch_summary.py 단위 시험 (kanban t_0f1f0767). 실행: tests/run_tests.sh tests/actbatch_summary -q  또는  python3 -m pytest tests/actbatch_summary -q

v31_act ①~⑤ / v32_batch ①~④ 의 항목별 FAIL 경로, PASS 경로, 경계값(기준값 그대로 = 통과), DISCARD 문구 분기(지시 불이행 / 항목),
보류(M5 없음/누락), 측정 불가(완주 0), python 실행 판별, trace 지표 추출을 judge_*() 에 집계 dict 를 직접 넣어 검사한다.
마지막 시험들은 가짜 번들 폴더(records.jsonl·task_results.jsonl·traces)로 compare() 전체를 돌린다.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import actbatch_summary as A  # noqa: E402

V10, V31, V32 = "v10_temp10", "v31_act", "v32_batch"
CORE = [f"rich_{i}" for i in range(8)]
IDS = CORE + list(A.CONTROL_TASKS)   # 완주 과제 11개 (대조 3 포함)


def G(name, **kw):
    """집계 dict (aggregate() 반환 모양). 기본값 = v10 모양."""
    d = dict(name=name, complete=list(IDS), n_runs=len(IDS), T=300.0, heavy=20, comp_tokens=100000, llm_steps=500, py_exec=22, call_turns=400, multi_turns=0,
             calls_in_multi=0, edit_in_multi=0, tool_calls=400, llm_turns=220, step60=10, harness=[], parse_err=0, malformed=5, heavy_time_s=0.0, step60_time_s=0.0,
             step_time_s=0.0, per_task={}, mal_tasks=3, absorb=0, absorb_by_task={})
    d.update(kw)
    return d


def M5(**kv):
    """m5 = {번들: {id: resolved}}; kv 값 = 대조 3과제 중 해결 수(앞에서부터), 코어는 모두 해결로 둔다."""
    out = {}
    for b, n in kv.items():
        out[b] = {i: True for i in CORE}
        out[b].update({c: k < n for k, c in enumerate(A.CONTROL_TASKS)})
    return out


def status(j):
    return {c["id"]: c["status"] for c in j["conditions"]}


# ================================================================ v31_act
def j31(c=None, b=None, m5="ok"):
    agg = {V10: G(V10, **(b or {})), V31: G(V31, **(c or {}))}
    m = M5(**{V10: 2, V31: 2}) if m5 == "ok" else m5
    return A.judge_v31(agg, m)


def test_v31_pass_at_boundaries():
    # 기준값 그대로 = 통과: heavy 10 = 0.5x20, 토큰/스텝 160 = 0.8x200, 시간 270 = 0.90x300
    j = j31(dict(heavy=10, comp_tokens=80000, llm_steps=500, T=270.0))
    assert status(j) == {1: A.PASS, 2: A.PASS, 3: A.REF, 4: A.PASS, 5: A.PASS}
    assert j["final"] == "PASS"


def test_v31_fail_1_only_is_not_discard_by_itself():
    j = j31(dict(heavy=11, comp_tokens=60000, T=250.0))   # ① 11 > 10 FAIL, ② 120 <= 160 PASS
    s = status(j)
    assert s[1] == A.FAIL and s[2] == A.PASS
    assert j["final"] == "PASS" and "하나만 미달" in j["ref"]["note"]


def test_v31_fail_2_only_is_not_discard_by_itself():
    j = j31(dict(heavy=5, comp_tokens=100500, T=250.0))   # ② 201 > 160 FAIL (v10 은 200)
    s = status(j)
    assert s[1] == A.PASS and s[2] == A.FAIL and j["final"] == "PASS"


def test_v31_heavy_just_above_limit_fails():
    j = j31(dict(heavy=11))
    assert status(j)[1] == A.FAIL
    j = j31(dict(heavy=10))
    assert status(j)[1] == A.PASS


def test_v31_tokens_just_above_limit_fails():
    j = j31(dict(comp_tokens=80100, llm_steps=500))   # 160.2 > 160
    assert status(j)[2] == A.FAIL
    j = j31(dict(comp_tokens=80000, llm_steps=500))
    assert status(j)[2] == A.PASS


def test_v31_both_1_2_fail_is_instruction_not_followed_even_if_time_also_fails():
    j = j31(dict(heavy=19, comp_tokens=99000, T=290.0))   # ①② FAIL, ④ FAIL(290>270)
    s = status(j)
    assert s[1] == A.FAIL and s[2] == A.FAIL and s[4] == A.FAIL
    assert j["final"] == "DISCARD: 지시 불이행"
    j = j31(dict(heavy=19, comp_tokens=99000, T=250.0, harness=["rich_1"]))   # ⑤ 도 FAIL 이어도 문구는 같다
    assert j["final"] == "DISCARD: 지시 불이행"


def test_v31_fail_time_gives_discard_item():
    j = j31(dict(heavy=5, comp_tokens=50000, T=270.1))   # ①② PASS, ④ FAIL
    assert status(j)[4] == A.FAIL
    assert j["final"].startswith("DISCARD: ") and "④" in j["final"] and "지시 불이행" not in j["final"]


def test_v31_one_of_12_fail_and_time_fail_names_item_not_instruction():
    j = j31(dict(heavy=11, comp_tokens=50000, T=280.0))   # ① FAIL, ② PASS, ④ FAIL -> DISCARD ④ (지시 불이행 아님)
    assert j["final"].startswith("DISCARD: ") and "④" in j["final"] and "지시 불이행" not in j["final"]


def test_v31_fail_harness_error():
    j = j31(dict(heavy=5, comp_tokens=50000, T=250.0, harness=["rich_3"]))
    assert status(j)[5] == A.FAIL and j["final"].startswith("DISCARD: ") and "⑤" in j["final"]
    j = j31(dict(heavy=5, comp_tokens=50000, T=250.0), b=dict(harness=["rich_1"]))   # v10 쪽 오류도 ⑤ 실패
    assert status(j)[5] == A.FAIL


def test_v31_controls_boundary_v10_minus_1():
    base = dict(heavy=5, comp_tokens=50000, T=250.0)
    j = j31(base, m5=M5(**{V10: 3, V31: 2}))   # 2 >= 3-1
    assert status(j)[5] == A.PASS and j["final"] == "PASS"
    j = j31(base, m5=M5(**{V10: 3, V31: 1}))   # 1 < 2
    assert status(j)[5] == A.FAIL and j["final"].startswith("DISCARD: ") and "⑤" in j["final"]


def test_v31_both_time_and_controls_fail_lists_both():
    j = j31(dict(heavy=5, comp_tokens=50000, T=290.0), m5=M5(**{V10: 3, V31: 0}))
    assert "④" in j["final"] and "⑤" in j["final"]


def test_v31_pending_without_m5_and_fail_beats_pending():
    ok = dict(heavy=5, comp_tokens=50000, T=250.0)
    j = j31(ok, m5=None)
    assert status(j)[5] == A.PENDING and j["final"] == A.FINAL_PENDING
    j = j31(dict(ok, T=290.0), m5=None)   # ④ FAIL 이 있으면 보류와 무관하게 DISCARD
    assert j["final"].startswith("DISCARD: ") and "④" in j["final"]
    m5 = M5(**{V10: 2, V31: 2})
    del m5[V31]["rich_3905"]   # 행 누락
    j = j31(ok, m5=m5)
    assert status(j)[5] == A.PENDING and "rich_3905" in j["conditions"][4]["detail"]


def test_v31_empty_complete_is_not_measurable():
    j = A.judge_v31({V10: G(V10, complete=[], n_runs=0, T=None, heavy=0, llm_steps=0, py_exec=0), V31: G(V31, complete=[], n_runs=0, T=None, heavy=0, llm_steps=0, py_exec=0)}, None)
    s = status(j)
    assert s[1] == A.NA and s[2] == A.NA and s[4] == A.NA and s[5] == A.NA
    assert j["final"].startswith("측정 불가")


def test_v31_item3_python_is_reference_only():
    j = j31(dict(heavy=5, comp_tokens=50000, T=250.0, py_exec=22 * 1.3))   # 정확히 1.3x
    assert status(j)[3] == A.REF and "증거" in j["conditions"][2]["detail"] and "증거 아님" not in j["conditions"][2]["detail"]
    j = j31(dict(heavy=5, comp_tokens=50000, T=250.0, py_exec=22 * 1.29))
    assert "증거 아님" in j["conditions"][2]["detail"] and j["final"] == "PASS"
    j = j31(dict(heavy=5, comp_tokens=50000, T=250.0, py_exec=0))   # ③ 이 낮아도 판정에는 영향 없음
    assert j["final"] == "PASS"


# ================================================================ v32_batch
def j32(c=None, b=None, m5="ok"):
    agg = {V10: G(V10, **(b or {})), V32: G(V32, **(c or {}))}
    m = M5(**{V10: 2, V32: 2}) if m5 == "ok" else m5
    return A.judge_v32(agg, m)


GOOD32 = dict(multi_turns=80, call_turns=400, calls_in_multi=170, llm_turns=187, T=270.0, malformed=5)   # 0.20, 187 <= 0.85x220, 270 = 0.90x300


def test_v32_pass_at_boundaries():
    j = j32(GOOD32)
    assert status(j) == {1: A.PASS, 2: A.PASS, 3: A.PASS, 4: A.PASS}
    assert j["final"] == "PASS"
    assert j["ref"]["같은 턴 호출 평균 개수"]["v32_batch"] == 2.12 and j["ref"]["한 턴에 묶인 편집 호출 수"][V32] == 0


def test_v32_fail_1_multi_ratio_is_instruction_not_followed_even_if_others_fail():
    j = j32(dict(GOOD32, multi_turns=79))   # 0.1975 < 0.20
    assert status(j)[1] == A.FAIL and j["final"] == "DISCARD: 지시 불이행"
    j = j32(dict(GOOD32, multi_turns=0, T=400.0, llm_turns=300, malformed=99))
    assert j["final"] == "DISCARD: 지시 불이행"


def test_v32_no_call_turns_counts_as_not_followed():
    j = j32(dict(GOOD32, multi_turns=0, call_turns=0))
    assert status(j)[1] == A.FAIL and j["final"] == "DISCARD: 지시 불이행"


def test_v32_fail_2_llm_turns():
    j = j32(dict(GOOD32, llm_turns=188))   # 188/11=17.09 > 0.85x20 = 17.0
    assert status(j)[2] == A.FAIL and j["final"].startswith("DISCARD: ") and "②" in j["final"] and "지시 불이행" not in j["final"]


def test_v32_fail_3_time():
    j = j32(dict(GOOD32, T=270.1))
    assert status(j)[3] == A.FAIL and "③" in j["final"] and j["final"].startswith("DISCARD: ")


def test_v32_fail_4_each_part():
    j = j32(dict(GOOD32, harness=["rich_1"]))   # (a) 하네스 오류 v32 쪽
    assert status(j)[4] == A.FAIL and "④" in j["final"]
    j = j32(GOOD32, b=dict(harness=["rich_1"]))   # (a) v10 쪽 1 -> FAIL(유지)
    assert status(j)[4] == A.FAIL and "④" in j["final"]
    j = j32(dict(GOOD32, parse_err=2), b=dict(parse_err=1))   # (b) v10=1 v32=2 -> PASS
    assert status(j)[4] == A.PASS and j["final"] == "PASS"
    j = j32(dict(GOOD32, parse_err=2), b=dict(parse_err=0))   # v10=0 v32=2 -> FAIL
    assert status(j)[4] == A.FAIL and "④" in j["final"]
    j = j32(dict(GOOD32, parse_err=0), b=dict(parse_err=2))   # v10=2 v32=0 -> PASS
    assert status(j)[4] == A.PASS
    j = j32(dict(GOOD32, parse_err=1), b=dict(parse_err=0))   # 경계: v10+1 = 통과
    assert status(j)[4] == A.PASS
    j = j32(dict(GOOD32, mal_tasks=3), b=dict(mal_tasks=1))   # (c) 발생 과제 v10=1 v32=3 -> PASS
    assert status(j)[4] == A.PASS
    j = j32(dict(GOOD32, mal_tasks=4), b=dict(mal_tasks=1))   # v32=4 -> FAIL
    assert status(j)[4] == A.FAIL and "④" in j["final"]
    j = j32(dict(GOOD32, malformed=99, mal_tasks=3), b=dict(mal_tasks=1, malformed=5))   # 합계는 참고일 뿐: 합계 99 라도 발생 과제 수가 한도 안이면 통과
    assert status(j)[4] == A.PASS
    j = j32(GOOD32, m5=M5(**{V10: 3, V32: 1}))   # (d) 대조 1 < 3-1
    assert status(j)[4] == A.FAIL
    j = j32(GOOD32, m5=M5(**{V10: 3, V32: 2}))   # 대조 2 >= 3-1
    assert status(j)[4] == A.PASS


def test_v32_item4_detail_prints_values_and_limits_for_a_to_d():
    d = j32(dict(GOOD32, parse_err=2, mal_tasks=4), b=dict(parse_err=1, mal_tasks=1, malformed=7))["conditions"][3]["detail"]
    for frag in ("(a) 하네스 오류 v10=0 v32=0", "(b) 파서 오류 v10=1 v32=2 한도 2", "(c) 깨진 인수 발생 과제 v10=1 v32=4 한도 3 미달", "(d) 대조:", "참고 깨진 인수 합계 v10=7"):
        assert frag in d, (frag, d)


# ================================================================ 개정 1: 완주 하한
def _with_complete(n, **kw):
    ids = IDS[:n]
    return dict(complete=ids, n_runs=n, **kw)


def test_min_complete_7_is_not_measurable_for_both_bundles():
    j = A.judge_v31({V10: G(V10, **_with_complete(7, heavy=20)), V31: G(V31, **_with_complete(7, heavy=5, comp_tokens=50000, T=250.0))}, M5(**{V10: 2, V31: 2}))
    assert j["final"] == "측정 불가(완주 7/11 < 8) → LB에 올리지 않음"
    assert status(j)[4] == A.PASS   # 항목별 계산값은 그대로 나온다
    j = A.judge_v32({V10: G(V10, **_with_complete(7)), V32: G(V32, **_with_complete(7, **GOOD32))}, M5(**{V10: 2, V32: 2}))
    assert j["final"] == "측정 불가(완주 7/11 < 8) → LB에 올리지 않음" and status(j)[1] == A.PASS


def test_min_complete_overrides_discard_and_pending():
    j = A.judge_v32({V10: G(V10, **_with_complete(7)), V32: G(V32, **_with_complete(7, **dict(GOOD32, multi_turns=0)))}, None)   # ① FAIL 이어도
    assert status(j)[1] == A.FAIL and j["final"].startswith("측정 불가(완주 7/11")


def test_min_complete_8_judges_normally():
    j = A.judge_v31({V10: G(V10, **_with_complete(8)), V31: G(V31, **_with_complete(8, heavy=5, comp_tokens=50000, T=250.0))}, M5(**{V10: 2, V31: 2}))
    assert j["final"] == "PASS"
    j = A.judge_v32({V10: G(V10, **_with_complete(8)), V32: G(V32, **_with_complete(8, **GOOD32))}, M5(**{V10: 2, V32: 2}))
    assert j["final"] == "PASS"
    j = A.judge_v32({V10: G(V10, **_with_complete(8)), V32: G(V32, **_with_complete(8, **dict(GOOD32, T=300.0)))}, M5(**{V10: 2, V32: 2}))
    assert j["final"].startswith("DISCARD: ") and "③" in j["final"]


# ================================================================ 개정 1: cross_call_absorb (참고)
def test_has_absorb_markers_and_nesting():
    assert A.has_absorb({"filepath": "a.py<tool_call|><|tool_call>call:run_command{"})
    assert A.has_absorb({"command": "echo <|tool_call>"}) and A.has_absorb({"x": "<tool_call|>"}) and A.has_absorb({"x": "call:read_file{"})
    assert A.has_absorb({"a": {"b": ["ok", {"c": "x call:run_command{y"}]}})   # 중첩
    assert not A.has_absorb({"filepath": "src/a.py", "command": "ls -la", "n": 3})
    assert not A.has_absorb({"command": "echo call: {x}"}) and not A.has_absorb(None) and not A.has_absorb({})


def test_absorb_counted_per_call_and_per_task_and_does_not_affect_judgment():
    d = Path(tempfile.mkdtemp())
    steps = [mk_step(1, 0.0, src="system"),
             mk_step(2, 10.0, calls=[("read_file", {"filepath": "a.py<tool_call|><|tool_call>call:run_command{"}), ("run_command", {"command": "ls"})]),
             mk_step(3, 20.0, calls=[("run_command", {"command": "echo hi"})])]
    write_trace(d / "t.json", steps)
    m = A.run_metrics(str(d / "t.json"))
    assert m["absorb"] == 1 and m["tool_calls"] == 3
    # 판정 불변: absorb 값만 다른 두 집계는 같은 판정
    j0 = A.judge_v32({V10: G(V10), V32: G(V32, **GOOD32)}, M5(**{V10: 2, V32: 2}))
    j1 = A.judge_v32({V10: G(V10, absorb=9), V32: G(V32, absorb=7, absorb_by_task={"rich_1": 7}, **GOOD32)}, M5(**{V10: 2, V32: 2}))
    assert j0["final"] == j1["final"] == "PASS" and [c["status"] for c in j0["conditions"]] == [c["status"] for c in j1["conditions"]]
    assert j1["ref"]["cross_call_absorb"] == {V10: 9, "v32_batch": 7}
    j0 = A.judge_v31({V10: G(V10), V31: G(V31, heavy=5, comp_tokens=50000, T=250.0)}, M5(**{V10: 2, V31: 2}))
    j1 = A.judge_v31({V10: G(V10), V31: G(V31, heavy=5, comp_tokens=50000, T=250.0, absorb=5)}, M5(**{V10: 2, V31: 2}))
    assert j0["final"] == j1["final"] == "PASS"


def test_v32_multiple_fail_items_listed():
    j = j32(dict(GOOD32, llm_turns=250, T=300.0))
    assert "②" in j["final"] and "③" in j["final"]


def test_v32_pending_and_not_measurable():
    j = j32(GOOD32, m5=None)
    assert status(j)[4] == A.PENDING and j["final"] == A.FINAL_PENDING
    j = j32(dict(GOOD32, T=300.0), m5=None)
    assert j["final"].startswith("DISCARD: ") and "③" in j["final"]
    z = dict(complete=[], n_runs=0, T=None, heavy=0, llm_steps=0, py_exec=0, call_turns=0, llm_turns=0)
    j = A.judge_v32({V10: G(V10, **z), V32: G(V32, **z)}, None)
    assert status(j)[1] == A.NA and j["final"].startswith("측정 불가")


def test_v32_edit_in_multi_is_reported_not_judged():
    j = j32(dict(GOOD32, edit_in_multi=3))
    assert j["final"] == "PASS" and j["ref"]["한 턴에 묶인 편집 호출 수"][V32] == 3


# ================================================================ 정의
def test_is_python_exec():
    yes = ["python3 -c \"print(1)\"", "python x.py", "cd /workspace && python3 repro.py", "PYTHONPATH=. python3 -m pytest tests/x.py", "./run.py", "sudo python3 a.py",
           "cat x | python3 -c 'import sys'", "python3.12 foo.py", "/usr/bin/python3 -c 1"]
    no = ["pytest tests/test_x.py", "cat <<EOF > repro.py\nprint(1)\nEOF", "git grep -n python3", "ls *.py", "echo python3", "sed -n 1,5p foo.py", ""]
    assert all(A.is_python_exec(c) for c in yes), [c for c in yes if not A.is_python_exec(c)]
    assert not any(A.is_python_exec(c) for c in no), [c for c in no if A.is_python_exec(c)]


def mk_step(sid, ts, ct=100, calls=(), src="agent"):
    s = {"step_id": sid, "source": src, "extra": {"timestamp": ts}, "metrics": {"completion_tokens": ct}}
    if calls:
        s["tool_calls"] = [{"function_name": n, "arguments": a} for n, a in calls]
    return s


def write_trace(path, steps):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"steps": steps}))


def test_run_metrics_definitions(tmp_path=None):
    d = Path(tempfile.mkdtemp())
    steps = [mk_step(1, 100.0, src="system"), mk_step(2, 100.0, src="user"),
             mk_step(3, 130.0, ct=2000, calls=[("run_command", {"command": "python3 -c 1"})]),                                # gap 30, heavy(2000 경계), python
             mk_step(4, 191.0, ct=1999, calls=[("read_file", {"filepath": "a"}), ("run_command", {"command": "ls"})]),        # gap 61 > 60 -> 60초 스텝, 다중 호출, heavy 아님(1999)
             mk_step(5, 251.0, ct=500, calls=[("edit_file", {}), ("write_file", {}), ("read_file", {})]),                    # gap 60 -> 60초 스텝 아님, 편집 2개가 한 턴에
             mk_step(6, 260.0, ct=3000)]                                                                                      # 호출 없는 마지막 텍스트, heavy
    write_trace(d / "t.json", steps)
    m = A.run_metrics(str(d / "t.json"))
    assert m["heavy"] == 2 and m["step60"] == 1 and m["call_turns"] == 3 and m["multi_turns"] == 2 and m["calls_in_multi"] == 5
    assert m["edit_in_multi"] == 2 and m["py_exec"] == 1 and m["llm_steps"] == 4 and m["comp_tokens"] == 2000 + 1999 + 500 + 3000
    assert abs(m["heavy_time_s"] - (30.0 + 9.0)) < 1e-6 and abs(m["step60_time_s"] - 61.0) < 1e-6


# ================================================================ 가짜 폴더 전체 흐름
def mk_bundle(root, name, runs):
    """runs = {id: dict(status, agent_s, llm_calls, parse, steps)}"""
    folder = Path(root) / name
    (folder / "traces").mkdir(parents=True)
    with open(folder / "task_results.jsonl", "w") as tr, open(Path(root) / "records.jsonl", "a") as rec:
        for iid, r in runs.items():
            write_trace(folder / "traces" / f"trace_{iid}.json", r["steps"])
            tr.write(json.dumps({"instance_id": iid, "resolved": True, "tool_calls": 5, "duration_seconds": r["agent_s"] + 5, "agent_patch_size": 100}) + "\n")
            rec.write(json.dumps({"instance_id": iid, "bundle": name, "status": r.get("status", "done"), "agent_wall_s": r["agent_s"], "task_wall_s": r["agent_s"] + 5,
                                  "tool_calls": 5, "total_llm_calls": r["llm_calls"], "budget_hit": "none", "parse_error_hits": r.get("parse", 0),
                                  "resolved": True}) + "\n")
    return str(folder)


def steps_for(n_heavy, multi, py):
    st = [mk_step(1, 0.0, src="system"), mk_step(2, 0.0, src="user")]
    t = 0.0
    for k in range(6):
        t += 10.0
        calls = [("run_command", {"command": "python3 -c 1" if k < py else "ls"})]
        if k < multi:
            calls.append(("read_file", {"filepath": "x"}))
        st.append(mk_step(3 + k, t, ct=2500 if k < n_heavy else 100, calls=calls))
    st.append(mk_step(20, t + 5, ct=50))
    return st


def test_compare_full_flow_on_fake_folders():
    root = tempfile.mkdtemp()
    ids = [f"rich_{i}" for i in range(1, 8)] + ["rich_3905"]   # 완주 8 = MIN_COMPLETE
    mk = lambda **kw: {i: dict(agent_s=kw["T"], llm_calls=kw["llm"], parse=0, steps=steps_for(kw["h"], kw["m"], kw["p"])) for i in ids}   # noqa: E731
    f10 = mk_bundle(root, V10, mk(T=300.0, llm=20, h=4, m=0, p=1))
    f31 = mk_bundle(root, V31, mk(T=250.0, llm=18, h=1, m=0, p=4))
    f32 = mk_bundle(root, V32, mk(T=240.0, llm=14, h=4, m=3, p=1))
    m5 = {b: {i: True for i in ids} for b in (V10, V31, V32)}
    res = A.compare({V10: f10, V31: f31, V32: f32}, m5)
    assert res["n_complete"] == 8 and res["judgment"][V31]["final"] == "PASS" and res["judgment"][V32]["final"] == "PASS"
    assert res["agg"][V10]["heavy"] == 32 and res["agg"][V31]["heavy"] == 8 and res["agg"][V32]["multi_turns"] == 24
    A.print_report(res)
    json.dumps(res, default=str)
    # M5 없이: ⑤/④ 는 보류
    res = A.compare({V10: f10, V31: f31, V32: f32}, None)
    assert res["judgment"][V31]["final"] == A.FINAL_PENDING and res["judgment"][V32]["final"] == A.FINAL_PENDING


def test_compare_incomplete_task_is_excluded_and_harness_error_counts():
    root = tempfile.mkdtemp()
    ids = [f"rich_{i}" for i in range(1, 10)]   # 9과제 중 1개 exception -> 완주 8
    mk = lambda **kw: {i: dict(agent_s=kw["T"], llm_calls=20, parse=0, steps=steps_for(2, 0, 1)) for i in ids}   # noqa: E731
    f10 = mk_bundle(root, V10, mk(T=300.0))
    r31 = {i: dict(agent_s=250.0, llm_calls=20, parse=0, steps=steps_for(0, 0, 1)) for i in ids}   # heavy 0 -> ①② 통과, 문구가 ⑤ 로 나오게
    r31["rich_2"]["status"] = "exception"
    f31 = mk_bundle(root, V31, r31)
    res = A.compare({V10: f10, V31: f31}, None)
    assert res["complete"] == [i for i in ids if i != "rich_2"] and res["incomplete"]["rich_2"][V31] == "exception"
    assert res["judgment"][V31]["conditions"][4]["status"] == A.FAIL and "⑤" in res["judgment"][V31]["final"]


def test_compare_under_min_complete_is_not_measurable_and_report_prints():
    root = tempfile.mkdtemp()
    ids = [f"rich_{i}" for i in range(1, 8)]   # 완주 7
    f10 = mk_bundle(root, V10, {i: dict(agent_s=300.0, llm_calls=20, parse=0, steps=steps_for(2, 0, 1)) for i in ids})
    f31 = mk_bundle(root, V31, {i: dict(agent_s=250.0, llm_calls=18, parse=0, steps=steps_for(0, 0, 4)) for i in ids})
    f32 = mk_bundle(root, V32, {i: dict(agent_s=250.0, llm_calls=14, parse=0, steps=steps_for(2, 3, 1)) for i in ids})
    res = A.compare({V10: f10, V31: f31, V32: f32}, None)
    assert res["n_complete"] == 7
    assert all(j["final"] == "측정 불가(완주 7/11 < 8) → LB에 올리지 않음" for j in res["judgment"].values())
    A.print_report(res)


if __name__ == "__main__":
    fails = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", k)
            except Exception as e:   # noqa: BLE001
                fails += 1
                print("FAIL", k, repr(e))
    sys.exit(1 if fails else 0)
