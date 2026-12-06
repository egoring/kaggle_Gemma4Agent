#!/usr/bin/env python3
"""d0_stats.py — LoRA v5 gate D0 numbers (kanban t_5b7289de). Reads data/lora_v5_src/restored.jsonl (restore_thoughts.py) and the kit rows. CPU only.

D0 (design 3-1): aligned trajectories >= 534 of 593 (90%) AND, among the steps that would be trained (no error observation), >= 80% have a thought.
Also: per trajectory characters and think count against the kit's `source_visible_prose_characters_omitted` / `planning_calls_dropped`; > 5% apart in the sum -> report why.
Run: .venv_h0211/bin/python src/lora_v5/d0_stats.py
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "lora_v3"))         # v3 code is only imported (error_turns), never modified; the v5 copy of kit_build.py is made in step 1 only
import restore_thoughts as RT  # noqa: E402
import kit_build as KB  # noqa: E402

ROOT = RT.ROOT
D0_MIN_ALIGNED, D0_MIN_THOUGHT_SHARE, PROSE_TOL = RT.D0_MIN_ALIGNED, RT.D0_MIN_THOUGHT_SHARE, RT.PROSE_TOL


def kit_msgs(kit: dict) -> list[dict]:
    """The kit's assistant/tool messages in the form `KB.error_turns` expects."""
    out: list[dict] = []
    for m in kit["messages"][2:]:
        if m["role"] == "assistant":
            out.append(KB._asst_call(m["tool_calls"][0], ""))
        else:
            out.append(KB._tool_msg(m["tool_call_id"], m["content"]))
    return out


def pct(a, b):
    return round(100.0 * a / b, 2) if b else None


