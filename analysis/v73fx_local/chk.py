"""GPU 전 단계 확인(가짜 LLM, 점수 아님): 도구 호출 파싱·submit_patch 경로·"Done"(또는 요약)으로 끝나는 경로가 하네스에서 정상 종료로 처리되는지.
사용: python3 -B analysis/v73fx_local/chk.py   (먼저 run_one.sh 로 runs/{submit,summary,budget,submit74} 를 만든다)"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import v73fx_verdict as V  # noqa: E402

out = []
for lab in ("submit", "summary", "budget", "submit74"):
    d = HERE / "runs" / lab
    rec = [json.loads(x) for x in (d / "work/compare/records.jsonl").read_text().splitlines() if x.strip()][0]
    tp = next((d / "work/compare").glob("*/traces/trace_*.json"))
    tr = json.loads(tp.read_text())
    m = V.measure(tr)
    names = [tc["function_name"] for s in tr["steps"] for tc in (s.get("tool_calls") or [])]
    fin = [s for s in tr["steps"] if (s.get("extra") or {}).get("event_type") == "final"]
    log = (d / "local.log").read_text()
    reqs = [json.loads(x) for x in (d / "requests.jsonl").read_text().splitlines() if x.strip()]
    sysmsg = next(mm for mm in reqs[0]["body"]["messages"] if mm["role"] == "system")["content"]
    sysmsg = sysmsg if isinstance(sysmsg, str) else "".join(p.get("text", "") for p in sysmsg)
    out.append(f"[{lab}] bundle={rec['bundle']} status={rec['status']} budget_hit={rec['budget_hit']} tool_calls={rec['tool_calls']} llm_calls={rec['total_llm_calls']} "
               f"patch_chars={rec['agent_patch_chars']} error={rec['error']}")
    out.append(f"    도구 호출 {len(names)}건 이름 집합 {sorted(set(names))} submit_patch {names.count('submit_patch')}회 마지막 호출={names[-1]}; final step {len(fin)}개 "
               f"words={m['final_words']} ended_submit={m['ended_submit']} got_budget={m['got_budget']} calls_after_budget={m['calls_after_budget']} nudges={m['n_nudges']}")
    out.append(f"    system 프롬프트에 새 줄: single-word Done {sysmsg.count('single word')}회, budget-exhausted 줄 {sysmsg.count('tool call budget is exhausted')}회, "
               f"옛 줄 'short summary of the fix' {sysmsg.count('short summary of the fix')}회; KeyError={log.count('KeyError')} Traceback={log.count('Traceback')}")
(HERE / "chk_summary.txt").write_text("\n".join(out) + "\n")
print("\n".join(out))
