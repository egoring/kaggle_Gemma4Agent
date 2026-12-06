#!/usr/bin/env python3
"""d1_summary.py — LoRA v5 stage 1: the numbers of kanban t_5400271f items 4-5 (stop criteria, report numbers 6, D1) in one readable output.
Reads analysis/lora_v5/build_report.json (kit_build.py) and RE-CHECKS the shipped dataset files (data/lora_v5_ds/think8k_{train,valid}.jsonl and the instance lists) without using the
build's bookkeeping: mask runs, `__public_sft`, contamination (instances, repos, ids and PR numbers in all window text).
Run: .venv_h0211/bin/python src/lora_v5/d1_summary.py > analysis/lora_v5/d1_report.txt
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_build as K  # noqa: E402

ROOT = K.ROOT
REP = json.loads((ROOT / "analysis/lora_v5/build_report.json").read_text())
DS = ROOT / "data" / "lora_v5_ds"


def p(*a):
    print(*a)


def j(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def main() -> int:
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(K.TOK_PATH))
    tr = [json.loads(l) for l in open(DS / "think8k_train.jsonl", encoding="utf-8")]
    va = [json.loads(l) for l in open(DS / "think8k_valid.jsonl", encoding="utf-8")]
    teacher = [w for w in tr if "steps" in w]
    native = [w for w in tr if "turn" in w]
    p("== files (data/lora_v5_ds, shipped dataset) ==")
    p(f"train windows {len(tr)} = teacher {len(teacher)} + native {len(native)} (unique {len({json.dumps(w, sort_keys=True) for w in native})} x2); valid windows {len(va)}")
    p("train sha256", K.sha256_file(DS / "think8k_train.jsonl"), "| valid sha256", K.sha256_file(DS / "think8k_valid.jsonl"), "| manifest sha256", K.sha256_file(DS / "manifest.json"))
    ids, nums = K.valset_keys()
    # ---------------------------------------------------------------- stop criteria (item 7)
    ep, fu, cov, tp, tr_steps = REP["episodes"], REP["funnel"], REP["coverage"], REP["tpu_estimate"], REP["trained_teacher_steps"]
    p("\n== item 7: stop criteria (fixed in the card before the numbers) ==")
    p(f"trained teacher steps {cov['trained_units']} (trainable {cov['trainable_units']}, one could not fit) >= 13,171: {cov['trained_units'] >= 13171}  [before cleaning 14,634; 90% = 13,171]")
    p(f"episodes without any trained step: {REP['stop_criteria']['episodes_without_trained_step']} (min trained steps per episode {tr_steps['per_episode_min']})")
    p(f"TPU time estimate {tp['total_hours_conservative_0.75']} h (conservative) <= 7.5 h: {tp['total_hours_conservative_0.75'] <= 7.5}")
    p("=> any stop criterion hit:", REP["stop_criteria"]["any_stop"])
    # ---------------------------------------------------------------- item 6
    p("\n== item 6: numbers after cleaning ==")
    p("episodes", j(ep))
    p("funnel", j(fu))
    p("trained teacher steps by tool (trainable / actually in a window):", j(cov["per_tool"]))
    p("thought length, trained steps: chars", j(tr_steps["thought_chars"]), "tokens", j(tr_steps["thought_tokens"]))
    p("  first step (k=0):", j(tr_steps["first_step"]))
    p("  later steps:", j(tr_steps["later_steps"]))
    p("trained steps per episode: min", tr_steps["per_episode_min"], "median", tr_steps["per_episode_median"], "max", tr_steps["per_episode_max"])
    w = REP["windows"]
    p(f"windows: teacher {w['teacher']}, native {w['native_unique']} x {w['native_repeat']}, per epoch {w['per_epoch']}, valid {w['valid']}; teacher header tokens p50 {w['teacher_header_tokens_p50']} max {w['teacher_header_tokens_max']}")
    p("teacher window tokens", j(w["teacher_stats"]))
    p("TPU estimate", j(tp))
    p("\n== item 4: cleaning rules, steps affected ==")
    for k, v in REP["cleaning"].items():
        p(" ", k, j(v))
    p("  wrapper removal (calls)", j(REP["wrapper_removal"]))
    # ---------------------------------------------------------------- D1, re-checked on the shipped files
    p("\n== D1 re-checked on the shipped files ==")
    chk = K.check_window_lines(teacher, sorted(json.loads(l)["root"] for l in open(K.RESTORED, encoding="utf-8")))
    p("teacher windows, file-level checks:", j(chk))
    st = K.window_stats(teacher, tok)
    p("teacher windows, token-level:", j(st))
    p(f"loss-1 runs {st['loss1_runs']} == trained turns in the file {chk['trained_turns']} == trained steps in windows {cov['trained_units']}: {st['loss1_runs'] == chk['trained_turns'] == cov['trained_units']}")
    p("mask invariant (build audit):", j(REP["mask_invariants"]))
    p("  = steps without thought / CJK / emptied / error observation: loss tokens", j(REP["mask_invariants"]["loss_tokens_in_untrained_categories"]), "-> all 0:",
      all(v == 0 for v in REP["mask_invariants"]["loss_tokens_in_untrained_categories"].values()))
    all_text = (DS / "think8k_train.jsonl").read_text(encoding="utf-8") + (DS / "think8k_valid.jsonl").read_text(encoding="utf-8")
    p(f"`__public_sft` occurrences in the whole shipped dataset text: {all_text.count('__public_sft')}")
    ratio = cov["trained_ratio"]
    p(f"trained ratio (denominator = steps that keep a thought, not an error observation, not CJK): {cov['trained_units']}/{cov['trainable_units']} = {100 * ratio:.3f}% >= 99%: {ratio >= 0.99}")
    p(f"  (if the {fu['of_which_error_observation']} error-observation steps with text were also counted in the denominator: {cov['trained_units']}/{fu['text_survives']} = {100 * REP['trained_ratio_incl_error_observation_steps_in_denominator']:.3f}%)")
    p("budget lines:", j(REP["budget_note"]))
    # ---------------------------------------------------------------- contamination, from the shipped files and the instance lists
    p("\n== contamination (AGENTS 1-5), recomputed from the shipped files ==")
    t_rows = [ln.split("\t") for ln in (ROOT / "analysis/lora_v5/instances_train.txt").read_text().splitlines() if ln.strip()]       # uid, B, repo, n_calls, tree, trained, windows
    t_inst, t_repos = {r[0] for r in t_rows}, {r[2].lower() for r in t_rows}
    n_tr = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_train.txt").read_text().splitlines() if ln.strip()]
    n_va = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_valid.txt").read_text().splitlines() if ln.strip()]
    n_inst = {r[0].split("#")[0] for r in n_tr + n_va}
    n_repos = {r[1].lower() for r in n_tr}
    n_val_repos = {r[1].lower() for r in n_va}
    ev_repos = {ln.split("\t")[2].lower() for ln in (ROOT / "analysis/lora_v3_kit/instances_eval.txt").read_text().splitlines() if ln.strip()}
    p(f"teacher instances {len(t_inst)} (repos {len(t_repos)}); native instances {len(n_inst)} (train repos {len(n_repos)}, validation repos {len(n_val_repos)}); eval-50 repos {len(ev_repos)}; valset ids V4|V2|V3b {len(ids)}")
    rows = [
        ("teacher instances  & valset ids (V4|V2|V3b)", sorted(t_inst & ids)),
        ("native instances   & valset ids (V4|V2|V3b)", sorted(n_inst & ids)),
        ("teacher repos that are a contest repo or a fork of one (fastapi/rich/requests/httpx by owner/name or name)", sorted(r for r in t_repos if K.contest_repo_hit(r))),
        ("native repos that are a contest repo or a fork of one", sorted(r for r in n_repos | n_val_repos if K.contest_repo_hit(r))),
        ("teacher repos      & eval-50 repos", sorted(t_repos & ev_repos)),
        ("native repos       & eval-50 repos", sorted((n_repos | n_val_repos) & ev_repos)),
        ("teacher repos      & native validation repos", sorted(t_repos & n_val_repos)),
        ("teacher instances  & native validation instances", sorted(t_inst & {r[0].split("#")[0] for r in n_va})),
        ("native train repos & native validation repos", sorted(n_repos & n_val_repos)),
    ]
    hits = []
    for name, lines in (("train", tr), ("valid", va)):
        for w_ in lines:
            h = K.text_hits("".join(t for t, _ in w_["segments"]), ids, nums)
            if h:
                hits.append((name, w_["instance_id"], h[:2]))
    rows.append(("windows whose text contains a valset id or a valset PR/issue number of a contest repo (all text of the shipped train+valid files)", hits))
    total = 0
    for name, v in rows:
        p(f"  overlap {len(v)}  <- {name}" + (f"  {v[:5]}" if v else ""))
        total += len(v)
    p(f"  TOTAL overlaps {total}  (windows scanned {len(tr) + len(va)}, valset ids {len(ids)})")
    # information only: mentions of contest repos' PR/issue URLs of ANY number, and repo names that merely contain a contest name
    urls = Counter(m.group(0).lower() for m in re.finditer(r"github\.com/(?:tiangolo|fastapi|textualize|willmcgugan|psf|kennethreitz|encode)/(?:fastapi|rich|requests|httpx)/(?:pull|issues)/\d+", all_text, re.I))
    p(f"  info: contest-repo PR/issue URLs of any number in the shipped text: {sum(urls.values())} mentions of {len(urls)} URLs; those with a valset number: 0 (see row above)")
    p("  info: teacher repos whose name merely contains a contest name (third-party libraries, not forks):", j(REP["contamination"]["info_only_episodes_of_those_repos"]))
    both = sorted(t_inst & {r[0].split("#")[0] for r in n_tr})
    p(f"  info: {len(both)} tasks appear in the teacher set AND the native TRAIN set (same task, two different solvers; both are training data; none is a native validation task): e.g. {both[:3]}")
    p("  build-time contamination (kit_build.py) total_overlaps:", REP["contamination"]["total_overlaps"])
    ok = (total == 0 and REP["contamination"]["total_overlaps"] == 0 and all_text.count("__public_sft") == 0 and st["loss1_runs"] == cov["trained_units"] and not REP["stop_criteria"]["any_stop"]
          and ratio >= 0.99)
    p("\n== D1 verdict ==", "ALL PASS" if ok and all(REP["d1"].values()) else "NOT ALL PASS", j(REP["d1"]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
