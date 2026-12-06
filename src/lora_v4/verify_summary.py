"""LoRA v4 verification verdict (kanban t_cce6e649; design: reviewer-bot gemma4_lora_v4/design_prep.md §4). Pure python, stdlib only; embedded verbatim in the verify kernel.

Pre-registered verdict (fixed before any result). PASS iff every item below passes; anything that could not be measured is a missed item.
  G1            tool-call parse success over all 80 offline prompts           : lora - base >= -2 pp
  G2-initial/mid each:  responses with thinking (reasoning.strip() non-empty)  : lora - base >= -5 pp   and   median thinking tokens ratio in [0.7, 1.3]
  G5-initial/mid each:  median completion tokens ratio lora/base               : <= 1.15
  G6            real harness (6 tasks): LLM calls after the first call of a task that carry no thought (event 'thinking' / 'final' right after a thought) : lora - base <= 5 pp
  time          real harness (6 tasks, paired): median of per-task agent_wall ratios <= 1.15 ; mean of per-task ratios without tasks where either arm hit a cap <= 1.15 ;
                ratio of means is reported only
  empty patch   lora count <= base count ;  non-English text-only responses (CJK, kana, hangul, cyrillic, arabic) lora <= base
  harness errors 0 in both arms (budget exhaustion is counted separately, not an error)

harness error = task status != done, or an `error` text that is neither a budget hit nor a patch-apply failure.
"""
from __future__ import annotations

import re
import statistics
from typing import Any

G1_MARGIN_PP = 2.0
G2_RATE_MARGIN_PP = 5.0
G2_RATIO_RANGE = (0.7, 1.3)
G5_MAX_RATIO = 1.15
G6_MARGIN_PP = 5.0
TIME_MEDIAN_MAX = 1.15
TIME_MEAN_MAX = 1.15
MIN_OFFLINE_FRAC = 0.9
NON_EN_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f\u0400-\u04ff\u0600-\u06ff]")


def has_non_english(text: str | None) -> bool:
    return bool(text and NON_EN_RE.search(text))


# ------------------------------------------------------------------------------------------------ offline (G1, G2, G5)
def _pct(xs: list[bool]) -> float | None:
    return round(100 * sum(xs) / len(xs), 2) if xs else None


def _med(xs: list[float]) -> float | None:
    return statistics.median(xs) if xs else None


def offline_arm(scores: list[dict]) -> dict[str, Any]:
    think = [s["think_tokens"] for s in scores if s.get("has_thinking")]
    return {"n": len(scores), "parse_ok_pct": _pct([s["parse_ok"] for s in scores]), "has_thinking_pct": _pct([bool(s.get("has_thinking")) for s in scores]),
            "think_tokens_median": _med(think), "completion_tokens_median": _med([s["completion_tokens"] for s in scores])}


def offline_gates(per_prompt: list[dict]) -> dict[str, Any]:
    """per_prompt: [{"id", "base": score, "lora": score}] (scores as src/lora_v4/offline_eval.score). Returns G1 (all), G2/G5 per kind."""
    out: dict[str, Any] = {}
    allb, alll = [r["base"] for r in per_prompt], [r["lora"] for r in per_prompt]
    b, l = offline_arm(allb), offline_arm(alll)
    d1 = None if b["parse_ok_pct"] is None else round(l["parse_ok_pct"] - b["parse_ok_pct"], 2)
    out["G1"] = {"n": len(per_prompt), "base_pct": b["parse_ok_pct"], "lora_pct": l["parse_ok_pct"], "diff_pp": d1, "pass": d1 is not None and d1 >= -G1_MARGIN_PP}
    for kind in ("initial", "mid"):
        kb = offline_arm([r["base"] for r in per_prompt if r["base"]["kind"] == kind])
        kl = offline_arm([r["lora"] for r in per_prompt if r["lora"]["kind"] == kind])
        if kb["n"] == 0:
            out[f"G2_{kind}"] = {"n": 0, "pass": False}
            out[f"G5_{kind}"] = {"n": 0, "pass": False}
            continue
        d2 = round(kl["has_thinking_pct"] - kb["has_thinking_pct"], 2)
        ratio = None if not kb["think_tokens_median"] or kl["think_tokens_median"] is None else round(kl["think_tokens_median"] / kb["think_tokens_median"], 3)
        rate_ok = d2 >= -G2_RATE_MARGIN_PP
        ratio_ok = ratio is not None and G2_RATIO_RANGE[0] <= ratio <= G2_RATIO_RANGE[1]
        out[f"G2_{kind}"] = {"n": kb["n"], "base_has_thinking_pct": kb["has_thinking_pct"], "lora_has_thinking_pct": kl["has_thinking_pct"], "has_thinking_diff_pp": d2,
                             "think_median_base": kb["think_tokens_median"], "think_median_lora": kl["think_tokens_median"], "think_median_ratio": ratio,
                             "rate_pass": rate_ok, "ratio_pass": ratio_ok, "pass": bool(rate_ok and ratio_ok)}
        g5r = None if not kb["completion_tokens_median"] or kl["completion_tokens_median"] is None else round(kl["completion_tokens_median"] / kb["completion_tokens_median"], 3)
        out[f"G5_{kind}"] = {"n": kb["n"], "completion_median_base": kb["completion_tokens_median"], "completion_median_lora": kl["completion_tokens_median"],
                             "completion_median_ratio": g5r, "pass": g5r is not None and g5r <= G5_MAX_RATIO}
    return out


