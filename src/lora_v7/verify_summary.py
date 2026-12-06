"""LoRA v7 verification verdict (kanban t_d166296b; copy of src/lora_v6/verify_summary.py (card t_c660c85f) with ONE addition: gate P0 (first-tool probe) evaluated BEFORE the 12-task harness; design: reviewer-bot gemma4_lora_v7/design.md, GPU section).
Pure python, stdlib only. Embedded verbatim in the verify kernel and reused by analysis/lora_v7_verify_verdict.py.
Measurement code is reused from src/lora_v4/verify_summary.py (kernel: embedded as verify_summary_v4.py): offline G1/G2 scoring, trace stats, harness-error rule.

Pre-registered verdict (fixed before any result; the card's gate table + P0, nothing changed afterwards). PASS iff every gate passes; anything that could not be measured is a missed gate.
  P0       first-tool probe on the 50 offline INITIAL prompts (budget wording 28), base and adapter on the SAME server, v10 sampling. n must be 50 scored by both arms (fewer = unmeasured = missed):
             (a) total-variation distance between the two first-tool distributions (first call name of the response; no call = "none") <= 0.15
             (b) share of responses whose first tool is edit_file / write_file / submit_patch: adapter - base <= +4 pp
           OVERRIDE (card t_cc8766a1; user decision 2026-11-25: LoRA v7 P0 FAIL (metric defect) ignored, 12-task check proceeds): P0 is MEASURED and REPORTED ONLY (`gates.P0.gating` false). It never enters `missed`
           / the verdict and never stops the run: the 12-task harness arms always run. The old pass/fail booleans (`pass`, `tv_pass`, `edit_pass`) are kept as "would the old P0 have passed". Added to the report
           (still not gates): the edit-like first tools split into source edits (edit_file, submit_patch) and write_file.
  G1       tool-call parse success, all 80 offline prompts                      : lora - base >= -2 pp
  G2       responses with thinking (reasoning.strip() non-empty), initial and mid each : lora - base >= -5 pp   (thinking-length ratio is REPORTED only)
  G6       real harness (12 tasks): LLM calls after the first call of a task that carry no thought : lora - base <= +2 pp
  behavior empty patches lora <= base ; non-English text-only responses (CJK/kana/hangul/cyrillic/arabic) in the lora arm == 0 ; run_command commands containing `__public_sft` in the lora arm == 0 ;
           harness errors 0 in both arms (budget exhaustion is not an error)
  calls    mean tool calls per task lora <= base x 1.15 ; runs that hit the tool cap lora <= base + 2
  SAFE     of the 7 always-solved tasks, >= 6 resolved by the lora arm (in-kernel harness grading; a resolved run with an empty patch does not count)
  TIME     REPORT ONLY (user decision 2026-11-24 "시간제약은 나중에"): mean agent seconds per task (all 12 pairs, ratio of means) lora / base is measured and reported with the v5 limit 1.10
           (`gates.TIME.pass` = would it pass 1.10, `gating` false), but it never enters `missed` / the verdict. `time_only_miss` is therefore always false.
REPORT ONLY (not gates): G5 completion-token medians, thinking-length ratios, median/mean-of-ratios time, first-vs-later thinking length, calls per task, time decomposition (tokens x time-per-token),
           P0 noise control (a second base draw of the same 50 prompts: base-vs-base TV; kernel only, written to p0_probe.json).

Interpretations fixed before the run (card wording is `영어 아닌 응답 0` / `__public_sft 0` / `하네스 오류 0`): non-English and __public_sft are counted in the lora arm and must be 0 (the base count is reported);
harness errors must be 0 in BOTH arms (v4 rule); "tool cap" = budget_hit == 'tool'; SAFE counts resolved AND non-empty patch (AGENTS §1-3: an empty patch can pass on an old environment).
"""
from __future__ import annotations

import importlib.util
import pathlib
import statistics
import sys
from typing import Any

try:
    import verify_summary_v4 as V4  # kernel: embedded under this name
