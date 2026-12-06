"""analysis/v4full_summary.py : V4 108과제 기준선(v10_temp10) 실행의 채점·집계 (kanban t_4236d96f). CPU·로컬 Docker만. 정답 패치 본문은 출력하지 않는다(특징 수치만).

입력
  --run-dir   커널 출력의 compare 폴더(records.jsonl 과 <번들>/{patches,test_outputs,task_results.jsonl} 가 있는 곳)
  --grade     로컬 V4 채점 결과 jsonl (grade_patches_v3.py 출력). --run-grade 를 주면 먼저 채점기를 돌려 만든다.
  --history   과거 v10 V4 채점 결과 jsonl 들(기본: results/v4_abv2/v10_temp10.jsonl, results/compare_*/v4_grade_v10_temp10.jsonl). 파일 1개 = 1회 실행.
채점 (--run-grade)
  .venv/bin/python src/grade_patches_v3.py --patches-dir <run-dir>/<번들>/patches --out <grade> --v4-envs configs/valset_v4_envs.json
  (V4 환경·로컬 Docker. 커널이 낸 resolved 는 판정에 쓰지 않는다 — AGENTS §1-3)
집계
  1. 해결 수/n 과 저장소별 해결 수 (n = valset_v4 108. 미실행·채점 불가는 미해결로 세되 따로 표시)
  2. AGENTS §4 실패 분류 5종(빈 패치/패치 적용 실패/테스트 실패/시간·예산 초과/도구 루프·형식 오류)의 과제별 표와 개수
     분류는 src/abv2/abv2_lib.classify_failure 와 같은 우선순위. 보완: status 가 cut_by_task_wall_cap·cut_by_time_guard 면 시간·예산 초과,
     exception 이면 도구 루프·형식 오류(+ 하네스 예외 수를 따로 표시). skipped_time_guard 는 5종 밖의 '미실행'.
  3. 시간 분포(agent_wall_s, task_wall_s: 평균/중앙/p90/최대, 저장소별)와 budget_hit(tool/time/turns/none)
  4. 과제 특징별 해결률: 정답 패치의 파일 수·hunk 수·변경 줄 수·새 파일 여부 (tasks.jsonl 의 patch 에서 수치만 뽑는다)
  5. 과거 v10 V4 채점 결과와의 대조: 과거 실행 ≥1회인 과제를 과거 기준 항상/가끔/한 번도 못 품으로 나누고 이번 결과와 교차
사용: .venv/bin/python analysis/v4full_summary.py --run-dir data/v4full_v10_gpu/compare [--run-grade] [--json out.json]
"""
import argparse
import glob
import json
import os
import statistics
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "abv2"))
import abv2_lib as L  # noqa: E402

BUNDLE = "v10_temp10"
CLASSES = L.CLASSES   # ("빈 패치", "패치 적용 실패", "테스트 실패", "시간·예산 초과", "도구 루프·형식 오류")
NOT_RUN = "미실행(skipped_time_guard)"
NO_GRADE = "채점 불가(harness_error/행 없음)"


def load_jsonl(path):
    out = []
    if path and os.path.exists(path):
        for ln in open(path, encoding="utf-8", errors="replace"):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def repo_short(iid):
    return iid.rsplit("_", 1)[0]


def gold_features(patch):
    """정답 패치 텍스트 -> 수치 특징 {files, hunks, lines, new_file}. 본문은 반환하지 않는다.
    tasks.jsonl 의 patch 는 `diff --git` 헤더 없이 `--- a/x` / `+++ b/x` 쌍으로 파일을 구분한다(git 형식 헤더가 있어도 같은 방식으로 센다).
    새 파일 = `--- /dev/null` 또는 hunk 머리 `@@ -0,0 `."""
    files = hunks = lines = 0
    new_file = False
    rows = (patch or "").splitlines()
    for k, ln in enumerate(rows):
        nxt = rows[k + 1] if k + 1 < len(rows) else ""
        if ln.startswith("--- ") and nxt.startswith("+++ "):   # 파일 헤더 쌍
            files += 1
            if ln.startswith("--- /dev/null"):
                new_file = True
        elif ln.startswith("+++ ") and k > 0 and rows[k - 1].startswith("--- "):
            continue
        elif ln.startswith("@@"):
            hunks += 1
            if ln.startswith("@@ -0,0 "):
                new_file = True
        elif ln.startswith("+") or ln.startswith("-"):
            lines += 1
    return {"files": files, "hunks": hunks, "lines": lines, "new_file": new_file}