# ------------------------------------------------------------------------------------------------ harness traces (G6, non-English)
def trace_stats(steps: list[dict]) -> dict[str, Any]:
    """Per task: LLM calls after the first that carry no thought, and non-English text-only responses.
    Steps (source == agent, extra.event_type): 'thinking' = thought (with or without a tool call); 'final' = answer text, it carries a thought only when the previous step is a
    thinking step without a tool call (the same LLM call); 'text' = raw text (a thought only if it contains `<|channel>thought`); anything else (no message) = no thought."""
    ag = [s for s in steps if s.get("source") == "agent"]
    thoughtless_after_first, non_en = 0, 0
    for i, s in enumerate(ag):
        et = (s.get("extra") or {}).get("event_type")
        msg = s.get("message") or ""
        if et == "thinking":
            th = True
        elif et == "final":
            p = ag[i - 1] if i else None
            th = bool(p and (p.get("extra") or {}).get("event_type") == "thinking" and not p.get("tool_calls"))
        elif et == "text":
            # raw-text fragment of a call whose structured step follows (v3: '£' then a no-message call; total_llm_calls counts the pair once): not a call of its own
            th = i + 1 < len(ag) or "<|channel>thought" in msg
        else:
            th = False
        if i > 0 and not th:
            thoughtless_after_first += 1
        if not s.get("tool_calls") and et in ("final", "text") and has_non_english(msg):
            non_en += 1
    return {"agent_steps": len(ag), "thoughtless_after_first": thoughtless_after_first, "non_english_text_only": non_en}


def g6(base_recs: list[dict], lora_recs: list[dict], traces: dict[str, dict[str, list[dict]]]) -> dict[str, Any]:
    out: dict[str, Any] = {"measured": True}
    for arm, recs in (("base", base_recs), ("lora", lora_recs)):
        num = den = 0
        for r in recs:
            st = (traces.get(arm) or {}).get(r["instance_id"])
            if st is None or not r.get("total_llm_calls"):
                out["measured"] = False
                continue
            ts = trace_stats(st)
            num += ts["thoughtless_after_first"]
            den += int(r["total_llm_calls"]) - 1                 # calls after the first of each task
        out[arm] = {"thoughtless": num, "calls_after_first": den, "pct": round(100 * num / den, 2) if den else None}
    if out["measured"] and out["base"]["pct"] is not None and out["lora"]["pct"] is not None:
        out["diff_pp"] = round(out["lora"]["pct"] - out["base"]["pct"], 2)
        out["pass"] = out["diff_pp"] <= G6_MARGIN_PP
    else:
        out["measured"], out["pass"] = False, False
    return out


