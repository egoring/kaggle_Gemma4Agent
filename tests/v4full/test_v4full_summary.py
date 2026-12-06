"""analysis/v4full_summary.py, src/v4full_pick.py 단위 시험 (t_4236d96f). 실행: /opt/anaconda3/bin/python -m pytest tests/v4full -q"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
sys.path.insert(0, os.path.join(ROOT, "src"))
import v4full_summary as S  # noqa: E402
import v4full_pick as P  # noqa: E402

IDS = ["fastapi_1", "fastapi_2", "fastapi_3", "fastapi_4", "fastapi_5", "rich_1", "rich_2", "rich_3", "rich_4", "rich_5"]


def rec(t, status="done", hit="none", patch=100, parse=0, err=None, agent=100.0, wall=120.0):
    return {"instance_id": t, "bundle": "v10_temp10", "status": status, "budget_hit": hit, "agent_patch_chars": patch,
            "parse_error_hits": parse, "error": err, "agent_wall_s": agent, "task_wall_s": wall}


def gr(t, ok, harness=False):
    return {"instance_id": t, "resolved": ok, "harness_error": harness}


def test_five_classes_and_counts():
    recs = [rec("fastapi_1"), rec("fastapi_2", patch=0), rec("fastapi_3", hit="tool"), rec("fastapi_4", parse=2), rec("fastapi_5"),
            rec("rich_1"), rec("rich_2"), rec("rich_3"), rec("rich_4"), rec("rich_5")]
    g = {t: gr(t, t in ("rich_1", "rich_2")) for t in IDS}
    logs = {"fastapi_5": "error: patch failed: x.py:3\n"}
    s = S.summarize(IDS, recs, g, grade_logs=logs)
    assert s["resolved"] == 2 and s["n"] == 10
    assert s["by_repo"] == {"fastapi": {"n": 5, "resolved": 0}, "rich": {"n": 5, "resolved": 2}}
    pt = s["per_task"]
    assert pt["fastapi_1"]["class"] == "테스트 실패" and pt["fastapi_2"]["class"] == "빈 패치" and pt["fastapi_3"]["class"] == "시간·예산 초과"
    assert pt["fastapi_4"]["class"] == "도구 루프·형식 오류" and pt["fastapi_5"]["class"] == "패치 적용 실패"
    c = s["class_counts"]
    assert c["빈 패치"] == 1 and c["테스트 실패"] == 1 + 3 and c["패치 적용 실패"] == 1  # fastapi_1 + rich_3..5
    assert sum(c.values()) == 10 - 2   # 해결 2개는 분류 없음


def test_time_guard_skipped_and_missing_records():
    recs = [rec(t) for t in IDS[:6]] + [{"instance_id": t, "bundle": "v10_temp10", "status": "skipped_time_guard", "budget_hit": "none"} for t in IDS[6:8]]   # rich_3~ 은 기록 자체가 없음
    g = {t: gr(t, True) for t in IDS[:6]}
    s = S.summarize(IDS, recs, g)
    assert s["resolved"] == 6
    assert s["class_counts"][S.NOT_RUN] == 4        # 기록된 skipped 2 + 기록 없음 2
    assert s["time"]["status"]["skipped_time_guard"] == 2
    assert sum(s["time"]["budget_hit"].values()) == 6   # skipped 는 budget_hit 에 세지 않는다


def test_ungraded_and_harness_error_not_counted_resolved():
    recs = [rec(t) for t in IDS]
    g = {t: gr(t, True) for t in IDS[:8]}
    g["rich_1"] = gr("rich_1", True, harness=True)   # harness_error 는 해결로 세지 않는다
    s = S.summarize(IDS, recs, g)                     # fastapi 중 2개(rich_4, rich_5)는 채점 행 없음
    assert s["resolved"] == 8 - 1
    assert s["class_counts"][S.NO_GRADE] == 1 + 2


def test_status_cut_and_exception_mapping():
    recs = [rec("fastapi_1", status="cut_by_task_wall_cap", patch=0), rec("fastapi_2", status="exception", patch=0)]
    s = S.summarize(["fastapi_1", "fastapi_2"], recs, {t: gr(t, False) for t in ("fastapi_1", "fastapi_2")})
    assert s["per_task"]["fastapi_1"]["class"] == "시간·예산 초과"
    assert s["per_task"]["fastapi_2"]["class"] == "도구 루프·형식 오류" and s["harness_exceptions"] == 1


def test_time_distribution():
    recs = [rec(f"fastapi_{i}", agent=float(i * 10), wall=float(i * 10 + 20)) for i in range(1, 6)] + [rec("rich_1", agent=500.0, wall=520.0, hit="time")]
    t = S.time_stats(recs)
    assert t["agent_wall_s"]["n"] == 6 and t["agent_wall_s"]["max"] == 500.0 and t["agent_wall_s"]["median"] == 35.0
    assert t["by_repo"]["rich"]["mean"] == 520.0 and t["budget_hit"]["time"] == 1


def test_gold_features_and_bins():
    patch = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,2 @@\n-x\n+y\n@@ -9 +9 @@\n-p\n+q\n"
             "diff --git a/n.py b/n.py\nnew file mode 100644\n--- /dev/null\n+++ b/n.py\n@@ -0,0 +1 @@\n+z\n")
    f = S.gold_features(patch)
    assert f == {"files": 2, "hunks": 3, "lines": 5, "new_file": True}   # '+++'/'---' 헤더는 줄 수에서 제외
    recs = [rec("fastapi_1"), rec("fastapi_2")]
    g = {"fastapi_1": gr("fastapi_1", True), "fastapi_2": gr("fastapi_2", False)}
    one = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x\n+y\n"
    s = S.summarize(["fastapi_1", "fastapi_2"], recs, g, golds={"fastapi_1": one, "fastapi_2": patch})
    fb = {r["bin"]: r for r in s["features"]["files"]}
    assert fb["1"] == {"bin": "1", "n": 1, "resolved": 1} and fb["2"]["n"] == 1 and fb["2"]["resolved"] == 0
    nf = {r["bin"]: r for r in s["features"]["new_file"]}
    assert nf["yes"]["n"] == 1 and nf["no"]["resolved"] == 1


def test_history_crosstab():
    ids = ["rich_1", "rich_2", "rich_3", "rich_4"]
    hist = [{"rich_1": True, "rich_2": True, "rich_3": False}, {"rich_1": True, "rich_2": False, "rich_3": False}]
    cur = {"rich_1": True, "rich_2": True, "rich_3": True, "rich_4": False}
    h = S.history_table(hist, cur, ids)
    assert h["n_overlap"] == 3                      # rich_4 는 과거 기록 없음
    assert h["rows"]["rich_1"]["category"] == "항상 품" and h["rows"]["rich_2"]["category"] == "가끔 품" and h["rows"]["rich_3"]["category"] == "한 번도 못 품"
    assert h["matrix"]["한 번도 못 품"] == {"n": 1, "now_resolved": 1, "now_unresolved": 0, "now_ungraded": 0}   # 뒤집힌 과제


def test_render_runs():
    recs = [rec(t) for t in IDS]
    g = {t: gr(t, t.startswith("rich")) for t in IDS}
    txt = S.render(S.summarize(IDS, recs, g, golds={}, history=[{"rich_1": False}]))
    assert "해결 수: 5/10" in txt and "과거 v10 V4 채점과의 대조" in txt


def test_pick_order_deterministic_and_interleaved():
    a, b = P.order(), P.order()
    ids = open(os.path.join(ROOT, "data", "valset", "valset_v4.txt")).read().split()
    assert a == b and sorted(a) == sorted(ids) and len(a) == 108
    reps = [P.repo_of(t) for t in a]
    run = best = 1
    for x, y in zip(reps, reps[1:]):
        run = run + 1 if x == y else 1
        best = max(best, run)
    assert best <= 2                                  # 같은 저장소가 3개 이상 연달아 나오지 않는다
    assert {r: reps.count(r) for r in set(reps)} == {"fastapi": 60, "rich": 45, "requests": 2, "httpx": 1}
    assert reps[:54].count("fastapi") == 30 or abs(reps[:54].count("fastapi") - 30) <= 1   # 앞 절반에도 고르게 퍼진다


def test_gold_features_headerless_tasks_jsonl_format():
    # data/raw/tasks.jsonl 의 patch 는 diff --git 없이 ---/+++ 쌍으로 시작한다. 지워진 줄이 '-- '로 시작해도 헤더로 세지 않는다.
    p = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,1 @@\n--- note\n+y\n--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+z\n"
    assert S.gold_features(p) == {"files": 2, "hunks": 2, "lines": 3, "new_file": True}


# ---- 채점기 출력 모양(빈 패치 과제는 채점 행이 없다) ----
def test_grader_shape_empty_patch_no_row():
    recs = [rec("fastapi_1", patch=0), rec("fastapi_2")]
    s = S.summarize(["fastapi_1", "fastapi_2"], recs, {"fastapi_2": gr("fastapi_2", True)})   # fastapi_1: 행 없음
    assert s["per_task"]["fastapi_1"]["class"] == "빈 패치" and s["resolved"] == 1
    assert s["class_counts"][S.NO_GRADE] == 0


def test_grader_shape_cut_and_exception_no_row():
    recs = [rec("fastapi_1", status="cut_by_task_wall_cap", patch=0, hit="time"), rec("fastapi_2", status="cut_by_time_guard", patch=0),
            rec("fastapi_3", status="exception", patch=0, err="boom")]
    s = S.summarize(["fastapi_1", "fastapi_2", "fastapi_3"], recs, {})
    pt = s["per_task"]
    assert pt["fastapi_1"]["class"] == "시간·예산 초과" and pt["fastapi_2"]["class"] == "시간·예산 초과"
    assert pt["fastapi_3"]["class"] == "도구 루프·형식 오류" and s["class_counts"][S.NO_GRADE] == 0


def test_grader_shape_empty_patch_budget_tool_no_row():
    s = S.summarize(["rich_1"], [rec("rich_1", patch=0, hit="tool")], {})
    assert s["per_task"]["rich_1"]["class"] == "시간·예산 초과"


def test_patch_present_but_no_row_is_no_grade():
    s = S.summarize(["fastapi_1"], [rec("fastapi_1", patch=50)], {})
    assert s["per_task"]["fastapi_1"]["class"] == S.NO_GRADE and s["resolved"] == 0
