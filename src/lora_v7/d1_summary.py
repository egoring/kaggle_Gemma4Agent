#!/usr/bin/env python3
"""d1_summary.py — LoRA v7 data build D1^7 (kanban t_1a5485f5): the D1^7 numbers in one readable output, RE-COUNTED from the shipped dataset files
(data/lora_v7_ds/think8k_{train,valid}.jsonl), tokenized the way the trainer does (each segment encoded alone, add_special_tokens=False), WITHOUT the build's bookkeeping:
  - layout of the train file (teacher x3, native x1), shas
  - every loss-1 run: is it exactly the edit_file argument region? (7 tokens before it decode to `<|tool_call>call:edit_file{`, it decodes to `filepath:...}`, the next two tokens decode to
    `<tool_call|>` `<|tool_response>`), loss-1 tokens outside such runs, loss-1 tokens inside thought blocks / on the call head (tool name) / on the closing token / on the turn end (state machine)
  - per-step argument loss tokens (median, mean, min, max), teacher / native loss tokens, teacher share (teacher x3 / all)
  - against the SHIPPED v6 train file (sha pinned): same windows, same token ids, and the v7 mask == the v6 mask restricted to the argument region of each v6 run
  - the trained call's file read from the call text and classified with an independent reader of the source parquet's `model_patch`
  - 20 random trained steps decoded into analysis/lora_v7/mask_samples.txt (loss-1 text between >>L1 and L1<<)
  - budget line, `__public_sft`, contamination (the v5 check), TPU estimate
The two items that cannot be judged here (two builds with equal sha, mutants) are printed as "outside" and are added to the card by the caller.
Run: .venv_h0211/bin/python src/lora_v7/d1_summary.py > analysis/lora_v7/d1_report.txt
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics as stat
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_build as K  # noqa: E402

ROOT = K.ROOT
REP = json.loads((ROOT / "analysis/lora_v7/build_report.json").read_text())
DS = ROOT / "data" / "lora_v7_ds"
V6_TRAIN = ROOT / "data" / "lora_v6_ds" / "think8k_train.jsonl"
V6_TRAIN_SHA = "482d608d6774356ff4e43a8f807ee2ec5a73d1ad9c50f1cf5abb077a0381938a"          # analysis/lora_v6/twice_build_sha.txt (kit_build.py of commit 77b95d4)
V6_STEPS = ROOT / "analysis/lora_v7/trained_steps_v6.tsv"                                  # written by dump_trained_steps.py with src/lora_v6/kit_build.py
ALLOW = re.compile(r"- Tool calls allowance: (\d+) calls")
ARGS_FP_RE = re.compile(r'^filepath:<\|"\|>(.*?)<\|"\|>,', re.S)                            # keys are sorted: edit_file starts with filepath
SAMPLE_SEED = 20261125
N_SAMPLES = 20


def p(*a):
    print(*a)


def j(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def read_patch(patch: str, root: str) -> dict[str, tuple[str, set[str]]]:
    """An independent reader of `model_patch` (regex on `a/P b/P` blocks, not kit_build.patch_files): {normalized path: (status, added lines)}."""
    out: dict[str, tuple[str, set[str]]] = {}
    for blk in re.split(r"(?m)^diff --git ", patch or "")[1:]:
        head, _, rest = blk.partition("\n")
        m = re.match(r"a/(.+?) b/\1$", head)
        if not m:
            out.setdefault("\0unread", ("unread", set()))
            continue
        pre = re.split(r"(?m)^@@", rest, maxsplit=1)[0]
        status = "new" if re.search(r"(?m)^new file mode", pre) else "deleted" if re.search(r"(?m)^deleted file mode", pre) else "renamed" if re.search(r"(?m)^rename (from|to) ", pre) else "modified"
        out[K.norm_path(m[1], root)] = (status, {ln[1:].rstrip() for ln in rest.split("\n") if ln.startswith("+") and not ln.startswith("+++")})
    return out


def tokenize(lines: list[dict], tok) -> list[tuple[list[int], list[int]]]:
    """(token ids, mask) per window, exactly as the trainer's tokenize_windows (every segment encoded alone)."""
    res = []
    for w in lines:
        ids, mk = [], []
        for text, f in w["segments"]:
            e = tok.encode(text, add_special_tokens=False).ids
            ids += e
            mk += [int(f)] * len(e)
        res.append((ids, mk))
    return res