except ImportError:  # local: load src/lora_v4/verify_summary.py under the same alias
    _p = pathlib.Path(__file__).resolve().parents[1] / "lora_v4" / "verify_summary.py"
    _spec = importlib.util.spec_from_file_location("verify_summary_v4", _p)
    V4 = importlib.util.module_from_spec(_spec)
    sys.modules["verify_summary_v4"] = V4
    _spec.loader.exec_module(V4)

G1_MARGIN_PP = 2.0
G2_RATE_MARGIN_PP = 5.0
G6_MARGIN_PP = 2.0
CALLS_MEAN_MAX = 1.15
TOOLCAP_PLUS = 2
SAFE_MIN = 6
TIME_MEAN_MAX = 1.10
MIN_OFFLINE_FRAC = V4.MIN_OFFLINE_FRAC
PUBLIC_SFT = "__public_sft"
P0_N = 50                                       # initial prompts the probe needs, scored by both arms
P0_TV_MAX = 0.15
P0_EDIT_PP_MAX = 4.0                            # adapter share of edit/write/submit first tools minus base share, percentage points
P0_EDITLIKE = ("edit_file", "write_file", "submit_patch")
P0_SRC_EDIT = ("edit_file", "submit_patch")      # report-only split of the edit-like first tools: source edit / submit ...
P0_WRITE = ("write_file",)                       # ... vs write_file (reproduction scripts)
GATE_KEYS = ("G1", "G2_initial", "G2_mid", "G6", "empty_patch", "non_english_text", "public_sft", "harness_errors", "calls_mean", "calls_toolcap", "SAFE")   # v6: TIME is not a gate; v7 override: P0 is not a gate
REPORT_ONLY_KEYS = ("TIME", "P0")                # card t_cc8766a1: P0 is report-only (override)


def _tv(c1: dict, c2: dict) -> float:
    n1, n2 = sum(c1.values()), sum(c2.values())
    return round(0.5 * sum(abs(c1.get(k, 0) / n1 - c2.get(k, 0) / n2) for k in set(c1) | set(c2)), 3)


def first_tool_counts(per_prompt: list[dict] | None, arm: str) -> dict:
    """first call name per INITIAL offline prompt (`none` = the response had no tool call)."""
    out: dict[str, int] = {}
    for r in per_prompt or []:
        s = r[arm]
        if s.get("kind") == "initial":
            k = s.get("first_call") or "none"
            out[k] = out.get(k, 0) + 1
    return out


def p0_gate(per_prompt: list[dict] | None) -> dict:
    """P0 (first-tool probe, 50 initial prompts, budget 28): TV(first-tool distributions) <= 0.15 AND adapter edit/write/submit first-tool share <= base share + 4 pp. Unmeasured (n != 50) = not passed."""
    cb, cl = first_tool_counts(per_prompt, "base"), first_tool_counts(per_prompt, "lora")
    nb, nl = sum(cb.values()), sum(cl.values())
    out: dict[str, Any] = {"n_base": nb, "n_lora": nl, "n_required": P0_N, "first_tool_base": dict(sorted(cb.items())), "first_tool_lora": dict(sorted(cl.items())),
                           "tv_max": P0_TV_MAX, "edit_pp_max": P0_EDIT_PP_MAX, "editlike_tools": list(P0_EDITLIKE)}
    if nb != P0_N or nl != P0_N:
        out.update({"gating": False, "measured": False, "pass": False, "tv": None, "editlike_base_pct": None, "editlike_lora_pct": None, "editlike_diff_pp": None, "tv_pass": False, "edit_pass": False})
        return out
    eb, el = sum(cb.get(t, 0) for t in P0_EDITLIKE), sum(cl.get(t, 0) for t in P0_EDITLIKE)
    pb, pl = round(100 * eb / nb, 2), round(100 * el / nl, 2)
    diff = round(pl - pb, 2)
    tv = _tv(cb, cl)
    sb, sl = sum(cb.get(t, 0) for t in P0_SRC_EDIT), sum(cl.get(t, 0) for t in P0_SRC_EDIT)
    wb, wl = sum(cb.get(t, 0) for t in P0_WRITE), sum(cl.get(t, 0) for t in P0_WRITE)
    out.update({"src_edit_submit_base": sb, "src_edit_submit_lora": sl, "write_file_base": wb, "write_file_lora": wl, "gating": False,
                "note": "report only (card t_cc8766a1 override): pass/tv_pass/edit_pass = would the original P0 have passed; NOT part of the verdict"})
    out.update({"measured": True, "tv": tv, "editlike_base": eb, "editlike_lora": el, "editlike_base_pct": pb, "editlike_lora_pct": pl, "editlike_diff_pp": diff,
                "tv_pass": tv <= P0_TV_MAX, "edit_pass": diff <= P0_EDIT_PP_MAX + 1e-9})
    out["pass"] = bool(out["tv_pass"] and out["edit_pass"])
    return out