# ------------------------------------------------------------------------------------------------ harness records (time, errors, behaviour)
def harness_error(rec: dict, budget_hit_fn, apply_fail_re) -> bool:
    if rec.get("status") != "done":
        return True
    err = rec.get("error")
    if not err:
        return False
    if budget_hit_fn(err, None) != "none":
        return False
    return not apply_fail_re.search(err)


def capped(rec: dict) -> bool:
    """Task ended at a budget cap (time / tools / turns) or was cut: excluded from the mean of ratios."""
    return rec.get("budget_hit") not in (None, "none") or rec.get("status") != "done"


def time_gate(base: list[dict], lora: list[dict], n_tasks: int) -> dict[str, Any]:
    b = {r["instance_id"]: r for r in base if r.get("status") == "done" and r.get("agent_wall_s")}
    l = {r["instance_id"]: r for r in lora if r.get("status") == "done" and r.get("agent_wall_s")}
    ids = sorted(set(b) & set(l))
    if not ids:
        return {"n_pairs": 0, "median_of_ratios": None, "mean_ratio_excl_capped": None, "ratio_of_means": None, "per_task": {}, "capped_tasks": [], "pass": False}
    per = {i: round(l[i]["agent_wall_s"] / b[i]["agent_wall_s"], 3) for i in ids}
    cap_ids = [i for i in ids if capped(b[i]) or capped(l[i])]
    kept = [per[i] for i in ids if i not in cap_ids]
    med = round(statistics.median(per.values()), 3)
    mean_ex = round(statistics.mean(kept), 3) if kept else None
    mb, ml = statistics.mean(b[i]["agent_wall_s"] for i in ids), statistics.mean(l[i]["agent_wall_s"] for i in ids)
    return {"n_pairs": len(ids), "n_tasks": n_tasks, "median_of_ratios": med, "mean_ratio_excl_capped": mean_ex, "n_kept_for_mean": len(kept), "capped_tasks": cap_ids,
            "ratio_of_means": round(ml / mb, 3), "per_task": per, "mean_agent_s_base": round(mb, 1), "mean_agent_s_lora": round(ml, 1),
            "median_pass": med <= TIME_MEDIAN_MAX, "mean_pass": mean_ex is not None and mean_ex <= TIME_MEAN_MAX,
            "pass": len(ids) >= n_tasks and med <= TIME_MEDIAN_MAX and mean_ex is not None and mean_ex <= TIME_MEAN_MAX}