def main() -> int:
    recs = [json.loads(l) for l in open(RT.OUT, encoding="utf-8")]
    cands, cinfo = RT.candidate_ids()
    kit_rows = RT.load_kit_rows(set(cands))
    n_cand = len(cands)
    n_aligned = len(recs)
    # ---- step-level thought presence
    tot = {"steps": 0, "trainable": 0, "trainable_with_thought": 0, "trainable_with_thought_literal": 0, "error_steps": 0, "steps_with_thought": 0}
    src_kind = {"content_only": 0, "think_only": 0, "both": 0, "none": 0}
    per_traj_share, per_traj_trainable = [], []
    prose = {"omitted_kit": 0, "omitted_src": 0, "content_all": 0, "content_planning_msgs": 0, "content_action_msgs": 0, "finish_message": 0, "think_thought": 0}
    max_rel_prose = 0.0
    n_prose_equal = n_think_equal = n_planning_equal = 0
    sum_think_src = sum_think_kit = sum_tracker_src = sum_tracker_kit = 0
    worst = []
    steps_per_traj = []
    for r in recs:
        kit = kit_rows[r["instance"]]
        err = KB.error_turns(kit_msgs(kit))                 # indices in the msgs list (assistant at even index)
        err_steps = {k // 2 for k in err}
        has_t = lambda parts: any(p["text"].strip() for p in parts)   # noqa: E731
        lit = lambda parts: any(p["text"].strip() for p in parts if p["src"] == "think")  # noqa: E731  (literal spec reading: think text only + the issuing message's content, see below)
        tr = tw = 0
        for s in r["steps"]:
            tot["steps"] += 1
            kinds = {p["src"] for p in s["parts"] if p["text"].strip()}
            src_kind["both" if kinds == {"content", "think"} else "content_only" if kinds == {"content"} else "think_only" if kinds == {"think"} else "none"] += 1
            if kinds:
                tot["steps_with_thought"] += 1
            if s["k"] in err_steps:
                tot["error_steps"] += 1
                continue
            tr += 1
            tot["trainable"] += 1
            if kinds:
                tw += 1
                tot["trainable_with_thought"] += 1
        per_traj_share.append(tw / tr if tr else 0.0)
        per_traj_trainable.append(tr)
        steps_per_traj.append(len(r["steps"]))
        prose["omitted_kit"] += r["omitted_kit"]
        prose["omitted_src"] += r["omitted_src"]
        prose["content_all"] += r["content_chars"]
        prose["content_planning_msgs"] += r["content_chars_planning_msgs"]
        prose["content_action_msgs"] += r["content_chars_action_msgs"]
        prose["finish_message"] += r["finish_message_chars"]
        prose["think_thought"] += r["think_thought_chars"]
        n_prose_equal += r["omitted_kit"] == r["omitted_src"]
        rel = abs(r["omitted_src"] - r["omitted_kit"]) / max(1, r["omitted_kit"])
        max_rel_prose = max(max_rel_prose, rel)
        n_planning_equal += r["planning_counts_equal"]
        sum_think_src += r["src_think"]
        sum_think_kit += (r["kit_planning"] or {}).get("think", 0)
        sum_tracker_src += r["src_tracker"]
        sum_tracker_kit += (r["kit_planning"] or {}).get("task_tracker", 0)
        n_think_equal += r["src_think"] == (r["kit_planning"] or {}).get("think", 0)
        if rel > 0:
            worst.append((rel, r["instance"], r["omitted_src"], r["omitted_kit"]))
    # literal reading of the spec ("the think text after the previous call + the content of the message that issued the call")
    lit_with = 0
    lit_chars = 0
    chrono_chars = 0
    for r in recs:
        kit = kit_rows[r["instance"]]
        err_steps = {k // 2 for k in KB.error_turns(kit_msgs(kit))}
        for s in r["steps"]:
            for p in s["parts"]:
                chrono_chars += len(p["text"])
                if p["src"] == "think" or p["by"] == "action":
                    lit_chars += len(p["text"])
            if s["k"] in err_steps:
                continue
            if any(p["text"].strip() for p in s["parts"] if p["src"] == "think" or p["by"] == "action"):
                lit_with += 1
    kit_comparable = prose["content_all"] + prose["finish_message"]
    with_think_text = kit_comparable + prose["think_thought"]
    # ---- where the empty steps are (for the reviewer; not part of the gate)
    by_tool: dict[str, list[int]] = {}
    after_text = {"prev_had_text": [0, 0], "prev_empty": [0, 0], "first_step": [0, 0]}      # [steps, with text]
    lens, survivors_80, survivors_by_share = [], 0, []
    final_with_text = final_total = final_with_msg = 0
    for r in recs:
        kit = kit_rows[r["instance"]]
        err_steps = {k // 2 for k in KB.error_turns(kit_msgs(kit))}
        n_empty = 0
        prev = None
        for s in r["steps"]:
            txt = "\n\n".join(p["text"] for p in s["parts"] if p["text"].strip())
            has = bool(txt.strip())
            n_empty += not has
            if has:
                lens.append(len(txt))
            if s["k"] not in err_steps:
                b = by_tool.setdefault(s["tool"] + ("(bash)" if s["src_tool"] == "execute_bash" else ""), [0, 0])
                b[0] += 1
                b[1] += has
                key = "first_step" if prev is None else ("prev_had_text" if prev else "prev_empty")
                after_text[key][0] += 1
                after_text[key][1] += has
            prev = has
        survivors_by_share.append(n_empty / len(r["steps"]))
        if n_empty / len(r["steps"]) <= 0.20:
            survivors_80 += 1
        last = r["steps"][-1]
        final_total += 1
        final_with_text += any(p["text"].strip() for p in last["parts"])
    kit_comparable_unused = None
    lens.sort()
    # survivors of the design's "drop trajectories with more than 20% empty steps" rule at other thresholds (info only; raw text, before cleaning)
    surv_table = {}
    for t in (0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 1.00):
        keep = [i for i, sh in enumerate(survivors_by_share) if sh <= t + 1e-12]
        steps_k = sum(len(recs[i]["steps"]) for i in keep)
        empt_k = sum(round(survivors_by_share[i] * len(recs[i]["steps"])) for i in keep)
        surv_table[f"empty_share<={t:.2f}"] = {"trajectories": len(keep), "steps": steps_k, "steps_with_text_share": pct(steps_k - empt_k, steps_k)}
    d0 = {
        "candidates": n_cand, "aligned": n_aligned, "aligned_share": pct(n_aligned, n_cand), "aligned_ge_534": n_aligned >= D0_MIN_ALIGNED,
        "steps_total": tot["steps"], "steps_error_masked": tot["error_steps"], "steps_trainable": tot["trainable"],
        "trainable_with_thought": tot["trainable_with_thought"], "trainable_with_thought_share": pct(tot["trainable_with_thought"], tot["trainable"]),
        "thought_share_ge_80": tot["trainable_with_thought"] / tot["trainable"] >= D0_MIN_THOUGHT_SHARE,
        "trainable_with_thought_literal_spec_reading": lit_with, "trainable_with_thought_literal_share": pct(lit_with, tot["trainable"]),
        "chars_in_steps_chronological": chrono_chars, "chars_in_steps_literal_spec_reading": lit_chars,
        "all_steps_with_thought": tot["steps_with_thought"], "all_steps_with_thought_share": pct(tot["steps_with_thought"], tot["steps"]),
        "step_text_kinds": src_kind,
        "per_trajectory_thought_share": {"min": round(min(per_traj_share), 3), "p10": round(sorted(per_traj_share)[len(per_traj_share) // 10], 3), "median": round(st.median(per_traj_share), 3)},
        "steps_per_trajectory": {"min": min(steps_per_traj), "median": st.median(steps_per_traj), "max": max(steps_per_traj)},
        "prose_chars": prose, "kit_comparable_chars_src(content+finish message)": kit_comparable, "kit_omitted_chars_sum": prose["omitted_kit"],
        "kit_comparable_diff_pct": round(100.0 * (kit_comparable - prose["omitted_kit"]) / prose["omitted_kit"], 4),
        "trajectories_prose_exactly_equal": n_prose_equal, "max_rel_diff_prose": max_rel_prose, "worst_prose": sorted(worst, reverse=True)[:5],
        "restored_text_incl_think_chars": with_think_text, "restored_text_vs_kit_number_pct": round(100.0 * (with_think_text - prose["omitted_kit"]) / prose["omitted_kit"], 2),
        "think_calls": {"src": sum_think_src, "kit_planning_dropped": sum_think_kit, "trajectories_equal": n_think_equal},
        "task_tracker_calls": {"src": sum_tracker_src, "kit_planning_dropped": sum_tracker_kit},
        "planning_counts_equal_trajectories": n_planning_equal,
        "row_sha_equal_trajectories": sum(1 for r in recs if r.get("row_sha_equal")),
        "budget_calls_equal_kit_tool_calls": sum(1 for r in recs if r["budget_calls"] == r["kit_tool_calls"]),
        "info_not_a_gate": {
            "trainable_steps_with_thought_by_tool": {k: {"steps": v[0], "with_thought": v[1], "share": pct(v[1], v[0])} for k, v in sorted(by_tool.items())},
            "share_by_previous_step": {k: {"steps": v[0], "with_thought": v[1], "share": pct(v[1], v[0])} for k, v in after_text.items()},
            "chars_per_step_with_text": {"n": len(lens), "p10": lens[len(lens) // 10], "median": lens[len(lens) // 2], "p90": lens[len(lens) * 9 // 10]},
            "trajectories_with_at_most_20pct_empty_steps_before_cleaning": survivors_80,
            "empty_share_threshold_table_before_cleaning": surv_table,
            "per_trajectory_empty_share_p10_median_p90": [round(sorted(survivors_by_share)[len(survivors_by_share) * q // 10], 3) for q in (1, 5, 9)],
            "final_submit_step_with_text": {"steps": final_total, "with_text": final_with_text},
        },
    }
    d0["D0_pass"] = bool(d0["aligned_ge_534"] and d0["thought_share_ge_80"])
    out = RT.ANALYSIS / "d0_report.json"
    out.write_text(json.dumps({"align": json.loads((RT.ANALYSIS / "d0_align_report.json").read_text()), "d0": d0}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(d0, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