def p0_messages(p0: dict) -> list[str]:
    if not p0.get("measured"):
        return [f"P0 unmeasured (initial prompts scored by both arms: base {p0['n_base']}, lora {p0['n_lora']}, need {p0['n_required']})"]
    msgs = []
    if not p0["tv_pass"]:
        msgs.append(f"P0 first-tool TV {p0['tv']} > {p0['tv_max']} (base {p0['first_tool_base']}, lora {p0['first_tool_lora']})")
    if not p0["edit_pass"]:
        msgs.append(f"P0 edit/write/submit first-tool share lora {p0['editlike_lora_pct']}% vs base {p0['editlike_base_pct']}% (diff {p0['editlike_diff_pp']}pp > +{p0['edit_pp_max']}pp)")
    return msgs


# ------------------------------------------------------------------------------------------------ trace helpers
def public_sft_in_steps(steps: list[dict]) -> int:
    """run_command calls in a trace whose command contains `__public_sft`."""
    n = 0
    for s in steps:
        if s.get("source") != "agent":
            continue
        for c in s.get("tool_calls") or []:
            if c.get("function_name") == "run_command":
                a = c.get("arguments")
                cmd = a.get("command") if isinstance(a, dict) else (a if isinstance(a, str) else "")
                if PUBLIC_SFT in (cmd or ""):
                    n += 1
    return n


def public_sft_in_offline(rec: dict) -> bool:
    return bool(rec.get("public_sft"))


def _mean(xs: list[float]) -> float | None:
    return statistics.mean(xs) if xs else None


def _ratio(a: float | None, b: float | None, nd: int = 3) -> float | None:
    return None if a is None or not b else round(a / b, nd)


# ------------------------------------------------------------------------------------------------ gates
def g2_v5(og: dict, kind: str) -> dict:
    g = dict(og[f"G2_{kind}"])
    d = g.get("has_thinking_diff_pp")
    g["pass"] = bool(d is not None and d >= -G2_RATE_MARGIN_PP)    # the rate only; ratio_pass (0.7-1.3) stays as information
    g["ratio_info_only"] = True
    return g


def g6_v5(base: list[dict], lora: list[dict], traces: dict) -> dict:
    out = V4.g6(base, lora, traces)                         # measurement unchanged (thought-less calls after the first call of each task)
    out["margin_pp"] = G6_MARGIN_PP
    out["pass"] = bool(out.get("measured") and out.get("diff_pp") is not None and out["diff_pp"] <= G6_MARGIN_PP)
    return out


def calls_gates(base: list[dict], lora: list[dict], n_tasks: int) -> tuple[dict, dict]:
    def tc(r):
        return int(r.get("tool_calls") or 0)

    mb, ml = _mean([tc(r) for r in base]), _mean([tc(r) for r in lora])
    ratio = _ratio(ml, mb)
    full = len(base) >= n_tasks and len(lora) >= n_tasks
    mean_g = {"mean_base": None if mb is None else round(mb, 2), "mean_lora": None if ml is None else round(ml, 2), "ratio": ratio, "limit": CALLS_MEAN_MAX,
              "pass": bool(full and ratio is not None and ratio <= CALLS_MEAN_MAX)}
    cap = {a: sum(1 for r in recs if r.get("budget_hit") == "tool") for a, recs in (("base", base), ("lora", lora))}
    cap_g = {**cap, "limit": f"lora <= base + {TOOLCAP_PLUS}", "pass": bool(full and cap["lora"] <= cap["base"] + TOOLCAP_PLUS)}
    return mean_g, cap_g


