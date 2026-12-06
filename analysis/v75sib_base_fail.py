"""analysis/v75sib_base_fail.py : compare_v75sib 기준 번들(BASE) 실패 분류 (AGENTS §4: 분류별 개수는 기준 번들과 나란히). t_d520dce4 리뷰 r1 🔴1.

판정 스크립트(v75sib_verdict.py, 사전 등록 636c69c)와 판정 문구는 건드리지 않는다. 이 스크립트는 사후 보조 집계이며 판정에 쓰지 않는다.
분류 규칙은 프로젝트의 기존 5분류 함수 src/abv2/abv2_lib.py::classify_failure 를 그대로 쓴다(새 규칙을 만들지 않는다):
  패치 적용 실패 > 시간·예산 초과 > 도구 루프·형식 오류 > 빈 패치 > 테스트 실패 (미해결 실행마다 정확히 하나)
  패치 적용 실패  : Docker 채점 로그(<채점>.logs/<iid>.log)나 채점 행 error / records.error 에 'Failed to apply' 등(APPLY_FAIL_RE)
  시간·예산 초과  : records.budget_hit 이 tool / time / turns
  도구 루프·형식 오류: records.parse_error_hits > 0 또는 records.error 에 loop 표지(LOOP_RE)
  빈 패치         : records.agent_patch_chars == 0
  테스트 실패     : 위 어느 것도 아니고 채점이 resolved=False
입력(이미 있는 파일만, 정답 패치·이슈 본문은 읽지도 출력하지도 않는다):
  BASE 실행 목록 = indeprepro.list_runs() 중 같은 5과제 · 번들 v10_temp10 / v36_nograph (verdict 스크립트의 load_base와 같은 선택)
  실행별 records.jsonl = data/<compare_X>_gpu/compare/records.jsonl (abv2는 reviewer-bot 캐시의 abv2/records.jsonl)
  실행별 채점 행·로그 = results/compare_X/v4_grade_<번들>.jsonl(.logs/) (abv2는 results/v3_abv2/<번들>.jsonl(.logs/), V3 채점기)
  에이전트 패치 파일 = list_runs()의 patch 경로 (records.agent_patch_chars 와 비어 있음이 같은지 교차 확인)
v75 = results/compare_v75sib (raw records + v4_grade_v75_nog_sibling.jsonl + _grade_run_NN_<iid>.logs + patches), 핵심 5과제 15실행(대조 rich_3718 제외).
사용: python analysis/v75sib_base_fail.py [--selftest]   출력 보관: analysis/v75sib_base_fail_out.txt
"""
import argparse
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "analysis")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "abv2"))
import v75sib_verdict as V  # noqa: E402
import abv2_lib as A  # noqa: E402  (프로젝트 기존 5분류: classify_failure)

CLASSES = list(A.CLASSES)
ABV2_REC = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/records.jsonl")
NEW_RAW = os.path.join(ROOT, "results/compare_v75sib/raw/compare")
NEW_GRADE = os.path.join(ROOT, "results/compare_v75sib/v4_grade_v75_nog_sibling.jsonl")


def classify(resolved, rec, grade_error, grade_log, patch_chars):
    """미해결 실행 하나 -> (분류, 플래그 dict). 분류는 A.classify_failure 그대로. 순수 함수.
    rec: records 행(budget_hit, error, parse_error_hits, agent_patch_chars). grade_error: 채점 행 error. grade_log: Docker 채점 로그 텍스트."""
    r = dict(rec)
    r["resolved"] = resolved
    r["error"] = " | ".join(x for x in (rec.get("error"), grade_error) if x) or None
    cls = A.classify_failure(r, grade_log or "")
    flags = {
        "apply": bool(A.APPLY_FAIL_RE.search(grade_log or "") or A.APPLY_FAIL_RE.search(r["error"] or "")),
        "budget": rec.get("budget_hit") in ("tool", "time", "turns"),
        "parse": (rec.get("parse_error_hits") or 0) > 0 or bool(A.LOOP_RE.search(r["error"] or "")),
        "empty": not rec.get("agent_patch_chars") or not patch_chars,
    }
    return cls, flags


def _jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def _read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def _rel(p):
    return os.path.relpath(p, ROOT) if p.startswith(ROOT) else p


def _records_path(source):
    d = source.split("/")[0]
    return ABV2_REC if d.startswith("abv2") else os.path.join(ROOT, f"data/{d}_gpu/compare/records.jsonl")


def _grade_path(source, bundle):
    d = source.split("/")[0]
    if d.startswith("abv2"):
        return os.path.join(ROOT, f"results/v3_abv2/{bundle}.jsonl")
    return os.path.join(ROOT, f"results/{d}/v4_grade_{bundle}.jsonl")


