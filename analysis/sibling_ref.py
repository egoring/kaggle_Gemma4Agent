"""analysis/sibling_ref.py : (1) v23 비교 OOS 4과제 선택 규칙 재현, (2) abv2 v10_temp10 trace 로 판정 ①②의 참고값 (kanban t_c74ccba7).

(1) 선택 규칙(설계 t_acbbc4c1): V4 108개 중 abv2 에 없는 과제 가운데 "정답 소스 .py 파일 1개, hunk 2~6개, 같은 파일 hunk 간 거리 >= 90행" 후보에서
    random.Random(1103).sample(sorted(후보), 4). 거리 = max(hunk 시작줄) - min(hunk 끝줄) (설계 근거 스크립트 oos_pick.py 와 같은 정의).
    설계 근거 스크립트는 정렬 없이 V4 파일 순서로 sample 했으므로 두 방식을 모두 출력해 비교한다.
(2) 참고값(판정 밖): abv2 v10_temp10 에서 CORE 중 in-sample 4과제(fastapi_14986·rich_3052·rich_3675·rich_3772)의
    ② v10 쪽 같은 파일 커버리지, 그리고 ① 이행 정의를 v10 에 적용했을 때의 우연 이행률(소스 편집이 있는 실행 / 이행 실행; 4과제와 abv2 34 trace 전체 둘 다).
사용: python3 analysis/sibling_ref.py [--json out.json]
"""
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sibling_summary as S  # noqa: E402

ROOT = os.path.dirname(HERE)
ABV2 = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2")
EXPECT_OOS = ["fastapi_14463", "fastapi_14616", "rich_3468", "rich_3935"]
EXPECT_N_CAND = 9
IN_SAMPLE = ["fastapi_14986", "rich_3052", "rich_3675", "rich_3772"]
SEED, N_OOS = 1103, 4


def candidates(tasks, v4_list, abv2_ids):
    """(후보 목록(V4 파일 순서), {id: (hunk 수, 거리)})"""
    cand, info = [], {}
    for i in v4_list:
        if i in abv2_ids or i not in tasks:
            continue
        g = S.hunks(tasks[i]["patch"])
        files = {f for f, _, _ in g}
        by = collections.defaultdict(list)
        for f, s, e in g:
            by[f].append((s, e))
        spread = max((max(x[0] for x in v) - min(x[1] for x in v)) for v in by.values() if len(v) >= 2) if any(len(v) >= 2 for v in by.values()) else 0
        if spread >= 90 and len(files) == 1 and 2 <= len(g) <= 6:
            cand.append(i)
            info[i] = (len(g), spread)
    return cand, info


def oos_selection():
    tasks = S.load_tasks(os.path.join(ROOT, "data", "raw", "tasks.jsonl"))
    v4 = [l.strip() for l in open(os.path.join(ROOT, "data", "valset", "valset_v4.txt")) if l.strip() and not l.startswith("#")]
    abv2_ids = {json.loads(l)["instance_id"] for l in open(os.path.join(ABV2, "records.jsonl")) if l.strip()}
    envs = json.load(open(os.path.join(ROOT, "configs", "valset_v4_envs.json")))["tasks"]
    cand, info = candidates(tasks, v4, abv2_ids)
    sorted_pick = sorted(random.Random(SEED).sample(sorted(cand), min(N_OOS, len(cand))))
    design_pick = sorted(random.Random(SEED).sample(cand, min(N_OOS, len(cand))))   # 설계 근거 스크립트 방식(V4 파일 순서)
    return {"v4": len(v4), "abv2_ids": len(abv2_ids), "overlap": len(set(v4) & abv2_ids), "n_cand": len(cand), "candidates": sorted(cand), "info": info,
            "pick_sorted": sorted_pick, "pick_v4order": design_pick, "match_sorted": sorted_pick == EXPECT_OOS, "match_v4order": design_pick == EXPECT_OOS,
            "n_cand_ok": len(cand) == EXPECT_N_CAND, "in_v4": all(i in v4 for i in EXPECT_OOS), "has_env": all(i in envs for i in EXPECT_OOS)}