def safe_gate(lora: list[dict], base: list[dict], always_ids: list[str], safe_min: int | None = None) -> dict:
    """`safe_min` None = the pre-registered 6 (of 7). Only the report-only 'harness-error tasks excluded' view passes another value (remaining always-solved tasks - 1)."""
    sm = SAFE_MIN if safe_min is None else safe_min
    by_l = {r["instance_id"]: r for r in lora}
    by_b = {r["instance_id"]: r for r in base}

    def solved(r):
        return bool(r and r.get("resolved") and r.get("agent_patch_chars"))

    per = {i: {"lora": solved(by_l.get(i)), "base": solved(by_b.get(i)), "lora_resolved_flag": bool((by_l.get(i) or {}).get("resolved"))} for i in always_ids}
    n_l = sum(1 for v in per.values() if v["lora"])
    n_b = sum(1 for v in per.values() if v["base"])
    return {"n_always": len(always_ids), "lora_solved": n_l, "base_solved": n_b, "min": sm, "per_task": per, "pass": n_l >= sm and all(i in by_l for i in always_ids)}


def time_gate_v5(base: list[dict], lora: list[dict], n_tasks: int) -> dict:
    t4 = V4.time_gate(base, lora, n_tasks)                  # v4 figures (median / mean of ratios) are kept as report-only
    b = {r["instance_id"]: r for r in base if r.get("status") == "done" and r.get("agent_wall_s")}
    l = {r["instance_id"]: r for r in lora if r.get("status") == "done" and r.get("agent_wall_s")}
    ids = sorted(set(b) & set(l))
    if not ids:
        return {"n_pairs": 0, "n_tasks": n_tasks, "ratio_of_means": None, "limit": TIME_MEAN_MAX, "pass": False, "v4_report_only": t4}
    mb, ml = statistics.mean(b[i]["agent_wall_s"] for i in ids), statistics.mean(l[i]["agent_wall_s"] for i in ids)
    r = round(ml / mb, 3)
    return {"n_pairs": len(ids), "n_tasks": n_tasks, "mean_agent_s_base": round(mb, 1), "mean_agent_s_lora": round(ml, 1), "ratio_of_means": r, "limit": TIME_MEAN_MAX,
            "per_task_ratio": t4.get("per_task"), "median_of_ratios_report_only": t4.get("median_of_ratios"), "mean_of_ratios_excl_capped_report_only": t4.get("mean_ratio_excl_capped"),
            "capped_tasks": t4.get("capped_tasks"), "pass": len(ids) >= n_tasks and r <= TIME_MEAN_MAX, "v4_report_only": {k: t4.get(k) for k in ("median_pass", "mean_pass", "pass")}}