def base_rows():
    import indeprepro as I
    runs = [r for r in I.list_runs() if r["iid"] in V.CORE_TASKS and r.get("bundle") in V.BASE_BUNDLES]
    rows, cache = [], {}
    for r in runs:
        rp, gp = _records_path(r["source"]), _grade_path(r["source"], r["bundle"])
        for p in (rp, gp):
            if p not in cache:
                cache[p] = _jl(p)
        rec = [x for x in cache[rp] if x["instance_id"] == r["iid"] and x["bundle"] == r["bundle"]]
        gr = [x for x in cache[gp] if x["instance_id"] == r["iid"]]
        assert len(rec) == 1, (r["source"], r["iid"], "records", len(rec))
        assert len(gr) == 1, (r["source"], r["iid"], "grade", len(gr))
        rec, gr = rec[0], gr[0]
        assert bool(gr["resolved"]) == bool(r["resolved"]), (r["source"], r["iid"], "resolved 불일치")
        logp = gp[:-len(".jsonl")] + f".logs/{r['iid']}.log"
        rows.append({"group": "BASE", "bundle": r["bundle"], "source": r["source"], "iid": r["iid"], "grader": r["grader"], "resolved": bool(r["resolved"]),
                     "rec": rec, "patch_chars": len(_read(r["patch"]).strip()), "grade_error": gr.get("error"), "exit": gr.get("test_exit_code"),
                     "harness_error": bool(gr.get("harness_error")), "grade_log": _read(logp), "grade_log_path": _rel(logp),
                     "paths": f"records={_rel(rp)} grade={_rel(gp)} grade_log={_rel(logp)} patch={_rel(r['patch'])} trace={_rel(r['trace'])}"})
    return rows


def new_rows():
    rec = {x["instance_id"] + "|" + str(x["order_index"]): x for x in _jl(os.path.join(NEW_RAW, "records.jsonl"))}
    gr = {x["run_index"]: x for x in _jl(NEW_GRADE)}
    bdir = os.path.join(NEW_RAW, "v75_nog_sibling", "runs")
    rows = []
    for rn in sorted(os.listdir(bdir)):
        idx, iid = rn.split("_", 1)
        if iid not in V.CORE_TASKS:
            continue
        rc, g = rec[iid + "|" + str(int(idx))], gr[int(idx)]
        pd = os.path.join(bdir, rn, "patches")
        ptxt = "".join(_read(os.path.join(pd, f)) for f in sorted(os.listdir(pd))) if os.path.isdir(pd) else ""
        logp = os.path.join(ROOT, f"results/compare_v75sib/_grade_run_{rn}.logs/{iid}.log")
        rows.append({"group": "v75", "bundle": "v75_nog_sibling", "source": "compare_v75sib", "iid": iid, "grader": "v4", "resolved": bool(g["resolved"]),
                     "rec": rc, "patch_chars": len(ptxt.strip()), "grade_error": g.get("error"), "exit": g.get("test_exit_code"),
                     "harness_error": bool(g.get("harness_error")), "grade_log": _read(logp), "grade_log_path": _rel(logp),
                     "paths": f"records={_rel(os.path.join(NEW_RAW, 'records.jsonl'))} grade={_rel(NEW_GRADE)} grade_log={_rel(logp)} patch={_rel(pd)} trace={_rel(os.path.join(bdir, rn, 'traces', 'trace_' + iid + '.json'))}"})
    return rows


def summarize(rows):
    out = {}
    for b in sorted({r["bundle"] for r in rows}):
        rs = [r for r in rows if r["bundle"] == b]
        c = Counter(r["cls"] for r in rs if not r["resolved"])
        out[b] = (len(rs), sum(1 for r in rs if r["resolved"]), c)
    return out