def abv2_reference():
    tasks = S.load_tasks(os.path.join(ROOT, "data", "raw", "tasks.jsonl"))
    folder = os.path.join(ABV2, "v10_temp10")
    ids = sorted(json.loads(l)["instance_id"] for l in open(os.path.join(ABV2, "records.jsonl")) if l.strip() and json.loads(l).get("bundle") == "v10_temp10")
    rows = {}
    for i in ids:
        if i in tasks and os.path.exists(os.path.join(folder, "traces", f"trace_{i}.json")):
            rows[i] = S.task_row(folder, i, tasks[i]["patch"])
    ins = {i: rows[i] for i in IN_SAMPLE if i in rows}
    h, t = sum(r["cov_hit"] for r in ins.values()), sum(r["cov_tot"] for r in ins.values())
    ed_all = [i for i, r in rows.items() if r["edited"]]
    ed_in = [i for i, r in ins.items() if r["edited"]]
    return {
        "n_traces": len(rows), "in_sample_present": sorted(ins),
        "cov_in_sample": [h, t], "cov_in_sample_ratio": (h / t) if t else None,
        "cov_per_task": {i: [r["cov_hit"], r["cov_tot"]] for i, r in ins.items()},
        "chance_all": [sum(rows[i]["complied"] for i in ed_all), len(ed_all)],
        "chance_in_sample": [sum(ins[i]["complied"] for i in ed_in), len(ed_in)],
        "chance_all_ratio": (sum(rows[i]["complied"] for i in ed_all) / len(ed_all)) if ed_all else None,
        "chance_in_sample_ratio": (sum(ins[i]["complied"] for i in ed_in) / len(ed_in)) if ed_in else None,
        "complied_tasks": sorted(i for i in ed_all if rows[i]["complied"]),
    }


def main(argv):
    res = {"oos": oos_selection(), "abv2": abv2_reference()}
    o, a = res["oos"], res["abv2"]
    print(f"V4 {o['v4']}개, abv2 과제 {o['abv2_ids']}개, 겹침 {o['overlap']}, 후보 {o['n_cand']}개 (기대 {EXPECT_N_CAND}: {'일치' if o['n_cand_ok'] else '불일치'})")
    for i in o["candidates"]:
        print(f"  {i}: hunk {o['info'][i][0]}, 거리 {o['info'][i][1]}")
    print(f"sample(sorted 후보, seed {SEED}) = {o['pick_sorted']}  설계와 일치: {'YES' if o['match_sorted'] else 'NO'}")
    print(f"sample(V4 파일 순서 후보, seed {SEED}) = {o['pick_v4order']}  설계와 일치: {'YES' if o['match_v4order'] else 'NO'}  (설계 근거 스크립트 방식)")
    print(f"OOS 4과제 모두 V4 안: {o['in_v4']}, envs 있음: {o['has_env']}")
    print(f"\nabv2 v10_temp10 trace {a['n_traces']}개. in-sample 4과제 존재: {a['in_sample_present']}")
    print(f"참고1 ② v10 쪽 같은 파일 커버리지(in-sample 4과제): {a['cov_in_sample'][0]}/{a['cov_in_sample'][1]} = {a['cov_in_sample_ratio']}  과제별 {a['cov_per_task']}")
    print(f"참고2 우연 이행률(① 정의를 v10 에 적용): in-sample 4과제 {a['chance_in_sample'][0]}/{a['chance_in_sample'][1]} = {a['chance_in_sample_ratio']};"
          f" abv2 v10 전체 {a['chance_all'][0]}/{a['chance_all'][1]} = {a['chance_all_ratio']}  이행 과제 {a['complied_tasks']}")
    if "--json" in argv:
        json.dump(res, open(argv[argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok = res["oos"]["match_sorted"] and res["oos"]["n_cand_ok"] and res["oos"]["in_v4"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
