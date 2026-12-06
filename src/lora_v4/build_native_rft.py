#!/usr/bin/env python3
"""build_native_rft.py — LoRA v4 data prep: kit native resolved 103 -> per-turn (served prompt -> generated completion) windows (kanban t_cce6e649). CPU only.

Spec: ~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v4/design_prep.md (card t_7457299a). Implemented as written; deviations are reported, never silent.

R10/R11 (reviewer r1 corrections): for k>0 the window is [[head,0],[tail minus gen head,0],["<|channel>thought\\n",1],[completion,1]] and j runs over 0..m-1 (>= 1 history unit); k=0 is unchanged.
Per main turn k (request starts with `system`; the 45 ADK compaction calls are excluded) one window
    [[head, 0], [tail of kit prefix[k], 0], [kit completion[k], 1]]
  head  = render(v10 system + single_v10 first user) + `<|turn>model\\n`   (train mode)   |  kit's own first user (verify mode, used only for checks)
  tail  = prefix[k][b_j:]  where unit j is the smallest j whose trainer-style (per-segment encode) token sum is <= 8192; j == 0 -> whole text after the head
  turns whose tool call produced an error observation (kit curate.tool_error) or whose next observation says "mandatory input parameters", and turns whose
  completion carries `[REDACTED_`, get no window (they stay in the context of later windows).
Split: 6 repositories (random.Random(20261108) over the sorted repo list) -> valid; all their episodes.
Run: .venv_h0211/bin/python src/lora_v4/build_native_rft.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v3"))
import kit_build as KB  # noqa: E402  (imports build_lora_train + vendored gemma4_swe_kit; v3 files are only imported, never modified)

INPUT = ROOT / "data" / "lora_v3_kit" / "lora_native_resolved.jsonl"
EXPECTED_INPUT_SHA = "2a4771640ed867adf273945f75e7392707d62427c6c3468c8ad46db8a19fc3ca"
TOK_PATH = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"
EXPECTED_TOK_SHA = KB.EXPECTED_TOK_SHA
BUILD = ROOT / "data" / "lora_v4_build"
ANALYSIS = ROOT / "analysis" / "lora_v4"
EVAL_INSTANCES_V3 = ROOT / "analysis" / "lora_v3_kit" / "instances_eval.txt"
EVAL_PROMPTS_V3 = ROOT / "data" / "lora_v3_kit_build" / "eval_prompts.jsonl"
MAX_LEN = 8192
SPLIT_SEED = 20261108
N_VALID_REPOS = 6
HEAD0 = KB.MODEL_HEAD                    # "<|turn>model\n"  (k == 0 generation head)
HEADK = "<|channel>thought\n"            # k > 0 generation head (what the served prompt ends with)
TOOL_RESPONSE, TURN_END = "<|tool_response>", "<turn|>"
MANDATORY = "mandatory input parameters"
CJK_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
NON_EN_RE = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f\u0400-\u04ff\u0600-\u06ff]")


def sha256_file(p: Path) -> str:
    return KB.sha256_file(p)


def placeholder_strings() -> set[str]:
    """Every mechanical placeholder thought the v3 builders can emit (kit_build + build_lora_train)."""
    out = {KB.BLT.FINAL_THOUGHT}
    cmds = ["pytest -q", "python x.py", "grep -n a b", "echo hi", "python -c 'x'", "ls"]
    for fn in (KB.placeholder_thought, KB.BLT.placeholder_thought):
        for name in ("run_command", "read_file", "edit_file", "write_file", "submit_patch", "get_status", "other_tool"):
            for cmd in cmds if name == "run_command" else [""]:
                out.add(fn({"function": {"name": name, "arguments": {"command": cmd}}}))
    return out


# ------------------------------------------------------------------------------------------------ worker
_W: dict = {}


def _init_worker(exclude_post: bool = False) -> None:
    _W["exclude_post"] = exclude_post
    from tokenizers import Tokenizer
    _W["tok"] = Tokenizer.from_file(str(TOK_PATH))
    _W["assets"] = KB.BLT.load_v10_assets(KB.V3_ASSETS_DIR)
    _W["ph"] = placeholder_strings()


def _enc(text: str) -> list[int]:
    return _W["tok"].encode(text, add_special_tokens=False).ids


def _render(msgs: list[dict]) -> str:
    return KB.renderer().render(msgs, _W["assets"]["tools"], add_generation_prompt=False, chat_template_kwargs={"enable_thinking": True})


def pick_j(head_tok: int, tails: list[str], comp_tok: int, max_len: int) -> int | None:
    """Smallest j (0..k) with head + enc(tails[j]) + comp <= max_len (trainer style: per-segment encode). None if even j == k does not fit."""
    cache: dict[int, int] = {}

    def fits(j: int) -> bool:
        if j not in cache:
            cache[j] = head_tok + len(_enc(tails[j])) + comp_tok
        return cache[j] <= max_len

    k = len(tails) - 1
    if not fits(k):
        return None
    lo, hi = 0, k
    while lo < hi:                       # token count is non-increasing in j (suffix at a special-token boundary)
        mid = (lo + hi) // 2
        if fits(mid):
            hi = mid
        else:
            lo = mid + 1
    assert fits(lo) and (lo == 0 or not fits(lo - 1)), "pick_j: non-monotone token counts"
    return lo


def known_user_diff(single_v10_user: str, kit_user: str) -> bool:
    """True iff the only differences are the two designed ones: `8.0 minutes` -> `8 minutes` and the removal of the 6-line Code Intelligence section."""
    import difflib
    a, b = single_v10_user.split("\n"), kit_user.split("\n")
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    if len(ops) != 2:
        return False
    (t1, i1, i2, j1, j2), (t2, k1, k2, l1, l2) = ops
    ok1 = t1 == "replace" and a[i1:i2] == ["- Time allowance: 8.0 minutes"] and b[j1:j2] == ["- Time allowance: 8 minutes"]
    ok2 = t2 == "delete" and (k2 - k1) == 6 and a[k1].startswith("## Code Intelligence Tools") and a[k2 - 1] == ""
    return ok1 and ok2


def process_episode(rec: dict) -> dict:
    assets, tok = _W["assets"], _W["tok"]
    tools = assets["tools"]
    c = KB.conv_from_native(rec)
    main = [e for e in rec["sft_examples"] if e["request"]["messages"] and e["request"]["messages"][0]["role"] == "system"]
    n_comp = len(rec["sft_examples"]) - len(main)
    nt = len(main)
    assert len(c["msgs"]) == 2 * nt - 1, (c["uid"], len(c["msgs"]), nt)
    uid = c["uid"]
    res: dict = {"uid": uid, "instance": c["instance"], "repo": c["repo"].lower(), "n_main": nt, "n_compaction": n_comp}
    # ---- C3: system / tools / first user
    kit_sys = main[0]["request"]["messages"][0]["content"]
    res["c3_system_equal"] = kit_sys.encode() == assets["system_request"].encode()
    res["c3_tools_equal_first"] = main[0]["request"]["tools"] == tools
    res["c3_tools_equal_all"] = all(e["request"]["tools"] == tools for e in main)
    res["c3_all_main_one_user"] = all(sum(1 for m in e["request"]["messages"] if m["role"] == "user") == 1 for e in main)
    first_v10 = KB.build_first_messages(c, assets)
    res["c3_user_known_diff"] = known_user_diff(first_v10[1]["content"], c["kit_user"])
    # ---- renders. The messages of every main request are used as served (the kit stores them with `reasoning`); render(request.messages) + generation head must equal the kit prefix.
    # 17% of the main turns come after an ADK context compaction: their first user is the summary ("For context:[model] said: ..."), not the task statement (see docs/lora_v4_prep.md).
    cache: dict[str, str] = {}

    def R(ms: list[dict]) -> str:
        key = hashlib.sha1(json.dumps(ms, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if key not in cache:
            cache[key] = _render(ms)
        return cache[key]

    head_t_orig = _render(first_v10) + HEAD0               # train head of the original-task turns: v10 system + single_v10 first user
    head_t_orig_tok = len(_enc(head_t_orig))
    res["header_tokens"] = {"train": head_t_orig_tok}
    orig_user = main[0]["request"]["messages"][1]["content"]
    # ---- error / redaction masks
    err_tool = {i // 2 for i in KB.error_turns(c["msgs"])}
    err_mand = {k for k in range(nt - 1) if MANDATORY in (c["msgs"][2 * k + 1]["content"] or "")}
    redacted = {k for k in range(nt) if "[REDACTED_" in main[k]["completion"]}
    if _W.get("exclude_post"):                              # optional: post-compaction turns get no window (still context)
        redacted |= {k for k in range(nt) if main[k]["request"]["messages"][1]["content"] != main[0]["request"]["messages"][1]["content"]}
    res["masks"] = {"tool_error": sorted(err_tool), "mandatory": sorted(err_mand), "redacted": sorted(redacted)}
    ex_err = []
    for k in sorted(err_tool | err_mand):
        tc = c["msgs"][2 * k]["tool_calls"][0]["function"]
        rule = "both" if (k in err_tool and k in err_mand) else ("tool_error" if k in err_tool else "mandatory")
        ex_err.append({"uid": uid, "turn": k, "rule": rule, "tool": tc["name"], "observation": (c["msgs"][2 * k + 1]["content"] or "")[:160]})
    res["error_examples"] = ex_err
    ids_headk, ids_head0 = _enc(HEADK), _enc(HEAD0)
    id_tr, id_te = tok.token_to_id(TOOL_RESPONSE), tok.token_to_id(TURN_END)
    id_ch_end = tok.token_to_id("<channel|>")
    id_trc = [tok.token_to_id("<tool_response|>")]
    turn_rows, lines_train, lines_verify_bad = [], [], []
    c4 = Counter()
    c4_list = []
    c5 = Counter()
    for k in range(nt):
        e = main[k]
        prefix, comp = e["prefix"], e["completion"]
        p_ids, c_ids = e["prompt_token_ids"], e["completion_token_ids"]
        M = e["request"]["messages"]
        m_units = (len(M) - 2) // 2                         # history units (assistant+tool pairs) inside this request
        assert len(M) == 2 + 2 * m_units and all(M[2 + 2 * i]["role"] == "assistant" and M[3 + 2 * i]["role"] == "tool" for i in range(m_units)), (uid, k)
        post = M[1]["content"] != orig_user                 # first user is a compaction summary
        gen_head = HEAD0 if m_units == 0 else HEADK
        text_ok = (R(M) + gen_head) == prefix
        c4["post_compaction_turns"] += post
        c4["post_compaction_text_equal"] += post and text_ok
        pre_ids_ok = _enc(prefix) == p_ids
        comp_enc = _enc(comp)
        comp_ids_ok = comp_enc == c_ids
        c4["turns"] += 1
        c4["text_equal"] += text_ok
        c4["prompt_ids_equal"] += pre_ids_ok
        c4["completion_ids_equal"] += comp_ids_ok
        if not comp_ids_ok:
            c4_list.append({"uid": uid, "turn": k, "served_ids_unchanged": e.get("served_ids_unchanged"), "n_enc": len(comp_enc), "n_served": len(c_ids)})
        c4[f"served_unchanged={e.get('served_ids_unchanged')}"] += 1
        row = {"turn": k, "has_call": bool(c["msgs"][2 * k].get("tool_calls")), "excluded": None, "j": None, "kind": None, "comp_tokens": len(comp_enc), "text_ok": text_ok,
               "post_compaction": post, "units": m_units}
        if k in err_tool or k in err_mand:
            row["excluded"] = "both" if (k in err_tool and k in err_mand) else ("tool_error" if k in err_tool else "mandatory")
        if k in redacted:
            row["excluded"] = (row["excluded"] + "+redacted") if row["excluded"] else "redacted"
        # boundaries of units inside prefix[k]: unit 0 starts after the head, unit j >= 1 at len(R(2+2j))
        if not text_ok:
            row["excluded"] = row["excluded"] or "render_mismatch"
            turn_rows.append(row)
            continue
        head_v = R(M[:2]) + HEAD0                           # the request's own head (kit user, or the compaction summary)
        h = len(head_v)
        starts = [h] + [len(R(M[:2 + 2 * j])) for j in range(1, m_units + 1)]
        assert all(prefix.startswith(R(M[:2 + 2 * j])) for j in range(1, m_units + 1)) and prefix.startswith(head_v)
        tails = [prefix[s:] for s in starts]
        # R10/R11 (design_prep r1 corrections): k>0 -> the served generation head HEADK leaves the context and becomes the first loss-1 segment;
        # the context ends with `<tool_response|>`, and j ranges over 0..m-1 only (a window must keep >= 1 history unit).
        if m_units == 0:
            ctx_tails, extra = tails, 0
        else:
            assert all(t.endswith(HEADK) for t in tails)
            ctx_tails, extra = [t[:-len(HEADK)] for t in tails[:m_units]], len(ids_headk)
        head_v_tok = len(_enc(head_v))
        # ---- verify mode (own head): C5
        jv = pick_j(head_v_tok, ctx_tails, len(comp_enc) + extra, MAX_LEN)
        row["j_verify"] = jv
        if jv is not None and pre_ids_ok:
            win_tok = _enc(head_v) + _enc(ctx_tails[jv]) + (ids_headk if m_units else []) + comp_enc
            h_tok, b_tok = len(_enc(prefix[:starts[0]])), len(_enc(prefix[:starts[jv]]))
            ok5 = win_tok == p_ids[:h_tok] + p_ids[b_tok:] + comp_enc
            c5["windows"] += 1
            c5["tokens_equal_slices"] += ok5
            if jv == 0 and comp_ids_ok:
                c5["full_roundtrip"] += 1
                c5["full_roundtrip_equal_prompt_plus_completion"] += win_tok == p_ids + c_ids
        if row["excluded"]:
            turn_rows.append(row)
            continue
        # ---- train mode: single_v10 head for original-task turns; the kit's own head (summary user) for post-compaction turns
        head_t, head_t_tok = (head_v, head_v_tok) if post else (head_t_orig, head_t_orig_tok)
        row["head_kind"] = "kit_summary" if post else "single_v10"
        j = pick_j(head_t_tok, ctx_tails, len(comp_enc) + extra, MAX_LEN)
        row["j"] = j
        if j is None:
            row["excluded"] = "skipped_too_long"
            row["min_context_tokens"] = head_t_tok + len(_enc(ctx_tails[-1])) + extra + len(comp_enc)
            turn_rows.append(row)
            continue
        kind = "full" if j == 0 else "truncated"
        row["kind"] = kind
        row["history_units"] = m_units - j                  # R11: >= 1 for every k>0 window
        if m_units == 0:
            segs = [[head_t, 0], [ctx_tails[j], 0], [comp, 1]]
        else:
            segs = [[head_t, 0], [ctx_tails[j], 0], [HEADK, 1], [comp, 1]]      # R10: HEADK is a loss-1 segment (the model must open the thought itself)
        # trainer-style tokens/mask (vendor train_lib.tokenize_windows: per-segment encode)
        toks, mask = [], []
        for text, train in segs:
            ids = _enc(text)
            toks += ids
            mask += [int(train)] * len(ids)
        first1 = mask.index(1)
        ctx = toks[:first1]
        want = ids_head0 if m_units == 0 else id_trc
        n_gen_head = len(ids_headk) if m_units else 0
        expect_loss1 = len(comp_enc) + n_gen_head
        thought_n = ((comp_enc.index(id_ch_end) + 1) if id_ch_end in comp_enc else 0) + n_gen_head
        inv = {"len": len(toks), "loss1": sum(mask[1:]), "target_tokens": len(comp_enc), "expect_loss1": expect_loss1, "loss_eq_target": sum(mask[1:]) == expect_loss1,
               "loss1_contiguous_tail": mask[first1:] == [1] * (len(mask) - first1), "loss1_segments": sum(1 for _, f in segs if f), "gen_head_loss1": n_gen_head,
               "ctx_ends_ok": ctx[-len(want):] == want, "last_ok": comp_enc[-1] == (id_tr if row["has_call"] else id_te), "thought_tokens": thought_n,
               "ph": any(p in comp for p in _W["ph"]), "public": "__public_sft_output" in comp, "cjk": bool(CJK_RE.search(comp)), "redacted": "[REDACTED_" in comp}
        row["inv"] = inv
        lines_train.append({"segments": segs, "instance_id": uid, "turn": k, "kind": kind})
        turn_rows.append(row)
    res["c4"] = dict(c4)
    res["c4_completion_mismatch"] = c4_list
    res["c5"] = dict(c5)
    res["turns"] = turn_rows
    res["lines"] = lines_train
    return res


# ------------------------------------------------------------------------------------------------ main
def write_jsonl(path: Path, lines: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for ln in lines:
            f.write(json.dumps(ln, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--build-dir", type=Path, default=BUILD)
    ap.add_argument("--analysis-dir", type=Path, default=ANALYSIS)
    ap.add_argument("--limit", type=int, default=0, help="(test) first N episodes only")
    ap.add_argument("--post-compaction", choices=["include", "exclude"], default="include",
                    help="turns after an ADK context compaction (first user = summary): include (default, own served head) or exclude (no window; they stay context)")
    a = ap.parse_args(argv)
    # ---- C1: input sha, tokenizer sha
    in_sha = sha256_file(INPUT)
    if in_sha != EXPECTED_INPUT_SHA:
        print(f"ABORT: input sha256 {in_sha} != {EXPECTED_INPUT_SHA}", file=sys.stderr)
        return 2
    tok_sha = sha256_file(TOK_PATH)
    if tok_sha != EXPECTED_TOK_SHA:
        print(f"ABORT: tokenizer sha256 {tok_sha} != {EXPECTED_TOK_SHA}", file=sys.stderr)
        return 2
    a.build_dir.mkdir(parents=True, exist_ok=True)
    a.analysis_dir.mkdir(parents=True, exist_ok=True)
    recs = list(KB.iter_native())
    convs, conv_fail = [], []
    for r in recs:
        try:
            convs.append(KB.conv_from_native(r))
        except KB.ConvError as e:
            conv_fail.append((r["task_id"], str(e)))
    rep: dict = {"input": {"path": str(INPUT.relative_to(ROOT)), "sha256": in_sha, "sha256_ok": True, "tokenizer": str(TOK_PATH.relative_to(ROOT)), "tokenizer_sha256": tok_sha}}
    n_main = sum(1 for r in recs for e in r["sft_examples"] if e["request"]["messages"][0]["role"] == "system")
    n_comp = sum(1 for r in recs for e in r["sft_examples"] if e["request"]["messages"][0]["role"] != "system")
    rep["c1"] = {"episodes": len(recs), "tasks": len({r["task_id"] for r in recs}), "main_turns": n_main, "compaction_calls_excluded": n_comp, "conversion_failures": conv_fail,
                 "compaction_first_roles": dict(Counter(e["request"]["messages"][0]["role"] for r in recs for e in r["sft_examples"] if e["request"]["messages"][0]["role"] != "system"))}
    # ---- C2: contamination (v3 functions, imported)
    ids, nums = KB.valset_keys()
    sel = KB.select(convs, [])
    contam = sel["report"]["excluded_valset_text_hits"]["native"]
    contest = [c["uid"] for c in convs if KB.contest_repo_hit(c["repo"])]
    keep_uids = {c["uid"] for c in sel["train_native"]}
    rep["c2"] = {"valset_ids": len(ids), "contest_repo_or_fork_hits": len(contest), "id_pr_text_hits": len(contam), "contaminated_uids": contam,
                 "instances_in_valset_ids": sorted(c["instance"] for c in convs if c["instance"] in ids), "kept_episodes": len(keep_uids)}
    recs_keep = [r for r in recs if f"{r['task_id']}#{r['id'][:8]}" in keep_uids]
    if a.limit:
        recs_keep = recs_keep[:a.limit]
    # ---- per-episode processing
    with ProcessPoolExecutor(max_workers=a.workers, initializer=_init_worker, initargs=(a.post_compaction == "exclude",)) as ex:
        results = list(ex.map(process_episode, sorted(recs_keep, key=lambda r: f"{r['task_id']}#{r['id'][:8]}"), chunksize=2))
    results.sort(key=lambda r: r["uid"])
    # ---- split by repository
    repos = sorted({r["repo"] for r in results})
    shuf = list(repos)
    random.Random(SPLIT_SEED).shuffle(shuf)
    valid_repos = sorted(shuf[:N_VALID_REPOS])
    vset = set(valid_repos)
    train_res = [r for r in results if r["repo"] not in vset]
    valid_res = [r for r in results if r["repo"] in vset]
    train_lines = [ln for r in train_res for ln in r["lines"]]
    valid_lines = [ln for r in valid_res for ln in r["lines"]]
    rd = a.build_dir / "render_8192"
    rd.mkdir(parents=True, exist_ok=True)
    write_jsonl(rd / "train.jsonl", train_lines)
    write_jsonl(rd / "valid.jsonl", valid_lines)
    # ---- instance lists
    def inst_lines(rs):
        return "".join(f"{r['uid']}\t{r['repo']}\t{r['n_main']}\t{len(r['lines'])}\n" for r in rs)
    (a.analysis_dir / "instances_train.txt").write_text(inst_lines(train_res), encoding="utf-8")
    (a.analysis_dir / "instances_valid.txt").write_text(inst_lines(valid_res), encoding="utf-8")
    tr_uid, va_uid = {r["uid"] for r in train_res}, {r["uid"] for r in valid_res}
    tr_inst, va_inst = {r["instance"] for r in train_res}, {r["instance"] for r in valid_res}
    tr_repo, va_repo = {r["repo"] for r in train_res}, {r["repo"] for r in valid_res}
    # eval repos of the v3 initial 50 (repo not in training)
    ev_rows = [ln.split("\t") for ln in EVAL_INSTANCES_V3.read_text().splitlines() if ln.strip()]
    ev_repos = {x[2].lower() for x in ev_rows}
    ev_uids = {x[0] for x in ev_rows}
    prompt_ids = {json.loads(l)["id"] for l in EVAL_PROMPTS_V3.read_text().splitlines() if l.strip()}
    init_ids = {i[len("initial:"):] for i in prompt_ids if i.startswith("initial:")}
    rep["c2"].update({"train_valid_uid_overlap": len(tr_uid & va_uid), "train_valid_instance_overlap": len(tr_inst & va_inst),
                      "train_instances_in_valset_ids": len(tr_inst & ids), "valid_instances_in_valset_ids": len(va_inst & ids),
                      "eval_initial_n": len(init_ids), "eval_initial_ids_match_instances_eval": init_ids == ev_uids, "eval_repos_n": len(ev_repos),
                      "eval_repos_cap_train_repos": len(ev_repos & tr_repo), "eval_repos_cap_valid_repos": len(ev_repos & va_repo),
                      "eval_uids_cap_train_valid_uids": len(ev_uids & (tr_uid | va_uid))})
    rep["c10"] = {"n_repos": len(repos), "valid_repos": valid_repos, "n_valid_repos": len(valid_repos), "repo_overlap": len(tr_repo & va_repo), "seed": SPLIT_SEED,
                  "episodes_train": len(train_res), "episodes_valid": len(valid_res), "windows_train": len(train_lines), "windows_valid": len(valid_lines)}
    # ---- per-turn stats (C4..C9)
    def sm(key):
        return sum(r["c4"].get(key, 0) for r in results)
    rep["c3"] = {"episodes": len(results), "system_equal": sum(r["c3_system_equal"] for r in results), "tools_equal_first_request": sum(r["c3_tools_equal_first"] for r in results),
                 "tools_equal_all_main_requests": sum(r["c3_tools_equal_all"] for r in results), "main_requests_single_user": sum(r["c3_all_main_one_user"] for r in results),
                 "first_user_only_known_2_diffs": sum(r["c3_user_known_diff"] for r in results),
                 "system_bytes": len(KB.BLT.load_v10_assets(KB.V3_ASSETS_DIR)["system_request"].encode()), "system_chars": len(KB.BLT.load_v10_assets(KB.V3_ASSETS_DIR)["system_request"])}
    mism = [x for r in results for x in r["c4_completion_mismatch"]]
    rep["c4"] = {"turns": sm("turns"), "prefix_text_equal": sm("text_equal"), "post_compaction_turns": sm("post_compaction_turns"), "post_compaction_text_equal": sm("post_compaction_text_equal"), "prompt_ids_equal": sm("prompt_ids_equal"), "completion_ids_equal": sm("completion_ids_equal"),
                 "by_served_ids_unchanged": {k.split("=", 1)[1]: sm(k) for k in sorted({k for r in results for k in r["c4"] if k.startswith("served_unchanged=")})},
                 "completion_mismatch_by_served_ids_unchanged": dict(Counter(str(x["served_ids_unchanged"]) for x in mism)), "completion_mismatch_list": mism}
    rep["c5_verify_mode"] = {k: sum(r["c5"].get(k, 0) for r in results) for k in ("windows", "tokens_equal_slices", "full_roundtrip", "full_roundtrip_equal_prompt_plus_completion")}
    rows = [(r["uid"], t) for r in results for t in r["turns"]]
    n_turns = len(rows)
    exc = Counter(t["excluded"] for _, t in rows if t["excluded"])
    err_tool = sum(1 for r in results for _ in r["masks"]["tool_error"])
    err_mand = sum(1 for r in results for _ in r["masks"]["mandatory"])
    both = sum(len(set(r["masks"]["tool_error"]) & set(r["masks"]["mandatory"])) for r in results)
    union = sum(len(set(r["masks"]["tool_error"]) | set(r["masks"]["mandatory"])) for r in results)
    red = sum(len(r["masks"]["redacted"]) for r in results)
    red_and_err = sum(len(set(r["masks"]["redacted"]) & (set(r["masks"]["tool_error"]) | set(r["masks"]["mandatory"]))) for r in results)
    excluded_union = sum(len(set(r["masks"]["tool_error"]) | set(r["masks"]["mandatory"]) | set(r["masks"]["redacted"])) for r in results)
    targets = n_turns - excluded_union
    skipped = [(u, t) for u, t in rows if t["excluded"] == "skipped_too_long"]
    wins = [t for _, t in rows if t.get("kind")]
    exs = [x for r in results for x in r["error_examples"]]
    ex10 = [x for x in exs if x["rule"] != "mandatory"][:5] + [x for x in exs if x["rule"] == "mandatory"][:5]
    rep["c9"] = {"tool_error_rule": err_tool, "mandatory_rule": err_mand, "both": both, "union": union, "tool_error_only": err_tool - both, "mandatory_only": err_mand - both,
                 "redacted_completions": red, "redacted_also_error": red_and_err, "examples_10": ex10}
    inv = [t["inv"] for _, t in rows if t.get("inv")]
    tr_inv = lambda uids: [t["inv"] for r in results if r["uid"] in uids for t in r["turns"] if t.get("inv")]  # noqa: E731
    rep["c6"] = {"turns_considered": n_turns, "excluded_union_error_redacted": excluded_union, "targets": targets, "windows": len(wins), "skipped_too_long": len(skipped),
                 "skipped_list": [{"uid": u, "turn": t["turn"], "min_context_tokens": t["min_context_tokens"]} for u, t in skipped], "kind_full": sum(t["kind"] == "full" for t in wins),
                 "kind_truncated": sum(t["kind"] == "truncated" for t in wins), "windows_len_le_8192": sum(i["len"] <= MAX_LEN for i in inv), "max_window_len": max(i["len"] for i in inv),
                 "targets_equal_windows_plus_skipped": targets == len(wins) + len(skipped), "excluded_by_reason": dict(exc)}
    one_win = Counter((ln["instance_id"], ln["turn"]) for ln in train_lines + valid_lines)
    rep["c6"]["each_target_exactly_one_window"] = all(v == 1 for v in one_win.values()) and len(one_win) == len(wins)
    rep["c6"]["post_compaction"] = {"turns": sum(1 for _, t in rows if t["post_compaction"]), "episodes": sum(1 for r in results if any(t["post_compaction"] for t in r["turns"])),
                                    "windows": sum(1 for _, t in rows if t.get("kind") and t["post_compaction"]), "skipped": sum(1 for _, t in skipped if t["post_compaction"]),
                                    "excluded_by_reason": dict(Counter(t["excluded"] for _, t in rows if t["post_compaction"] and t["excluded"])),
                                    "note": "first user = ADK compaction summary ('For context:[model] said: ...'); train head = the kit's own served head (no single_v10 version exists)"}
    rep["c6"]["windows_by_head_kind"] = dict(Counter(t["head_kind"] for t in wins))
    rep["c6"]["windows_loss1_by_origin"] = {
        origin: {"windows": sum(1 for t in wins if t["post_compaction"] == flag), "loss1_tokens": sum(t["inv"]["loss1"] for t in wins if t["post_compaction"] == flag),
                 "tokens": sum(t["inv"]["len"] for t in wins if t["post_compaction"] == flag),
                 "train_windows": sum(1 for r in train_res for t in r["turns"] if t.get("kind") and t["post_compaction"] == flag),
                 "train_loss1_tokens": sum(t["inv"]["loss1"] for r in train_res for t in r["turns"] if t.get("kind") and t["post_compaction"] == flag),
                 "valid_windows": sum(1 for r in valid_res for t in r["turns"] if t.get("kind") and t["post_compaction"] == flag),
                 "valid_loss1_tokens": sum(t["inv"]["loss1"] for r in valid_res for t in r["turns"] if t.get("kind") and t["post_compaction"] == flag)}
        for origin, flag in (("original_task_turns", False), ("post_compaction_turns", True))}
    rep["c7"] = {"windows": len(inv), "loss1_eq_target_tokens": sum(i["loss_eq_target"] for i in inv), "ctx_ends_with_gen_head": sum(i["ctx_ends_ok"] for i in inv),
                 "last_token_ok": sum(i["last_ok"] for i in inv), "loss1_contiguous_tail": sum(i["loss1_contiguous_tail"] for i in inv),
                 "windows_k_gt0": sum(1 for i in inv if i["gen_head_loss1"]), "windows_k0": sum(1 for i in inv if not i["gen_head_loss1"]),
                 "loss1_segments_k_gt0_all_2": all(i["loss1_segments"] == 2 for i in inv if i["gen_head_loss1"]), "loss1_segments_k0_all_1": all(i["loss1_segments"] == 1 for i in inv if not i["gen_head_loss1"]),
                 "loss1_tokens_total": sum(i["loss1"] for i in inv), "completion_tokens_total": sum(i["target_tokens"] for i in inv), "gen_head_loss1_tokens_total": sum(i["gen_head_loss1"] for i in inv)}
    hu = Counter(t["history_units"] for _, t in rows if t.get("kind") and t["turn"] > 0)
    rep["c6"]["history_units_k_gt0"] = {"distribution": {str(k): v for k, v in sorted(hu.items())}, "min": min(hu), "zero_unit_windows": hu.get(0, 0),
                                        "p50": sorted(x for x, n in hu.items() for _ in range(n))[sum(hu.values()) // 2], "max": max(hu)}
    rep["c8"] = {"native_share": 1.0, "placeholder_thought": sum(i["ph"] for i in inv), "__public_sft_output": sum(i["public"] for i in inv), "cjk_hangul": sum(i["cjk"] for i in inv),
                 "redacted": sum(i["redacted"] for i in inv), "thought_token_share_of_loss1": round(sum(i["thought_tokens"] for i in inv) / max(1, sum(i["loss1"] for i in inv)), 4)}
    def split_stats(rs):
        iv = [t["inv"] for r in rs for t in r["turns"] if t.get("inv")]
        return {"windows": len(iv), "loss1_tokens": sum(i["loss1"] for i in iv), "tokens": sum(i["len"] for i in iv)}
    rep["c10"].update({"train": split_stats(train_res), "valid": split_stats(valid_res)})
    rep["header_tokens"] = {"train_p50": sorted(r["header_tokens"]["train"] for r in results)[len(results) // 2], "train_max": max(r["header_tokens"]["train"] for r in results)}
    rep["outputs"] = {"train": str((rd / "train.jsonl").relative_to(ROOT)) if rd.is_relative_to(ROOT) else str(rd / "train.jsonl"), "train_sha256": sha256_file(rd / "train.jsonl"),
                      "valid_sha256": sha256_file(rd / "valid.jsonl"), "build_native_rft_sha256": sha256_file(Path(__file__)), "kit_build_sha256": sha256_file(Path(KB.__file__))}
    log = (f"{len(results)} episodes -> {len(train_lines) + len(valid_lines)} per-turn windows ({len(train_lines)} train, {len(valid_lines)} valid), "
           f"{union} error turns + {red} redacted untrained, {len(skipped)} skipped too long, max_len {MAX_LEN}; loss on the whole generated completion (served prompt -> served completion)")
    (a.build_dir / "render_8192.log").write_text(log + "\n", encoding="utf-8")
    (a.analysis_dir / "build_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(log)
    print(json.dumps({k: rep[k] for k in ("c1", "c2", "c3", "c4", "c5_verify_mode", "c6", "c7", "c8", "c9", "c10")}, indent=1, ensure_ascii=False, default=str)[:9000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