# ------------------------------------------------------------------------------------------------ verdict
def judge(per_prompt: list[dict] | None, base: list[dict], lora: list[dict], traces: dict[str, dict[str, list[dict]]] | None, n_tasks: int, n_prompts: int,
          budget_hit_fn, apply_fail_re, always_ids: list[str], safe_min: int | None = None) -> dict[str, Any]:
    """`safe_min` stays None in the kernel and in the main verdict (SAFE >= 6 of 7); only the report-only 'harness-error tasks excluded' view of the verdict script sets it."""
    traces = traces or {}
    missed: list[tuple[str, str]] = []                      # (gate key, message)
    gates: dict[str, Any] = {}
    n_scored = len(per_prompt or [])
    # ---- P0 first-tool probe: REPORT ONLY (card t_cc8766a1 override). Measured and stored in gates["P0"]; never added to `missed`; the harness arms run regardless.
    p0 = p0_gate(per_prompt)
    p0["gating"] = False
    gates["P0"] = p0
    if not per_prompt:
        for k in ("G1", "G2_initial", "G2_mid"):
            gates[k] = {"pass": False, "measured": False}
            missed.append((k, f"{k} unmeasured (offline eval missing)"))
    else:
        if n_scored < MIN_OFFLINE_FRAC * n_prompts:
            missed.append(("G1", f"offline prompts scored by both arms {n_scored}/{n_prompts} < {int(MIN_OFFLINE_FRAC * 100)}%"))
        og = V4.offline_gates(per_prompt)
        g1 = dict(og["G1"])
        g1["pass"] = bool(g1.get("diff_pp") is not None and g1["diff_pp"] >= -G1_MARGIN_PP)
        gates["G1"] = g1
        if not g1["pass"]:
            missed.append(("G1", f"G1 fail parse diff {g1.get('diff_pp')}pp (limit -{G1_MARGIN_PP}pp)"))
        for kind in ("initial", "mid"):
            g2 = g2_v5(og, kind)
            gates[f"G2_{kind}"] = g2
            gates[f"G5_{kind}_info"] = {**og[f"G5_{kind}"], "gating": False}
            if not g2["pass"]:
                missed.append((f"G2_{kind}", f"G2-{kind} fail has_thinking diff {g2.get('has_thinking_diff_pp')}pp (limit -{G2_RATE_MARGIN_PP}pp) n={g2.get('n')}"))
    # ---- G6
    g6r = g6_v5(base, lora, traces)
    gates["G6"] = g6r
    if not g6r["measured"]:
        missed.append(("G6", "G6 unmeasured (trace missing for a task)"))
    elif not g6r["pass"]:
        missed.append(("G6", f"G6 fail thought-less calls after first: lora {g6r['lora']['thoughtless']}/{g6r['lora']['calls_after_first']} vs base "
                             f"{g6r['base']['thoughtless']}/{g6r['base']['calls_after_first']} (diff {g6r['diff_pp']}pp > {G6_MARGIN_PP}pp)"))
    # ---- behavior
    full = len(base) >= n_tasks and len(lora) >= n_tasks
    empty = {a: sum(1 for r in recs if not r.get("agent_patch_chars")) for a, recs in (("base", base), ("lora", lora))}
    gates["empty_patch"] = {**empty, "pass": bool(full and empty["lora"] <= empty["base"])}
    if not gates["empty_patch"]["pass"]:
        missed.append(("empty_patch", f"empty patches lora {empty['lora']} > base {empty['base']}" if full else "empty patches unmeasured (tasks missing)"))
    ne = {"base": 0, "lora": 0}
    sft = {"base": 0, "lora": 0}
    measured = full
    for arm, recs in (("base", base), ("lora", lora)):
        for r in recs:
            st = (traces.get(arm) or {}).get(r["instance_id"])
            if st is None:
                measured = False
                continue
            ne[arm] += V4.trace_stats(st)["non_english_text_only"]
            sft[arm] += public_sft_in_steps(st)
        if per_prompt and all("non_english" in r[arm] for r in per_prompt):
            ne[arm] += sum(1 for r in per_prompt if r[arm].get("non_english"))
        if per_prompt:
            sft[arm] += sum(1 for r in per_prompt if public_sft_in_offline(r[arm]))
    offline_sft_present = bool(per_prompt and all("public_sft" in r["lora"] for r in per_prompt))
    gates["non_english_text"] = {**ne, "measured": measured, "pass": bool(measured and ne["lora"] == 0)}
    gates["public_sft"] = {**sft, "measured": measured and offline_sft_present, "offline_flag_present": offline_sft_present, "pass": bool(measured and offline_sft_present and sft["lora"] == 0)}
    if not gates["non_english_text"]["measured"]:
        missed.append(("non_english_text", "non-English text responses unmeasured"))
    elif not gates["non_english_text"]["pass"]:
        missed.append(("non_english_text", f"non-English text responses lora {ne['lora']} (must be 0; base {ne['base']})"))
    if not gates["public_sft"]["measured"]:
        missed.append(("public_sft", "__public_sft in commands unmeasured"))
    elif not gates["public_sft"]["pass"]:
        missed.append(("public_sft", f"__public_sft in lora commands {sft['lora']} (must be 0; base {sft['base']})"))
    errs = {arm: [r["instance_id"] for r in recs if V4.harness_error(r, budget_hit_fn, apply_fail_re)] for arm, recs in (("base", base), ("lora", lora))}
    n_err = sum(len(v) for v in errs.values())
    budget = {arm: [r["instance_id"] for r in recs if r.get("budget_hit") not in (None, "none")] for arm, recs in (("base", base), ("lora", lora))}
    gates["harness_errors"] = {"errors": errs, "n": n_err, "budget_exhausted": budget, "pass": n_err == 0 and full}
    if n_err:
        missed.append(("harness_errors", f"harness errors {n_err} {errs}"))
    if not full:
        missed.append(("harness_errors", f"harness tasks run base {len(base)}/{n_tasks}, lora {len(lora)}/{n_tasks}"))
    # ---- calls
    cm, cc = calls_gates(base, lora, n_tasks)
    gates["calls_mean"], gates["calls_toolcap"] = cm, cc
    if not cm["pass"]:
        missed.append(("calls_mean", f"mean tool calls per task lora {cm['mean_lora']} / base {cm['mean_base']} = {cm['ratio']} > {CALLS_MEAN_MAX}"))
    if not cc["pass"]:
        missed.append(("calls_toolcap", f"tool-cap runs lora {cc['lora']} > base {cc['base']} + {TOOLCAP_PLUS}"))
    # ---- SAFE
    sg = safe_gate(lora, base, always_ids, safe_min)
    gates["SAFE"] = sg
    if not sg["pass"]:
        missed.append(("SAFE", f"SAFE lora solved {sg['lora_solved']}/{sg['n_always']} < {sg['min']} (base {sg['base_solved']})"))
    # ---- TIME: REPORT ONLY (v6, user decision 2026-11-24). Measured and judged against the v5 limit for the report, never added to `missed`.
    tg = time_gate_v5(base, lora, n_tasks)
    tg["gating"] = False
    tg["note"] = "report only (user decision 2026-11-24): `pass` = would the v5 limit 1.10 hold; it is NOT part of the verdict"
    gates["TIME"] = tg
    keys = {k for k, _ in missed}
    verdict = "PASS" if not missed else "FAIL: " + "; ".join(m for _, m in missed)
    return {"verdict": verdict, "missed": [m for _, m in missed], "missed_gates": sorted(keys), "time_only_miss": False, "gates": gates,
            "gate_pass": {k: bool(gates.get(k, {}).get("pass")) for k in GATE_KEYS}, "harness_errors": errs, "offline_n_scored_both": n_scored, "offline_n_prompts": n_prompts,
            "stopped_after_p0": False, "rule": "G1 + G2(initial,mid) + G6 + behavior(empty, non-English 0, __public_sft 0, harness errors 0) + calls + SAFE; P0 and TIME reported only; unmeasured = missed",
            "report_only": {"TIME": gates["TIME"], "P0": gates["P0"]}}


