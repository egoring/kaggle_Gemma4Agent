#!/usr/bin/env python3
"""analysis/lora_v7_verify_verdict.py — LoRA v7 GPU check: verdict + report (kanban t_d166296b). Committed BEFORE any result of the check exists.
Copy of analysis/lora_v6_verify_verdict.py (card t_c660c85f; commit 3f2b71a); changes: (1) first-tool probe P0 on the 50 initial prompts. Card t_cc8766a1 OVERRIDE (user decision 2026-11-25: "LoRA v7 P0 FAIL(지표 결함) 무시하고
12과제 점검 진행"): P0 is MEASURED AND REPORTED ONLY, not a gate; the 12-task harness arms always run (the first v7 run ended at P0 and never ran them),
(2) report-only additions: tool calls per tool and arm (edit/run/read/write/submit), per-task "final patch the same in both arms?", the noise control of P0 (second base draw), the same P0 code applied to the v6 raw run (power check),
(3) the comparison table is v6 vs v7 (previous run = results/lora_v6_verify). All v6 gates and constants are unchanged.

The gate logic is src/lora_v7/verify_summary.py (the same file the kernel embeds), which reuses the v4 measurement code (src/lora_v4/verify_summary.py).
This script re-computes the verdict from the raw files pulled from the kernel, compares it with the kernel's own VERDICT.txt, and prints the report-only items of the card.

Pre-registered gates (card gate table; P0 removed from the gates by the override, committed BEFORE the second run): G1 parse -2pp | G2 has-thinking -5pp (initial, mid; length ratio reported only) | G6 thought-less calls after the first +2pp |
behavior: empty patches <= base, non-English text 0, `__public_sft` commands 0, harness errors 0 | calls: mean tool calls <= base x 1.15 and tool-cap runs <= base + 2 |
SAFE: >= 6 of the 7 always-solved tasks resolved. Any miss = FAIL. A gate that cannot be measured (no trace) is missed (as in v5).
TIME (mean agent seconds per task lora/base, v5 limit 1.10) is REPORTED, never a gate.
P0 (REPORT ONLY): first tool on the 50 initial prompts, TV(base, adapter) and the edit-like (edit_file / write_file / submit_patch) share; the old thresholds (TV <= 0.15, share <= base + 4 pp) are shown only as "would the old P0 pass".
  Edit-like first tools are also split into source edit / submit (edit_file, submit_patch) and write_file (reproduction scripts); the kernel's second base draw (noise control) is printed too.

Report-only view "harness-error tasks excluded" (fixed before the run): the tasks whose run is a harness error in EITHER arm (V4.harness_error) are removed from both arms and the judge is run again on the rest
(n_tasks = 12 - k; SAFE needs (remaining always-solved tasks) - 1, i.e. the same one-miss tolerance as 6 of 7). It is information for the reader; the official verdict is the full 12-task one.

Report-only user items (2026-11-24): per arm and task the number of write_file calls (trace), the number of NEW files in the final patch (harness/<arm>/patches/<id>.patch, `new file mode`), and the number of runs whose
final patch touches a test path (same path rule as src/lora_v6/kit_build.py::path_kind == "test_path"). A task without a trace/patch (harness error) counts 0 and is listed.

Report-only item 10 (budget 28 vs 40, 50 offline initial prompts) classification rule, fixed before the run:
  the adapter's first response at 28 is INDISTINGUISHABLE from the base's iff ALL hold on the 50 initial prompts (no-thought responses count 0 thinking tokens):
    (a) median thinking tokens ratio lora/base in [0.80, 1.25]
    (b) Mann-Whitney U (two-sided, normal approximation with tie correction) p >= 0.05 on thinking tokens
    (c) first-tool distribution total-variation distance <= 0.15
  The plan-count heuristics (numbered plan items, stated call numbers) are reported but are not part of the rule.

Usage:
  python3 analysis/lora_v7_verify_verdict.py --selftest
  python3 analysis/lora_v7_verify_verdict.py RESULTS_DIR [--out OUT_DIR]      (RESULTS_DIR = kernel output: harness_records.jsonl, offline_eval_per_prompt.jsonl, harness/<arm>/traces, ...)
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
sys.path.insert(0, str(ROOT / "src" / "lora_v7"))
import abv2_lib as L  # noqa: E402
import verify_summary as VS  # noqa: E402  (src/lora_v7/verify_summary.py; v4 helpers are loaded as verify_summary_v4)
import make_lora_v7_verify_kernel as MK  # noqa: E402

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
    patches = {"base": {}, "lora": {}}
    for arm, rs in (("base", base), ("lora", lora)):
        for r in rs:
            pp = d / "harness" / arm / "patches" / f"{r['instance_id']}.patch"
            if pp.exists():
                patches[arm][r["instance_id"]] = pp.read_text(encoding="utf-8", errors="replace")
            p = d / "harness" / arm / "traces" / f"trace_{r['instance_id']}.json"
            if p.exists():
                j = json.loads(p.read_text(encoding="utf-8"))
                traces[arm][r["instance_id"]] = j["steps"]
                fm[arm][r["instance_id"]] = j.get("final_metrics")
    per = _jsonl(d / "offline_eval_per_prompt.jsonl") or None
    return {"base": base, "lora": lora, "traces": traces, "final_metrics": fm, "per": per, "texts": _jsonl(d / "offline_texts.jsonl"), "patches": patches,
            "think": json.loads((d / "think_stats.json").read_text()) if (d / "think_stats.json").exists() else None,
            "kernel_verdict": (d / "VERDICT.txt").read_text().strip() if (d / "VERDICT.txt").exists() else None,
            "run_meta": json.loads((d / "run_meta.json").read_text()) if (d / "run_meta.json").exists() else None,
            "p0_probe": json.loads((d / "p0_probe.json").read_text()) if (d / "p0_probe.json").exists() else None}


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


# ------------------------------------------------------------------------------------------------ report-only: user items (write_file / new files / test paths), excluded view, v5 comparison
TEST_PATH_RULE = "tests/test dir component, test_* / *_test.py basename, conftest.py (src/lora_v6/kit_build.py::path_kind)"


def is_test_path(p: str) -> bool:
    parts = p.split("/")
    b = parts[-1]
    return any(x in ("tests", "test") for x in parts[:-1]) or b.startswith("test_") or b.endswith("_test.py") or b == "conftest.py"


def norm_path(p: str) -> str:
    p = p.strip()
    for pre in ("/workspace/", "./"):
        while p.startswith(pre):
            p = p[len(pre):]
    return p


def patch_files(text: str) -> dict[str, str]:
    """git diff text -> {path (b side): 'new' | 'deleted' | 'modified'}."""
    out: dict[str, str] = {}
    cur = None
    for ln in text.splitlines():
        if ln.startswith("diff --git "):
            m = re.match(r"diff --git a/(.*?) b/(.*)$", ln)
            cur = norm_path(m.group(2)) if m else None
            if cur is not None:
                out[cur] = "modified"
        elif cur is not None and ln.startswith("new file mode"):
            out[cur] = "new"
        elif cur is not None and ln.startswith("deleted file mode"):
            out[cur] = "deleted"
    return out


def trace_tool_counts(steps: list[dict]) -> dict:
    cnt: collections.Counter = collections.Counter()
    wf_paths, edit_test, write_test = [], 0, 0
    for s in steps:
        if s.get("source") != "agent":
            continue
        for c in s.get("tool_calls") or []:
            name = c.get("function_name")
            cnt[name] += 1
            a = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
            fp = next((a[k] for k in ("filepath", "file_path", "path") if isinstance(a.get(k), str)), None)
            if name == "write_file":
                wf_paths.append(norm_path(fp) if fp else None)
                if fp and is_test_path(norm_path(fp)):
                    write_test += 1
            elif name == "edit_file" and fp and is_test_path(norm_path(fp)):
                edit_test += 1
    return {"write_file": cnt["write_file"], "edit_file": cnt["edit_file"], "write_file_paths": wf_paths, "write_file_on_test_path": write_test, "edit_file_on_test_path": edit_test}


def user_items(res: dict) -> dict:
    """card item 5 (report only): per arm and task write_file calls (trace), new files and test-path files of the final patch."""
    out: dict = {}
    for arm in ("base", "lora"):
        rows = {}
        for r in res[arm]:
            i = r["instance_id"]
            st = (res["traces"].get(arm) or {}).get(i)
            pt = ((res.get("patches") or {}).get(arm) or {}).get(i)
            tc = trace_tool_counts(st) if st is not None else None
            pf = patch_files(pt) if pt else None
            rows[i] = {"write_file_calls": None if tc is None else tc["write_file"], "trace": tc is not None, "patch": pf is not None,
                       "new_files": None if pf is None else sorted(p for p, s in pf.items() if s == "new"),
                       "test_path_files": None if pf is None else sorted(p for p in pf if is_test_path(p)),
                       "n_patch_files": None if pf is None else len(pf), "write_file_on_test_path": None if tc is None else tc["write_file_on_test_path"],
                       "edit_file_on_test_path": None if tc is None else tc["edit_file_on_test_path"]}
        traced = [v for v in rows.values() if v["trace"]]
        patched = [v for v in rows.values() if v["patch"]]
        wf = [v["write_file_calls"] for v in traced]
        out[arm] = {"per_task": rows, "n_runs": len(rows), "n_with_trace": len(traced), "n_with_patch": len(patched),
                    "write_file_total": sum(wf), "write_file_mean_per_traced_task": round(statistics.mean(wf), 2) if wf else None, "runs_with_write_file": sum(1 for x in wf if x),
                    "new_files_total": sum(len(v["new_files"]) for v in patched), "runs_with_new_file": sum(1 for v in patched if v["new_files"]),
                    "new_files_mean_per_patched_task": round(statistics.mean(len(v["new_files"]) for v in patched), 2) if patched else None,
                    "runs_patch_touches_test_path": sum(1 for v in patched if v["test_path_files"]), "test_path_files_total": sum(len(v["test_path_files"]) for v in patched),
                    "runs_without_trace": sorted(i for i, v in rows.items() if not v["trace"]), "runs_without_patch": sorted(i for i, v in rows.items() if not v["patch"])}
    return out


def user_items_lines(ui: dict) -> list[str]:
    lines = [f"(report only, not gates; test-path rule: {TEST_PATH_RULE}; a run without trace/patch counts 0 and is listed)"]
    for arm in ("base", "lora"):
        u = ui[arm]
        lines.append(f"{arm:<4} write_file calls: total {u['write_file_total']} over {u['n_with_trace']} traced tasks (mean {u['write_file_mean_per_traced_task']} per task, runs with >=1: {u['runs_with_write_file']}) | "
                     f"new files in final patch: total {u['new_files_total']} over {u['n_with_patch']} patched tasks (mean {u['new_files_mean_per_patched_task']}, runs with >=1: {u['runs_with_new_file']}) | "
                     f"runs whose final patch touches a test path: {u['runs_patch_touches_test_path']} (files {u['test_path_files_total']}) | no trace: {u['runs_without_trace']} no patch: {u['runs_without_patch']}")
    lines.append("per task (write_file calls / new files / test-path files in patch), base -> lora:")
    for i in TASK_IDS:
        b, l = ui["base"]["per_task"].get(i), ui["lora"]["per_task"].get(i)

        def f(x):
            return "-" if x is None else f"{x['write_file_calls']}/{None if x['new_files'] is None else len(x['new_files'])}/{None if x['test_path_files'] is None else len(x['test_path_files'])}"
        lines.append(f"  {i:<15} {f(b)} -> {f(l)}")
    for arm in ("base", "lora"):
        extra = [(i, v["write_file_on_test_path"], v["edit_file_on_test_path"]) for i, v in ui[arm]["per_task"].items() if v["trace"] and (v["write_file_on_test_path"] or v["edit_file_on_test_path"])]
        lines.append(f"{arm:<4} traced edit/write calls aimed at a test path (task, write_file, edit_file): {extra}")
    return lines


def judge_excluding_harness_errors(res: dict) -> dict:
    """report-only view: tasks that are harness errors in either arm are removed from both arms; the same judge runs on the rest."""
    v = judge(res)
    errs = sorted(set(v["harness_errors"]["base"]) | set(v["harness_errors"]["lora"]))
    if not errs:
        return {"excluded": [], "same_as_official": True, "verdict": v["verdict"], "judge": v}
    keep = lambda recs: [r for r in recs if r["instance_id"] not in errs]  # noqa: E731
    traces = {a: {i: s for i, s in (res["traces"].get(a) or {}).items() if i not in errs} for a in ("base", "lora")}
    always = [i for i in ALWAYS_IDS if i not in errs]
    v2 = VS.judge(res["per"], keep(res["base"]), keep(res["lora"]), traces, N_TASKS - len(errs), N_PROMPTS, L.budget_hit, L.APPLY_FAIL_RE, always, safe_min=len(always) - 1)
    return {"excluded": errs, "same_as_official": False, "verdict": v2["verdict"], "judge": v2, "n_tasks": N_TASKS - len(errs), "always_remaining": len(always)}


def excluded_lines(ex: dict) -> list[str]:
    if not ex["excluded"]:
        return ["no harness-error task: the excluded view equals the official verdict"]
    v2 = ex["judge"]
    lines = [f"excluded tasks (harness error in either arm): {ex['excluded']}; n_tasks {ex['n_tasks']}; SAFE needs {ex['always_remaining'] - 1} of the {ex['always_remaining']} remaining always-solved tasks",
             f"verdict on the remaining tasks: {v2['verdict']}"]
    lines += fmt_gate_rows(v2)
    return lines


def _arm_summary(res: dict) -> dict:
    """calls: all tasks present in both arms (same population as the calls gate); times: pairs with status done and agent_wall_s in both arms (same population as the TIME report)."""
    b = {r["instance_id"]: r for r in res["base"]}
    l = {r["instance_id"]: r for r in res["lora"]}
    ids_all = [i for i in TASK_IDS if i in b and i in l]
    ids = [i for i in ids_all if b[i].get("status") == "done" and l[i].get("status") == "done" and b[i].get("agent_wall_s") and l[i].get("agent_wall_s")]
    mean = lambda xs: round(statistics.mean(xs), 2) if xs else None  # noqa: E731
    out = {"n_pairs": len(ids), "pair_ids": ids, "n_calls_tasks": len(ids_all)}
    for arm, d in (("base", b), ("lora", l)):
        out[f"tools_{arm}"] = mean([d[i].get("tool_calls") or 0 for i in ids_all])
        out[f"llm_{arm}"] = mean([d[i].get("total_llm_calls") or 0 for i in ids_all])
        out[f"wall_{arm}"] = mean([d[i]["agent_wall_s"] for i in ids])
        out[f"toolcap_{arm}"] = sum(1 for r in d.values() if r.get("budget_hit") == "tool")
        out[f"budget_hit_{arm}"] = sum(1 for r in d.values() if r.get("budget_hit") not in (None, "none"))
        out[f"resolved_{arm}"] = sum(1 for i in TASK_IDS if d.get(i, {}).get("resolved"))
        out[f"resolved_always_{arm}"] = sum(1 for i in ALWAYS_IDS if d.get(i, {}).get("resolved") and d.get(i, {}).get("agent_patch_chars"))
    out["tools_ratio"] = round(out["tools_lora"] / out["tools_base"], 3) if out["tools_base"] else None
    out["llm_ratio"] = round(out["llm_lora"] / out["llm_base"], 3) if out["llm_base"] else None
    out["wall_ratio"] = round(out["wall_lora"] / out["wall_base"], 3) if out["wall_base"] else None
    return out


V5_DIR = ROOT / "results" / "lora_v6_verify"      # the previous run: v6 (the comparison column "prev")


def v6_compare_lines(res6: dict, v6: dict, v5_dir: Path = V5_DIR) -> list[str]:
    raw = v5_dir / "raw"
    if not (raw / "harness_records.jsonl").exists():
        return [f"v6 raw results not found at {raw}: comparison not made"]
    res5 = load_results(raw)
    s5, s6 = _arm_summary(res5), _arm_summary(res6)
    g5 = json.loads((v5_dir / "verdict.json").read_text())["gates"] if (v5_dir / "verdict.json").exists() else {}
    g6 = v6["gates"]
    lines = ["(report only; both runs = the same 12 tasks and the same two arms; each run has its OWN base arm, so base-vs-base shows run-to-run noise)", "",
             "| | v6 (ckpt_01000, 8156ed9f) | v7 (ckpt_final, 2e44cfe0) |", "|---|---|---|"]

    def row(name, a, b):
        lines.append(f"| {name} | {a} | {b} |")
    row("tasks with both arms for call means / pairs with times (done in both arms)", f"{s5['n_calls_tasks']} / {s5['n_pairs']}", f"{s6['n_calls_tasks']} / {s6['n_pairs']}")
    row("mean tool calls / task base -> lora (ratio) [calls gate population]", f"{s5['tools_base']} -> {s5['tools_lora']} ({s5['tools_ratio']})", f"{s6['tools_base']} -> {s6['tools_lora']} ({s6['tools_ratio']})")
    ts5, ts6 = tool_sums(res5), tool_sums(res6)
    for arm in ("base", "lora"):
        row(f"tool calls summed over traced tasks, {arm} arm (edit/run/read/write/submit; other)", "/".join(str(ts5[arm]["calls"][lab]) for lab, _ in TOOL_GROUPS) + f"; {ts5[arm]['other']} (n={ts5[arm]['n_traced']})",
            "/".join(str(ts6[arm]["calls"][lab]) for lab, _ in TOOL_GROUPS) + f"; {ts6[arm]['other']} (n={ts6[arm]['n_traced']})")
    row("mean LLM calls / task base -> lora (ratio)", f"{s5['llm_base']} -> {s5['llm_lora']} ({s5['llm_ratio']})", f"{s6['llm_base']} -> {s6['llm_lora']} ({s6['llm_ratio']})")
    row("mean agent s / task base -> lora (ratio) [TIME, report only, done pairs]", f"{s5['wall_base']} -> {s5['wall_lora']} ({s5['wall_ratio']})", f"{s6['wall_base']} -> {s6['wall_lora']} ({s6['wall_ratio']})")
    t5, t6 = ((res5.get("think") or {}).get("tokens") or {}), ((res6.get("think") or {}).get("tokens") or {})
    row("time ratio = token ratio x time-per-token ratio", f"{t5.get('time_ratio')} = {t5.get('token_ratio')} x {t5.get('time_per_token_ratio')}", f"{t6.get('time_ratio')} = {t6.get('token_ratio')} x {t6.get('time_per_token_ratio')}")
    row("mean completion tokens / task base -> lora", f"{t5.get('mean_completion_tokens_base')} -> {t5.get('mean_completion_tokens_lora')}", f"{t6.get('mean_completion_tokens_base')} -> {t6.get('mean_completion_tokens_lora')}")
    row("tool-cap runs base / lora", f"{s5['toolcap_base']} / {s5['toolcap_lora']}", f"{s6['toolcap_base']} / {s6['toolcap_lora']}")
    row("budget-exhausted runs (tool or time) base / lora", f"{s5['budget_hit_base']} / {s5['budget_hit_lora']}", f"{s6['budget_hit_base']} / {s6['budget_hit_lora']}")
    row("SAFE: always-solved 7, lora (base)", f"{(g5.get('SAFE') or {}).get('lora_solved')} ({(g5.get('SAFE') or {}).get('base_solved')})", f"{g6['SAFE']['lora_solved']} ({g6['SAFE']['base_solved']})")
    row("resolved by in-kernel grading base / lora (of 12, reference only)", f"{s5['resolved_base']} / {s5['resolved_lora']}", f"{s6['resolved_base']} / {s6['resolved_lora']}")
    th5, th6 = (res5.get("think") or {}).get("think") or {}, (res6.get("think") or {}).get("think") or {}

    def th(t, arm, part):
        x = (t.get(arm) or {}).get(part) or {}
        return f"n={x.get('n')} median {x.get('median')} mean {x.get('mean')}"
    row("thinking tokens, FIRST response, base", th(th5, "base", "first_response"), th(th6, "base", "first_response"))
    row("thinking tokens, FIRST response, lora", th(th5, "lora", "first_response"), th(th6, "lora", "first_response"))
    row("thinking tokens, LATER responses, base", th(th5, "base", "later_responses"), th(th6, "base", "later_responses"))
    row("thinking tokens, LATER responses, lora", th(th5, "lora", "later_responses"), th(th6, "lora", "later_responses"))
    gg = lambda g, k, f: (g.get(k) or {}).get(f)  # noqa: E731
    row("G1 parse diff (pp)", gg(g5, "G1", "diff_pp"), gg(g6, "G1", "diff_pp"))
    row("G2 has-thinking diff initial / mid (pp)", f"{gg(g5, 'G2_initial', 'has_thinking_diff_pp')} / {gg(g5, 'G2_mid', 'has_thinking_diff_pp')}", f"{gg(g6, 'G2_initial', 'has_thinking_diff_pp')} / {gg(g6, 'G2_mid', 'has_thinking_diff_pp')}")
    row("G6 thought-less after first diff (pp)", gg(g5, "G6", "diff_pp"), gg(g6, "G6", "diff_pp"))
    row("empty patches base / lora", f"{gg(g5, 'empty_patch', 'base')} / {gg(g5, 'empty_patch', 'lora')}", f"{gg(g6, 'empty_patch', 'base')} / {gg(g6, 'empty_patch', 'lora')}")
    row("harness errors (n)", gg(g5, "harness_errors", "n"), gg(g6, "harness_errors", "n"))
    lines += ["", "per task: tool/LLM calls and wall seconds, lora arm (base arm of the same run in brackets):", "task | v6 lora calls (base) | v6 lora resolved | v7 lora calls (base) | v7 lora resolved"]
    for i in TASK_IDS:
        def f(res):
            b = next((r for r in res["base"] if r["instance_id"] == i), None)
            l = next((r for r in res["lora"] if r["instance_id"] == i), None)
            fm = lambda r: "-" if r is None else f"{r.get('tool_calls')}/{r.get('total_llm_calls')} {r.get('agent_wall_s')}s {r.get('budget_hit')}"  # noqa: E731
            return f"{fm(l)} ({fm(b)})", ("-" if l is None else int(bool(l.get("resolved"))))
        a5, r5 = f(res5)
        a6, r6 = f(res6)
        lines.append(f"{i:<15} | {a5} | {r5} | {a6} | {r6}")
    return lines


def adapter_lines(res: dict) -> list[str]:
    rm = res.get("run_meta") or {}
    ad = rm.get("adapter") or {}
    att = rm.get("attach_check") or {}
    st = (rm.get("stages") or {}).get("B_adapter") or {}
    cfg = ad.get("config_sha256") or st.get("config_sha256")
    return [f"adapter found {ad.get('found')} sha256 {ad.get('sha256')} (pinned {ad.get('pinned')}; expected {MK.PINNED_ADAPTER_SHA}; match {ad.get('sha256') == MK.PINNED_ADAPTER_SHA})",
            f"adapter_config.json sha256 {cfg} (expected {MK.ADAPTER_CONFIG_SHA}; match {cfg == MK.ADAPTER_CONFIG_SHA}) rank {st.get('rank')} alpha {st.get('alpha')}",
            f"attach check: adapter_loaded {att.get('adapter_loaded')} outputs_differ {att.get('outputs_differ')} served ids {rm.get('served_model_ids')}",
            f"kernel total elapsed {rm.get('total_elapsed_s')} s = {None if not rm.get('total_elapsed_s') else round(rm['total_elapsed_s'] / 3600, 3)} h; GPU quota estimate = 2 x elapsed (L4x4 counts double; ESTIMATE, not read from the Kaggle screen)"]


TOOL_GROUPS = (("edit", "edit_file"), ("run", "run_command"), ("read", "read_file"), ("write", "write_file"), ("submit", "submit_patch"))


def tool_sums(res: dict) -> dict:
    """card item 5 (report only): per arm, calls per tool over all traced tasks."""
    out: dict = {}
    names = {n for _, n in TOOL_GROUPS}
    for arm in ("base", "lora"):
        cnt: collections.Counter = collections.Counter()
        tr = res["traces"].get(arm) or {}
        for st in tr.values():
            for s in st:
                if s.get("source") != "agent":
                    continue
                for c in s.get("tool_calls") or []:
                    cnt[c.get("function_name")] += 1
        out[arm] = {"n_traced": len(tr), "calls": {lab: cnt[n] for lab, n in TOOL_GROUPS}, "other": sum(v for k, v in cnt.items() if k not in names), "total": sum(cnt.values())}
    return out


def tool_sum_line(ts: dict, arm: str) -> str:
    x = ts[arm]
    return f"{arm:<4} traced tasks {x['n_traced']}: " + ", ".join(f"{lab} {x['calls'][lab]}" for lab, _ in TOOL_GROUPS) + f", other {x['other']} | total {x['total']}"


def patches_same(res: dict) -> dict:
    """card item 5 (report only): per task, is the final patch of the two arms the same text? (whitespace at both ends ignored)."""
    out: dict = {}
    for i in TASK_IDS:
        b, l = ((res.get("patches") or {}).get("base") or {}).get(i), ((res.get("patches") or {}).get("lora") or {}).get(i)
        if b is None and l is None:
            st = "neither arm has a patch file"
        elif b is None or l is None:
            st = "only the " + ("lora" if b is None else "base") + " arm has a patch file"
        else:
            st = "same" if b.strip() == l.strip() else "different"
        out[i] = {"status": st, "base_chars": None if b is None else len(b), "lora_chars": None if l is None else len(l)}
    return out


def patches_same_lines(ps: dict) -> list[str]:
    n_same = sum(1 for v in ps.values() if v["status"] == "same")
    n_diff = sum(1 for v in ps.values() if v["status"] == "different")
    lines = [f"final patch identical in both arms: {n_same} of {len(ps)} tasks; different: {n_diff}; one/both missing: {len(ps) - n_same - n_diff} (text equality of harness/<arm>/patches/<id>.patch; report only)"]
    lines += [f"  {i:<15} {v['status']} (chars base {v['base_chars']}, lora {v['lora_chars']})" for i, v in ps.items()]
    return lines


V6_DIR = ROOT / "results" / "lora_v6_verify"


def p0_lines(res: dict, v: dict) -> list[str]:
    """P0 numbers, the report-only noise control (kernel's second base draw), and the SAME gate code applied to the v6 raw data (a power check: v6's known first-tool shift must be caught by P0)."""
    p0 = v["gates"]["P0"]
    lines = [f"P0 (REPORT ONLY, not a gate; pass/fail below = would the old P0 pass): n base/lora {p0['n_base']}/{p0['n_lora']} (need {p0['n_required']}); measured {p0.get('measured')}",
             f"  first tool, base: {p0['first_tool_base']}", f"  first tool, lora: {p0['first_tool_lora']}",
             f"  (a) TV {p0.get('tv')} (old limit {p0['tv_max']}): {'would pass' if p0.get('tv_pass') else 'would NOT pass'}",
             f"  (b) edit/write/submit first-tool share base {p0.get('editlike_base')}/{p0['n_base']} = {p0.get('editlike_base_pct')}%  lora {p0.get('editlike_lora')}/{p0['n_lora']} = {p0.get('editlike_lora_pct')}%  diff {p0.get('editlike_diff_pp')}pp (old limit +{p0['edit_pp_max']}pp): {'would pass' if p0.get('edit_pass') else 'would NOT pass'}",
             f"  edit-like split: source edit_file+submit_patch base {p0.get('src_edit_submit_base')} lora {p0.get('src_edit_submit_lora')} of {p0['n_lora']} | write_file base {p0.get('write_file_base')} lora {p0.get('write_file_lora')} of {p0['n_lora']} (what each write_file wrote: see offline_eval_texts / by hand)"]
    noise = (res.get("p0_probe") or {}).get("noise_control_report_only")
    if noise:
        lines.append(f"  noise control (report only, not a gate): second base draw of the same 50 prompts {noise.get('first_tool_base2')} -> TV base vs base2 {noise.get('tv_base_vs_base2')}, TV lora vs base2 {noise.get('tv_lora_vs_base2')} {noise.get('error') or ''}")
    else:
        lines.append("  noise control: not available")
    p6 = V6_DIR / "raw" / "offline_eval_per_prompt.jsonl"
    if p6.exists():
        g6 = VS.p0_gate(_jsonl(p6))
        lines.append(f"  power check (same P0 code on the v6 raw run): TV {g6.get('tv')} edit/write/submit share base {g6.get('editlike_base_pct')}% lora {g6.get('editlike_lora_pct')}% diff {g6.get('editlike_diff_pp')}pp -> {'PASS' if g6['pass'] else 'FAIL'} (the v6 shift was 18 of 50 vs 1 of 50; P0 must flag it)")
    return lines


# ------------------------------------------------------------------------------------------------ report
def fmt_gate_rows(v: dict) -> list[str]:
    g = v["gates"]
    rows = []
    x = g["P0"]
    rows.append(f"P0  (REPORT ONLY, not a gate) first tool (50 initial, 28) TV {x.get('tv')} (old limit {x.get('tv_max')})  edit/write/submit first-tool share base {x.get('editlike_base_pct')}% lora {x.get('editlike_lora_pct')}% diff {x.get('editlike_diff_pp')}pp (old limit +{x.get('edit_pp_max')})  "
                f"n base/lora {x.get('n_base')}/{x.get('n_lora')}  old rule would {'pass' if x['pass'] else 'NOT pass'}")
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
    rows.append(f"SAFE always-solved {x['n_always']}   lora {x['lora_solved']}/{x['n_always']} (>= {x['min']})  base {x['base_solved']}/{x['n_always']}  {'PASS' if x['pass'] else 'FAIL'}")
    x = g["TIME"]
    rows.append(f"TIME mean agent s (REPORT ONLY, not a gate)  base {x.get('mean_agent_s_base')}  lora {x.get('mean_agent_s_lora')}  ratio {x.get('ratio_of_means')} (v5 limit 1.10: {'would pass' if x['pass'] else 'would NOT pass'})  pairs {x.get('n_pairs')}/{x.get('n_tasks')}")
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
             "P0 (override 2026-11-25) and TIME (user decision 2026-11-24) are report-only; they are not part of the verdict.", "", "== adapter / run ==", *adapter_lines(res), "", "== P0 (first-tool probe, REPORT ONLY since the card t_cc8766a1 override) =="] + p0_lines(res, v) + ["", "== gates (pre-registered) =="] + fmt_gate_rows(v)
    lines += ["", "== tool calls per tool, both arms (report only: edit / run / read / write / submit) =="] + [tool_sum_line(tool_sums(res), a) for a in ("base", "lora")]
    lines += ["", "== final patch: same in both arms? (report only) =="] + patches_same_lines(patches_same(res))
    ex = judge_excluding_harness_errors(res)
    lines += ["", "== report-only view: harness-error tasks excluded (official verdict above is the 12-task one) =="] + excluded_lines(ex)
    lines += ["", "== user items 2026-11-24: write_file calls, new files in final patch, test-path runs =="] + user_items_lines(user_items(res))
    lines += ["", "== v6 vs v7 (report only) =="] + v6_compare_lines(res, v)
    lines += ["", "== per task (agent wall s, tool calls, llm calls, resolved, patch chars, budget hit) ==", ] + per_task_table(res)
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
    return {"id": "x", "kind": kind, "parse_ok": parse, "has_thinking": has, "think_tokens": think if has else 0, "completion_tokens": comp, "non_english": ne, "public_sft": sft, "first_call": "read_file"}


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
    ok("P0" not in VS.GATE_KEYS and VS.GATE_KEYS[0] == "G1" and v["gates"]["P0"]["pass"] and v["gates"]["P0"]["tv"] == 0.0 and v["gates"]["P0"]["gating"] is False and "P0" in v["report_only"], "P0 is report-only, measured on identical first tools")

    # ---- P0 (first-tool probe on the 50 initial prompts): TV <= 0.15 AND adapter edit/write/submit share <= base + 4pp; n must be 50 in both arms
    def p0_scn(lora_first=(), base_first=()):
        sc = _scenario()
        for k, name in enumerate(base_first):
            sc["per"][k]["base"]["first_call"] = name
        for k, name in enumerate(lora_first):
            sc["per"][k]["lora"]["first_call"] = name
        return sc
    # (a) TV on first-tool distributions: 7 of 50 moved = 0.14 pass, 8 = 0.16 fail (use a tool that is NOT edit-like so (b) stays out of it)
    for moved, want in ((7, True), (8, False)):
        g = _j(p0_scn(["run_command"] * moved))["gates"]["P0"]
        ok(g["tv_pass"] == want and g["edit_pass"] and g["pass"] == want and g["tv"] == round(moved / 50, 3), f"P0 TV {moved}: {g}")
    # (b) edit/write/submit first-tool share: +2 prompts = +4.0pp pass, +3 = +6.0pp fail (each of the three tools counts)
    for tool in ("edit_file", "write_file", "submit_patch"):
        for moved, want in ((2, True), (3, False)):
            g = _j(p0_scn([tool] * moved))["gates"]["P0"]
            ok(g["edit_pass"] == want and g["editlike_diff_pp"] == 2.0 * moved and g["tv_pass"], f"P0 edit {tool} {moved}: {g}")
    # a base that already starts with edit_file is the reference: base 5 edit-like, lora 7 -> +4pp pass; lora 8 -> +6pp fail
    for lora_n, want in ((7, True), (8, False)):
        g = _j(p0_scn(["edit_file"] * lora_n, ["edit_file"] * 5))["gates"]["P0"]
        ok(g["edit_pass"] == want and g["editlike_base"] == 5 and g["editlike_lora"] == lora_n, f"P0 edit vs base 5 -> {lora_n}: {g}")
    # a response with no tool call is a first tool of its own ('none'), and an edit-like tool the base also uses does not count against the adapter
    g = _j(p0_scn([None] * 8))["gates"]["P0"]
    ok(g["first_tool_lora"].get("none") == 8 and not g["tv_pass"], f"P0 none {g}")
    # P0 split (report only): edit_file / submit_patch (source edit, submit) vs write_file (reproduction scripts)
    g = _j(p0_scn(["edit_file", "submit_patch", "write_file", "write_file"], ["write_file"]))["gates"]["P0"]
    ok(g["src_edit_submit_lora"] == 2 and g["src_edit_submit_base"] == 0 and g["write_file_lora"] == 2 and g["write_file_base"] == 1 and g["editlike_lora"] == 4 and g["editlike_base"] == 1, f"P0 split {g}")
    # not measurable (49 initial prompts scored) = P0 unmeasured, but it is REPORT ONLY: it never enters the verdict
    s0 = _scenario()
    del s0["per"][3]
    g = _j(s0)["gates"]["P0"]
    ok(not g["measured"] and not g["pass"] and g["gating"] is False and _j(s0)["verdict"] == "PASS" and "P0" not in _j(s0)["missed_gates"], f"P0 unmeasured is report only {g}")
    ok(not _j({**_scenario(), "per": None})["gates"]["P0"]["pass"], "P0 without offline data")
    # OVERRIDE: a P0 miss (old rule) does not change the verdict, with or without further misses, and no run is ever 'stopped after P0'
    s0 = p0_scn(["run_command"] * 10)
    v0 = _j(s0)
    ok(v0["verdict"] == "PASS" and v0["missed_gates"] == [] and not v0["stopped_after_p0"] and not v0["gates"]["P0"]["pass"] and not v0["gates"]["P0"]["tv_pass"], f"P0 miss is report only {v0['verdict']}")
    for tool in ("edit_file", "write_file", "submit_patch"):
        v0 = _j(p0_scn([tool] * 10))
        ok(v0["verdict"] == "PASS" and not v0["gates"]["P0"]["edit_pass"], f"P0 edit-like {tool} x10 is report only {v0['verdict']}")
    s0 = p0_scn(["edit_file"] * 10)
    s0["lora"][0]["agent_patch_chars"] = 0
    s0["base"][0]["agent_patch_chars"] = 50
    v0 = _j(s0)
    ok(v0["verdict"].startswith("FAIL: empty patches") and v0["missed_gates"] == ["empty_patch"] and "P0" not in v0["verdict"], f"other gates still decide {v0['verdict']}")
    v0 = VS.judge(s0["per"], [], [], {}, N_TASKS, N_PROMPTS, lambda e, _=None: "none", re.compile("apply"), ALWAYS_IDS)
    ok(v0["verdict"].startswith("FAIL") and "FAIL(P0)" not in v0["verdict"] and not v0["stopped_after_p0"] and "harness_errors" in v0["missed_gates"] and "P0" not in v0["missed_gates"], f"no harness arm is a FAIL on the harness gates, not on P0 {v0['verdict']}")
    ok("FAIL(P0)" not in VS.judge(None, [], [], {}, N_TASKS, N_PROMPTS, lambda e, _=None: "none", re.compile("apply"), ALWAYS_IDS)["verdict"], "no offline data and no harness -> still not a P0 stop")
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
    # TIME is REPORT ONLY in v6: the ratio of means is computed (v5 limit 1.10 -> `pass` = would pass) but never changes the verdict; time_only_miss is always False
    for w, want in ((110.0, True), (111.0, False), (400.0, False)):
        s = _scenario()
        for r in s["lora"]:
            r["agent_wall_s"] = w
        v = _j(s)
        ok(v["gates"]["TIME"]["pass"] == want and v["gates"]["TIME"]["gating"] is False and v["verdict"] == "PASS" and not v["time_only_miss"] and "TIME" not in v["missed_gates"], f"TIME report only {w}")
        ok(v["gates"]["TIME"]["ratio_of_means"] == round(w / 100.0, 3), f"TIME ratio {w}")
    ok("TIME" not in VS.GATE_KEYS and "P0" not in VS.GATE_KEYS and VS.REPORT_ONLY_KEYS == ("TIME", "P0"), "TIME and P0 are not gate keys")
    s = _scenario()
    for k, r in enumerate(s["lora"]):
        r["agent_wall_s"] = 100.0 if k < 6 else 120.0                    # mean ratio 1.10 although half the tasks are 1.2x -> would pass (mean of all tasks, no exclusion)
    ok(_j(s)["gates"]["TIME"]["pass"], "TIME mean of all tasks")
    s = _scenario()
    for r in s["lora"]:
        r["agent_wall_s"] = 160.0
        r["agent_patch_chars"] = 0
    v = _j(s)
    ok(v["verdict"].startswith("FAIL") and "TIME" not in v["missed_gates"] and "empty_patch" in v["missed_gates"] and "TIME" not in v["verdict"], "other gates still fail; TIME not named in the verdict")
    s = _scenario()
    s["lora"][5]["status"] = "cut_by_time_guard"
    ok(not _j(s)["gates"]["TIME"]["pass"] and _j(s)["gates"]["TIME"]["n_pairs"] == 11 and "TIME" not in _j(s)["missed_gates"], "TIME needs 12 pairs (reported); the cut run is a harness error instead")
    # SAFE minimum parameter (report-only excluded view): default stays 6 of 7
    s = _scenario()
    for r in [r for r in s["lora"] if r["instance_id"] in ALWAYS_IDS][:2]:
        r["resolved"] = False
    ok(not _j(s)["gates"]["SAFE"]["pass"] and _j(s)["gates"]["SAFE"]["min"] == 6, "SAFE default min 6")
    ok(VS.judge(s["per"], s["base"], s["lora"], s["traces"], N_TASKS, N_PROMPTS, lambda e, _=None: "none", re.compile("apply"), ALWAYS_IDS, safe_min=5)["gates"]["SAFE"]["pass"], "SAFE safe_min=5")
    # excluded-view report: a harness-error task (lora arm cut, no trace) is removed from both arms; the official verdict stays FAIL
    s = _scenario()
    bad = ALWAYS_IDS[1]
    s["lora"] = [dict(r, status="cut_by_task_wall_cap", error="cut_by_task_wall_cap after 780s", agent_patch_chars=0, resolved=False) if r["instance_id"] == bad else r for r in s["lora"]]
    del s["traces"]["lora"][bad]
    res = {**s, "final_metrics": {}, "texts": [], "think": None, "kernel_verdict": None, "run_meta": None, "patches": {"base": {}, "lora": {}}}
    ofc = judge(res)
    ok(ofc["verdict"].startswith("FAIL") and "G6 unmeasured" in ofc["verdict"] and "harness errors 1" in ofc["verdict"], f"official fails on an error task: {ofc['verdict']}")
    exv = judge_excluding_harness_errors(res)
    ok(exv["excluded"] == [bad] and exv["judge"]["verdict"] == "PASS" and exv["n_tasks"] == 11 and exv["judge"]["gates"]["SAFE"]["min"] == 5 and exv["judge"]["gates"]["SAFE"]["n_always"] == 6, f"excluded view {exv['verdict']}")
    ok(judge_excluding_harness_errors({**_scenario(), "final_metrics": {}, "texts": [], "think": None, "kernel_verdict": None, "run_meta": None, "patches": {}})["excluded"] == [], "no error -> no exclusion")
    # a real miss survives the exclusion: another always-solved task unresolved -> excluded view needs 5 of 6, one more miss than allowed -> FAIL
    s2 = {k: (list(v) if isinstance(v, list) else v) for k, v in s.items()}
    s2["lora"] = [dict(r, resolved=False) if r["instance_id"] in (ALWAYS_IDS[0], ALWAYS_IDS[2]) else r for r in s["lora"]]
    res2 = {**s2, "final_metrics": {}, "texts": [], "think": None, "kernel_verdict": None, "run_meta": None, "patches": {"base": {}, "lora": {}}}
    ok(judge_excluding_harness_errors(res2)["verdict"].startswith("FAIL: SAFE"), "excluded view keeps real misses")
    # user items: path rule, patch parsing, trace counting (same rule as kit_build.path_kind test_path)
    ok(all(is_test_path(p) for p in ("tests/test_x.py", "rich/tests/helper.py", "test/a.py", "a/b/test_c.py", "a/c_test.py", "conftest.py", "pkg/conftest.py")) and
       not any(is_test_path(p) for p in ("rich/console.py", "setup.py", "fastapi/testing.py", "docs/latest.md", "rich/protocol.py")), "is_test_path")
    pt = ("diff --git a/rich/a.py b/rich/a.py\nindex 1..2 100644\n--- a/rich/a.py\n+++ b/rich/a.py\n@@ -1 +1 @@\n-x\n+y\n"
          "diff --git a/repro.py b/repro.py\nnew file mode 100644\n--- /dev/null\n+++ b/repro.py\n@@ -0,0 +1 @@\n+print(1)\n"
          "diff --git a/tests/test_a.py b/tests/test_a.py\nnew file mode 100644\n--- /dev/null\n+++ b/tests/test_a.py\n@@ -0,0 +1 @@\n+pass\n"
          "diff --git a/old.py b/old.py\ndeleted file mode 100644\n--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-z\n")
    ok(patch_files(pt) == {"rich/a.py": "modified", "repro.py": "new", "tests/test_a.py": "new", "old.py": "deleted"}, f"patch_files {patch_files(pt)}")
    wst = [{"source": "agent", "tool_calls": [{"function_name": "write_file", "arguments": {"filepath": "/workspace/repro.py", "content": "x"}}, {"function_name": "write_file", "arguments": {"filepath": "tests/test_n.py"}}]},
           {"source": "agent", "tool_calls": [{"function_name": "edit_file", "arguments": {"filepath": "tests/test_a.py"}}, {"function_name": "edit_file", "arguments": {"filepath": "rich/a.py"}}, {"function_name": "read_file", "arguments": {}}]},
           {"source": "system", "tool_calls": [{"function_name": "write_file", "arguments": {}}]}]
    tcn = trace_tool_counts(wst)
    ok(tcn["write_file"] == 2 and tcn["edit_file"] == 2 and tcn["write_file_on_test_path"] == 1 and tcn["edit_file_on_test_path"] == 1 and tcn["write_file_paths"] == ["repro.py", "tests/test_n.py"], f"trace_tool_counts {tcn}")
    s = _scenario()
    s["traces"]["lora"][ALWAYS_IDS[0]] = wst
    resu = {**s, "final_metrics": {}, "texts": [], "think": None, "kernel_verdict": None, "run_meta": None, "patches": {"base": {ALWAYS_IDS[0]: pt}, "lora": {ALWAYS_IDS[0]: pt, ALWAYS_IDS[1]: "diff --git a/rich/b.py b/rich/b.py\n--- a/rich/b.py\n+++ b/rich/b.py\n"}}}
    ui = user_items(resu)
    ok(ui["lora"]["write_file_total"] == 2 and ui["lora"]["runs_with_write_file"] == 1 and ui["lora"]["new_files_total"] == 2 and ui["lora"]["runs_with_new_file"] == 1 and ui["lora"]["runs_patch_touches_test_path"] == 1
       and ui["lora"]["n_with_patch"] == 2 and ui["base"]["new_files_total"] == 2 and ui["base"]["write_file_total"] == 0 and ui["lora"]["runs_without_patch"] == sorted(set(TASK_IDS) - {ALWAYS_IDS[0], ALWAYS_IDS[1]}), f"user_items {ui['lora']}")
    ok(any("write_file calls" in ln for ln in user_items_lines(ui)), "user item lines")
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
    ex_view = judge_excluding_harness_errors(res)
    (out / "verdict.json").write_text(json.dumps({"verdict": v["verdict"], "missed_gates": v["missed_gates"], "time_only_miss": v["time_only_miss"], "gate_pass": v["gate_pass"], "gates": v["gates"],
                                                  "report_only": {"TIME": v["gates"].get("TIME"), "excluding_harness_errors": {k: ex_view[k] for k in ("excluded", "verdict")} | {"gates": ex_view["judge"]["gates"]},
                                                                  "user_items": user_items(res)}}, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
