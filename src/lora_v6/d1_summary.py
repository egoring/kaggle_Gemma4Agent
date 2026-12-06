#!/usr/bin/env python3
"""d1_summary.py — LoRA v6 data build (kanban t_48660de7, rule "나" of the user decision 2026-11-24 00:06): the D1' numbers in one readable output.
Reads analysis/lora_v6/build_report.json (kit_build.py) and RE-CHECKS the shipped dataset files (data/lora_v6_ds/think8k_{train,valid}.jsonl and the instance lists) WITHOUT using
the build's bookkeeping: loss-1 runs and their tool, the file each trained edit_file call targets (read from the call text, classified with an independent reader of the source
parquet's `model_patch`), the user budget line of every teacher window, windows without a loss token, `__public_sft`, contamination (instances, repos, ids and PR numbers in all window text),
the teacher's share of the loss-1 tokens. The first build (discarded; its train file is kept outside git) can be given with --old-train to count what the rule dropped.
The two items that cannot be judged here (two builds with equal sha, tests + mutants) are printed as "outside" and are added to the card by the caller.
Run: .venv_h0211/bin/python src/lora_v6/d1_summary.py [--old-train PATH] > analysis/lora_v6/d1_report.txt
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as stat
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_build as K  # noqa: E402

ROOT = K.ROOT
REP = json.loads((ROOT / "analysis/lora_v6/build_report.json").read_text())
DS = ROOT / "data" / "lora_v6_ds"
CALL_RE = re.compile(r"^<\|tool_call>call:(\w+)")
HEAD_FP_RE = re.compile(r'^<\|tool_call>call:\w+\{filepath:<\|"\|>(.*?)<\|"\|>', re.S)                 # keys are sorted: edit_file / read_file start with filepath
TAIL_FP_RE = re.compile(r',filepath:<\|"\|>(.*?)<\|"\|>\}<tool_call\|>$', re.S)                          # write_file: content comes first, filepath last
EDIT_RE = re.compile(r'^<\|tool_call>call:edit_file\{filepath:<\|"\|>(.*?)<\|"\|>,new_string:<\|"\|>(.*?)<\|"\|>,old_string:<\|"\|>(.*?)<\|"\|>\}<tool_call\|>$', re.S)
ALLOW = re.compile(r"- Tool calls allowance: (\d+) calls")
OLD_TRAIN_SHA = "01e0b26645d0f57cfc124953cf3864637eaa6981da4e812e60d5ab72a87465a4"        # the discarded first build (before the selection rule was corrected)
DEFAULT_OLD = Path("~/.hermes/profiles/coder-bot/cache/scratch/v6_old/think8k_train.jsonl")


def p(*a):
    print(*a)


def j(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------- an independent reader of `model_patch` (regex on `a/P b/P` blocks, not kit_build.patch_files)
def read_patch(patch: str, root: str) -> dict[str, tuple[str, set[str]]]:
    """{normalized path: (status, set of added lines rstripped)}; status new / deleted / renamed (header with a != b is not read: counted under key `\\0unread`) / modified."""
    out: dict[str, tuple[str, set[str]]] = {}
    for blk in re.split(r"(?m)^diff --git ", patch or "")[1:]:
        head, _, rest = blk.partition("\n")
        m = re.match(r"a/(.+?) b/\1$", head)
        if not m:
            out.setdefault("\0unread", ("unread", set()))
            continue
        pre = re.split(r"(?m)^@@", rest, maxsplit=1)[0]
        status = "new" if re.search(r"(?m)^new file mode", pre) else "deleted" if re.search(r"(?m)^deleted file mode", pre) else "renamed" if re.search(r"(?m)^rename (from|to) ", pre) else "modified"
        added = {ln[1:].rstrip() for ln in rest.split("\n") if ln.startswith("+") and not ln.startswith("+++")}
        out[K.norm_path(m[1], root)] = (status, added)
    return out


def call_facts(t: str) -> tuple[str, str | None]:
    """(tool name, filepath or None) of a rendered call segment."""
    name = CALL_RE.match(t).group(1)
    m = (TAIL_FP_RE.search(t) if name == "write_file" else HEAD_FP_RE.match(t))
    return name, (m.group(1) if m else None)


def loss1_calls(lines: list[dict]) -> list[tuple[str, str]]:
    """(instance id, rendered call text) of every loss-1 call segment of the teacher windows."""
    out = []
    for w in lines:
        if "steps" not in w:
            continue
        for t, f in w["segments"]:
            if f and CALL_RE.match(t):
                out.append((w["instance_id"], t))
    return out


def classify(calls: list[tuple[str, str]], rec: dict, pat: dict) -> list[dict]:
    rows = []
    for inst, t in calls:
        name, fp = call_facts(t)
        root = rec[inst][1]
        q = K.norm_path(fp, root) if isinstance(fp, str) else None
        st_added = pat[inst].get(q) if q is not None else None
        rows.append({"inst": inst, "tool": name, "q": q, "status": st_added[0] if st_added else None, "kind": K.path_kind(q) if q is not None and name in K.SELECT_TOOLS else None, "text": t})
    return rows


def table(rows: list[dict]) -> dict[str, int]:
    return {f"{r_[0]}|{r_[1]}|{r_[2]}": n for r_, n in sorted(Counter((r["tool"], r["status"], r["kind"]) for r in rows).items(), key=str)}


def survival(rows: list[dict], pat: dict) -> dict[str, int]:
    """REPORT ONLY: for each edit_file step on an existing file, do the lines it ADDED (non-blank lines of new_string that old_string does not have) stay in the final patch?"""
    c: Counter = Counter()
    for r in rows:
        if r["tool"] != "edit_file":
            continue
        m = EDIT_RE.match(r["text"])
        if not m:
            c["unparsed"] += 1
            continue
        new, old = m.group(2), m.group(3)
        old_lines = {ln.rstrip() for ln in old.split("\n")}
        add = [ln.rstrip() for ln in new.split("\n") if ln.strip() and ln.rstrip() not in old_lines]
        plus = pat[r["inst"]][r["q"]][1]
        if not add:
            c["deletion_only"] += 1
        else:
            kept = sum(1 for ln in add if ln in plus)
            c["all_kept" if kept == len(add) else "some_kept" if kept else "none_kept"] += 1
    c["total"] = sum(v for k, v in c.items() if k != "unparsed" and k != "total")
    return dict(c)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-train", type=Path, default=DEFAULT_OLD, help="the discarded first v6 train file (sha 01e0b266...); skipped if missing")
    a = ap.parse_args()
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(K.TOK_PATH))
    tr = [json.loads(l) for l in open(DS / "think8k_train.jsonl", encoding="utf-8")]
    va = [json.loads(l) for l in open(DS / "think8k_valid.jsonl", encoding="utf-8")]
    teacher = [w for w in tr if "steps" in w]
    native = [w for w in tr if "turn" in w]
    p("== files (data/lora_v6_ds, shipped dataset; not uploaded) ==")
    p(f"train windows {len(tr)} = teacher {len(teacher)} + native {len(native)} (unique {len({json.dumps(w, sort_keys=True) for w in native})} x2); valid windows {len(va)}")
    p("train sha256", K.sha256_file(DS / "think8k_train.jsonl"), "| valid sha256", K.sha256_file(DS / "think8k_valid.jsonl"), "| manifest sha256", K.sha256_file(DS / "manifest.json"))
    p("kit_build.py sha256", K.sha256_file(HERE / "kit_build.py"), "(build_report input:", REP["inputs"]["kit_build_py_sha256"] + ")")
    ids, nums = K.valset_keys()
    ep, fu, cov, tp, ts = REP["episodes"], REP["funnel"], REP["coverage"], REP["tpu_estimate"], REP["trained_teacher_steps"]
    sel = REP["selection"]

    # ---------------------------------------------------------------- the patch-file match
    p("\n== step selection: rule \"나\" (user decision 2026-11-24 00:06) ==")
    p("rule:", sel["rule"])
    p("source:", sel["model_patch_source"])
    p(f"patch headers read {sel['patch_headers']} (unparsed {sel['patch_headers_unparsed']}); patch files {sel['patch_files']} {j(sel['patch_file_status'])}; episodes with an empty model_patch {sel['episodes_with_empty_model_patch']}")
    p("edit_file / write_file calls vs the file list:", j(sel["calls"]))
    p(f"patch files hit by >= 1 edit/write call: {sel['patch_files_hit_by_an_edit_or_write_call']} of {sel['patch_files']}; without such a call (changed some other way): "
      f"{sel['patch_files_without_an_edit_or_write_call']} files in {sel['episodes_with_such_a_patch_file']} episodes")
    p("calls NOT in the patch whose file NAME is in the patch (path-rule suspects):", j(sel["near_miss_calls_not_in_patch_but_file_name_in_patch"]))
    p(f"steps selected by the path rule (before the thought / error filters): {sel['selected_steps']} (first v6 rule: {sel['first_v6_rule_selected_steps']}); "
      "selected steps by tool and what became of them:", j(sel["selected_steps_by_tool_and_category"]))
    p("episodes with zero trained steps:", sel["episodes_with_zero_trained_steps"], REP["stop_criteria"]["episodes_without_trained_step_ids"])
    p("what rule \"나\" dropped from the first v6 rule, by tool|patch status|path kind|category (build bookkeeping):", j(sel["dropped_vs_first_v6_rule_by_tool_status_kind_and_category"]))
    p("  of which would have been trained (category not_selected = a thought survives, no error):", sel["dropped_vs_first_v6_rule_trainable_total"])

    # ---------------------------------------------------------------- independent classification of the shipped loss-1 calls
    p("\n== trained steps classified from the SHIPPED file (call text -> file -> independent patch reader) ==")
    recs = {}
    for ln in open(K.RESTORED, encoding="utf-8"):
        r = json.loads(ln)
        recs[r["instance"]] = (r["id"], r["root"])
    patches = K.load_model_patches({v[0] for v in recs.values()})
    pat = {inst: read_patch(patches[tid], root) for inst, (tid, root) in recs.items()}
    agree = bad = 0
    for inst, (tid, root) in recs.items():                                     # the independent reader and kit_build.patch_files must read the same files and statuses
        mine = {q: s for q, (s, _a) in pat[inst].items() if q != "\0unread"}
        theirs = {q: s for q, s in K.patch_files(patches[tid], root)["files"].items() if s in ("new", "modified", "deleted")}
        mine_cmp = {q: s for q, s in mine.items() if s in ("new", "modified", "deleted")}
        agree += mine_cmp == theirs
        bad += mine_cmp != theirs
    p(f"independent patch reader vs kit_build.patch_files on all {len(recs)} patches (new/modified/deleted files and their status): same {agree}, different {bad}")
    rows = classify(loss1_calls(teacher), recs, pat)
    p(f"loss-1 calls in the shipped teacher windows: {len(rows)}; by (tool | patch status | path kind): {j(table(rows))}")
    n_write = sum(1 for r in rows if r["tool"] == "write_file")
    n_submit = sum(1 for r in rows if r["tool"] == "submit_patch")
    n_testp = sum(1 for r in rows if r["tool"] in K.SELECT_TOOLS and r["kind"] == "test_path")
    n_top = sum(1 for r in rows if r["tool"] in K.SELECT_TOOLS and r["kind"] == "top_level_file")
    n_notmod = sum(1 for r in rows if r["tool"] in K.SELECT_TOOLS and r["status"] != "modified")
    n_other_tool = sum(1 for r in rows if r["tool"] not in K.ALLOWED_TRAINED_TOOLS)
    p(f"  write_file {n_write} | submit_patch {n_submit} | edit/write on a test path {n_testp} | edit/write on a top-level file {n_top} | edit/write on a file whose patch status is not modified {n_notmod} | any tool but edit_file {n_other_tool}")
    per_inst = Counter(r["inst"] for r in rows)
    rows_per_traj = [per_inst.get(i, 0) for i in recs]
    p(f"  per trajectory over all {len(recs)} (0 counted): min {min(rows_per_traj)} median {stat.median(rows_per_traj)} max {max(rows_per_traj)}; trajectories with >= 1 trained step {sum(1 for n in rows_per_traj if n)}")
    p("  REPORT ONLY: do the lines a trained edit ADDED stay in the final patch? (added = non-blank new_string lines that old_string lacks; kept = same line among the patch's + lines)", j(survival(rows, pat)))

    # ---------------------------------------------------------------- against the discarded first build
    p("\n== against the discarded first v6 build (train sha 01e0b266..., before the selection rule was corrected) ==")
    if a.old_train.exists():
        old_sha = K.sha256_file(a.old_train)
        p("old train file", a.old_train, "sha256", old_sha, "(expected", OLD_TRAIN_SHA + ")", "MATCH" if old_sha == OLD_TRAIN_SHA else "DIFFERENT FILE")
        old_lines = [json.loads(l) for l in open(a.old_train, encoding="utf-8")]
        old_t = [w for w in old_lines if "steps" in w]
        old_calls = loss1_calls(old_t)
        old_rows = classify(old_calls, recs, pat)
        p(f"old: teacher windows {len(old_t)}, loss-1 calls {len(old_calls)} by (tool | patch status | path kind): {j(table(old_rows))}")
        cnt_old, cnt_new = Counter(old_calls), Counter(loss1_calls(teacher))
        kept = cnt_old & cnt_new
        drop = cnt_old - cnt_new
        added = cnt_new - cnt_old
        p(f"new trained calls also trained in the old build: {sum(kept.values())}; trained only in the new build: {sum(added.values())}; trained only in the old build (dropped): {sum(drop.values())}")
        dropped_rows = classify(list(drop.elements()), recs, pat)
        p("  dropped, by (tool | patch status | path kind):", j(table(dropped_rows)))
        p(f"  dropped: {sum(1 for r in dropped_rows if r['tool'] == 'write_file')} write_file, {sum(1 for r in dropped_rows if r['tool'] == 'submit_patch')} submit_patch, "
          f"{sum(1 for r in dropped_rows if r['tool'] == 'edit_file')} edit_file")
        p("  survival of the old build's edit_file steps on existing files incl. test/top-level (REPORT ONLY):", j(survival([r for r in old_rows if r["status"] == "modified"], pat)))
        p("  same, restricted to the steps of the reviewer's 714 (edit_file on a modified file that is not a test path = nested 672 + top-level 42; reviewer counted 660 all / 30 some / 12 none / 12 deletion-only):",
          j(survival([r for r in old_rows if r["tool"] == "edit_file" and r["status"] == "modified" and r["kind"] in ("other_nested", "top_level_file")], pat)))
        old_native = [w for w in old_lines if "turn" in w]
        p(f"  old windows: teacher {len(old_t)} (new {len(teacher)}), native {len(old_native)} (new {len(native)}), per epoch {len(old_lines)} (new {len(tr)})")
    else:
        p("old train file not found:", a.old_train)

    # ---------------------------------------------------------------- loss-1 turns of the shipped teacher windows, counted independently
    p("\n== D1' recount on the shipped teacher windows (independent of the build's bookkeeping) ==")
    by_tool: Counter = Counter()
    n_turn = n_windows_without_loss = n_allow28 = n_allow_other = 0
    odd = 0
    for w in teacher:
        segs = w["segments"]
        vals = ALLOW.findall(segs[0][0])
        if vals == ["28"]:
            n_allow28 += 1
        else:
            n_allow_other += 1
        loss = [(t, f) for t, f in segs if f]
        n_windows_without_loss += not loss
        for t, f in segs:
            m_call = CALL_RE.match(t) if f else None
            if m_call:
                by_tool[m_call.group(1)] += 1
        n_turn += sum(1 for t, f in segs if f and t.startswith("<|channel>thought\n"))
        odd += sum(1 for t, f in segs if f and not (t.startswith("<|channel>thought\n") or CALL_RE.match(t) or t == K.STOP))
    p(f"teacher windows {len(teacher)}: loss-1 turns {n_turn}; by the tool of the call {j(dict(by_tool))}; run_command {by_tool.get('run_command', 0)}, read_file {by_tool.get('read_file', 0)}; loss-1 pieces of another shape {odd}")
    p(f"teacher windows whose first user line says exactly `Tool calls allowance: 28 calls` (once): {n_allow28}/{len(teacher)} = {100 * n_allow28 / len(teacher):.2f}%  (other {n_allow_other})")
    p(f"  native train windows: {j({','.join(k): v for k, v in Counter(tuple(ALLOW.findall(w['segments'][0][0])) for w in native).items()})} (empty = the first user message is not in that window); "
      f"valid {j({','.join(k): v for k, v in Counter(tuple(ALLOW.findall(w['segments'][0][0])) for w in va).items()})}")
    p(f"teacher windows without any loss-1 token (segment level): {n_windows_without_loss}")
    chk = K.check_window_lines(teacher, sorted(json.loads(l)["root"] for l in open(K.RESTORED, encoding="utf-8")))
    p("teacher windows, file-level checks (kit_build.check_window_lines):", j(chk))
    stt = K.window_stats(teacher, tok)
    stn = K.window_stats(native, tok)                                           # `native` = every native window of the train file = BOTH copies
    share = stt["loss1_tokens"] / (stt["loss1_tokens"] + stn["loss1_tokens"])
    p("native windows (both copies in the train file), token-level (the loss-1 run shape differs from the teacher's, so the run-shape counter is not meaningful here):", j(stn))
    p("teacher windows, token-level:", j(stt))
    p(f"loss-1 tokens per epoch: teacher {stt['loss1_tokens']} | native {stn['loss1_tokens']} (= {stn['loss1_tokens'] // K.NATIVE_REPEAT} x {K.NATIVE_REPEAT} copies) | teacher share {100 * share:.2f}%  (build_report: {100 * REP['windows']['teacher_loss_share']:.2f}%)")
    p(f"loss-1 runs {stt['loss1_runs']} == trained turns in the file {chk['trained_turns']} == turns by thought head {n_turn} == trained steps in windows {cov['trained_units']}: "
      f"{stt['loss1_runs'] == chk['trained_turns'] == n_turn == cov['trained_units']}")
    p("mask invariant (build audit):", j(REP["mask_invariants"]))
    all_text = (DS / "think8k_train.jsonl").read_text(encoding="utf-8") + (DS / "think8k_valid.jsonl").read_text(encoding="utf-8")
    pub = all_text.count("__public_sft")
    p(f"`__public_sft` occurrences in the whole shipped dataset text: {pub}")
    ratio = cov["trained_ratio"]
    p(f"trained ratio of the trainable steps: {cov['trained_units']}/{cov['trainable_units']} = {100 * ratio:.3f}%  (skipped: {REP['coverage']['skipped_trainable_steps']})")

    # ---------------------------------------------------------------- numbers asked for in the card
    p("\n== numbers (card item 4 / 5) ==")
    p("episodes", j(ep))
    p("funnel", j(fu))
    p("trained teacher steps by tool:", j(ts["by_tool"]), "| total", ts["total"], "(trainable", ts["trainable_before_window_fit"], ")")
    p("  per trajectory (all 593 rendered; 0 counted): min", ts["per_episode_min"], "median", ts["per_episode_median"], "max", ts["per_episode_max"])
    p("  per trajectory by tool:", j(ts["per_episode_by_tool"]))
    p("  by tool and the patch file's status:", j(ts["by_tool_and_patch_file_status"]))
    p("  by tool, the patch file's status and path kind:", j(ts["by_tool_patch_status_and_path_kind"]))
    p("thought length of the trained steps: chars", j(ts["thought_chars"]), "| tokens (gemma tokenizer)", j(ts["thought_tokens"]))
    w = REP["windows"]
    p(f"windows per epoch: teacher {w['teacher']}, native {w['native_unique']} x {w['native_repeat']} = {w['native_unique'] * w['native_repeat']}, total {w['per_epoch']}, valid {w['valid']}; teacher header tokens p50 {w['teacher_header_tokens_p50']} max {w['teacher_header_tokens_max']}")
    p("TPU estimate", j(tp))
    p("budget note", j(REP["budget_note"]))
    p("cleaning (v5 rules, unchanged)", j(REP["cleaning"]))

    # ---------------------------------------------------------------- contamination, from the shipped files and the instance lists (same check as v5)
    p("\n== contamination (AGENTS 1-5), recomputed from the shipped files (the v5 check, unchanged) ==")
    t_rows = [ln.split("\t") for ln in (ROOT / "analysis/lora_v6/instances_train.txt").read_text().splitlines() if ln.strip()]       # uid, B, repo, n_calls, tree, trained, windows
    t_inst, t_repos = {r[0] for r in t_rows}, {r[2].lower() for r in t_rows}
    n_tr = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_train.txt").read_text().splitlines() if ln.strip()]
    n_va = [ln.split("\t") for ln in (ROOT / "analysis/lora_v4/instances_valid.txt").read_text().splitlines() if ln.strip()]
    n_inst = {r[0].split("#")[0] for r in n_tr + n_va}
    n_repos = {r[1].lower() for r in n_tr}
    n_val_repos = {r[1].lower() for r in n_va}
    ev_repos = {ln.split("\t")[2].lower() for ln in (ROOT / "analysis/lora_v3_kit/instances_eval.txt").read_text().splitlines() if ln.strip()}
    p(f"teacher instances {len(t_inst)} (repos {len(t_repos)}); native instances {len(n_inst)} (train repos {len(n_repos)}, validation repos {len(n_val_repos)}); eval-50 repos {len(ev_repos)}; valset ids V4|V2|V3b {len(ids)}")
    rows_c = [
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
    rows_c.append(("windows whose text contains a valset id or a valset PR/issue number of a contest repo (all text of the shipped train+valid files)", hits))
    total = 0
    for name, v in rows_c:
        p(f"  overlap {len(v)}  <- {name}" + (f"  {v[:5]}" if v else ""))
        total += len(v)
    p(f"  TOTAL overlaps {total}  (windows scanned {len(tr) + len(va)}, valset ids {len(ids)})")
    urls = Counter(m.group(0).lower() for m in re.finditer(r"github\.com/(?:tiangolo|fastapi|textualize|willmcgugan|psf|kennethreitz|encode)/(?:fastapi|rich|requests|httpx)/(?:pull|issues)/\d+", all_text, re.I))
    p(f"  info: contest-repo PR/issue URLs of any number in the shipped text: {sum(urls.values())} mentions of {len(urls)} URLs; those with a valset number: 0 (see row above)")
    p("  info: teacher repos whose name merely contains a contest name (third-party libraries, not forks):", j(REP["contamination"]["info_only_episodes_of_those_repos"]))
    p("  build-time contamination (kit_build.py) total_overlaps:", REP["contamination"]["total_overlaps"])

    # ---------------------------------------------------------------- D1' verdict
    p("\n== D1' (card t_48660de7; thresholds set by the user decision of 2026-11-24 00:06 before these numbers were seen) ==")
    lo, hi = K.TRAINED_STEPS_RANGE
    n_tr_steps = len(rows)
    items = [
        (f"D1'-n trained teacher steps in [{lo}, {hi}] (672 +-1%; outside = implementation mismatch -> stop)", f"{n_tr_steps} (build {cov['trained_units']})", lo <= n_tr_steps <= hi and lo <= cov["trained_units"] <= hi and n_tr_steps == cov["trained_units"]),
        (f"D1'-s teacher share of loss-1 tokens >= {100 * K.MIN_TEACHER_LOSS_SHARE:.0f}%", f"{100 * share:.2f}%", share >= K.MIN_TEACHER_LOSS_SHARE),
        ("trained steps that are run_command / read_file = 0", by_tool.get("run_command", 0) + by_tool.get("read_file", 0), by_tool.get("run_command", 0) + by_tool.get("read_file", 0) == 0 and set(by_tool) <= set(K.ALLOWED_TRAINED_TOOLS)),
        ("trained write_file = 0", n_write, n_write == 0 and by_tool.get("write_file", 0) == 0),
        ("trained submit_patch = 0", n_submit, n_submit == 0 and by_tool.get("submit_patch", 0) == 0),
        ("trained edit/write on a test path = 0", n_testp, n_testp == 0),
        ("trained edit/write on a top-level file = 0", n_top, n_top == 0),
        ("trained edit/write on a file that is not `modified` in the final patch = 0", n_notmod, n_notmod == 0),
        ("teacher windows with the budget line 28 = 100%", f"{n_allow28}/{len(teacher)}", n_allow28 == len(teacher) and n_allow_other == 0),
        ("contamination 0 (v5 check)", total, total == 0 and REP["contamination"]["total_overlaps"] == 0),
        ("`__public_sft` 0", pub, pub == 0),
        ("TPU estimate <= 6.5 h (conservative 0.75 h overhead)", tp["total_hours_conservative_0.75"], tp["total_hours_conservative_0.75"] <= K.MAX_TPU_HOURS),
        ("teacher windows without a loss-1 token = 0 (design change 3)", n_windows_without_loss + stt["windows_without_loss_tokens"], n_windows_without_loss == 0 and stt["windows_without_loss_tokens"] == 0),
        ("mask invariant (loss only on the thought+call+stop run of a trained step)", stt["loss1_runs_not_exactly_one_thought_call_turn"], REP["d1"]["mask_invariant_ok"] and stt["loss1_runs"] == cov["trained_units"]),
    ]
    ok = True
    for name, val, good in items:
        p(f"  [{'PASS' if good else 'FAIL'}] {name}: {val}")
        ok &= bool(good)
    p("  [outside this script] two builds with equal sha; tests + mutants (see the card / docs)")
    p("== D1' verdict (this script's items) ==", "ALL PASS" if ok else "NOT ALL PASS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