def runs_of(mask: list[int]) -> list[tuple[int, int]]:
    out, i = [], 1                           # mask[0] is never a target (position p predicts token p+1 with the mask of p+1; token 0 has no prediction)
    while i < len(mask):
        if mask[i] and not mask[i - 1]:
            k = i
            while k < len(mask) and mask[k]:
                k += 1
            out.append((i, k))
            i = k
        else:
            i += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples-out", type=Path, default=ROOT / "analysis/lora_v7/mask_samples.txt")
    a = ap.parse_args()
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(K.TOK_PATH))
    tok_trainer = Tokenizer.from_file(str(ROOT / "data/lora_p1/tok/serve_w4a16_ct/tokenizer.json"))          # the tokenizer file the trainer / check_dataset uses
    sp = {n: tok.token_to_id(n) for n in ("<|channel>", "<channel|>", "<|tool_call>", "<tool_call|>", "<|tool_response>", "<tool_response|>", '<|"|>')}
    head_ids = tok.encode(K.CALL_HEAD, add_special_tokens=False).ids
    open_id = head_ids[-1]
    dec = lambda ids: tok.decode(ids, skip_special_tokens=False)           # noqa: E731
    tr_lines = [json.loads(l) for l in open(DS / "think8k_train.jsonl", encoding="utf-8")]
    va_lines = [json.loads(l) for l in open(DS / "think8k_valid.jsonl", encoding="utf-8")]
    teacher_all = [w for w in tr_lines if "steps" in w]
    native = [w for w in tr_lines if "turn" in w]
    n_t = len(teacher_all) // K.TEACHER_REPEAT
    teacher = teacher_all[:n_t]                                             # ONE copy
    p("== files (data/lora_v7_ds, shipped dataset; not uploaded) ==")
    p(f"train windows {len(tr_lines)} = teacher {len(teacher_all)} ({n_t} x {K.TEACHER_REPEAT} copies) + native {len(native)} (unique {len({json.dumps(w, sort_keys=True) for w in native})}); valid windows {len(va_lines)}")
    p("train sha256", K.sha256_file(DS / "think8k_train.jsonl"), "| valid sha256", K.sha256_file(DS / "think8k_valid.jsonl"), "| manifest sha256", K.sha256_file(DS / "manifest.json"))
    p("kit_build.py sha256", K.sha256_file(HERE / "kit_build.py"), "(build_report input:", REP["inputs"]["kit_build_py_sha256"] + ")")
    man = json.loads((DS / "manifest.json").read_text())
    p("manifest checkpoint_rule:", j(man.get("checkpoint_rule")))
    blocks_same = all(teacher_all[k * n_t:(k + 1) * n_t] == teacher for k in range(K.TEACHER_REPEAT))
    order_ok = all("steps" in w for w in tr_lines[:len(teacher_all)]) and all("turn" in w for w in tr_lines[len(teacher_all):])
    p(f"teacher blocks identical: {blocks_same}; teacher windows (`steps` key) first, native windows (`turn` key) after: {order_ok}")
    ids, nums = K.valset_keys()

    # ---------------------------------------------------------------- token-level recount of the teacher windows (one copy)
    tt = tokenize(teacher, tok)
    tn = tokenize(native, tok)
    p("\n== D1^7-2/3: where the loss-1 tokens are (shipped teacher windows, one copy, re-tokenized per segment like the trainer) ==")
    run_rows = []                    # (window idx, i, j, ok, text, n_tokens)
    n_loss = n_outside = in_thought = on_head = on_close = on_stop = n_runs = 0
    thought_tokens_shown = 0
    forbidden = {v for n, v in sp.items() if n != '<|"|>'}
    for wi, (toks, mask) in enumerate(tt):
        n_loss += sum(mask[1:])
        for i, k in runs_of(mask):
            n_runs += 1
            txt = dec(toks[i:k])
            ok = (i >= len(head_ids) and dec(toks[i - len(head_ids):i]) == K.CALL_HEAD and txt.startswith('filepath:<|"|>') and txt.endswith("}") and k + 1 < len(toks)
                  and dec([toks[k]]) == "<tool_call|>" and dec([toks[k + 1]]) == "<|tool_response>" and not (set(toks[i:k]) & forbidden))
            run_rows.append((wi, i, k, ok, txt, k - i))
            n_outside += 0 if ok else k - i
            s_ = max(q for q in range(0, i) if toks[q] == sp["<|channel>"])          # the thought block right before the run is SHOWN (loss 0)
            c_ = max(q for q in range(s_, i) if toks[q] == sp["<channel|>"])
            assert not any(mask[s_:c_ + 1]), "thought tokens with loss 1"
            thought_tokens_shown += c_ - s_ + 1
        state = None
        for t, m in zip(toks, mask):                 # state machine, independent of the run shapes
            if t == sp["<|channel>"]:
                state = "thought"
            elif t == sp["<|tool_call>"]:
                state = "head"
            if m and state == "thought":
                in_thought += 1
            elif m and state == "head":
                on_head += 1
            if state == "thought" and t == sp["<channel|>"]:
                state = None
            elif state == "head" and t == open_id:
                state = "args"
            elif t == sp["<tool_call|>"]:
                on_close += m
                state = "after_call"
            elif state == "after_call" and t == sp["<|tool_response>"]:
                on_stop += m
                state = None
    arg_tokens = [r[5] for r in run_rows]
    p(f"teacher windows {len(teacher)} (one copy): loss-1 tokens {n_loss}; loss-1 runs {n_runs}; runs that are exactly one edit_file argument region {sum(1 for r in run_rows if r[3])}")
    p(f"  loss-1 tokens OUTSIDE the argument region (tokens of runs failing the shape): {n_outside}   <- D1^7-2 (0 required)")
    p(f"  state machine: loss-1 tokens inside a thought block {in_thought} | on the call head `<|tool_call>call:edit_file{{` (tool name) {on_head} | on the closing `<tool_call|>` {on_close} | on the turn end `<|tool_response>` {on_stop}   <- D1^7-3 (0 required)")
    p(f"  the thought block of each trained step is still in the window and carries loss 0: {len(run_rows)} thought blocks, {thought_tokens_shown} tokens (all mask 0, asserted)")
    p(f"  loss-1 tokens per trained step (= its argument region): median {stat.median(arg_tokens)} mean {stat.mean(arg_tokens):.1f} min {min(arg_tokens)} max {max(arg_tokens)} p10 {sorted(arg_tokens)[len(arg_tokens) // 10]} "
      f"p90 {sorted(arg_tokens)[len(arg_tokens) * 9 // 10]}; steps below 30: {sum(1 for x in arg_tokens if x < 30)}   <- D1^7-5 (median >= 30)")
    n_nat = sum(sum(m[1:]) for _, m in tn)
    teacher_x = n_loss * K.TEACHER_REPEAT
    share = teacher_x / (teacher_x + n_nat)
    p(f"loss-1 tokens per epoch: teacher {n_loss} x {K.TEACHER_REPEAT} = {teacher_x} | native {n_nat} (x 1 copy) | teacher share {100 * share:.2f}%  (build_report: {100 * REP['windows']['teacher_loss_share']:.2f}%)   <- D1^7-4 (>= 25%)")
    trainer_sum = sum(sum(m[1:]) for _, m in tokenize(tr_lines, tok_trainer))
    tr_ok = trainer_sum == teacher_x + n_nat
    p(f"whole train file re-tokenized with the trainer's tokenizer file (serve_w4a16_ct): loss-1 tokens {trainer_sum} (= {teacher_x} + {n_nat}: {tr_ok})")
    p(f"loss-1 runs {n_runs} == trained steps in windows {REP['coverage']['trained_units']} == build window_stats runs {REP['windows']['teacher_stats_one_copy']['loss1_runs']}: "
      f"{n_runs == REP['coverage']['trained_units'] == REP['windows']['teacher_stats_one_copy']['loss1_runs']}")
    p("mask invariant (build audit):", j(REP["mask_invariants"]))

    # ---------------------------------------------------------------- the trained calls, classified from the shipped text
    p("\n== D1^7-1: trained steps classified from the SHIPPED file (args text -> file -> independent patch reader) ==")
    recs = {}
    for ln in open(K.RESTORED, encoding="utf-8"):
        r = json.loads(ln)
        recs[r["instance"]] = (r["id"], r["root"])
    patches = K.load_model_patches({v[0] for v in recs.values()})
    pat = {inst: read_patch(patches[tid], root) for inst, (tid, root) in recs.items()}
    rows = []
    for w in teacher:
        for t, f in w["segments"]:
            if f:
                m = ARGS_FP_RE.match(t)
                q = K.norm_path(m.group(1), recs[w["instance_id"]][1]) if m else None
                stt = pat[w["instance_id"]].get(q) if q is not None else None
                rows.append({"inst": w["instance_id"], "q": q, "status": stt[0] if stt else None, "kind": K.path_kind(q) if q is not None else None})
    tab = {f"edit_file|{s}|{k_}": n for (s, k_), n in sorted(Counter((r["status"], r["kind"]) for r in rows).items(), key=str)}
    p(f"loss-1 argument regions in the shipped teacher windows: {len(rows)}; by (tool | patch status | path kind): {j(tab)}")
    n_bad = sum(1 for r in rows if (r["status"], r["kind"]) != ("modified", "other_nested"))
    p(f"  steps whose file is not (modified, other_nested): {n_bad}")
    per_inst = Counter(r["inst"] for r in rows)
    per_traj = [per_inst.get(i, 0) for i in recs]
    p(f"  per trajectory over all {len(recs)} (0 counted): min {min(per_traj)} median {stat.median(per_traj)} max {max(per_traj)}; trajectories with >= 1 trained step {sum(1 for n in per_traj if n)}")
    step_list = [ln.split("\t")[:2] for ln in (ROOT / "analysis/lora_v7/trained_steps.tsv").read_text().splitlines() if ln.strip()]
    p(f"v7 build's (trajectory, step) list: {len(step_list)} lines; equals the number of loss-1 runs in the file: {len(step_list) == len(run_rows)}; the run's instance id == the list's uid for every run: "
      f"{all(step_list[ri][0] == teacher[r[0]]['instance_id'] for ri, r in enumerate(run_rows))}")

    # ---------------------------------------------------------------- against the shipped v6 file
    p("\n== D1^7-1: against the SHIPPED v6 train file (data/lora_v6_ds, kit_build.py of commit 77b95d4; not modified) ==")
    v6_ok = False
    if V6_TRAIN.exists():
        v6_sha = K.sha256_file(V6_TRAIN)
        p("v6 train file sha256", v6_sha, "MATCH" if v6_sha == V6_TRAIN_SHA else "DIFFERENT FILE (expected " + V6_TRAIN_SHA + ")")
        v6_lines = [json.loads(l) for l in open(V6_TRAIN, encoding="utf-8")]
        v6_teacher = [w for w in v6_lines if "steps" in w]
        v6_native = [w for w in v6_lines if "turn" in w]
        p(f"v6 teacher windows {len(v6_teacher)}; v7 teacher windows one copy {len(teacher)}; same count: {len(v6_teacher) == len(teacher)}")
        same_id = all(a_["instance_id"] == b_["instance_id"] and a_["steps"] == b_["steps"] for a_, b_ in zip(v6_teacher, teacher))
        same_text = all("".join(t for t, _ in a_["segments"]) == "".join(t for t, _ in b_["segments"]) for a_, b_ in zip(v6_teacher, teacher))
        t6 = tokenize(v6_teacher, tok)
        same_tok = all(x[0] == y[0] for x, y in zip(t6, tt))
        n6_runs = mask_eq = 0
        for (tk6, m6), (tk7, m7) in zip(t6, tt):
            exp = [0] * len(m6)
            for i, k in runs_of(m6):                                  # a v6 run = thought + call + stop; its argument region = after the 7-token head, up to the `}` before `<tool_call|>`
                n6_runs += 1
                c0 = max(q for q in range(i, k) if tk6[q] == sp["<|tool_call>"])
                a0 = c0 + len(head_ids)
                assert tk6[c0:a0] == head_ids
                a1 = max(q for q in range(i, k) if tk6[q] == sp["<tool_call|>"])
                for q in range(a0, a1):
                    exp[q] = 1
            mask_eq += exp == m7
        p(f"  same instance + step range in every window: {same_id}; same window text: {same_text}; same token ids: {same_tok}")
        p(f"  v6 loss-1 runs {n6_runs} (thought + call + stop) -> v7 mask == the v6 mask cut down to the argument region of each v6 run, in {mask_eq}/{len(tt)} windows")
        p(f"  native block: v6 native windows {len(v6_native)} (= {len(v6_native) // 1368} copies) -> v7 native {len(native)}; v7 native == the first v6 copy byte for byte: {native == v6_native[:1368]}")
        old = [ln.split("\t") for ln in V6_STEPS.read_text().splitlines() if ln.strip()] if V6_STEPS.exists() else None
        if old is not None:
            p(f"  (trajectory, step number) list: v6 build {len(old)} | v7 build {len(step_list)} | same list in the same order: {old == step_list}; same set: {set(map(tuple, old)) == set(map(tuple, step_list))}")
            lists_same = old == step_list
        else:
            p("  (trajectory, step number) list of the v6 build: not found (", V6_STEPS, ") -> run dump_trained_steps.py src/lora_v6 first")
            lists_same = False
        v6_ok = bool(v6_sha == V6_TRAIN_SHA and len(v6_teacher) == len(teacher) and same_id and same_text and same_tok and mask_eq == len(tt) and n6_runs == n_runs and native == v6_native[:1368] and lists_same)
    else:
        p("v6 train file not found:", V6_TRAIN)

    # ---------------------------------------------------------------- budget line, public_sft
    p("\n== D1^7-6: budget line, `__public_sft` ==")
    n28 = sum(1 for w in teacher_all if ALLOW.findall(w["segments"][0][0]) == ["28"])
    p(f"teacher windows in the train file whose first user line says exactly `Tool calls allowance: 28 calls` (once): {n28}/{len(teacher_all)} = {100 * n28 / len(teacher_all):.2f}%")
    p(f"  native train windows: {j({','.join(k): v for k, v in Counter(tuple(ALLOW.findall(w['segments'][0][0])) for w in native).items()})} (empty = the first user message is not in that window); valid {j({','.join(k): v for k, v in Counter(tuple(ALLOW.findall(w['segments'][0][0])) for w in va_lines).items()})}")
    chk = K.check_window_lines(teacher, sorted(json.loads(l)["root"] for l in open(K.RESTORED, encoding="utf-8")))
    p("teacher windows (one copy), file-level checks (kit_build.check_window_lines):", j(chk))
    all_text = (DS / "think8k_train.jsonl").read_text(encoding="utf-8") + (DS / "think8k_valid.jsonl").read_text(encoding="utf-8")
    pub = all_text.count("__public_sft")
    p(f"`__public_sft` occurrences in the whole shipped dataset text (train + valid): {pub}")
    n_noloss = sum(1 for _, m in tt if not sum(m[1:]))
    p("teacher windows without any loss-1 token:", n_noloss)

    # ---------------------------------------------------------------- 20 random trained steps decoded
    rnd = random.Random(SAMPLE_SEED)
    pick = sorted(rnd.sample(range(len(run_rows)), N_SAMPLES))
    out = [f"LoRA v7 mask samples (kanban t_1a5485f5): {N_SAMPLES} random trained teacher steps of the {len(run_rows)} (random.Random({SAMPLE_SEED}).sample), decoded from data/lora_v7_ds/think8k_train.jsonl (first teacher copy),",
           "tokens re-encoded per segment like the trainer, decoded with the tokenizer (special tokens kept).",
           "Reading: the text between `>>L1` and `L1<<` is LOSS 1 (the only loss-1 text of the step); everything else is loss 0. Expected: the loss-1 text starts right after `<|tool_call>call:edit_file{`",
           "and ends with the closing `}`; the thought block, the tool name `call:edit_file`, `<tool_call|>` and `<|tool_response>` are loss 0.", ""]
    for n_, ri in enumerate(pick, 1):
        wi, i, k, ok, txt, n_arg = run_rows[ri]
        toks, mask = tt[wi]
        w = teacher[wi]
        s_ = max(q for q in range(0, i) if toks[q] == sp["<|channel>"])
        c_ = max(q for q in range(s_, i) if toks[q] == sp["<channel|>"])
        th = dec(toks[s_:c_ + 1])
        uid, kk = step_list[ri]
        out += [f"==== sample {n_}/{N_SAMPLES}: run #{ri} | instance {w['instance_id']} (list: {uid}) | step k={kk} | window {wi} (steps {w['steps']}) | loss-1 tokens of this step {n_arg} | loss-1 tokens in the whole window {sum(mask[1:])} (runs in the window: {len(runs_of(mask))}) | shape ok: {ok}",
                f"thought block: {c_ - s_ + 1} tokens, loss-1 tokens inside: {sum(mask[s_:c_ + 1])}; first 160 chars: {th[:160]!r}",
                f"                                         last 200 chars : {th[-200:]!r}",
                f"call head (loss values {sorted(set(mask[i - len(head_ids):i]))}): {dec(toks[i - len(head_ids):i])!r}",
                ">>L1" + txt + "L1<<",
                f"after (loss values {sorted(set(mask[k:k + 2]))}): {dec(toks[k:k + 2])!r}", ""]
    a.samples_out.write_text("\n".join(out) + "\n", encoding="utf-8")
    p(f"\n{N_SAMPLES} random trained steps decoded -> {a.samples_out.relative_to(ROOT)} (seed {SAMPLE_SEED}); file sha256 {K.sha256_file(a.samples_out)}")

    # ---------------------------------------------------------------- numbers + contamination
    p("\n== numbers ==")
    ep, fu, cov, tp, ts = REP["episodes"], REP["funnel"], REP["coverage"], REP["tpu_estimate"], REP["trained_teacher_steps"]
    p("episodes", j(ep))
    p("funnel", j(fu))
    p("trained teacher steps by tool:", j(ts["by_tool"]), "| total", ts["total"], "(trainable", ts["trainable_before_window_fit"], ")")
    p("thought length of the trained steps (shown, loss 0): chars", j(ts["thought_chars"]), "| tokens (gemma tokenizer)", j(ts["thought_tokens"]))
    w_ = REP["windows"]
    p(f"windows per epoch: teacher {w_['teacher_unique']} x {w_['teacher_repeat']} + native {w_['native_unique']} x {w_['native_repeat']} = {w_['per_epoch']}, valid {w_['valid']}; teacher header tokens p50 {w_['teacher_header_tokens_p50']} max {w_['teacher_header_tokens_max']}")
    p("TPU estimate", j(tp))
    p("budget note", j(REP["budget_note"]))
    p("checkpoint rule (build_report)", j(REP["checkpoint_rule"]))
    p("\n== contamination (AGENTS 1-5), recomputed from the shipped files (the v5 check, unchanged) ==")
    t_rows = [ln.split("\t") for ln in (ROOT / "analysis/lora_v7/instances_train.txt").read_text().splitlines() if ln.strip()]       # uid, B, repo, n_calls, tree, trained, windows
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
    for name, lines in (("train", tr_lines), ("valid", va_lines)):
        for w in lines:
            h = K.text_hits("".join(t for t, _ in w["segments"]), ids, nums)
            if h:
                hits.append((name, w["instance_id"], h[:2]))
    rows_c.append(("windows whose text contains a valset id or a valset PR/issue number of a contest repo (all text of the shipped train+valid files)", hits))
    total = 0
    for name, v in rows_c:
        p(f"  overlap {len(v)}  <- {name}" + (f"  {v[:5]}" if v else ""))
        total += len(v)
    p(f"  TOTAL overlaps {total}  (windows scanned {len(tr_lines) + len(va_lines)}, valset ids {len(ids)})")
    p("  build-time contamination (kit_build.py) total_overlaps:", REP["contamination"]["total_overlaps"])

    # ---------------------------------------------------------------- D1^7 verdict (the items this script can judge)
    p("\n== D1^7 (card t_1a5485f5; thresholds fixed in design.md before these numbers were seen) ==")
    lo, hi = K.TRAINED_STEPS_RANGE
    items = [
        ("1. trained teacher steps = 672 (+-0), same (trajectory, step) list and same windows/tokens as the shipped v6 file", f"{len(rows)} (build {cov['trained_units']}); v6 comparison above", lo <= len(rows) <= hi and len(rows) == cov["trained_units"] and v6_ok and n_bad == 0),
        ("2. loss-1 tokens outside the edit_file argument region = 0", n_outside, n_outside == 0 and all(r[3] for r in run_rows) and chk.get("loss1_piece_outside_a_turn", 0) == 0),
        ("3. loss-1 tokens on thought / tool name / closing token / turn end = 0", f"{in_thought}/{on_head}/{on_close}/{on_stop}", in_thought == on_head == on_close == on_stop == 0),
        (f"4. teacher loss share >= {100 * K.MIN_TEACHER_LOSS_SHARE:.0f}% (teacher x{K.TEACHER_REPEAT})", f"{100 * share:.2f}%", share >= K.MIN_TEACHER_LOSS_SHARE and tr_ok),
        ("5. median loss-1 tokens per trained step >= 30", f"{stat.median(arg_tokens)} (mean {stat.mean(arg_tokens):.1f})", stat.median(arg_tokens) >= K.MIN_ARG_LOSS_TOKENS_MEDIAN),
        ("6a. contamination 0 (v5 check)", total, total == 0 and REP["contamination"]["total_overlaps"] == 0),
        ("6b. `__public_sft` 0", pub, pub == 0),
        ("6c. teacher windows with budget line 28 = 100%", f"{n28}/{len(teacher_all)}", n28 == len(teacher_all)),
        ("9. TPU estimate <= 6.5 h (conservative 0.75 h overhead)", tp["total_hours_conservative_0.75"], tp["total_hours_conservative_0.75"] <= K.MAX_TPU_HOURS),
        ("(design change 3 of v6) teacher windows without a loss-1 token = 0", n_noloss, n_noloss == 0),
        ("(v7 change 2 + 3) train file = teacher x3 identical blocks, teacher first, + native x1; manifest has the checkpoint rule", f"{blocks_same} {order_ok}; {man.get('checkpoint_rule', {}).get('rule')}", blocks_same and order_ok and man.get("checkpoint_rule", {}).get("rule") == "final_first"),
    ]
    ok_all = True
    for name, val, good in items:
        p(f"  [{'PASS' if good else 'FAIL'}] {name}: {val}")
        ok_all &= bool(good)
    p("  [outside this script] 7. two builds with equal sha (build_twice_check.sh); 8. three mutants detected (tests/lora_v7/mutants.py)")
    p("== D1^7 verdict (this script's items) ==", "ALL PASS" if ok_all else "NOT ALL PASS")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