def selftest():
    base = {"budget_hit": "none", "error": None, "parse_error_hits": 0, "agent_patch_chars": 100}
    cases = [
        (dict(base), None, "", 100, "테스트 실패"),
        (dict(base, agent_patch_chars=0), None, "", 0, "빈 패치"),
        (dict(base), "Failed to apply agent patch", "", 100, "패치 적용 실패"),
        (dict(base), None, "error: patch failed: foo.py:3", 100, "패치 적용 실패"),            # 채점 로그에서
        (dict(base, budget_hit="time", error="Agent exceeded session timeout (8.0 min)"), None, "", 100, "시간·예산 초과"),
        (dict(base, budget_hit="tool"), None, "", 100, "시간·예산 초과"),
        (dict(base, budget_hit="tool", agent_patch_chars=0), None, "", 0, "시간·예산 초과"),     # 예산 소진으로 비면 시간·예산 초과
        (dict(base, parse_error_hits=2), None, "", 100, "도구 루프·형식 오류"),
        (dict(base, budget_hit="tool", parse_error_hits=2), None, "", 100, "시간·예산 초과"),   # 예산이 형식보다 먼저
        (dict(base, budget_hit="tool"), "Failed to apply", "", 100, "패치 적용 실패"),          # 적용 실패가 예산보다 먼저
        ({"budget_hit": None, "error": None}, None, "", 100, "빈 패치"),                       # 값이 없는 옛 records(agent_patch_chars 없음)
        (dict(base, error="repeated tool call detected"), None, "", 100, "도구 루프·형식 오류"),
    ]
    for rec, ge, log, pc, want in cases:
        got, _ = classify(False, rec, ge, log, pc)
        assert got == want, (rec, ge, log, got, want)
    got, _ = classify(True, dict(base), None, "", 100)
    assert got is None
    print(f"selftest {len(cases) + 1}/{len(cases) + 1} PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    selftest()
    if a.selftest:
        return
    base, new = base_rows(), new_rows()
    for r in base + new:
        r["cls"], r["flags"] = classify(r["resolved"], r["rec"], r["grade_error"], r["grade_log"], r["patch_chars"])
        # 교차 확인: records 의 agent_patch_chars 와 패치 파일의 비어 있음이 같은 방향이어야 한다.
        assert (not r["rec"].get("agent_patch_chars")) == (not r["patch_chars"]), (r["source"], r["iid"], "patch 길이 불일치", r["rec"].get("agent_patch_chars"), r["patch_chars"])
        if not r["resolved"]:
            assert r["grade_log"], (r["source"], r["iid"], "채점 로그 없음", r["grade_log_path"])
    print("\n== 실행별 (BASE 27 + v75 핵심 15): 번들 | 출처 | 과제 | 채점기 | 결과 | 패치 글자 | budget_hit | records.error | parse_hits | 채점 error | 채점 로그에 적용 실패 표지 | exit | 분류")
    for r in base + new:
        rc = r["rec"]
        print(f"{r['bundle']:16s} {r['source']:27s} {r['iid']:14s} {r['grader']} {'해결' if r['resolved'] else '미해결':3s} patch={r['patch_chars']:>5} budget={rc.get('budget_hit')} rec_err={rc.get('error')!r} "
              f"parse={rc.get('parse_error_hits')} grade_err={r['grade_error']!r} log_apply_fail={bool(A.APPLY_FAIL_RE.search(r['grade_log']))} exit={r['exit']} harness_err={r['harness_error']} -> {r['cls'] or '(해결)'}")
    print("\n== 경로(실행별 records / 채점 행 / 채점 로그 / 패치 / trace)")
    for r in base + new:
        print(f"{r['source']:27s} {r['iid']:14s} {r['paths']}")
    sb, sn = summarize(base), summarize(new)
    print("\n== 번들별 실패 분류 (미해결 실행 수. v75는 핵심 5과제 15실행, 대조 rich_3718 제외. 분류 함수 = src/abv2/abv2_lib.py::classify_failure)")
    print(f"{'번들':18s} {'실행':>4s} {'해결':>4s} {'미해결':>6s} " + " ".join(f"{c:>12s}" for c in CLASSES))
    tot, ntot, rtot = Counter(), 0, 0
    for b, (n, res, c) in list(sb.items()) + [("BASE 합계", (None, None, None))] + list(sn.items()):
        if b == "BASE 합계":
            print(f"{'BASE 합계':18s} {ntot:>4d} {rtot:>4d} {ntot - rtot:>6d} " + " ".join(f"{tot.get(k, 0):>12d}" for k in CLASSES))
            continue
        print(f"{b:18s} {n:>4d} {res:>4d} {n - res:>6d} " + " ".join(f"{c.get(k, 0):>12d}" for k in CLASSES))
        if b in V.BASE_BUNDLES:
            tot.update(c)
            ntot += n
            rtot += res
    print("\n== 겹침(우선순위로 하나에만 센 실행의 다른 플래그)")
    n_overlap = 0
    for r in base + new:
        if r["resolved"]:
            continue
        extra = [k for k, v in r["flags"].items() if v]
        if len(extra) > 1:
            n_overlap += 1
            print(f"{r['bundle']} {r['source']} {r['iid']}: 분류={r['cls']}, 플래그={extra}")
    if not n_overlap:
        print("(없음)")
    print("\n== 시간·예산 초과로 센 실행의 budget_hit / 채점 exit / 패치 글자")
    for r in base + new:
        if not r["resolved"] and r["cls"] == "시간·예산 초과":
            print(f"{r['bundle']} {r['source']} {r['iid']}: budget_hit={r['rec'].get('budget_hit')} exit={r['exit']} 패치글자={r['patch_chars']}")
    print("\n== 확인용 분포(미해결 실행)")
    print("채점 행 error:", dict(Counter(r["grade_error"] for r in base + new if not r["resolved"])))
    print("채점 로그의 적용 실패 표지:", dict(Counter(bool(A.APPLY_FAIL_RE.search(r["grade_log"])) for r in base + new if not r["resolved"])))
    print("budget_hit:", dict(Counter((r["group"], r["rec"].get("budget_hit")) for r in base + new if not r["resolved"])))
    print("채점 exit:", dict(Counter((r["group"], r["exit"]) for r in base + new if not r["resolved"])))
    print("패치가 빈 실행:", sum(1 for r in base + new if not r["patch_chars"]), "/ 전체", len(base + new))
    v3 = [r for r in base if r["grader"] == "v3"]
    print(f"\n주의: BASE 중 abv2 {len(v3)}행은 V3 채점기 결과다(나머지는 V4). 분류에는 records·채점 error·채점 로그만 쓰며 해결 여부는 각 채점 파일 값 그대로다.")


if __name__ == "__main__":
    main()
