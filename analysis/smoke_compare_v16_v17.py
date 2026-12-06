"""v16 vs v17 스모크 과제별 나란히 표 (kanban t_426ccd75). 사용: python3 analysis/smoke_compare_v16_v17.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from smoke_summary import summarize
from malformed_args import count

R = {"v16": "data/smoke_v16_gpu", "v17": "data/smoke_v17_gpu"}
B = {"v16": "v16_navskill", "v17": "v17_navskill2"}
out = {}
for v in R:
    f = f"{R[v]}/smoke/{B[v]}"
    s = summarize(f)
    g = {json.loads(l)["instance_id"]: json.loads(l)["resolved"] for l in open(f"{R[v]}/v4_grade.jsonl") if l.strip()}
    m = count(f)
    out[v] = (s, g, m)
ids = sorted(out["v16"][0]["tasks"] and [t["instance_id"] for t in out["v16"][0]["tasks"]])
print("| 과제 | 버전 | 도구 | 스킬 성공/오류 | 깨진 인수 호출(도구별) | budget_hit | agent_s | V4 해결 |")
print("|---|---|---|---|---|---|---|---|")
for i in ids:
    for v in R:
        t = {x["instance_id"]: x for x in out[v][0]["tasks"]}[i]
        mb = out[v][2]["by_task"].get(i, {})
        print(f"| {i} | {v} | {t['total_tools']} | {t['run_skill_ok']}/{t['run_skill_err']} | {json.dumps(mb) if mb else '-'} | {t['budget_hit']} | {round(t['agent_s'],1)} | {out[v][1].get(i)} |")
for v in R:
    a = out[v][0]["summary"]; g = out[v][1]
    print(f"{v}: n_harness_error={a['n_harness_error']} skill ok/err={a['run_skill_ok']}/{a['run_skill_err']} tasks_with_skill_success={a['tasks_with_skill_success']} "
          f"mean_agent_s={a['mean_agent_s']} resolved(V4)={sum(g.values())}/{len(g)} malformed total={out[v][2]['total']} by_tool={out[v][2]['by_tool']} "
          f"repeat_after_reject={a['repeat_after_reject']} verdict={a['verdict_rule']}")
