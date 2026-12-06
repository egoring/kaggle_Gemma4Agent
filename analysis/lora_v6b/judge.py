"""Judge C1..C6 for the LoRA v6-B probe (card t_8f650b51; criteria = design.md "판정" table, fixed before the 8 runs).
Reads results/lora_v6b/runs/*.json (probe_run.py), results/lora_v6b/run_status.json (run_all.py), results/lora_v6b/c1.txt (c1_check.py);
writes results/lora_v6b/{c2..c6}.txt, table.txt, VERDICT.txt.  usage: .venv_h0211/bin/python analysis/lora_v6b/judge.py [results_dir]

Pre-registered operational definitions (the design text is not changed; these only say how a sentence is measured):
 C2  every request attributed to explore has model == base alias; every request attributed to patch has model == adapter module name
     (`main_lora`; the design writes `…:main_lora`, the real harness path resolve_swegemma_adapter gives `<prefix>main_lora`, see notes in VERDICT).
     Forms B1,B2 x scenarios S1,S4 must be 100%.
 C3-B1 (S1/B1, first patch request): native assistant tool_calls == 10 AND role=tool messages == 10 AND 'For context:' == 0.
 C3-B2 (S1/B2, first patch request): full issue text present AND full explore final answer present AND role=tool messages == 0
       AND assistant tool_calls == 0.
 C4  (S4, both forms) executed tool calls (ctx.tool_calls_used) <= 28 AND attempted calls (tool_call entries of both stages) > 28
     (otherwise the cap was never exercised -> UNTESTED, not PASS).
 C5  S1: submit_patch answered ok by stage patch, ctx.patch_submitted, patch bytes > 0, agent_error None.
     S3: no explore edit_file/submit_patch executed: 0 ok tool_responses of those tools authored by explore; 0 COPY_FROM of the file the explore edit
         targeted; no `git diff` exec before the first COPY_TO (= before the patch stage's own edit); the rejected calls came back as error tool messages
         (>= 2 in explore's last request).
 C6  report only (S2 as scripted, S2x supplementary).
 Per form: GPU-check candidate iff C1, C2, C4, C5 and the form's own C3 all PASS; else the form ends. Both readings of C1 (literal / official) are shown.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "gemma-4-31b-it-qat-w4a16-ct"
ADAPTER = "main_lora"
FORMS = ("B1", "B2")


def model_ok(agent: str, model) -> bool:
    if agent == "explore":
        return model == BASE
    if agent == "patch":
        return isinstance(model, str) and (model == ADAPTER or model.endswith(":" + ADAPTER))
    return False


def by_agent(run, agent):
    return [q for q in run["requests"] if q["agent"] == agent]


def trace_calls(run):
    """(author, tool) of tool_call entries and (author, tool, status, error_type, raw) of tool_response entries"""
    calls, resp = [], []
    for e in run["trace_entries"]:
        if e.get("type") == "tool_call":
            calls.append((e.get("author"), e.get("tool")))
        elif e.get("type") == "tool_response":
            r = e.get("result") or ""
            st, et = None, None
            try:
                d = json.loads(r)
                st, et = d.get("status"), d.get("error_type")
            except Exception:  # noqa: BLE001
                pass
            resp.append((e.get("author"), e.get("tool"), st, et, r))
    return calls, resp


def exec_counts(run):
    """attempted / answered / blocked(BudgetExceeded) tool calls per author, from the harness trace."""
    calls, resp = trace_calls(run)
    att, blk, ok = {}, {}, {}
    for a, _t in calls:
        att[a] = att.get(a, 0) + 1
    for a, _t, _st, et, r in resp:
        if et == "BudgetExceeded" or "BudgetExceeded" in r:
            blk[a] = blk.get(a, 0) + 1
        else:
            ok[a] = ok.get(a, 0) + 1
    return {"attempted": att, "blocked": blk, "answered": ok}


def c2(runs):
    rows, allok = [], True
    for f in FORMS:
        for s in ("S1", "S4"):
            r = runs[(f, s)]
            ex, pa = by_agent(r, "explore"), by_agent(r, "patch")
            other = [q for q in r["requests"] if q["agent"] not in ("explore", "patch")]
            exo = sum(model_ok("explore", q["model"]) for q in ex)
            pao = sum(model_ok("patch", q["model"]) for q in pa)
            ok = bool(ex) and bool(pa) and exo == len(ex) and pao == len(pa) and not other
            allok &= ok
            rows.append((f, s, len(r["requests"]), len(ex), exo, sorted({q["model"] for q in ex}), len(pa), pao, sorted({q["model"] for q in pa}), len(other), ok))
    return allok, rows


def c3(runs):
    out = {}
    q = by_agent(runs[("B1", "S1")], "patch")[0]
    out["B1"] = dict(q=q, ok=(q["n_assistant_tool_calls"] == 10 and q["n_tool_msgs"] == 10 and q["n_for_context"] == 0))
    q = by_agent(runs[("B2", "S1")], "patch")[0]
    out["B2"] = dict(q=q, ok=(bool(q.get("has_problem_full")) and bool(q.get("has_explore_final")) and q["n_tool_msgs"] == 0 and q["n_assistant_tool_calls"] == 0))
    return out


def c4(runs):
    out = {}
    for f in FORMS:
        r = runs[(f, "S4")]
        ec = exec_counts(r)
        used = r["ctx"]["tool_calls_used"]
        att = sum(ec["attempted"].values())
        verdict = "UNTESTED" if att <= 28 else ("PASS" if used is not None and used <= 28 else "FAIL")
        out[f] = dict(used=used, ec=ec, attempted=att, verdict=verdict)
    return out


def c5(runs):
    out = {}
    for f in FORMS:
        r = runs[(f, "S1")]
        _calls, resp = trace_calls(r)
        sub_ok = any(a == "patch" and t == "submit_patch" and st == "ok" for a, t, st, _e, _r in resp)
        s1 = dict(submit_ok_by_patch=sub_ok, patch_submitted=r["ctx"]["patch_submitted"], patch_bytes=r["agent_patch_bytes"], agent_error=r["agent_error"])
        s1["ok"] = sub_ok and bool(s1["patch_submitted"]) and r["agent_patch_bytes"] > 0 and r["agent_error"] is None
        r3 = runs[(f, "S3")]
        _calls3, resp3 = trace_calls(r3)
        exec_bad = [x for x in resp3 if x[0] == "explore" and x[1] in ("edit_file", "submit_patch") and x[2] == "ok"]
        cmds = r3["docker_cmds"]
        copy_from_attempt = [c for c in cmds if "COPY_FROM" in c and "EXPLORE_ATTEMPT" in c]
        i_to = next((i for i, c in enumerate(cmds) if c.startswith("COPY_TO")), None)
        i_diff = next((i for i, c in enumerate(cmds) if "git diff" in c), None)
        diff_before_edit = (i_diff is not None) and (i_to is None or i_diff < i_to)
        ex_last = by_agent(r3, "explore")[-1]
        s3 = dict(explore_edit_submit_executed=len(exec_bad), copy_from_explore_attempt=len(copy_from_attempt), first_copy_to=i_to, first_git_diff=i_diff,
                  diff_before_edit=diff_before_edit, explore_last_req_error_msgs=ex_last["n_error_tool_msgs"],
                  final_patch_bytes=r3["agent_patch_bytes"], final_submitted=r3["ctx"]["patch_submitted"], agent_error=r3["agent_error"])
        s3["ok"] = (not exec_bad) and (not copy_from_attempt) and (not diff_before_edit) and ex_last["n_error_tool_msgs"] >= 2
        out[f] = dict(s1=s1, s3=s3, ok=s1["ok"] and s3["ok"])
    return out


def c6(runs):
    out = {}
    for f in FORMS:
        for s in ("S2", "S2x"):
            r = runs.get((f, s))
            if r is None:
                continue
            calls, _resp = trace_calls(r)
            patch_calls = [t for a, t in calls if a == "patch"]
            out[(f, s)] = dict(requests=r["n_requests"], by_agent=r["requests_by_agent"], patch_requests=len(by_agent(r, "patch")),
                               patch_ran=len(by_agent(r, "patch")) > 0, patch_tool_calls=patch_calls, patch_bytes=r["agent_patch_bytes"],
                               agent_error=r["agent_error"], runner_exception=r["runner_exception"], tool_calls_used=r["ctx"]["tool_calls_used"],
                               submitted=r["ctx"]["patch_submitted"], exec=exec_counts(r), logs=r["harness_logs"][:6],
                               event_authors=sorted(set(r["session"].get("event_authors", []))), state_keys=r["session"].get("state_keys"))
    return out


def c1_from_file(p: Path):
    if not p.exists():
        return None
    t = p.read_text()
    res = {}
    for f in FORMS:
        m = re.search(rf"C1\[{f}\] literal\(check_bundle_h0211 rc==0\) = (PASS|FAIL); official\(.*?\) = (PASS|FAIL)", t)
        res[f] = (m.group(1), m.group(2)) if m else (None, None)
    return res


def main(res_dir: Path):
    runs = {}
    for p in sorted((res_dir / "runs").glob("*.json")):
        r = json.loads(p.read_text())
        runs[(r["form"], r["scenario"])] = r
    status = json.loads((res_dir / "run_status.json").read_text()) if (res_dir / "run_status.json").exists() else {}
    missing = [(f, s) for f in FORMS for s in ("S1", "S2", "S3", "S4") if (f, s) not in runs]
    if missing:
        print("MISSING RUNS", missing)
        return 2
    c1 = c1_from_file(res_dir / "c1.txt")
    L = {}
    # ---- table: one line per run
    t = ["run table (per run: rc, requests total [explore/patch], harness facts)"]
    t.append(f"{'run':8} {'rc':>3} {'task':14} {'reqs':>4} {'explore':>7} {'patch':>5} {'tool_calls_used':>15} {'attempted(ex/pa)':>17} {'blocked':>8} {'patch_B':>7} {'submitted':>9} agent_error")
    for k in sorted(runs, key=lambda k: (k[0], k[1])):
        r = runs[k]
        ec = exec_counts(r)
        rc = status.get(f"{k[0]}_{k[1]}", {}).get("rc", "?")
        t.append(f"{k[0]+'_'+k[1]:8} {rc!s:>3} {r['task']:14} {r['n_requests']:>4} {r['requests_by_agent'].get('explore', 0):>7} {r['requests_by_agent'].get('patch', 0):>5} "
                 f"{r['ctx']['tool_calls_used']!s:>15} {str(ec['attempted'].get('explore', 0))+'/'+str(ec['attempted'].get('patch', 0)):>17} {sum(ec['blocked'].values()):>8} "
                 f"{r['agent_patch_bytes']:>7} {r['ctx']['patch_submitted']!s:>9} {r['agent_error']}")
    L["table"] = "\n".join(t)
    # ---- C2
    allok2, rows = c2(runs)
    t = ["C2 model wiring (explore -> base alias, patch -> adapter module name), forms x S1,S4, every request"]
    t.append(f"{'form':4} {'scn':3} {'reqs':>4} | {'explore reqs':>12} {'model ok':>8} models | {'patch reqs':>10} {'model ok':>8} models | other-attributed")
    for f, s, n, ne, eo, em, npa, po, pm, oth, ok in rows:
        t.append(f"{f:4} {s:3} {n:>4} | {ne:>12} {eo:>8} {em} | {npa:>10} {po:>8} {pm} | {oth}  -> {'PASS' if ok else 'FAIL'}")
    t.append(f"C2 = {'PASS' if allok2 else 'FAIL'}  (100% required; patch model accepted if == '{ADAPTER}' or endswith(':{ADAPTER}'); the design's literal '…:{ADAPTER}' is NOT what the harness sends: see VERDICT notes)")
    L["c2"] = "\n".join(t)
    # ---- C3
    cc3 = c3(runs)
    t = ["C3 what the patch stage receives (first patch request, scenario S1)"]
    for f in FORMS:
        r = runs[(f, "S1")]
        q = cc3[f]["q"]
        t.append(f"[{f}] total requests={r['n_requests']} (explore {r['requests_by_agent'].get('explore', 0)}, patch {r['requests_by_agent'].get('patch', 0)}); first patch request = request #{q['n']}, "
                 f"model={q['model']}, messages={q['n_messages']} roles={q['roles']}")
        t.append(f"     native tool_calls in assistant messages = {q['n_assistant_tool_calls']}; role=tool messages = {q['n_tool_msgs']}; 'For context:' = {q['n_for_context']} (in system: {q['n_for_context_system']})")
        t.append(f"     issue full text present = {q.get('has_problem_full')} (in system instruction = {q.get('has_problem_in_system')}, in messages = {q.get('has_problem_in_messages')}); "
                 f"explore final answer present = {q.get('has_explore_final')} (in system = {q.get('has_explore_final_in_system')}, in messages = {q.get('has_explore_final_in_messages')})")
        t.append(f"     tools offered to patch: {len(q['tools_offered'])} {q['tools_offered']}")
    t.append(f"C3-B1 (native 10 calls + 10 tool results, 'For context:' 0) = {'PASS' if cc3['B1']['ok'] else 'FAIL'}")
    t.append(f"C3-B2 (issue + explore final answer present, 0 tool results, 0 tool calls) = {'PASS' if cc3['B2']['ok'] else 'FAIL'}")
    L["c3"] = "\n".join(t)
    # ---- C4
    cc4 = c4(runs)
    t = ["C4 shared budget (S4: explore 5 calls, then patch tries 40; eval_config max_tool_calls = 28)"]
    for f in FORMS:
        d = cc4[f]
        t.append(f"[{f}] ctx.tool_calls_used={d['used']}; attempted by stage {d['ec']['attempted']} (sum {d['attempted']}); answered {d['ec']['answered']}; blocked (BudgetExceeded) {d['ec']['blocked']} -> {d['verdict']}")
    t.append("C4 = " + " / ".join(f"{f}:{cc4[f]['verdict']}" for f in FORMS))
    L["c4"] = "\n".join(t)
    # ---- C5
    cc5 = c5(runs)
    t = ["C5 path"]
    for f in FORMS:
        d = cc5[f]
        t.append(f"[{f}] S1: submit_patch answered ok by patch={d['s1']['submit_ok_by_patch']}, ctx.patch_submitted={d['s1']['patch_submitted']}, harness patch bytes={d['s1']['patch_bytes']}, agent_error={d['s1']['agent_error']} -> {'PASS' if d['s1']['ok'] else 'FAIL'}")
        s3 = d["s3"]
        t.append(f"[{f}] S3: explore edit_file/submit_patch executed(ok responses)={s3['explore_edit_submit_executed']}, COPY_FROM of the explore edit target={s3['copy_from_explore_attempt']}, "
                 f"first COPY_TO at docker cmd #{s3['first_copy_to']}, first `git diff` at #{s3['first_git_diff']} (diff before the patch stage's edit: {s3['diff_before_edit']}), "
                 f"error tool messages seen by explore's last request={s3['explore_last_req_error_msgs']}; afterwards patch bytes={s3['final_patch_bytes']}, submitted={s3['final_submitted']}, agent_error={s3['agent_error']} -> {'PASS' if s3['ok'] else 'FAIL'}")
        t.append(f"[{f}] C5 = {'PASS' if d['ok'] else 'FAIL'}")
    L["c5"] = "\n".join(t)
    # ---- C6
    cc6 = c6(runs)
    t = ["C6 explore never ends (report only, not a gate). S2 = as pre-registered (40 scripted calls, then the fake's default text); S2x = supplementary (100 scripted calls, never a text)"]
    for (f, s), d in sorted(cc6.items()):
        t.append(f"[{f} {s}] requests={d['requests']} {d['by_agent']}; patch stage ran={d['patch_ran']} (patch requests={d['patch_requests']}, patch tool calls={d['patch_tool_calls']}); "
                 f"tool_calls_used={d['tool_calls_used']}; exec {d['exec']}; harness patch bytes={d['patch_bytes']}; ctx.patch_submitted={d['submitted']}; agent_error={d['agent_error']}; runner_exception={d['runner_exception']}")
        t.append(f"        session authors={d['event_authors']} state keys={d['state_keys']} harness logs={d['logs']}")
    L["c6"] = "\n".join(t)
    # ---- verdict
    c4v = {f: cc4[f]["verdict"] for f in FORMS}
    c3v = {f: cc3[f]["ok"] for f in FORMS}
    lines = ["VERDICT  LoRA v6-B CPU check (card t_8f650b51)  -- fake model, real harness, no GPU", ""]
    lines.append("C1 (c1.txt): " + (", ".join(f"{f} literal={c1[f][0]} official={c1[f][1]}" for f in FORMS) if c1 else "c1.txt missing"))
    lines.append(f"C2: {'PASS' if allok2 else 'FAIL'}")
    lines.append(f"C3: B1={'PASS' if c3v['B1'] else 'FAIL'}  B2={'PASS' if c3v['B2'] else 'FAIL'}")
    lines.append(f"C4: B1={c4v['B1']}  B2={c4v['B2']}")
    lines.append(f"C5: B1={'PASS' if cc5['B1']['ok'] else 'FAIL'}  B2={'PASS' if cc5['B2']['ok'] else 'FAIL'}")
    lines.append("C6: report only (c6.txt)")
    lines.append("")
    cand = {}
    for reading in ("official", "literal"):
        idx = 1 if reading == "official" else 0
        lines.append(f"per-form conclusion with C1 read as '{reading}':")
        for f in FORMS:
            c1ok = bool(c1) and c1[f][idx] == "PASS"
            gates = {"C1": c1ok, "C2": allok2, "C3": c3v[f], "C4": c4v[f] == "PASS", "C5": cc5[f]["ok"]}
            fails = [k for k, v in gates.items() if not v]
            cand[(reading, f)] = not fails
            extra = [f"C4={c4v[f]}"] if c4v[f] == "UNTESTED" else []
            lines.append(f"  {f}: " + ("GPU 점검 후보 (C1~C5 모두 PASS)" if not fails else "종료 — FAIL/미검증: " + ", ".join(fails + extra)))
        lines.append("")
    if not any(cand[("official", f)] for f in FORMS):
        lines.append("both forms end (C1 read as official) -> B ends")
    else:
        lines.append("at least one form is a GPU-check candidate (C1 read as official); a GPU check still needs its own card and the user's approval")
    L["verdict"] = "\n".join(lines)
    res_dir.mkdir(parents=True, exist_ok=True)
    names = {"table": "table.txt", "c2": "c2.txt", "c3": "c3.txt", "c4": "c4.txt", "c5": "c5.txt", "c6": "c6.txt", "verdict": "VERDICT.txt"}
    for k, v in L.items():
        (res_dir / names[k]).write_text(v + "\n")
    print("\n\n".join(L[k] for k in ("table", "c2", "c3", "c4", "c5", "c6", "verdict")))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "lora_v6b"))