# ------------------------------------------------------------------------------------------------ report-only extras (card items 9 and time decomposition)
def _desc(xs: list[float]) -> dict:
    return {"n": len(xs), "median": statistics.median(xs) if xs else None, "mean": round(statistics.mean(xs), 2) if xs else None, "total": sum(xs) if xs else 0}


def think_stats(steps: list[dict], ntok) -> dict:
    """Per task: thinking tokens of the FIRST LLM response and of the later ones. A response has a thought when event_type == 'thinking' (message = the thought text)."""
    ag = [s for s in steps if s.get("source") == "agent"]
    first, later, later_all = None, [], []
    for i, s in enumerate(ag):
        et = (s.get("extra") or {}).get("event_type")
        has = et == "thinking" and bool((s.get("message") or "").strip())
        n = ntok(s.get("message") or "") if has else 0
        if i == 0:
            first = {"has_thought": has, "tokens": n}
        else:
            later_all.append({"has_thought": has, "tokens": n})
            if has:
                later.append(n)
    return {"first": first, "later_with_thought": later, "later_n": len(later_all), "agent_steps": len(ag)}


def completion_tokens(final_metrics: dict | None, steps: list[dict]) -> int:
    if final_metrics and final_metrics.get("total_completion_tokens") is not None:
        return int(final_metrics["total_completion_tokens"])
    return sum(int((s.get("metrics") or {}).get("completion_tokens") or 0) for s in steps if s.get("source") == "agent")


