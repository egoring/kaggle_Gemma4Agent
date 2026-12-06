"""analysis/root_nosubmit_doc.py : root_nosubmit.py 의 결과로 docs/root_nosubmit_analysis.md 를 만든다 (수치와 정의만; 결론 문장 없음)."""
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOC = os.path.join(ROOT, "docs", "root_nosubmit_analysis.md")


def cs(x):
    return "-" if x is None else f"{x[0]}/{x[1]}"


def fnum(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def res(x):
    return "없음" if x is None else ("Y" if x else "N")


def table(head, body):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in body]
    return "\n".join(out)


def write_doc(rows, sec2, tg, tg52, te, tc):
    L = []
    a = L.append
    v10 = [r for r in rows if r["bundle"] == "v10_temp10"]
    v28 = [r for r in rows if r["bundle"] == "v28_reviewtool"]
    mm = sec2["recon_mismatch"]
    a("# 루트 행동 분석: submit_patch 가 없을 때 루트가 더 고치는가 (kanban t_23e70f26, CPU만)\n")
    a("이 문서는 수치와 정의만 적는다. 해석·결론은 reviewer-bot 몫이다. 생성: `python3 analysis/root_nosubmit.py` (`analysis/root_nosubmit_doc.py` 가 이 문서를 쓴다). 원자료: `results/root_nosubmit/*.json`.\n")
    a("## 0. 입력과 정의\n")
    a("- 실행: `data/compare_{v20,v22,v23,v24,budget,v28}_gpu/compare/` 의 `v10_temp10` **%d 실행**(비교별 11·11·11·11·8·11) + `v28_reviewtool` **%d 실행** = **%d 행**." % (len(v10), len(v28), len(rows)))
    a("  카드 본문의 \"v10 52실행\"은 v28 비교의 v10 11실행을 뺀 5개 비교(11+11+11+11+8)의 값이다. 이 표는 6개 비교 전체 63을 싣고, 열 `cmp` 로 구분한다(52 부분집합은 `cmp != v28`). 빠진 실행 0.")
    a("- 루트/reviewer 구분: trace 의 `tool_call.extra.author` (`swe_agent` = 루트, `reviewer` = reviewer 내부). reviewer 호출 자체(`function_name == reviewer`)는 루트 호출이지만 `루트 호출 수`에서는 뺀다.")
    a("- `루트 호출 수` = 루트 도구 호출(submit_patch 포함, reviewer 호출 제외). `예산 집계` = 그중 하네스 예산에 세는 호출(`reviewtool_summary.UNCOUNTED_TOOLS`·`_rejected_obs` 규칙, 같은 정의).")
    a("- `소스 편집 수` = 성공(`status == ok`)한 루트 `edit_file`·`write_file` 호출 중, 대상이 소스 .py(`is_source_py`: tests·docs·conftest 아님)이고 **저장소 스냅샷(`data/raw/snapshots/<id>.tgz`)에 원래 있던 파일**인 것. `편집 파일 수` = 그 고유 파일 수.")
    a("- `끝난 방식`: submit(루트가 submit_patch 호출) / reviewer(루트가 reviewer 호출) / nudge 뒤 대체 채점 / time_cap(`agent_error` 에 session timeout, `budget_hit == time`, 또는 에이전트 시간 >= 480초) / budget(`budget_hit == tool`) / other_no_submit. 우선순위 reviewer > submit > time_cap > budget > other. **nudge 는 기존 번들에 없는 방식이라 해당 실행 0**(trace 의 두 번째 user step 수 = 전 실행 합계 %d)." % sum(r["nudges"] for r in rows))
    a("- 해결 여부 = 같은 비교 폴더의 로컬 V4 채점(`results/compare_<cmp>/v4_grade_<bundle>.jsonl`). 모든 63+11 실행에 채점 파일이 있다(없으면 \"없음\").")
    a("- 정답 hunk 커버리지 = `reviewtool_summary.coverage_all`(±60행, 분모는 모든 정답 소스 hunk). **최종 커버리지** = 최종 패치(`patches/<id>.patch`) 기준(공식). **시점 커버리지** = 아래 재구성 패치 기준.")
    a("- 편집 재구성: 원본 파일을 스냅샷 tgz 에서 읽고, 루트 `edit_file` 의 observation `diff`(truncated 이면 old/new_string)를 순서대로 적용, `write_file` 은 내용 교체. 원본 대비 `difflib.SequenceMatcher` unified diff(맥락 3줄)로 패치를 만들고 기존 파일만 포함(새 파일 repro 등 제외). 시점 K = 루트 호출 순번 <= K 인 편집만 적용.")
    a("- 셸(`run_command`)로 한 파일 수정(sed -i, `>`/`>>`, tee, python open(w), git checkout/stash/apply 등)은 재구성에 들어가지 않는다. 시점 K 이전에 그런 쓰기(저장소 스냅샷에 원래 있던 파일 대상, 대상 불명은 포함으로 처리)나 편집 적용 실패가 있으면 그 시점은 `재구성 불가`이며, K 뒤에 루트 편집이 전혀 없으면 `정확`(최종 값)이다.\n")

    a("## 1. 실행별 루트 지표 (%d행)\n" % len(rows))
    body = []
    for r in rows:
        body.append([r["cmp"], "v28" if r["bundle"] == "v28_reviewtool" else "v10", r["iid"], r["root_calls"], r["root_calls_counted"], r["src_edits"], r["src_files"],
                     r["end_mode"], r["budget_hit"], fnum(r["agent_s"]), res(r["resolved"]), cs(r["cov_final"])])
    a(table(["cmp", "번들", "과제", "루트 호출", "예산 집계", "소스 편집", "편집 파일", "끝난 방식", "budget_hit", "에이전트 시간(s)", "해결", "최종 커버리지"], body))
    from collections import Counter
    a("\n끝난 방식 집계: v10 %s / v28 %s\n" % (dict(Counter(r["end_mode"] for r in v10)), dict(Counter(r["end_mode"] for r in v28))))
    a("합계(평균): v10 루트 호출 %.1f, 소스 편집 %.2f, 해결 %d/%d; v28 루트 호출 %.1f, 소스 편집 %.2f, 해결 %d/%d.\n" % (
        statistics.mean(r["root_calls"] for r in v10), statistics.mean(r["src_edits"] for r in v10), sum(bool(r["resolved"]) for r in v10), len(v10),
        statistics.mean(r["root_calls"] for r in v28), statistics.mean(r["src_edits"] for r in v28), sum(bool(r["resolved"]) for r in v28), len(v28)))

    a("## 2. 시점별 커버리지\n")
    a("### 2-1. v10: 첫 submit_patch 시점 vs 최종\n")
    a("근거 열: **정확** = 첫 submit 뒤 루트 edit_file·write_file 이 없고 저장소 기존 파일을 쓰는 run_command 도 없다 → 시점 커버리지 = 최종 커버리지(공식). **재구성** = 편집 도구 호출 재구성 값(ord<=K 에 적용 실패·기존 파일 셸 쓰기 없음). **재구성 불가** = ord<=K 에 편집 적용 실패 또는 기존 파일을 쓰는 run_command(sed -i, `>`/`>>`, tee, python open(w), git checkout/stash/apply 등)가 있어 값을 내지 않고 집계에서 뺀다.\n")
    sub = [r for r in v10 if r["first_submit"]]
    body = []
    for r in sub:
        fs = r["first_submit"]
        body.append([r["run_id"], r["submit_calls"], fs["ord"], fs["remain_budget"], fnum(fs["elapsed_s"]), fs["basis"], cs(fs["cov_point"]), cs(r["cov_final"]),
                     "-" if r["delta_after_first_submit_official"] is None else r["delta_after_first_submit_official"], fs["reason"]])
    a(table(["실행", "submit 수", "첫 submit 호출 순번", "그때 남은 예산", "그때 경과(s)", "근거", "첫 submit 시점 커버", "최종 커버(공식)", "첫 submit 뒤 늘어난 hunk(최종-시점)", "재구성 불가 사유"], body))
    from collections import Counter as _C
    bc = _C(r["first_submit"]["basis"] for r in sub)
    ok = [r for r in sub if r["first_submit"]["cov_point"] is not None]
    multi = [r for r in ok if r["submit_calls"] >= 2]
    inc = [r for r in ok if r["delta_after_first_submit_official"] > 0]
    a("\n집계: submit 한 v10 실행 %d / %d. 근거별 %s. **재구성 불가로 집계에서 뺀 실행 %d** (집계 대상 %d). 대상 중 여러 번 제출한 실행 %d. 첫 submit 뒤 커버 hunk 가 늘어난 실행 %d (늘어난 hunk 합 %d); 줄어든 실행 %d.\n" % (
        len(sub), len(v10), dict(bc), len(sub) - len(ok), len(ok), len(multi), len(inc), sum(max(0, r["delta_after_first_submit_official"]) for r in ok),
        sum(r["delta_after_first_submit_official"] < 0 for r in ok)))
    a("첫 submit 시점 커버 합 %s, 최종 커버 합 %s, 분모 합 %s (집계 대상 %d 실행 기준).\n" % (sum(r["first_submit"]["cov_point"][0] for r in ok), sum(r["cov_final"][0] for r in ok), sum(r["cov_final"][1] for r in ok), len(ok)))
    a("### 2-2. v28: 첫 reviewer 호출 시점(= 루트 최종) vs 최종\n")
    body = []
    for r in v28:
        fr = r["first_reviewer"]
        body.append([r["run_id"], fr["root_calls_before"] if fr else "-", fr["basis"] if fr else "-", cs(fr["cov_point"]) if fr else "reviewer 미호출", cs(r["cov_final"]), cs(r["cov_recon_full"]),
                     fr["reason"] if fr else ""])
    a(table(["실행", "reviewer 호출 전 루트 호출", "근거", "첫 reviewer 호출 시점 커버", "최종 커버(공식)", "재구성 전체 커버", "재구성 불가 사유"], body))
    a("\n### 2-3. v28 루트가 \"v10 의 같은 과제 첫 submit 호출 순번\"에 도달했을 때\n")
    a("v10 의 첫 submit 이 루트 N 번째 호출이면 v28 루트의 N-1 번째 호출까지 적용한 시점(= v10 이 submit 을 내던 순간과 같은 순번). 같은 과제 v10 이 여러 번이면 각각 한 줄. `도달`=N-1 이 v28 루트 호출 수 이하(미도달이면 v28 루트는 그 전에 끝났고 시점 = 최종). 근거 열 의미는 2-1 과 같다. 합계는 **양쪽 값이 모두 있는 쌍**만 쓴다.\n")
    body = []
    for x in sec2["v28_at_v10_ordinal"]:
        body.append([x["iid"], x["v10_run"], x["v10_submit_ord"], x["v28_root_calls"], "Y" if x["reached"] else "N", x["v10_basis"], cs(x["v10_cov_first_submit"]), cs(x["v10_cov_final"]),
                     x["v28_basis"], cs(x["v28_cov_at_ord"]), cs(x["v28_cov_final"]), "; ".join(s for s in (("v10: " + x["v10_reason"]) if x["v10_reason"] else "", ("v28: " + x["v28_reason"]) if x["v28_reason"] else "") if s)])
    a(table(["과제", "v10 실행", "v10 첫 submit 순번 N", "v28 루트 호출 수", "도달", "v10 근거", "v10 첫 submit 시점 커버", "v10 최종 커버", "v28 근거", "v28 N-1 시점 커버", "v28 최종 커버", "재구성 불가 사유"], body))
    pairs = sec2["v28_at_v10_ordinal"]
    okp = [x for x in pairs if x["v28_cov_at_ord"] is not None and x["v10_cov_first_submit"] is not None]
    a("\n집계: 쌍 %d, 도달 %d. **재구성 불가로 뺀 쌍 %d** (v10 쪽 %d, v28 쪽 %d; 양쪽 겹침 포함). 남은 쌍 %d 기준: v28 N-1 시점 커버 합 %d, v10 첫 submit 시점 커버 합 %d, v28 최종 커버 합 %d, v10 최종 커버 합 %d (분모 합 %d).\n" % (
        len(pairs), sum(x["reached"] for x in pairs), len(pairs) - len(okp), sum(x["v10_cov_first_submit"] is None for x in pairs), sum(x["v28_cov_at_ord"] is None for x in pairs), len(okp),
        sum(x["v28_cov_at_ord"][0] for x in okp), sum(x["v10_cov_first_submit"][0] for x in okp),
        sum(x["v28_cov_final"][0] for x in okp), sum(x["v10_cov_final"][0] for x in okp), sum(x["v28_cov_final"][1] for x in okp)))
    a("### 2-4. 재구성 일치 (전체 편집 재구성 vs 최종 패치)\n")
    a("- 대상 %d 실행. 재구성 전체 패치와 최종 패치의 **커버리지가 다른 실행 %d** (%s)." % (mm["n_runs"], len(mm["coverage_differs"]), ", ".join(mm["coverage_differs"])))
    a("- **hunk 집합(파일·원본 줄 범위)이 다른 실행 %d** (%s)." % (len(mm["hunk_set_differs"]), ", ".join(mm["hunk_set_differs"])))
    a("- 편집 적용 실패가 있는 실행: " + (", ".join(f"{r['run_id']}({r['recon_failed']})" for r in rows if r["recon_failed"]) or "없음") + ".")
    a("- 불일치 사유(자동 분류):")
    for k, v in mm["reasons"].items():
        if k in mm["hunk_set_differs"] or k in mm["coverage_differs"] or "적용 실패" in v:
            a(f"  - `{k}`: {v}")
    a("- 위 불일치는 전체 재구성(편집 도구 호출만) 기준이다. 시점 커버리지는 2-1 의 근거 규칙(정확/재구성/재구성 불가)을 따르며, 불일치 실행이 시점 K 앞에 적용 실패·셸 쓰기를 갖지 않은 경우에만 재구성 값을 쓴다. (v22 rich_3454 는 테스트 파일 편집이 재구성에만 있어 hunk 비교 대상 밖 사유로 별도 표기.)\n")

    a("## 3. 대상 집단\n")
    a("규칙(카드 3항): v10 실행 중 **첫 submit 때 남은 예산 >= 8, 첫 submit 경과 < 360초, (V4 미해결 또는 최종 커버리지 < 1.0)**. 남은 예산 = 28 - 그 시점까지 예산 집계된 루트 호출. 커버리지 분모 0 인 과제는 커버리지 조건 불충족으로 둔다.\n")
    a("- 6개 비교 v10 %d 실행 중 **%d 실행**, 카드 기준 52 실행(v28 비교 제외) 중 **%d 실행**.\n" % (len(v10), len(tg), len(tg52)))
    body = [[x["run_id"], x["remain_at_submit"], x["elapsed_s"], res(x["resolved"]), cs(x["cov_final"])] for x in tg]
    a(table(["실행", "첫 submit 남은 예산", "첫 submit 경과(s)", "해결", "최종 커버"], body))
    a("\n과제 목록(52 기준): %s\n" % sorted({x["iid"] for x in tg52}))
    a("과제 목록(63 기준): %s\n" % sorted({x["iid"] for x in tg}))

    a("## 4. 시간 반사실 (추정)\n")
    a("**이 절의 v29 값은 모두 추정이다**(v29 를 돌린 적 없음). 입력값:\n")
    i = te["inputs"]
    a("- v10(같은 v28 실행) 과제당 평균 에이전트 시간 = %.2f초 (카드 값 %.1f)." % (i["v10_same_run_mean_agent_s"], i["v10_expected_per_card"]))
    a("- v28 평균 에이전트 시간 = %.2f초, reviewer 구간 평균 %.2f초, 루트만 평균 %.2f초." % (i["v28_mean_agent_s"], i["v28_mean_reviewer_span_s"], i["v28_mean_root_only_s"]))
    a("- reviewer 구간 = 첫 reviewer 항목 직전 루트 타임스탬프부터 마지막 reviewer 타임스탬프까지. 루트만 시간 = 에이전트 시간 - reviewer 구간(reviewer 미호출 실행은 구간 0).")
    a("- nudge 1회 비용 = 루트 연속 step 타임스탬프 간격의 평균(reviewer 구간을 가로지르는 간격 제외): 합산 %.3f초 (v10 %.3f, v28 %.3f; 간격 수 %s). nudge 횟수 가정 %d회." % (
        i["step_interval_s"]["pooled"], i["step_interval_s"]["v10"], i["step_interval_s"]["v28"], i["step_interval_s"]["n_gaps"], i["nudges_assumed"]))
    a("- 시간 상한(480초)에 걸린 v28 실행: %s → 그대로 %d초." % (i["time_cap_runs"], i["time_cap_s"]))
    a("- v29 추정 시간 = 실행별 (루트만 시간 + nudge 수 x 간격), 시간 상한 실행은 480초. 비용 열외: git diff 대체 채점 시간, 루트 행동 변화로 인한 호출 수 변화(반사실에 넣지 않음).\n")
    body = [[p["run_id"], p["agent_s"], p["reviewer_span_s"], p["root_only_s"], "Y" if p["time_cap"] else ""] for p in i["per_run"]]
    a(table(["v28 실행", "에이전트 시간(s)", "reviewer 구간(s)", "루트만(s)", "시간 상한"], body))
    a("\n| nudge 수 | v29 평균(s) [추정, 상한 실행 480] | 배수 vs v10 | 대안: 상한 실행도 루트만+nudge | 배수(대안) |\n|---|---|---|---|---|")
    for n, v in te["v29_estimate_by_nudges"].items():
        mark = " (카드 가정)" if int(n) == i["nudges_assumed"] else ""
        a(f"| {n}{mark} | {v['mean_s_cap_literal']} | {v['ratio_vs_v10']} | {v['mean_s_cap_runs_use_root_only']} | {v['ratio_alt']} |")
    m = te["v29_estimate_main"]
    a("\n카드 가정(nudge 3회, 상한 실행 480초): v29 과제당 평균 **%.1f초 [추정] = v10(%.2f초)의 %.3f배** (v10 247.0 기준 %.3f배).\n" % (m["mean_s"], i["v10_same_run_mean_agent_s"], m["ratio_vs_v10"], m["ratio_vs_v10_expected_247"]))

    a("## 5. 과제별 커버리지 (같은 11과제; 최종 커버 hunk 수, 공식)\n")
    body = []
    for r in tc["table"]:
        body.append([r["iid"], "Y" if r["core8"] else "", r["tot"], r["v10_v23"], r["v10_v24"], r["v10_v28cmp"], r["v28"],
                     "/".join(f"{d:+d}" for d in r["diff_v28_minus_each_v10"]), f"{r['diff_v28_minus_v10_mean']:+.2f}"])
    s = tc["sums"]
    body.append(["합계 11과제", "", s["all11"]["tot"], s["all11"]["v10_v23"], s["all11"]["v10_v24"], s["all11"]["v10_v28cmp"], s["all11"]["v28"], "", ""])
    body.append(["합계 CORE 8", "", s["core8"]["tot"], s["core8"]["v10_v23"], s["core8"]["v10_v24"], s["core8"]["v10_v28cmp"], s["core8"]["v28"], "", ""])
    a(table(["과제", "CORE 8", "정답 hunk 수", "v10(v23 비교)", "v10(v24 비교)", "v10(v28 비교)", "v28", "v28-v10 (v23/v24/v28 비교)", "v28 - v10 평균"], body))

    a("\n## 6. 작업 기록\n")
    a("- 스크립트: `analysis/root_nosubmit.py`(수집·재구성·집계), `analysis/root_nosubmit_doc.py`(이 문서 생성). 테스트: `tests/root_nosubmit/test_root_nosubmit.py`(`python3 tests/root_nosubmit/test_root_nosubmit.py`).")
    a("- 결과: `results/root_nosubmit/{runs,timepoint_coverage,target_group,time_estimate,task_coverage,summary}.json`.")
    a("- 정답 hunk 커버리지 함수는 `analysis/reviewtool_summary.py` 의 `coverage_all` 을 import 해서 썼다(새로 구현하지 않음). 원본 파일 캐시는 scratch 에만 두고 커밋하지 않는다.")
    a("- GPU·push·제출 없음. 커밋 해시는 `git log -1 -- docs/root_nosubmit_analysis.md` 로 확인한다.")
    open(DOC, "w", encoding="utf-8").write("\n".join(L) + "\n")