FEATURE_BINS = {
    "files": [("1", lambda v: v == 1), ("2", lambda v: v == 2), ("3+", lambda v: v >= 3)],
    "hunks": [("1", lambda v: v == 1), ("2-3", lambda v: 2 <= v <= 3), ("4+", lambda v: v >= 4)],
    "lines": [("<=10", lambda v: v <= 10), ("11-30", lambda v: 11 <= v <= 30), (">30", lambda v: v > 30)],
    "new_file": [("no", lambda v: not v), ("yes", lambda v: bool(v))],
}


def classify(rec, graded, grade_log=""):
    """한 과제의 최종 분류. graded = 채점 행(없으면 None). 반환: None(해결) 또는 CLASSES 5종/NOT_RUN/NO_GRADE 중 하나."""
    if rec.get("status") == "skipped_time_guard":
        return NOT_RUN
    if graded is not None and graded.get("harness_error"):
        return NO_GRADE
    if graded is None:
        # swegemma 는 빈 패치면 .patch 파일을 안 쓰고 grade_patches_v3 는 *.patch 만 채점하므로 빈 패치/cut/exception 과제는 채점 행이 없는 게 정상.
        # 실제 패치(agent_patch_chars>0)가 있는데 행이 없을 때만 채점 불가.
        if rec.get("status") not in ("done", "cut_by_task_wall_cap", "cut_by_time_guard", "exception") or rec.get("agent_patch_chars"):
            return NO_GRADE
        graded = {"resolved": False}   # 빈 패치 = 미해결
    if graded.get("resolved"):
        return None
    st = rec.get("status")
    if st in ("cut_by_task_wall_cap", "cut_by_time_guard"):
        return "시간·예산 초과"
    if st == "exception":
        return "도구 루프·형식 오류"
    r2 = dict(rec)
    r2["resolved"] = False
    return L.classify_failure(r2, grade_log)


def quantiles(v):
    if not v:
        return None
    s = sorted(v)
    q = lambda p: s[min(len(s) - 1, int(p * len(s)))]
    return {"n": len(s), "mean": round(statistics.mean(s), 1), "median": round(statistics.median(s), 1), "p90": q(.9), "max": s[-1]}


def time_stats(recs):
    ran = [r for r in recs if r.get("status") == "done"]
    out = {"agent_wall_s": quantiles([r["agent_wall_s"] for r in ran if r.get("agent_wall_s") is not None]),
           "task_wall_s": quantiles([r["task_wall_s"] for r in ran if r.get("task_wall_s") is not None]), "by_repo": {}}
    for rp in sorted({repo_short(r["instance_id"]) for r in ran}):
        out["by_repo"][rp] = quantiles([r["task_wall_s"] for r in ran if repo_short(r["instance_id"]) == rp and r.get("task_wall_s") is not None])
    hits = {}
    for r in recs:
        if r.get("status") != "skipped_time_guard":
            hits[r.get("budget_hit")] = hits.get(r.get("budget_hit"), 0) + 1
    out["budget_hit"] = hits
    out["status"] = {}
    for r in recs:
        out["status"][r.get("status")] = out["status"].get(r.get("status"), 0) + 1
    return out


