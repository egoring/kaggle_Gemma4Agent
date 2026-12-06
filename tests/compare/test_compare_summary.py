"""analysis/compare_summary.py 단위 시험 (t_c2e16052). 실행: .venv_h0211/bin/python -m pytest tests/compare -q"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import compare_summary as CS  # noqa: E402


def agg(M1=0, M1x=0, M5=0, M5c=0, T=100.0, n_calls=100, he=0):
    return {"n": 8, "M1": M1, "M1x": M1x, "M2": 0, "M3": 0, "M4": 0, "T": T, "n_calls": n_calls, "harness_errors": he, "M5": M5, "M5_control": M5c,
            "M1x_frac": M1x / n_calls if n_calls else None}


def run(v10, v14, v18):
    return CS.judge({"v10_temp10": v10, "v14_editfallback": v14, "v18_cmdedit": v18}, "v10_temp10", ["v14_editfallback", "v18_cmdedit"])


def test_all_pass_picks_higher_m5():
    r = run(agg(M1=10, M5=3, M5c=2), agg(M1=5, M5=3, M5c=2), agg(M1=2, M5=4, M5c=2, M1x=5))
    assert r["candidates"]["v14_editfallback"]["verdict"] == "PASS" and r["candidates"]["v18_cmdedit"]["verdict"] == "PASS"
    assert r["pick"] == "v18_cmdedit"


def test_tie_m5_picks_lower_m1():
    r = run(agg(M1=10, M5=3, M5c=2), agg(M1=4, M5=3, M5c=2), agg(M1=2, M5=3, M5c=2))
    assert r["pick"] == "v18_cmdedit"


def test_m1_v10_below_4_is_unmeasurable():
    r = run(agg(M1=3, M5=3, M5c=2), agg(M1=0, M5=3, M5c=2), agg(M1=0, M5=3, M5c=2))
    assert r["pick"] is None and all(c["verdict"] == "측정 불가" for c in r["candidates"].values())


def test_each_condition_can_fail():
    base = agg(M1=10, M5=3, M5c=2)
    assert run(base, agg(M1=6, M5=3, M5c=2), agg(M1=5, M5=3, M5c=2))["candidates"]["v14_editfallback"]["verdict"] == "FAIL"        # 2: M1 > 0.5·10
    assert run(base, agg(M1=5, M5=3, M5c=0), agg(M1=5, M5=3, M5c=2))["candidates"]["v14_editfallback"]["verdict"] == "FAIL"        # 3: 대조 0 < 2-1
    assert run(base, agg(M1=5, M5=1, M5c=2), agg(M1=5, M5=3, M5c=2))["candidates"]["v14_editfallback"]["verdict"] == "FAIL"        # 4: 1 < 3-1
    assert run(base, agg(M1=5, M5=3, M5c=2, T=116), agg(M1=5, M5=3, M5c=2))["candidates"]["v14_editfallback"]["verdict"] == "FAIL"   # 5: 116 > 115
    assert run(base, agg(M1=5, M5=3, M5c=2, he=1), agg(M1=5, M5=3, M5c=2))["candidates"]["v14_editfallback"]["verdict"] == "FAIL"   # 1
    r = run(base, agg(M1=5, M5=3, M5c=2), agg(M1=5, M5=3, M5c=2, M1x=11))                                                        # 6: 11/100 > 0.10
    assert r["candidates"]["v18_cmdedit"]["verdict"] == "FAIL" and r["pick"] == "v14_editfallback"
    r = run(base, agg(M1=5, M5=3, M5c=2), agg(M1=5, M5=3, M5c=2, M1x=10))                                                        # 6: 10/100 == 0.10 통과
    assert r["candidates"]["v18_cmdedit"]["verdict"] == "PASS"


def test_both_fail_keeps_v10_and_missing_m5_is_pending():
    base = agg(M1=10, M5=3, M5c=2)
    r = run(base, agg(M1=9, M5=3, M5c=2), agg(M1=9, M5=3, M5c=2))
    assert r["pick"] is None and "v10 반복 유지" in r["action"]
    r = run(agg(M1=10, M5=None, M5c=None), agg(M1=2, M5=None, M5c=None), agg(M1=2, M5=None, M5c=None))
    assert all(c["verdict"] == "보류" for c in r["candidates"].values())


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, "data/smoke_v16_gpu/smoke/v16_navskill")), reason="GPU 스모크 출력(data/, git 제외) 없음")
def test_reproduces_v16_17_and_v17_6():
    p16 = CS.per_bundle("v16_navskill", os.path.join(ROOT, "data/smoke_v16_gpu/smoke/v16_navskill"))
    p17 = CS.per_bundle("v17_navskill2", os.path.join(ROOT, "data/smoke_v17_gpu/smoke/v17_navskill2"))
    assert p16["mal_total"] == 17 and p17["mal_total"] == 6
    assert CS.aggregate(p16, sorted(p16["tasks"]))["M1"] == 17 and CS.aggregate(p17, sorted(p17["tasks"]))["M1"] == 6


def test_not_found_is_counted_as_m1x(tmp_path):
    import json
    tr = {"steps": [
        {"tool_calls": [{"function_name": "edit_file", "arguments": {"a": 1}}], "observation": {"content": "{'status': 'error', 'error': \"Tool 'edit_file' not found.\"}"}},
        {"tool_calls": [{"function_name": "edit_file", "arguments": {"a": 1}}], "observation": {"content": "{\"status\": \"error\", \"error\": \"Tool 'edit_file' not found.\"}"}},
        {"tool_calls": [{"function_name": "ghost", "arguments": {}}], "observation": {"content": "Tool 'ghost' not found."}}]}
    p = tmp_path / "trace_x.json"
    p.write_text(json.dumps(tr))
    assert CS.scan_trace(str(p), ())["m1x"] == 3                      # 정규식만으로 3건
    r = CS.scan_trace(str(p), ("edit_file",))
    assert r["m1x"] == 3 and r["m2"] == 1                             # 없는 도구 이름 + 같은 인수 재호출 1


# ---------------- t_cef7039b 0번 (c)(c') : 합성 폴더 시험 ----------------
BUNDLES3 = ["v10_temp10", "v14_editfallback", "v18_cmdedit"]
TASKS8 = ["rich_3063", "rich_3905", "rich_3934", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_4077"]


def _synth(tmp_path, special=None, tasks=TASKS8):
    """special: {(bundle, iid): status}. 나머지는 status=done 정상 실행(깨진 인수 없음, 패치 있음)."""
    import json
    special = special or {}
    recs = []
    for b in BUNDLES3:
        d = tmp_path / b
        (d / "traces").mkdir(parents=True)
        rows = []
        for iid in tasks:
            st = special.get((b, iid), "done")
            bad = st != "done"
            err = f"{st} after 400s" if bad else None
            rows.append({"instance_id": iid, "resolved": False, "error": err, "tool_calls": 5, "agent_patch_size": 0 if bad else 100})
            recs.append({"instance_id": iid, "bundle": b, "status": st, "agent_wall_s": 100.0, "error": err, "budget_hit": "none"})
            if st in ("done", "cut_by_task_wall_cap", "exception"):
                if st == "done" or st == "cut_by_task_wall_cap":   # exception 은 trace 없이 *.exception.txt
                    (d / "traces" / f"trace_{iid}.json").write_text(json.dumps({"steps": [{"tool_calls": [{"function_name": "read_file", "arguments": {"path": "x"}}], "observation": {"content": "ok"}}]}))
                if st == "exception":
                    (d / f"{iid}.exception.txt").write_text("boom")
        (d / "task_results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (tmp_path / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return {b: str(tmp_path / b) for b in BUNDLES3}


def test_c_prime_time_guard_cut_is_not_harness_error(tmp_path):
    # (a) v10 1건 cut_by_time_guard -> 판정 1 PASS, 그 과제는 완주 집합에서 빠진다
    r = CS.compare(_synth(tmp_path, {("v10_temp10", "rich_3905"): "cut_by_time_guard"}))
    assert r["aggregate"]["v10_temp10"]["harness_errors"] == 0
    assert "rich_3905" not in r["tasks_complete"] and len(r["tasks_complete"]) == 7
    assert r["tasks_incomplete_status"]["rich_3905"]["v10_temp10"] == "cut_by_time_guard"
    for v in r["judgment"]["candidates"].values():
        assert v["conditions"][0]["pass"] is True


def test_c_prime_exception_is_harness_error(tmp_path):
    # (b) 후보 X 1건 exception -> 판정 1 FAIL (완주 집합에서는 빠지지만 하네스 오류로 센다: fail-open 방지)
    r = CS.compare(_synth(tmp_path, {("v18_cmdedit", "rich_3063"): "exception"}))
    assert r["aggregate"]["v18_cmdedit"]["harness_errors"] == 1 and "rich_3063" not in r["tasks_complete"]
    j = r["judgment"]["candidates"]
    assert j["v18_cmdedit"]["conditions"][0]["pass"] is False and j["v18_cmdedit"]["verdict"] == "FAIL"
    assert j["v14_editfallback"]["conditions"][0]["pass"] is True        # 판정 1 은 v10·X 쌍: v10(0)·v14(0) 이므로 통과


def test_c_prime_task_wall_cap_is_harness_error(tmp_path):
    # (c) cut_by_task_wall_cap -> 판정 1 FAIL
    r = CS.compare(_synth(tmp_path, {("v10_temp10", "rich_3934"): "cut_by_task_wall_cap"}))
    assert r["aggregate"]["v10_temp10"]["harness_errors"] == 1
    assert all(v["conditions"][0]["pass"] is False for v in r["judgment"]["candidates"].values())


def test_c_incomplete_makes_j3_unmeasurable():
    base = agg(M1=10, M5=3, M5c=2)
    r = CS.judge({"v10_temp10": base, "v14_editfallback": agg(M1=2, M5=3, M5c=2), "v18_cmdedit": agg(M1=2, M5=3, M5c=2)}, "v10_temp10", ["v14_editfallback", "v18_cmdedit"], 5, 3)
    assert r["pick"] is None and all(c["verdict"] == "측정 불가" for c in r["candidates"].values())     # 완주 5 < 6
    r = CS.judge({"v10_temp10": base, "v14_editfallback": agg(M1=2, M5=3, M5c=2), "v18_cmdedit": agg(M1=2, M5=3, M5c=2)}, "v10_temp10", ["v14_editfallback", "v18_cmdedit"], 7, 1)
    assert all(c["verdict"] == "측정 불가" for c in r["candidates"].values())                           # 완주 대조 1 < 2
    r = CS.judge({"v10_temp10": base, "v14_editfallback": agg(M1=2, M5=3, M5c=2), "v18_cmdedit": agg(M1=2, M5=3, M5c=2)}, "v10_temp10", ["v14_editfallback", "v18_cmdedit"], 6, 2)
    assert all(c["verdict"] == "PASS" for c in r["candidates"].values())


def test_edit_ref_metrics(tmp_path):
    import json
    def st(cmd, obs, name="run_command"):
        return {"tool_calls": [{"function_name": name, "arguments": {"command": cmd} if name == "run_command" else {"path": "a"}}], "observation": {"content": obs}}
    ok = json.dumps({"status": "ok", "stdout": "", "stderr": "", "exit_code": 0})
    bad = json.dumps({"status": "error", "error_type": "CommandError", "error_message": "x", "details": {"exit_code": 1}})
    tr = {"steps": [
        st("python - <<'EOF'\nprint(1)\nEOF", ok),                       # 편집 시도, 정상
        st("cat > a.py <<'EOF'\nx\n", bad + " here-document at line 1 delimited by end-of-file"),   # 시도, 오류
        st("sed -i 's/a/b/' a.py", ok),                                # 시도, 정상
        st("grep -n foo a.py 2>&1 | head", ok),                        # 편집 아님
        st("ls > /dev/null", ok),                                      # 편집 아님
        st("", json.dumps({"status": "error", "error": "INVALID_ARGUMENTS missing required"}), "edit_file"),   # 파일 도구 거부
    ]}
    p = tmp_path / "trace_x.json"
    p.write_text(json.dumps(tr))
    m = CS.edit_ref_metrics(str(p))
    assert (m["cmd_edit_attempts"], m["cmd_edit_errors"]) == (3, 1) and (m["file_tool_calls"], m["file_tool_rejected"]) == (1, 1)
