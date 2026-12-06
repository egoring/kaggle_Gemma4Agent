"""e4b 결과 요약 (v36 vs v58): python3 e4b_summary58.py -> e4b_summary.txt
편집이 필요한 실행 = 편집 시도(edit_file/write_file/editor 호출)가 1번 이상 있었거나 최종 패치가 비어 있지 않은 실행.
editor 호출률 = (editor 를 1번 이상 부른 실행) / (편집이 필요한 실행). 루트 직접 편집 실패 = 관찰 결과가 "not found" 인 edit_file/write_file 호출(루트에는 두 도구가 없다)."""
import json
from pathlib import Path
base = Path(__file__).parent
out = []
rows = {}
for b in ("v36_nograph", "v58_coldedit"):
    d = base / f"e4b_{b}"
    px = [json.loads(l) for l in open(d / "proxy.jsonl")]
    temps = {}
    for p in px:
        agent = "summarizer" if not p["tool_names"] else ("editor" if ("run_command" not in p["tool_names"]) else "root")
        temps.setdefault(agent, []).append(p["keys"].get("temperature"))
    out.append(f"== {b}: proxy 요청 {len(px)}건; 에이전트별 요청 수/temperature 집합: " + ", ".join(f"{a}={len(v)}/{sorted(set(v))}" for a, v in temps.items()))
    recs = [json.loads(l) for l in open(d / "run/work/compare/records.jsonl")]
    for r in recs:
        tr = json.load(open(r["trace_path"]))
        steps = tr.get("steps", [])
        calls = []
        for s in steps:
            tcs = s.get("tool_calls") or []
            obs = ((s.get("observation") or {}).get("results") or [])
            for i, t in enumerate(tcs):
                c = str(obs[i].get("content")) if i < len(obs) else ""
                calls.append((t.get("function_name"), c))
        names = [n for n, _ in calls]
        edit_attempts = [n for n in names if n in ("edit_file", "write_file", "editor")]
        n_editor = names.count("editor")
        root_fail = sum(1 for n, c in calls if n in ("edit_file", "write_file") and "not found" in c)
        needs_edit = bool(edit_attempts) or (r.get("agent_patch_chars") or 0) > 0
        rows[(b, r["instance_id"])] = dict(wall=r["agent_wall_s"], needs_edit=needs_edit, editor_calls=n_editor, root_fail=root_fail)
        out.append("  " + json.dumps({k: r.get(k) for k in ("instance_id", "status", "error", "parse_error_hits", "tool_calls", "total_llm_calls", "agent_wall_s", "budget_hit", "agent_patch_chars")})
                   + f" editor_calls={n_editor} edit_attempts={len(edit_attempts)} root_direct_edit_fail={root_fail} submit_patch={names.count('submit_patch')} empty_patch={(r.get('agent_patch_chars') or 0) == 0}")
tasks = sorted({t for _, t in rows})
out.append("")
out.append("| 과제 | v36 시간(s) | v58 시간(s) | v58/v36 | v36 편집시도 | v58 editor호출 | 루트직접편집실패 |")
tot36 = tot58 = 0
for t in tasks:
    a, c = rows.get(("v36_nograph", t)), rows.get(("v58_coldedit", t))
    if a and c:
        tot36 += a["wall"]; tot58 += c["wall"]
        out.append(f"| {t} | {a['wall']} | {c['wall']} | {c['wall'] / a['wall']:.2f} | {a['needs_edit']} | {c['editor_calls']} | {c['root_fail']} |")
out.append(f"합계 시간비 v58/v36 = {tot58 / tot36:.3f} (평균 {tot36 / len(tasks):.1f}s vs {tot58 / len(tasks):.1f}s)")
need = [t for t in tasks if rows[("v58_coldedit", t)]["needs_edit"]]
called = [t for t in need if rows[("v58_coldedit", t)]["editor_calls"] > 0]
out.append(f"v58 editor 호출률 = {len(called)}/{len(need)} (편집이 필요한 실행 중 editor 를 부른 비율)")
out.append(f"v58 루트 직접 편집 실패 호출 합계 = {sum(rows[('v58_coldedit', t)]['root_fail'] for t in tasks)}")
(base / "e4b_summary.txt").write_text("\n".join(out) + "\n")
print("\n".join(out))
