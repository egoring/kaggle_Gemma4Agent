"""LoRA v3 verification verdict (kanban t_b082510f). Pure python, stdlib only; embedded verbatim in the verify kernel.

Pre-registered verdict (fixed before any result; design_stage1.md G1/G2/G5 + card t_b082510f):
  PASS iff  G1, G2, G5 pass (offline, same vLLM server, base vs adapter)
        and per-task agent time ratio (adapter arm / no-adapter arm, ratio of means over the 6 real-harness tasks) <= 1.15
        and harness errors == 0 (both arms)
  otherwise FAIL plus the list of missed items. Anything not measured (incomplete pair, too few offline prompts) is a missed item.

harness error  = task status in (exception, cut_by_task_wall_cap, cut_by_time_guard) or an `error` text that is neither a budget hit
                 (tool / time / turns, see abv2_lib.budget_hit) nor a patch-apply failure (a task outcome).
"""
from __future__ import annotations

import statistics
from typing import Any

TIME_RATIO_MAX = 1.15
MIN_OFFLINE_FRAC = 0.9          # at least 90% of the offline prompts must be scored by both arms


def harness_error(rec: dict, budget_hit_fn, apply_fail_re) -> bool:
    if rec.get("status") != "done":
        return True
    err = rec.get("error")
    if not err:
        return False
    if budget_hit_fn(err, None) != "none":
        return False
    return not apply_fail_re.search(err)


def time_ratio(base: list[dict], lora: list[dict]) -> dict[str, Any]:
    """Per-task agent seconds, paired by instance_id over tasks that finished (status done) in both arms."""
    b = {r["instance_id"]: r for r in base if r.get("status") == "done" and r.get("agent_wall_s")}
    l = {r["instance_id"]: r for r in lora if r.get("status") == "done" and r.get("agent_wall_s")}
    ids = sorted(set(b) & set(l))
    per = {i: round(l[i]["agent_wall_s"] / b[i]["agent_wall_s"], 3) for i in ids}
    if not ids:
        return {"n_pairs": 0, "ratio_of_means": None, "median_of_ratios": None, "per_task": {}}
    mb = statistics.mean(b[i]["agent_wall_s"] for i in ids)
    ml = statistics.mean(l[i]["agent_wall_s"] for i in ids)
    return {"n_pairs": len(ids), "ratio_of_means": round(ml / mb, 3), "median_of_ratios": round(statistics.median(per.values()), 3), "per_task": per,
            "mean_agent_s_base": round(mb, 1), "mean_agent_s_lora": round(ml, 1)}


def judge(offline: dict | None, base: list[dict], lora: list[dict], n_tasks: int, n_prompts: int, budget_hit_fn, apply_fail_re,
          ratio_max: float = TIME_RATIO_MAX) -> dict[str, Any]:
    missed: list[str] = []
    cmp_ = (offline or {}).get("compare") or None
    n_scored = (offline or {}).get("conditions", {}).get("n_scored_both", 0)
    if not cmp_:
        missed.append("offline G1/G2/G5 unmeasured")
    else:
        if n_scored < MIN_OFFLINE_FRAC * n_prompts:
            missed.append(f"offline prompts scored by both arms {n_scored}/{n_prompts} < {int(MIN_OFFLINE_FRAC * 100)}%")
        for g in ("G1", "G2", "G5"):
            if not cmp_[g]["pass"]:
                missed.append(f"{g} fail {_g_detail(g, cmp_[g])}")
    tr = time_ratio(base, lora)
    if tr["n_pairs"] < n_tasks:
        missed.append(f"time ratio measured on {tr['n_pairs']}/{n_tasks} task pairs")
    if tr["ratio_of_means"] is None or tr["ratio_of_means"] > ratio_max:
        missed.append(f"time ratio {tr['ratio_of_means']} > {ratio_max}")
    errs = {arm: [r["instance_id"] for r in recs if harness_error(r, budget_hit_fn, apply_fail_re)] for arm, recs in (("base", base), ("lora", lora))}
    n_err = sum(len(v) for v in errs.values())
    if n_err:
        missed.append(f"harness errors {n_err} {errs}")
    if len(base) < n_tasks or len(lora) < n_tasks:
        missed.append(f"harness tasks run base {len(base)}/{n_tasks}, lora {len(lora)}/{n_tasks}")
    verdict = "PASS" if not missed else "FAIL: " + "; ".join(missed)
    return {"verdict": verdict, "missed": missed, "time_ratio": tr, "harness_errors": errs, "offline_n_scored_both": n_scored, "offline_n_prompts": n_prompts,
            "rule": f"G1,G2,G5 pass + time ratio <= {ratio_max} + harness errors 0 (+ every item measured)"}


def _g_detail(g: str, d: dict) -> str:
    keep = {k: v for k, v in d.items() if k != "pass"}
    return str(keep)