def history_table(history, current, task_ids):
    """history: [{id: resolved}] (파일 1개 = 1회 실행). current: {id: resolved 또는 None(미채점)}.
    과거 ≥1회인 과제 -> 과거 기준 분류(always/sometimes/never) x 이번 결과."""
    rows = {}
    for t in task_ids:
        past = [h[t] for h in history if t in h]
        if not past:
            continue
        cat = "항상 품" if all(past) else ("한 번도 못 품" if not any(past) else "가끔 품")
        rows[t] = {"past_runs": len(past), "past_resolved": sum(past), "category": cat, "now": current.get(t)}
    matrix = {}
    for cat in ("항상 품", "가끔 품", "한 번도 못 품"):
        ids = [t for t, r in rows.items() if r["category"] == cat]
        matrix[cat] = {"n": len(ids), "now_resolved": sum(1 for t in ids if rows[t]["now"] is True),
                       "now_unresolved": sum(1 for t in ids if rows[t]["now"] is False), "now_ungraded": sum(1 for t in ids if rows[t]["now"] is None)}
    return {"rows": rows, "matrix": matrix, "n_overlap": len(rows)}


def summarize(task_ids, records, grades, golds=None, history=None, grade_logs=None):
    """순수 함수. task_ids: V4 목록, records: 번들 실행 기록 목록, grades: {id: 채점 행}, golds: {id: patch 텍스트},
    history: [{id: resolved}], grade_logs: {id: 로그 텍스트}."""
    recmap = {r["instance_id"]: r for r in records}
    grade_logs = grade_logs or {}
    per_task, cls_of = {}, {}
    for t in task_ids:
        rec = recmap.get(t)
        if rec is None:
            rec = {"instance_id": t, "status": "skipped_time_guard"}   # 기록이 아예 없으면 미실행으로 본다
        g = grades.get(t)
        c = classify(rec, g, grade_logs.get(t, ""))
        resolved = bool(g and not g.get("harness_error") and g.get("resolved"))
        per_task[t] = {"repo": repo_short(t), "resolved": resolved, "class": c, "status": rec.get("status"), "budget_hit": rec.get("budget_hit"),
                       "agent_wall_s": rec.get("agent_wall_s"), "task_wall_s": rec.get("task_wall_s")}
        cls_of[t] = c
    n = len(task_ids)
    n_res = sum(v["resolved"] for v in per_task.values())
    by_repo = {}
    for rp in sorted({v["repo"] for v in per_task.values()}):
        ids = [t for t in task_ids if per_task[t]["repo"] == rp]
        by_repo[rp] = {"n": len(ids), "resolved": sum(per_task[t]["resolved"] for t in ids)}
    counts = {c: sum(1 for v in cls_of.values() if v == c) for c in list(CLASSES) + [NOT_RUN, NO_GRADE]}
    counts_repo = {rp: {c: sum(1 for t in task_ids if per_task[t]["repo"] == rp and cls_of[t] == c) for c in list(CLASSES) + [NOT_RUN, NO_GRADE]} for rp in by_repo}
    out = {"n": n, "resolved": n_res, "by_repo": by_repo, "class_counts": counts, "class_counts_by_repo": counts_repo,
           "harness_exceptions": sum(1 for r in records if r.get("status") == "exception"), "per_task": per_task, "time": time_stats(records)}
    if golds is not None:
        feats = {t: gold_features(golds[t]) for t in task_ids if t in golds}
        tab = {}
        for fname, bins in FEATURE_BINS.items():
            tab[fname] = []
            for label, fn in bins:
                ids = [t for t in feats if fn(feats[t][fname])]
                tab[fname].append({"bin": label, "n": len(ids), "resolved": sum(per_task[t]["resolved"] for t in ids)})
        out["features"] = tab
    if history is not None:
        cur = {t: (per_task[t]["resolved"] if cls_of[t] not in (NOT_RUN, NO_GRADE) else None) for t in task_ids}
        out["history"] = history_table(history, cur, task_ids)
    return out


