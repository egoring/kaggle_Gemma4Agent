"""GPU 전 단계 확인(가짜 LLM, 점수 아님): v75_nog_sibling 번들이 실제 compare_v75sib 커널(TASK_IDS 만 바꿈)에서 하네스 경로로 돌고,
system 프롬프트에 새 줄이 1회 들어가며, 도구 호출 파싱(run_command `git grep -n`)·submit_patch·"Done" 종료가 정상인지.
사용: python3 -B analysis/v75sib_local/chk.py   (먼저 run_one.sh 로 runs/a, runs/b 를 만든다)"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW = "After the edit that fixes the case named in the issue, run one `git grep -n`"
out = []
ok = True
for lab in ("a", "b"):
    d = HERE / "runs" / lab / "work" / "compare"
    rec = [json.loads(x) for x in (d / "records.jsonl").read_text().splitlines() if x.strip()][0]
    tp = next(d.glob("*/runs/*/traces/trace_*.json"))
    tr = json.loads(tp.read_text())
    calls = [(tc["function_name"], tc["arguments"]) for s in tr["steps"] for tc in (s.get("tool_calls") or [])]
    names = [c[0] for c in calls]
    greps = [c for c in calls if c[0] == "run_command" and "git grep -n" in str(c[1].get("command"))]
    fin = [s for s in tr["steps"] if (s.get("extra") or {}).get("event_type") == "final"]
    log = (HERE / "runs" / lab / "local.log").read_text()
    reqs = [json.loads(x) for x in (HERE / "runs" / lab / "requests.jsonl").read_text().splitlines() if x.strip()]
    agent_reqs = [q for q in reqs if q["kind"] == "agent"]
    sysmsgs = []
    for q in agent_reqs:
        sm = next(mm for mm in q["body"]["messages"] if mm["role"] == "system")["content"]
        sysmsgs.append(sm if isinstance(sm, str) else "".join(p.get("text", "") for p in sm))
    n_line = [s.count(NEW) for s in sysmsgs]
    good = (rec["status"] == "done" and rec["bundle"] == "v75_nog_sibling" and rec["agent_patch_chars"] > 0 and names.count("submit_patch") == 1 and len(greps) == 1
            and len(fin) == 1 and (fin[0].get("message") or "").strip() == "Done" and all(n == 1 for n in n_line) and "KeyError" not in log and "Traceback" not in log and rec["error"] is None)
    ok &= good
    out.append(f"[{lab}] {'OK' if good else 'NG'} instance={rec['instance_id']} bundle={rec['bundle']} status={rec['status']} budget_hit={rec['budget_hit']} tool_calls={rec['tool_calls']} llm_calls={rec['total_llm_calls']} "
               f"patch_chars={rec['agent_patch_chars']} error={rec['error']}")
    out.append(f"    도구 호출 이름 {names}; git grep 호출 {len(greps)}건; submit_patch {names.count('submit_patch')}회; final step {len(fin)}개 message={[(f.get('message') or '')[:20] for f in fin]}")
    out.append(f"    agent 요청 {len(agent_reqs)}건의 system 프롬프트에 새 줄 포함 횟수 {n_line}; KeyError={log.count('KeyError')} Traceback={log.count('Traceback')}")
(HERE / "chk_summary.txt").write_text("\n".join(out) + "\n")
print("\n".join(out))
sys.exit(0 if ok else 1)