# ------------------------------------------------------------------------------------------------ verdict
def judge(per_prompt: list[dict] | None, base: list[dict], lora: list[dict], traces: dict[str, dict[str, list[dict]]] | None, n_tasks: int, n_prompts: int,
          budget_hit_fn, apply_fail_re) -> dict[str, Any]:
    missed: list[str] = []
    gates: dict[str, Any] = {}
    n_scored = len(per_prompt or [])
    if not per_prompt:
        missed.append("offline G1/G2/G5 unmeasured")
    else:
        if n_scored < MIN_OFFLINE_FRAC * n_prompts:
            missed.append(f"offline prompts scored by both arms {n_scored}/{n_prompts} < {int(MIN_OFFLINE_FRAC * 100)}%")
        og = offline_gates(per_prompt)
        gates.update(og)
        g1 = og["G1"]
        if not g1["pass"]:
            missed.append(f"G1 fail parse diff {g1['diff_pp']}pp (limit -{G1_MARGIN_PP}pp)")
        for kind in ("initial", "mid"):
            g2, g5 = og[f"G2_{kind}"], og[f"G5_{kind}"]
            if not g2["pass"]:
                missed.append(f"G2-{kind} fail has_thinking diff {g2.get('has_thinking_diff_pp')}pp (limit -{G2_RATE_MARGIN_PP}pp), think median ratio {g2.get('think_median_ratio')} "
                              f"(range {G2_RATIO_RANGE[0]}-{G2_RATIO_RANGE[1]}) n={g2['n']}")
            if not g5["pass"]:
                missed.append(f"G5-{kind} fail completion median ratio {g5.get('completion_median_ratio')} > {G5_MAX_RATIO} n={g5['n']}")
    g6r = g6(base, lora, traces or {})
    gates["G6"] = g6r
    if not g6r["measured"]:
        missed.append("G6 unmeasured (trace missing for a task)")
    elif not g6r["pass"]:
        missed.append(f"G6 fail thought-less calls after first: lora {g6r['lora']['thoughtless']}/{g6r['lora']['calls_after_first']} vs base {g6r['base']['thoughtless']}/{g6r['base']['calls_after_first']} "
                      f"(diff {g6r['diff_pp']}pp > {G6_MARGIN_PP}pp)")
    tg = time_gate(base, lora, n_tasks)
    gates["time"] = tg
    if tg["n_pairs"] < n_tasks:
        missed.append(f"time measured on {tg['n_pairs']}/{n_tasks} task pairs")
    if tg["median_of_ratios"] is None or tg["median_of_ratios"] > TIME_MEDIAN_MAX:
        missed.append(f"time median of per-task ratios {tg['median_of_ratios']} > {TIME_MEDIAN_MAX}")
    if tg["mean_ratio_excl_capped"] is None or tg["mean_ratio_excl_capped"] > TIME_MEAN_MAX:
        missed.append(f"time mean ratio excl. capped tasks {tg['mean_ratio_excl_capped']} > {TIME_MEAN_MAX} (n={tg.get('n_kept_for_mean')}, capped {tg['capped_tasks']})")
    # behaviour
    empty = {a: sum(1 for r in recs if not r.get("agent_patch_chars")) for a, recs in (("base", base), ("lora", lora))}
    gates["empty_patch"] = {**empty, "pass": len(base) >= n_tasks and len(lora) >= n_tasks and empty["lora"] <= empty["base"]}
    if not gates["empty_patch"]["pass"]:
        missed.append(f"empty patches lora {empty['lora']} > base {empty['base']}" if len(base) >= n_tasks and len(lora) >= n_tasks else "empty patches unmeasured (tasks missing)")
    ne = {"base": 0, "lora": 0}
    ne_ok = True
    for arm in ("base", "lora"):
        for r in (base if arm == "base" else lora):
            st = ((traces or {}).get(arm) or {}).get(r["instance_id"])
            if st is None:
                ne_ok = False
                continue
            ne[arm] += trace_stats(st)["non_english_text_only"]
        if per_prompt and all("non_english" in r[arm] for r in per_prompt):
            ne[arm] += sum(1 for r in per_prompt if r[arm].get("non_english"))
    gates["non_english_text"] = {**ne, "measured": ne_ok and len(base) >= n_tasks and len(lora) >= n_tasks, "offline_flag_present": bool(per_prompt and all("non_english" in r["lora"] for r in per_prompt))}
    gates["non_english_text"]["pass"] = gates["non_english_text"]["measured"] and ne["lora"] <= ne["base"]
    if not gates["non_english_text"]["measured"]:
        missed.append("non-English text responses unmeasured")
    elif not gates["non_english_text"]["pass"]:
        missed.append(f"non-English text responses lora {ne['lora']} > base {ne['base']}")
    errs = {arm: [r["instance_id"] for r in recs if harness_error(r, budget_hit_fn, apply_fail_re)] for arm, recs in (("base", base), ("lora", lora))}
    n_err = sum(len(v) for v in errs.values())
    budget = {arm: [r["instance_id"] for r in recs if r.get("budget_hit") not in (None, "none")] for arm, recs in (("base", base), ("lora", lora))}
    gates["harness_errors"] = {"errors": errs, "n": n_err, "budget_exhausted": budget, "pass": n_err == 0}
    if n_err:
        missed.append(f"harness errors {n_err} {errs}")
    if len(base) < n_tasks or len(lora) < n_tasks:
        missed.append(f"harness tasks run base {len(base)}/{n_tasks}, lora {len(lora)}/{n_tasks}")
    verdict = "PASS" if not missed else "FAIL: " + "; ".join(missed)
    return {"verdict": verdict, "missed": missed, "gates": gates, "time_ratio": gates["time"], "harness_errors": errs, "offline_n_scored_both": n_scored, "offline_n_prompts": n_prompts,
            "rule": "G1 + G2/G5 (initial and mid) + G6 + time (median and mean excl. capped) + empty patch + non-English + harness errors 0; unmeasured = missed"}
