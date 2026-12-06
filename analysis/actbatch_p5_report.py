"""actbatch_p5_report.py <compare 폴더> : P5 로컬 e4b 실행 결과 요약 (파싱 오류 수, v32 다중 호출 턴 수, v31 python 실행 수). 판정에는 쓰지 않는다(AGENTS §1-2 비교 불가).
사용: python3 analysis/actbatch_p5_report.py results/actbatch_p5_local/work/compare"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import actbatch_summary as AS  # noqa: E402


def main(folder):
    recs = [json.loads(ln) for ln in open(os.path.join(folder, "records.jsonl"), encoding="utf-8") if ln.strip()]
    print(f"{'과제':10s} {'번들':14s} {'상태':6s} {'도구':>4s} {'LLM턴':>5s} {'에이전트s':>9s} {'파싱오류':>6s} {'다중호출턴':>8s} {'(호출/턴)':>9s} {'python실행':>9s} {'heavy':>5s} {'budget_hit':>10s}")
    tot = {}
    for r in sorted(recs, key=lambda x: (x["bundle"], x["instance_id"])):
        tp = os.path.join(folder, r["bundle"], "traces", f"trace_{r['instance_id']}.json")
        m = AS.run_metrics(tp) if os.path.exists(tp) else None
        print(f"{r['instance_id']:10s} {r['bundle']:14s} {r['status']:6s} {r.get('tool_calls', '-'):>4} {r.get('total_llm_calls', '-'):>5} {r.get('agent_wall_s', '-'):>9} "
              f"{r.get('parse_error_hits', '-'):>6} {m['multi_turns'] if m else '-':>8} {(str(m['calls_in_multi']) + '/' + str(m['multi_turns'])) if m else '-':>9} "
              f"{m['py_exec'] if m else '-':>9} {m['heavy'] if m else '-':>5} {r.get('budget_hit'):>10s}")
        t = tot.setdefault(r["bundle"], dict(runs=0, parse=0, multi=0, py=0, call_turns=0, harness=0))
        t["runs"] += 1
        t["parse"] += int(r.get("parse_error_hits") or 0)
        t["harness"] += r["status"] in AS.HARNESS_STATUS
        if m:
            t["multi"] += m["multi_turns"]
            t["py"] += m["py_exec"]
            t["call_turns"] += m["call_turns"]
    print("\n번들별 합:", json.dumps(tot, ensure_ascii=False))
    for p in sorted(glob.glob(os.path.join(folder, "*", "task_results.jsonl"))):
        for ln in open(p, encoding="utf-8"):
            r = json.loads(ln)
            print(os.path.basename(os.path.dirname(p)), r["instance_id"], "resolved(참고, 비교 불가)=", r.get("resolved"), "error=", r.get("error"))


if __name__ == "__main__":
    main(sys.argv[1])