def render(s):
    L_ = []
    p = L_.append
    p(f"## 해결 수: {s['resolved']}/{s['n']}")
    for rp, v in s["by_repo"].items():
        p(f"  - {rp}: {v['resolved']}/{v['n']}")
    p("\n## 실패 분류 (AGENTS §4)")
    for c, k in s["class_counts"].items():
        p(f"  - {c}: {k}")
    p(f"  - (참고) 하네스 예외 status=exception: {s['harness_exceptions']}")
    p("\n| 과제 | 저장소 | 분류 | status | budget_hit | agent_s | task_s |\n|---|---|---|---|---|---|---|")
    for t, v in s["per_task"].items():
        if v["class"] is not None:
            p(f"| {t} | {v['repo']} | {v['class']} | {v['status']} | {v['budget_hit']} | {v['agent_wall_s']} | {v['task_wall_s']} |")
    tm = s["time"]
    p("\n## 시간 분포 (status=done 만, 초)")
    p(f"  agent_wall_s: {tm['agent_wall_s']}\n  task_wall_s: {tm['task_wall_s']}")
    for rp, q in tm["by_repo"].items():
        p(f"  task_wall_s {rp}: {q}")
    p(f"  budget_hit: {tm['budget_hit']}\n  status: {tm['status']}")
    if "features" in s:
        p("\n## 과제 특징별 해결률 (정답 패치 수치)")
        for fname, rows in s["features"].items():
            p("  " + fname + ": " + ", ".join(f"{r['bin']}: {r['resolved']}/{r['n']}" for r in rows))
    if "history" in s:
        h = s["history"]
        p(f"\n## 과거 v10 V4 채점과의 대조 (과거 실행 ≥1회 과제 {h['n_overlap']}개)")
        for cat, m in h["matrix"].items():
            p(f"  과거 {cat}({m['n']}): 이번 해결 {m['now_resolved']} / 미해결 {m['now_unresolved']} / 미채점 {m['now_ungraded']}")
        p("| 과제 | 과거 해결/실행 | 과거 분류 | 이번 |\n|---|---|---|---|")
        for t, r in h["rows"].items():
            p(f"| {t} | {r['past_resolved']}/{r['past_runs']} | {r['category']} | {r['now']} |")
    return "\n".join(L_)


def default_history_files():
    fs = [os.path.join(ROOT, "results", "v4_abv2", "v10_temp10.jsonl")]
    fs += sorted(glob.glob(os.path.join(ROOT, "results", "compare_*", "v4_grade_v10_temp10.jsonl")))
    return [f for f in fs if os.path.exists(f)]


def load_grades(path):
    return {r["instance_id"]: r for r in load_jsonl(path)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bundle", default=BUNDLE)
    ap.add_argument("--grade", default=os.path.join(ROOT, "results", "v4full_v10", "v4_grade_v10_temp10.jsonl"))
    ap.add_argument("--run-grade", action="store_true", help="로컬 V4 채점기를 먼저 실행(Docker 필요, 이어하기 지원)")
    ap.add_argument("--history", action="append", default=None)
    ap.add_argument("--tasks", default=os.path.join(ROOT, "data", "raw", "tasks.jsonl"))
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    task_ids = open(os.path.join(ROOT, "data", "valset", "valset_v4.txt")).read().split()
    pdir = os.path.join(a.run_dir, a.bundle, "patches")
    if a.run_grade:
        os.makedirs(os.path.dirname(a.grade), exist_ok=True)
        py = os.path.join(ROOT, ".venv", "bin", "python")
        cmd = [py, os.path.join(ROOT, "src", "grade_patches_v3.py"), "--patches-dir", pdir, "--out", a.grade, "--v4-envs", "configs/valset_v4_envs.json"]
        print("RUN", " ".join(cmd), flush=True)
        rc = subprocess.run(cmd, cwd=ROOT).returncode
        if rc != 0:
            print("grader exit", rc)
            return rc
    grades = load_grades(a.grade)
    logdir = os.path.splitext(a.grade)[0] + ".logs"
    logs = {}
    for t in task_ids:
        lp = os.path.join(logdir, f"{t}.log")
        if os.path.exists(lp):
            logs[t] = open(lp, encoding="utf-8", errors="replace").read()
    records = [r for r in load_jsonl(os.path.join(a.run_dir, "records.jsonl")) if r.get("bundle") == a.bundle]
    golds = {r.get("instance_id"): r.get("patch") for r in load_jsonl(a.tasks) if r.get("instance_id") in set(task_ids)}
    hist = [{i: bool(r.get("resolved")) for i, r in load_grades(f).items() if not r.get("harness_error")} for f in (a.history or default_history_files())]
    s = summarize(task_ids, records, grades, golds, hist, logs)
    print(render(s))
    if a.json:
        json.dump(s, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
