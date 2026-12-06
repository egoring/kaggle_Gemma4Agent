#!/usr/bin/env python3
"""analysis/lora_v5_verify_verdict.py — LoRA v5 GPU check: verdict + report (kanban t_80d29f36). Committed BEFORE any result of the check exists.

The gate logic is src/lora_v5/verify_summary.py (the same file the kernel embeds), which reuses the v4 measurement code (src/lora_v4/verify_summary.py).
This script re-computes the verdict from the raw files pulled from the kernel, compares it with the kernel's own VERDICT.txt, and prints the report-only items of the card.

Pre-registered gates (card gate table, not changed after the run): G1 parse -2pp | G2 has-thinking -5pp (initial, mid; length ratio reported only) | G6 thought-less calls after the first +2pp |
behavior: empty patches <= base, non-English text 0, `__public_sft` commands 0, harness errors 0 | calls: mean tool calls <= base x 1.15 and tool-cap runs <= base + 2 |
SAFE: >= 6 of the 7 always-solved tasks resolved | TIME: mean agent seconds per task <= base x 1.10. Any miss = FAIL; TIME alone missing still ends LoRA v5 (user default).

Report-only item 10 (budget 28 vs 40, 50 offline initial prompts) classification rule, fixed before the run:
  the adapter's first response at 28 is INDISTINGUISHABLE from the base's iff ALL hold on the 50 initial prompts (no-thought responses count 0 thinking tokens):
    (a) median thinking tokens ratio lora/base in [0.80, 1.25]
    (b) Mann-Whitney U (two-sided, normal approximation with tie correction) p >= 0.05 on thinking tokens
    (c) first-tool distribution total-variation distance <= 0.15
  The plan-count heuristics (numbered plan items, stated call numbers) are reported but are not part of the rule.

Usage:
  python3 analysis/lora_v5_verify_verdict.py --selftest
  python3 analysis/lora_v5_verify_verdict.py RESULTS_DIR [--out OUT_DIR]      (RESULTS_DIR = kernel output: harness_records.jsonl, offline_eval_per_prompt.jsonl, harness/<arm>/traces, ...)
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "abv2"))
sys.path.insert(0, str(ROOT / "src" / "lora_v5"))
import abv2_lib as L  # noqa: E402
import verify_summary as VS  # noqa: E402  (src/lora_v5/verify_summary.py; v4 helpers are loaded as verify_summary_v4)
import make_lora_v5_verify_kernel as MK  # noqa: E402

N_TASKS, N_PROMPTS = 12, 80
ALWAYS_IDS, TASK_IDS = MK.ALWAYS_IDS, MK.TASK_IDS
INDIST_RATIO_RANGE, INDIST_P_MIN, INDIST_TV_MAX = (0.80, 1.25), 0.05, 0.15


# ------------------------------------------------------------------------------------------------ loading
def _jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def load_results(d: Path) -> dict:
    recs = _jsonl(d / "harness_records.jsonl")
    base = [r for r in recs if r.get("bundle") == "base"]
    lora = [r for r in recs if r.get("bundle") == "lora"]
    traces, fm = {"base": {}, "lora": {}}, {"base": {}, "lora": {}}
    for arm, rs in (("base", base), ("lora", lora)):
        for r in rs:
            p = d / "harness" / arm / "traces" / f"trace_{r['instance_id']}.json"
            if p.exists():
                j = json.loads(p.read_text(encoding="utf-8"))
                traces[arm][r["instance_id"]] = j["steps"]
                fm[arm][r["instance_id"]] = j.get("final_metrics")
    per = _jsonl(d / "offline_eval_per_prompt.jsonl") or None
    return {"base": base, "lora": lora, "traces": traces, "final_metrics": fm, "per": per, "texts": _jsonl(d / "offline_texts.jsonl"),
            "think": json.loads((d / "think_stats.json").read_text()) if (d / "think_stats.json").exists() else None,
            "kernel_verdict": (d / "VERDICT.txt").read_text().strip() if (d / "VERDICT.txt").exists() else None,
            "run_meta": json.loads((d / "run_meta.json").read_text()) if (d / "run_meta.json").exists() else None}


def judge(res: dict) -> dict:
    return VS.judge(res["per"], res["base"], res["lora"], res["traces"], N_TASKS, N_PROMPTS, L.budget_hit, L.APPLY_FAIL_RE, ALWAYS_IDS)


# ------------------------------------------------------------------------------------------------ item 10 (budget 28 vs 40)
def mann_whitney_p(a: list[float], b: list[float]) -> float:
    """two-sided p, normal approximation with tie correction and continuity correction."""
    n1, n2 = len(a), len(b)
    if not n1 or not n2:
        return float("nan")
    allv = sorted([(v, 0) for v in a] + [(v, 1) for v in b])
    ranks, i = [0.0] * len(allv), 0
    tie_term = 0.0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = r
        t = j - i + 1
        tie_term += t ** 3 - t
        i = j + 1
    r1 = sum(r for r, (_, g) in zip(ranks, allv) if g == 0)
    u1 = r1 - n1 * (n1 + 1) / 2
    mu = n1 * n2 / 2
    n = n1 + n2
    sd = math.sqrt(n1 * n2 / 12 * ((n + 1) - tie_term / (n * (n - 1)))) if n > 1 else 0
    if sd == 0:
        return 1.0
    z = (abs(u1 - mu) - 0.5) / sd
    return max(0.0, min(1.0, math.erfc(max(z, 0.0) / math.sqrt(2))))


def tv_distance(c1: collections.Counter, c2: collections.Counter) -> float:
    n1, n2 = sum(c1.values()), sum(c2.values())
    if not n1 or not n2:
        return float("nan")
    return round(0.5 * sum(abs(c1[k] / n1 - c2[k] / n2) for k in set(c1) | set(c2)), 3)


NUM_ITEM_RE = re.compile(r"^\s*(\d{1,2})[.)]\s+\S", re.M)
CALLS_RE = re.compile(r"\b(\d{1,3})\s*(?:tool\s*)?calls?\b", re.I)


def plan_features(reasoning: str) -> dict:
    items = [int(x) for x in NUM_ITEM_RE.findall(reasoning or "")]
    stated = [int(x) for x in CALLS_RE.findall(reasoning or "")]
    return {"plan_items": max(items) if items else 0, "stated_calls_first": stated[0] if stated else None, "mentions_40": bool(re.search(r"\b40\b", reasoning or ""))}


def variant_table(texts: list[dict], variant: str, arm: str) -> dict | None:
    rows = {t["id"]: t for t in texts if t["variant"] == variant and t["arm"] == arm and t["kind"] == "initial"}
    if not rows:
        return None
    tt = [t["think_tokens"] if (t.get("reasoning") or "").strip() else 0 for t in rows.values()]
    first = collections.Counter((t["calls"][0]["name"] if t["calls"] else "none") for t in rows.values())
    pf = [plan_features(t.get("reasoning") or "") for t in rows.values()]
    items = [p["plan_items"] for p in pf]
    stated = [p["stated_calls_first"] for p in pf if p["stated_calls_first"] is not None]
    return {"n": len(rows), "think_tokens_median": statistics.median(tt), "think_tokens_mean": round(statistics.mean(tt), 1), "think_tokens": tt, "has_thinking_pct": round(100 * sum(1 for x in tt if x > 0) / len(tt), 1),
            "first_tool": dict(first), "first_tool_counter": first, "plan_items_median": statistics.median(items), "plan_items_mean": round(statistics.mean(items), 2),
            "stated_calls_n": len(stated), "stated_calls_median": statistics.median(stated) if stated else None, "mentions_40_n": sum(1 for p in pf if p["mentions_40"]),
            "ids": list(rows)}


def distinguishability_at_28(tb: dict | None, tl: dict | None) -> dict:
    if not tb or not tl:
        return {"measured": False, "indistinguishable": None}
    ratio = (tl["think_tokens_median"] / tb["think_tokens_median"]) if tb["think_tokens_median"] else None
    p = mann_whitney_p(tl["think_tokens"], tb["think_tokens"])
    tv = tv_distance(tl["first_tool_counter"], tb["first_tool_counter"])
    a = ratio is not None and INDIST_RATIO_RANGE[0] <= ratio <= INDIST_RATIO_RANGE[1]
    b = p >= INDIST_P_MIN
    c = tv <= INDIST_TV_MAX
    return {"measured": True, "median_ratio": None if ratio is None else round(ratio, 3), "mann_whitney_p": round(p, 4), "first_tool_tv": tv, "a_ratio_in_range": a, "b_p_ge_0.05": b, "c_tv_le_0.15": c,
            "indistinguishable": bool(a and b and c)}


def budget_report(texts: list[dict]) -> dict:
    out: dict = {"tables": {}, "paired_lora": {}, "distinguishability_b28": None}
    for variant in ("b28", "b40a", "b40u"):
        for arm in ("base", "lora"):
            t = variant_table(texts, variant, arm)
            out["tables"][f"{variant}/{arm}"] = t
    out["distinguishability_b28"] = distinguishability_at_28(out["tables"]["b28/base"], out["tables"]["b28/lora"])
    for arm in ("lora", "base"):
        for v in ("b40a", "b40u"):
            t28, t40 = out["tables"][f"b28/{arm}"], out["tables"][f"{v}/{arm}"]
            if not t28 or not t40:
                out["paired_lora" if arm == "lora" else "paired_base"] = out.get("paired_lora" if arm == "lora" else "paired_base", {})
                out.setdefault("paired_lora" if arm == "lora" else "paired_base", {})[v] = "not run"
                continue
            r28 = {t["id"]: t for t in texts if t["variant"] == "b28" and t["arm"] == arm and t["kind"] == "initial"}
            r40 = {t["id"]: t for t in texts if t["variant"] == v and t["arm"] == arm and t["kind"] == "initial"}
            ids = sorted(set(r28) & set(r40))
            d_think = [(r40[i]["think_tokens"] if (r40[i].get("reasoning") or "").strip() else 0) - (r28[i]["think_tokens"] if (r28[i].get("reasoning") or "").strip() else 0) for i in ids]
            tool = lambda r: (r["calls"][0]["name"] if r["calls"] else "none")  # noqa: E731
            changed = sum(1 for i in ids if tool(r28[i]) != tool(r40[i]))
            d_items = [plan_features(r40[i].get("reasoning") or "")["plan_items"] - plan_features(r28[i].get("reasoning") or "")["plan_items"] for i in ids]
            out.setdefault("paired_lora" if arm == "lora" else "paired_base", {})[v] = {
                "n_paired": len(ids), "think_tokens_delta_median": statistics.median(d_think) if d_think else None, "think_tokens_delta_mean": round(statistics.mean(d_think), 1) if d_think else None,
                "first_tool_changed": changed, "plan_items_delta_mean": round(statistics.mean(d_items), 2) if d_items else None,
                "mentions_40_28": [t28["mentions_40_n"], t40["mentions_40_n"]], "stated_calls_median_28_40": [t28["stated_calls_median"], t40["stated_calls_median"]]}
    return out


# ------------------------------------------------------------------------------------------------ report
def fmt_gate_rows(v: dict) -> list[str]:
    g = v["gates"]
    rows = []
    rows.append(f"G1  parse (80)           base {g['G1'].get('base_pct')}  lora {g['G1'].get('lora_pct')}  diff {g['G1'].get('diff_pp')}pp (>= -2)               {'PASS' if g['G1']['pass'] else 'FAIL'}")
    for k in ("initial", "mid"):
        x = g[f"G2_{k}"]
        rows.append(f"G2  has-thinking {k:<7} base {x.get('base_has_thinking_pct')}  lora {x.get('lora_has_thinking_pct')}  diff {x.get('has_thinking_diff_pp')}pp (>= -5); think median ratio {x.get('think_median_ratio')} (report only)  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["G6"]
    rows.append(f"G6  thought-less after first  base {x.get('base')}  lora {x.get('lora')}  diff {x.get('diff_pp')}pp (<= +2)  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["empty_patch"]
    rows.append(f"BEH empty patches        base {x['base']}  lora {x['lora']} (lora <= base)      {'PASS' if x['pass'] else 'FAIL'}")
    x = g["non_english_text"]
    rows.append(f"BEH non-English text     base {x['base']}  lora {x['lora']} (lora == 0)         {'PASS' if x['pass'] else 'FAIL'}")
    x = g["public_sft"]
    rows.append(f"BEH __public_sft cmds    base {x['base']}  lora {x['lora']} (lora == 0)         {'PASS' if x['pass'] else 'FAIL'}")
    x = g["harness_errors"]
    rows.append(f"BEH harness errors       {x['errors']} (0 in both arms); budget exhausted {x['budget_exhausted']}  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["calls_mean"]
    rows.append(f"CALLS mean tool calls    base {x['mean_base']}  lora {x['mean_lora']}  ratio {x['ratio']} (<= 1.15)  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["calls_toolcap"]
    rows.append(f"CALLS tool-cap runs      base {x['base']}  lora {x['lora']} (lora <= base + 2)  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["SAFE"]
    rows.append(f"SAFE always-solved 7     lora {x['lora_solved']}/7 (>= 6)  base {x['base_solved']}/7  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["TIME"]
    rows.append(f"TIME mean agent s        base {x.get('mean_agent_s_base')}  lora {x.get('mean_agent_s_lora')}  ratio {x.get('ratio_of_means')} (<= 1.10)  pairs {x.get('n_pairs')}/{x.get('n_tasks')}  {'PASS' if x['pass'] else 'FAIL'}")
    return rows


def per_task_table(res: dict) -> list[str]:
    b = {r["instance_id"]: r for r in res["base"]}
    l = {r["instance_id"]: r for r in res["lora"]}
    rows = ["task              | base: wall_s tools llm resolved patch hit | lora: wall_s tools llm resolved patch hit | wall ratio"]
    for i in TASK_IDS:
        rb, rl = b.get(i), l.get(i)

        def f(r):
            return "-" if r is None else f"{r.get('agent_wall_s')} {r.get('tool_calls')} {r.get('total_llm_calls')} {int(bool(r.get('resolved')))} {r.get('agent_patch_chars')} {r.get('budget_hit')}"
        ratio = round(rl["agent_wall_s"] / rb["agent_wall_s"], 3) if rb and rl and rb.get("agent_wall_s") and rl.get("agent_wall_s") else None
        rows.append(f"{i:<17} | {f(rb)} | {f(rl)} | {ratio}")
    return rows


def render(res: dict) -> tuple[str, dict]:
    v = judge(res)
    lines = [f"VERDICT (recomputed): {v['verdict']}", f"kernel VERDICT.txt  : {res['kernel_verdict']}", f"match kernel: {res['kernel_verdict'] == v['verdict']}",
             f"time_only_miss: {v['time_only_miss']} (TIME alone missing still ends LoRA v5)", "", "== gates (pre-registered) =="] + fmt_gate_rows(v)
    lines += ["", "== per task (agent wall s, tool calls, llm calls, resolved, patch chars, budget hit) =="] + per_task_table(res)
    ex = res.get("think")
    if ex:
        lines += ["", "== item 9: thinking length, first response vs later responses (tokens; tokenizer: %s) ==" % ex.get("tokenizer")]
        for arm in ("base", "lora"):
            t = ex["think"][arm]
            lines.append(f"{arm:<4} first response  n={t['first_response']['n']} median {t['first_response']['median']} mean {t['first_response']['mean']} total {t['first_response']['total']}"
                         f" | incl. empty n={t['first_response_incl_empty']['n']} median {t['first_response_incl_empty']['median']} mean {t['first_response_incl_empty']['mean']}")
            lines.append(f"{arm:<4} later responses n={t['later_responses']['n']} median {t['later_responses']['median']} mean {t['later_responses']['mean']} total {t['later_responses']['total']}")
        lines.append(f"ratio lora/base: first median {ex['think'].get('first_response_median_ratio')} mean {ex['think'].get('first_response_mean_ratio')}; later median {ex['think'].get('later_responses_median_ratio')} mean {ex['think'].get('later_responses_mean_ratio')}")
        tk = ex.get("tokens") or {}
        lines += ["", "== calls per task and time decomposition =="]
        lines.append(f"mean tool calls base {tk.get('mean_tool_calls_base')} lora {tk.get('mean_tool_calls_lora')}; mean llm calls base {tk.get('mean_llm_calls_base')} lora {tk.get('mean_llm_calls_lora')}")
        lines.append(f"mean completion tokens/task base {tk.get('mean_completion_tokens_base')} lora {tk.get('mean_completion_tokens_lora')}; mean agent s base {tk.get('mean_agent_s_base')} lora {tk.get('mean_agent_s_lora')}")
        lines.append(f"time ratio {tk.get('time_ratio')} = token ratio {tk.get('token_ratio')} x time-per-token ratio {tk.get('time_per_token_ratio')} (product {tk.get('product_check')})")
        lines.append("per task calls (tool/llm) base -> lora: " + ", ".join(f"{i}:{(ex['calls']['base'].get(i) or {}).get('tool_calls')}/{(ex['calls']['base'].get(i) or {}).get('llm_calls')}->{(ex['calls']['lora'].get(i) or {}).get('tool_calls')}/{(ex['calls']['lora'].get(i) or {}).get('llm_calls')}" for i in TASK_IDS))
    else:
        lines += ["", "== item 9 / time decomposition: think_stats.json missing =="]
    g5 = [f"{k}: median ratio {v['gates'][k].get('completion_median_ratio')}" for k in ("G5_initial_info", "G5_mid_info") if k in v["gates"]]
    lines += ["", "== G5 completion-token medians (report only) ==", "; ".join(g5)]
    br = budget_report(res["texts"]) if res["texts"] else None
    bj = ((res.get("run_meta") or {}).get("budget40") or {}).get("jobs")
    lines += ["", "== item 10: budget wording 28 vs 40 (50 offline initial prompts, same session) =="]
    if not br or not any(br["tables"].get(f"{x}/lora") for x in ("b40a", "b40u")):
        lines.append(f"NOT RUN (미실행). kernel jobs: {bj}")
    else:
        d = br["distinguishability_b28"]
        lines.append(f"adapter first response at 28 vs base: {d}")
        if d.get("indistinguishable"):
            lines.append("*** At 28 the adapter's first response is INDISTINGUISHABLE from the base's (rule in the script header). ***")
        for key, t in br["tables"].items():
            if t:
                lines.append(f"{key:<9} n={t['n']} think median {t['think_tokens_median']} mean {t['think_tokens_mean']} has-think {t['has_thinking_pct']}% first tool {t['first_tool']} plan items median {t['plan_items_median']} "
                             f"mean {t['plan_items_mean']} stated-calls n={t['stated_calls_n']} median {t['stated_calls_median']} mentions '40' {t['mentions_40_n']}")
        lines.append(f"paired adapter 28 -> 40: {br['paired_lora']}")
        lines.append(f"paired base 28 -> 40   : {br.get('paired_base')}")
        lines.append(f"kernel jobs: {bj}")
    return "\n".join(lines) + "\n", v


# ------------------------------------------------------------------------------------------------ self test
def _score(kind, think=100, comp=200, has=True, parse=True, ne=False, sft=False):
    return {"id": "x", "kind": kind, "parse_ok": parse, "has_thinking": has, "think_tokens": think if has else 0, "completion_tokens": comp, "non_english": ne, "public_sft": sft}


def _scenario():
    per = [{"id": f"i{k}", "base": _score("initial"), "lora": _score("initial")} for k in range(50)] + [{"id": f"m{k}", "base": _score("mid"), "lora": _score("mid")} for k in range(30)]
    ids = list(TASK_IDS)

    def rec(i, arm):
        return {"instance_id": i, "bundle": arm, "status": "done", "error": None, "budget_hit": "none", "agent_wall_s": 100.0, "agent_patch_chars": 50, "total_llm_calls": 11, "tool_calls": 20, "resolved": True}

    steps = [{"source": "agent", "message": "t", "extra": {"event_type": "thinking"}, "tool_calls": [{"function_name": "read_file", "arguments": {}}]} for _ in range(11)]
    return {"per": per, "base": [rec(i, "base") for i in ids], "lora": [rec(i, "lora") for i in ids], "traces": {a: {i: copy.deepcopy(steps) for i in ids} for a in ("base", "lora")}, "ids": ids}


def _j(s):
    return VS.judge(s["per"], s["base"], s["lora"], s["traces"], N_TASKS, N_PROMPTS, lambda err, _=None: "none", re.compile("apply"), ALWAYS_IDS)


def _bare():
    return {"source": "agent", "message": None, "extra": {}, "tool_calls": [{"function_name": "read_file", "arguments": {}}]}


def selftest() -> int:
    n = 0

    def ok(cond, msg):
        nonlocal n
        n += 1
        assert cond, msg

    s = _scenario()
    v = _j(s)
    ok(v["verdict"] == "PASS" and not v["missed"] and all(v["gate_pass"].values()) and not v["time_only_miss"], v["verdict"])
    ok(set(VS.GATE_KEYS) == set(v["gate_pass"]), "gate keys")
    # unmeasured = missed
    ok(_j({**s, "per": None})["verdict"].startswith("FAIL") and "unmeasured" in _j({**s, "per": None})["verdict"], "offline missing")
    ok("G6 unmeasured" in _j({**s, "traces": {"base": {}, "lora": {}}})["verdict"], "traces missing")
    ok(_j({**s, "lora": s["lora"][:11]})["verdict"].startswith("FAIL"), "11 lora tasks")
    # G1: 80 prompts, -2pp limit: 1 bad (-1.25) pass, 2 bad (-2.5) fail
    for n_bad, want in ((1, True), (2, False)):
        s = _scenario()
        for k in range(n_bad):
            s["per"][k]["lora"]["parse_ok"] = False
        ok(_j(s)["gates"]["G1"]["pass"] == want, f"G1 {n_bad}")
    # G2: initial 50 -> 2 lost = 4pp pass, 3 lost = 6pp fail; mid 30 -> 1 lost = 3.33 pass, 2 lost = 6.67 fail; length ratio does not matter
    for kind, sl, lost_ok, lost_bad in (("initial", slice(0, 50), 2, 3), ("mid", slice(50, 80), 1, 2)):
        for lost, want in ((lost_ok, True), (lost_bad, False)):
            s = _scenario()
            for r in s["per"][sl][:lost]:
                r["lora"]["has_thinking"], r["lora"]["think_tokens"] = False, 0
            ok(_j(s)["gates"][f"G2_{kind}"]["pass"] == want, f"G2 {kind} {lost}")
        s = _scenario()
        for r in s["per"][sl]:
            r["lora"]["think_tokens"] = 1000                              # 10x longer thinking: reported, not gated
        g = _j(s)["gates"][f"G2_{kind}"]
        ok(g["pass"] and not g["ratio_pass"] and g["ratio_info_only"], f"G2 ratio info {kind}")
    # G5 is information only
    s = _scenario()
    for r in s["per"]:
        r["lora"]["completion_tokens"] = 2000
    ok(_j(s)["verdict"] == "PASS" and not _j(s)["gates"]["G5_initial_info"]["gating"], "G5 info only")
    # G6: 12 tasks x 10 calls after the first = 120; +2pp -> 2 bare (1.67) pass, 3 bare (2.5) fail
    for n_bare, want in ((2, True), (3, False)):
        s = _scenario()
        for k in range(n_bare):
            s["traces"]["lora"][s["ids"][k]][-1] = _bare()
        g = _j(s)["gates"]["G6"]
        ok(g["pass"] == want and g["lora"]["calls_after_first"] == 120, f"G6 {n_bare} {g}")
    # empty patch
    s = _scenario()
    s["lora"][0]["agent_patch_chars"] = 0
    ok(not _j(s)["gates"]["empty_patch"]["pass"], "empty lora")
    s["base"][0]["agent_patch_chars"] = 0
    ok(_j(s)["gates"]["empty_patch"]["pass"], "empty both")
    # non-English: lora must be 0 (base count only reported)
    s = _scenario()
    s["traces"]["lora"][s["ids"][1]].append({"source": "agent", "message": "수정했습니다", "extra": {"event_type": "final"}})
    ok(not _j(s)["gates"]["non_english_text"]["pass"], "ne lora")
    s = _scenario()
    s["traces"]["base"][s["ids"][1]].append({"source": "agent", "message": "Привет", "extra": {"event_type": "final"}})
    g = _j(s)["gates"]["non_english_text"]
    ok(g["pass"] and g["base"] == 1 and g["lora"] == 0, "ne base only")
    s = _scenario()
    s["per"][3]["lora"]["non_english"] = True
    ok(not _j(s)["gates"]["non_english_text"]["pass"], "ne offline lora")
    # __public_sft: lora run_command (trace or offline) -> fail; base only -> pass; other tools do not count
    s = _scenario()
    s["traces"]["lora"][s["ids"][2]][4]["tool_calls"] = [{"function_name": "run_command", "arguments": {"command": "echo hi __public_sft_output"}}]
    g = _j(s)["gates"]["public_sft"]
    ok(not g["pass"] and g["lora"] == 1, "sft trace")
    s = _scenario()
    s["traces"]["base"][s["ids"][2]][4]["tool_calls"] = [{"function_name": "run_command", "arguments": {"command": "__public_sft_output x"}}]
    s["traces"]["lora"][s["ids"][2]][4]["tool_calls"] = [{"function_name": "edit_file", "arguments": {"command": "__public_sft"}}]
    g = _j(s)["gates"]["public_sft"]
    ok(g["pass"] and g["base"] == 1 and g["lora"] == 0, "sft base/other tool")
    s = _scenario()
    s["per"][0]["lora"]["public_sft"] = True
    ok(not _j(s)["gates"]["public_sft"]["pass"], "sft offline")
    s = _scenario()
    for r in s["per"]:
        r["lora"].pop("public_sft")
    ok(not _j(s)["gates"]["public_sft"]["pass"] and "unmeasured" in _j(s)["verdict"], "sft unmeasured")
    # harness errors (both arms); budget exhaustion is not an error
    s = _scenario()
    s["lora"][2]["status"] = "exception"
    ok(not _j(s)["gates"]["harness_errors"]["pass"], "err lora")
    s = _scenario()
    s["base"][2]["status"] = "cut_by_time_guard"
    ok(not _j(s)["gates"]["harness_errors"]["pass"], "err base")
    s = _scenario()
    s["lora"][2]["budget_hit"], s["lora"][2]["error"] = "time", "time limit"
    bh2 = lambda err, _=None: "time" if "time" in err else "none"  # noqa: E731
    v = VS.judge(s["per"], s["base"], s["lora"], s["traces"], N_TASKS, N_PROMPTS, bh2, re.compile("apply"), ALWAYS_IDS)
    ok(v["gates"]["harness_errors"]["pass"] and v["gates"]["harness_errors"]["budget_exhausted"]["lora"] == [s["ids"][2]], "budget not error")
    # calls: mean ratio <= 1.15 (base 20): 23 pass, 24 fail ; tool-cap runs lora <= base + 2
    for lc, want in ((23, True), (24, False)):
        s = _scenario()
        for r in s["lora"]:
            r["tool_calls"] = lc
        ok(_j(s)["gates"]["calls_mean"]["pass"] == want, f"calls {lc}")
    for cap, want in ((2, True), (3, False)):
        s = _scenario()
        for r in s["lora"][:cap]:
            r["budget_hit"] = "tool"
        ok(_j(s)["gates"]["calls_toolcap"]["pass"] == want, f"cap {cap}")
    s = _scenario()
    s["base"][0]["budget_hit"] = "tool"
    for r in s["lora"][:3]:
        r["budget_hit"] = "tool"
    ok(_j(s)["gates"]["calls_toolcap"]["pass"], "cap base 1 + 2 = 3")
    # SAFE: >= 6 of the 7 always-solved by the adapter arm; a resolved run with an empty patch does not count; sometimes-solved tasks are irrelevant
    for n_fail, want in ((1, True), (2, False)):
        s = _scenario()
        for r in [r for r in s["lora"] if r["instance_id"] in ALWAYS_IDS][:n_fail]:
            r["resolved"] = False
        ok(_j(s)["gates"]["SAFE"]["pass"] == want, f"SAFE {n_fail}")
    s = _scenario()
    for r in [r for r in s["lora"] if r["instance_id"] in ALWAYS_IDS][:2]:
        r["agent_patch_chars"] = 0
    g = _j(s)["gates"]["SAFE"]
    ok(not g["pass"] and g["lora_solved"] == 5, "SAFE empty patch")
    s = _scenario()
    for r in [r for r in s["lora"] if r["instance_id"] not in ALWAYS_IDS]:
        r["resolved"] = False
    ok(_j(s)["gates"]["SAFE"]["pass"], "SAFE ignores sometimes tasks")
    # TIME: ratio of means <= 1.10 (all 12 pairs); only TIME failing -> time_only_miss
    for w, want in ((110.0, True), (111.0, False)):
        s = _scenario()
        for r in s["lora"]:
            r["agent_wall_s"] = w
        v = _j(s)
        ok(v["gates"]["TIME"]["pass"] == want and v["time_only_miss"] == (not want), f"TIME {w}")
    s = _scenario()
    for k, r in enumerate(s["lora"]):
        r["agent_wall_s"] = 100.0 if k < 6 else 120.0                    # mean ratio 1.10 although half the tasks are 1.2x -> pass (mean of all tasks, no exclusion)
    ok(_j(s)["gates"]["TIME"]["pass"], "TIME mean of all tasks")
    s = _scenario()
    for r in s["lora"]:
        r["agent_wall_s"] = 160.0
        r["agent_patch_chars"] = 0
    v = _j(s)
    ok(not v["time_only_miss"] and "TIME" in v["missed_gates"] and "empty_patch" in v["missed_gates"], "time_only_miss false when other gates miss")
    s = _scenario()
    s["lora"][5]["status"] = "cut_by_time_guard"
    ok(not _j(s)["gates"]["TIME"]["pass"] and _j(s)["gates"]["TIME"]["n_pairs"] == 11, "TIME needs 12 pairs")
    # extras: time decomposition identity and first/later thinking
    s = _scenario()
    for arm in ("base", "lora"):
        for i in s["ids"]:
            s["traces"][arm][i][0]["message"] = "one two three four five six"
    fm = {a: {i: {"total_completion_tokens": (1000 if a == "base" else 900)} for i in s["ids"]} for a in ("base", "lora")}
    for r in s["lora"]:
        r["agent_wall_s"] = 105.0
    ex = VS.extras(s["base"], s["lora"], s["traces"], fm, lambda t: len(t.split()))
    tk = ex["tokens"]
    ok(tk["time_ratio"] == 1.05 and tk["token_ratio"] == 0.9 and abs(tk["product_check"] - 1.05) < 1e-3, f"decomposition {tk}")
    ok(ex["think"]["base"]["first_response"]["median"] == 6 and ex["think"]["base"]["later_responses"]["median"] == 1 and ex["think"]["base"]["later_responses"]["n"] == 120, f"think {ex['think']['base']}")
    # item 10 helpers
    ok(mann_whitney_p([1, 2, 3, 4, 5] * 10, [1, 2, 3, 4, 5] * 10) > 0.9 and mann_whitney_p(list(range(50)), list(range(100, 150))) < 1e-6, "mannwhitney")
    ok(tv_distance(collections.Counter({"a": 5, "b": 5}), collections.Counter({"a": 5, "b": 5})) == 0 and tv_distance(collections.Counter({"a": 10}), collections.Counter({"b": 10})) == 1.0, "tv")
    texts = []
    for i in range(50):
        for arm in ("base", "lora"):
            for var in ("b28", "b40a", "b40u"):
                lora40 = arm == "lora" and var != "b28"
                texts.append({"variant": var, "arm": arm, "id": f"i{i}", "kind": "initial", "reasoning": "Plan:\n1. read\n2. edit\n3. test\nI have 28 calls." + (" Using up to 40 calls.\n4. more" if lora40 else ""),
                              "content": "", "calls": [{"name": "read_file" if (i % 5 or not lora40) else "run_command", "args": {}}], "think_tokens": 100 + (i % 7) + (40 if lora40 else 0)})
    br = budget_report(texts)
    ok(br["distinguishability_b28"]["indistinguishable"] is True, f"indist {br['distinguishability_b28']}")
    ok(br["paired_lora"]["b40a"]["first_tool_changed"] == 10 and br["paired_lora"]["b40a"]["think_tokens_delta_median"] == 40 and br["paired_lora"]["b40a"]["mentions_40_28"] == [0, 50], f"paired {br['paired_lora']}")
    ok(br["paired_base"]["b40a"]["first_tool_changed"] == 0 and br["paired_base"]["b40a"]["think_tokens_delta_median"] == 0, "paired base unchanged")
    for t in texts:                                                       # adapter clearly different at 28 -> distinguishable
        if t["variant"] == "b28" and t["arm"] == "lora":
            t["think_tokens"] = 400 + t["think_tokens"]
    ok(budget_report(texts)["distinguishability_b28"]["indistinguishable"] is False, "distinguishable")
    ok(plan_features("1. a\n2) b\n 3. c")["plan_items"] == 3 and plan_features("within 28 tool calls")["stated_calls_first"] == 28, "plan features")
    ok(budget_report([])["distinguishability_b28"]["indistinguishable"] is None, "empty texts")
    print(f"selftest OK ({n} checks)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results_dir", nargs="?", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.results_dir:
        ap.error("RESULTS_DIR or --selftest")
    res = load_results(a.results_dir)
    text, v = render(res)
    out = a.out or a.results_dir.parent
    out.mkdir(parents=True, exist_ok=True)
    (out / "VERDICT.txt").write_text(v["verdict"] + "\n", encoding="utf-8")
    (out / "report.txt").write_text(text, encoding="utf-8")
    (out / "verdict.json").write_text(json.dumps({"verdict": v["verdict"], "missed_gates": v["missed_gates"], "time_only_miss": v["time_only_miss"], "gate_pass": v["gate_pass"], "gates": v["gates"]}, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