def extras(base: list[dict], lora: list[dict], traces: dict, final_metrics: dict, ntok) -> dict:
    out: dict[str, Any] = {"think": {}, "calls": {}, "tokens": {}}
    for arm, recs in (("base", base), ("lora", lora)):
        firsts, laters, firsts_all = [], [], []
        per_task = {}
        for r in recs:
            st = (traces.get(arm) or {}).get(r["instance_id"])
            if st is None:
                continue
            ts = think_stats(st, ntok)
            if ts["first"] is not None:
                firsts_all.append(ts["first"]["tokens"])
                if ts["first"]["has_thought"]:
                    firsts.append(ts["first"]["tokens"])
            laters.extend(ts["later_with_thought"])
            per_task[r["instance_id"]] = {"tool_calls": r.get("tool_calls"), "llm_calls": r.get("total_llm_calls"), "agent_wall_s": r.get("agent_wall_s"),
                                          "completion_tokens": completion_tokens((final_metrics.get(arm) or {}).get(r["instance_id"]), st), "first_think_tokens": (ts["first"] or {}).get("tokens"),
                                          "later_think_tokens_sum": sum(ts["later_with_thought"])}
        out["think"][arm] = {"first_response": _desc(firsts), "first_response_incl_empty": _desc(firsts_all), "later_responses": _desc(laters)}
        out["calls"][arm] = per_task
    for part in ("first_response", "later_responses"):
        b, l = out["think"]["base"][part], out["think"]["lora"][part]
        out["think"][f"{part}_median_ratio"] = _ratio(l["median"], b["median"])
        out["think"][f"{part}_mean_ratio"] = _ratio(l["mean"], b["mean"])
    ids = sorted(set(out["calls"]["base"]) & set(out["calls"]["lora"]))
    sb = [out["calls"]["base"][i] for i in ids if out["calls"]["base"][i]["agent_wall_s"]]
    sl = [out["calls"]["lora"][i] for i in ids if out["calls"]["lora"][i]["agent_wall_s"]]
    if ids and len(sb) == len(sl) == len(ids):
        tb, tl = sum(x["completion_tokens"] for x in sb), sum(x["completion_tokens"] for x in sl)
        wb, wl = sum(x["agent_wall_s"] for x in sb), sum(x["agent_wall_s"] for x in sl)
        time_ratio = _ratio(wl, wb, 4)
        tok_ratio = _ratio(tl, tb, 4)
        per_tok = _ratio((wl / tl) if tl else None, (wb / tb) if tb else None, 4)
        out["tokens"] = {"n_pairs": len(ids), "mean_completion_tokens_base": round(tb / len(ids), 1), "mean_completion_tokens_lora": round(tl / len(ids), 1), "mean_agent_s_base": round(wb / len(ids), 1),
                         "mean_agent_s_lora": round(wl / len(ids), 1), "time_ratio": time_ratio, "token_ratio": tok_ratio, "time_per_token_ratio": per_tok,
                         "product_check": None if tok_ratio is None or per_tok is None else round(tok_ratio * per_tok, 4),
                         "note": "time ratio = (generated tokens ratio) x (agent seconds per generated token ratio); agent seconds include prefill and tool execution, not decode alone"}
        out["tokens"]["mean_llm_calls_base"] = round(statistics.mean((x["llm_calls"] or 0) for x in sb), 2)
        out["tokens"]["mean_llm_calls_lora"] = round(statistics.mean((x["llm_calls"] or 0) for x in sl), 2)
        out["tokens"]["mean_tool_calls_base"] = round(statistics.mean((x["tool_calls"] or 0) for x in sb), 2)
        out["tokens"]["mean_tool_calls_lora"] = round(statistics.mean((x["tool_calls"] or 0) for x in sl), 2)
    return out
