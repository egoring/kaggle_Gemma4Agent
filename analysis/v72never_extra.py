"""analysis/v72never_extra.py : compare_v72never 보조 표(카드 t_ce94029d). 판정(v72never_verdict.py)은 바꾸지 않고 읽기만 한다. 정답 patch 본문은 읽지도 출력하지도 않는다.
사용: .venv/bin/python analysis/v72never_extra.py --bundle-dir <pull한 compare/v72_nog_tools40> --records <records.jsonl> --grades <v4_grade jsonl> --verdict-json <v72never_verdict.json>
출력 1) 실행별 소스 편집 목록(과금 호출 번호, 도구, 경로, 28 이하/초과)  2) 28 초과 편집이 있는 실행의 요약  3) 미해결 실행 실패 분류(AGENTS.md §4) + 로그 경로.
"""
import argparse
import difflib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v68late_verdict import OLD_CAP  # noqa: E402
from v71late_verdict import PATH_KEYS, read_jsonl, run_dir  # noqa: E402
from v72never_verdict import billed_calls  # noqa: E402


def edit_rows(trace):
    d = json.load(open(trace, encoding="utf-8"))
    calls = billed_calls(d)
    flat = [tc for st in d.get("steps", []) for tc in (st.get("tool_calls") or [])]
    assert len(flat) == len(calls)
    out = []
    for tc, c in zip(flat, calls):
        if c["src_edit"] and c["n"] is not None:
            a = tc.get("arguments") if isinstance(tc.get("arguments"), dict) else {}
            p = next((a[k] for k in PATH_KEYS if k in a), "") or ("(run_command)" if tc.get("function_name") == "run_command" else "")
            out.append({"n": c["n"], "name": c["name"], "path": p})
    return out


def classify(r, g, has_patch):
    """미해결 실행 한 줄 분류. 해결이면 None."""
    if g and g.get("resolved"):
        return None
    if not has_patch:
        base = "빈 패치"
    elif g is None:
        base = "채점 행 없음"
    elif g.get("harness_error"):
        base = "채점 오류"
    elif g.get("error"):
        base = "패치 적용 실패(채점 error 필드 있음)"
    else:
        base = "테스트 실패"
    bh = r.get("budget_hit")
    tail = {"tool": " (도구 상한 40회에서 끝)", "time": " (8분 상한에서 끝)", "turns": " (턴 상한)"}.get(bh, " (자체 종료/제출)")
    return base + tail


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-dir", required=True)
    ap.add_argument("--records", required=True)
    ap.add_argument("--grades", required=True)
    a = ap.parse_args()
    recs = sorted([r for r in read_jsonl(a.records) if r.get("status") != "skipped_time_guard"], key=lambda r: r.get("run_index", r.get("order_index")))
    grades = {int(g["run_index"]): g for g in read_jsonl(a.grades)}
    print("== 1) 실행별 성공 소스 편집(과금 호출 번호) ==")
    late_runs = []
    for r in recs:
        i = r["run_index"]
        tp = os.path.join(run_dir(a.bundle_dir, r), "traces", f"trace_{r['instance_id']}.json")
        er = edit_rows(tp) if os.path.exists(tp) else []
        le = [e for e in er if e["n"] <= OLD_CAP]
        gt = [e for e in er if e["n"] > OLD_CAP]
        res = bool(grades.get(i, {}).get("resolved"))
        print(f"  {i:2d} {r['instance_id']:14s} resolved={int(res)} 편집 {len(er)}건(28이하 {len(le)} / 초과 {len(gt)}) 번호={[e['n'] for e in er]}")
        if res and gt:
            late_runs.append((i, r["instance_id"], er))
    print("\n== 2) 해결 실행 중 28 초과 편집이 있는 실행 ==")
    for i, iid, er in late_runs:
        print(f"  run {i} {iid}: " + "; ".join(f"#{e['n']} {e['name']} {e['path']}" for e in er))
    print("\n== 2b) 늦은(28 초과) 편집의 내용 요약(에이전트가 한 편집이며 정답 patch 가 아님) ==")
    for i, iid, er in late_runs:
        r = next(x for x in recs if x["run_index"] == i)
        d = json.load(open(os.path.join(run_dir(a.bundle_dir, r), "traces", f"trace_{iid}.json"), encoding="utf-8"))
        calls = billed_calls(d)
        flat = [tc for st in d.get("steps", []) for tc in (st.get("tool_calls") or [])]
        for tc, c in zip(flat, calls):
            if c["src_edit"] and c["n"] is not None and c["n"] > OLD_CAP and isinstance(tc.get("arguments"), dict):
                ar = tc["arguments"]
                print(f"  run {i} #{c['n']} {c['name']} {ar.get('filepath')} old={len(ar.get('old_string') or '')}자 new={len(ar.get('new_string') or '')}자")
                print("      new_string 앞 300자: " + repr((ar.get("new_string") or "")[:300]))
                dl = list(difflib.unified_diff((ar.get("old_string") or "").splitlines(), (ar.get("new_string") or "").splitlines(), lineterm="", n=0))
                print("      old->new diff(앞 24줄): " + " | ".join(x for x in dl[2:26]))
        pf = os.path.join(run_dir(a.bundle_dir, r), "patches", f"{iid}.patch")
        ptxt = open(pf, encoding="utf-8", errors="replace").read() if os.path.exists(pf) else ""
        print(f"  run {i} 최종 에이전트 패치: {len(ptxt)}자, 'DEBUG' 포함 줄 {sum(1 for l in ptxt.splitlines() if l.startswith('+') and 'DEBUG' in l)}개, print( 추가 줄 {sum(1 for l in ptxt.splitlines() if l.startswith('+') and 'print(' in l)}개")
    print("\n== 3) 미해결 실행 실패 분류 ==")
    cnt = {}
    for r in recs:
        i = r["run_index"]
        rd = run_dir(a.bundle_dir, r)
        pd = os.path.join(rd, "patches")
        has_patch = os.path.isdir(pd) and any(os.scandir(pd))
        c = classify(r, grades.get(i), has_patch)
        if c is None:
            continue
        cnt[c] = cnt.get(c, 0) + 1
        print(f"  {i:2d} {r['instance_id']:14s} {c}  err={r.get('error')} parse_err={r.get('parse_error_hits')} log={os.path.relpath(os.path.join(rd, 'logs', r['instance_id'] + '.log'))}")
    print("\n분류별 개수:")
    for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]):
        print(f"  {v:2d}  {k}")
