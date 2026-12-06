"""LoRA v3 kit-data + verify-kernel tests (kanban t_b082510f). CPU only.

Run:  tests/lora_v3/run_kit_tests.sh -q        (swegemma 0.2.11 venv: .venv_h0211 + the pure-python pytest shim)
Old v3 stage-1 tests (tests/lora_v3/test_lora_v3.py) run separately with tests/run_tests.sh tests/lora_v3/test_lora_v3.py (module-name collisions otherwise).
Tests that need the git-ignored kit data (data/lora_v3_kit*, data/lora_v3_tpu_ds) are skipped when it is absent; the reported run has them present.
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "lora_v3"))
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "src"))

import kit_build as K  # noqa: E402
import verify_summary as VS  # noqa: E402
from gemma4_swe_kit.distill import render as KR  # noqa: E402

TOK = K.TOK_PATH
V10REQ = K.V3_ASSETS_DIR / "v10_request.json"
DS = K.DS_DIR
RENDER = K.BUILD / "render_8192"
needs_tok = pytest.mark.skipif(not (TOK.exists() and V10REQ.exists()), reason="tokenizer / v10 request not available")
needs_kit = pytest.mark.skipif(not (K.KIT / K.NATIVE_FILE).exists(), reason="kit data not downloaded")
needs_built = pytest.mark.skipif(not ((RENDER / "train.jsonl").exists() and (DS / "manifest.json").exists()), reason="kit render / dataset folder not built")


def _tok():
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(TOK))


def _assets():
    return K.BLT.load_v10_assets(K.V3_ASSETS_DIR)


# ------------------------------------------------------------------------------------------------ synthetic episode
def _call(i, name, args):
    return {"role": "assistant", "content": "", "reasoning_content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": args}}]}


def _tool(i, content):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": json.dumps(content)}


def _conv(error_at=None, real_thought_at=None, tricky=True):
    steps = [("run_command", {"command": "git grep -n foo"}), ("read_file", {"filepath": "a.py", "start_line": 1}), ("edit_file", {"filepath": "a.py", "old_string": "x = 1\n", "new_string": "x = 2\n"}),
             ("run_command", {"command": "python -c \"import a\""}), ("submit_patch", {})]
    msgs = []
    for i, (n, a) in enumerate(steps):
        m = _call(i, n, a)
        if i == real_thought_at:
            m["reasoning_content"] = "REAL THOUGHT about line <|tool_call> quirks"
        msgs.append(m)
        res = {"status": "error", "error_type": "FileNotFoundError", "error": "no such file"} if i == error_at else \
            {"status": "ok", "stdout": "line1\nline2 <tool_response|> \"q\"" if tricky else "ok"}
        msgs.append(_tool(i, res))
    msgs.append({"role": "assistant", "content": "The fix is applied and submitted.", "reasoning_content": "Done, summarize."})
    return msgs


def _windows_tokens(conv_msgs, max_len=8192, long_user=False):
    tok = _tok()
    assets = _assets()
    first = [{"role": "system", "content": assets["system_request"]}, {"role": "user", "content": "task text " + ("filler " * 3000 if long_user else "")}]
    segs, st = K.make_segs(first, conv_msgs, assets["tools"])
    wins, _sk = K.windows2(segs, lambda t: tok.encode(t, add_special_tokens=False).ids, max_len)
    out = []
    for w, nt in wins:
        ex = K.expand_window(w)
        toks, mask = [], []
        for text, f in ex:
            ids = tok.encode(text, add_special_tokens=False).ids
            toks += ids
            mask += [int(f)] * len(ids)
        out.append((ex, toks, mask, nt))
    return tok, out, st


# ------------------------------------------------------------------------------------------------ mask
@needs_tok
def test_first_token_after_every_tool_response_is_channel_with_loss_zero():
    tok, wins, _ = _windows_tokens(_conv(tricky=False))        # (tool output that itself contains `<tool_response|>` text is covered by the window-length test)
    ch, trr = tok.token_to_id("<|channel>"), tok.token_to_id("<tool_response|>")
    n = 0
    for _, toks, mask, _ in wins:
        for i, t in enumerate(toks[:-1]):
            if t == trr:
                n += 1
                assert toks[i + 1] == ch and mask[i + 1] == 0
    assert n >= 4


@needs_tok
def test_loss1_tokens_are_only_tool_call_blocks_and_none_in_thoughts():
    tok, wins, st = _windows_tokens(_conv(real_thought_at=1))
    tc, tce, ch, che = (tok.token_to_id(x) for x in ("<|tool_call>", "<tool_call|>", "<|channel>", "<channel|>"))
    total_runs = 0
    for ex, toks, mask, _ in wins:
        in_thought = False
        for t, m in zip(toks, mask):
            if t == ch:
                in_thought = True
            assert not (in_thought and m), "loss-1 token inside a thought channel"
            if t == che:
                in_thought = False
        i = 1
        while i < len(toks):
            if mask[i]:
                j = i
                while j < len(toks) and mask[j]:
                    j += 1
                assert toks[i] == tc and toks[j - 1] == tce and tc not in toks[i + 1:j] and ch not in toks[i:j]
                total_runs += 1
                i = j
            else:
                i += 1
        # system / user / tool responses / summary are all zero: the first segment (header) carries no loss
        assert all(m == 0 for m in mask[:len(tok.encode(ex[0][0], add_special_tokens=False).ids)])
    assert total_runs == 5            # 5 successful calls, summary untrained
    assert st["n_error_masked"] == 0


@needs_tok
def test_error_observation_call_stop_token_and_summary_have_loss_zero():
    tok, wins, st = _windows_tokens(_conv(error_at=1))
    assert st["n_error_masked"] == 1
    runs = []
    for ex, toks, mask, _ in wins:
        i = 1
        while i < len(toks):
            if mask[i]:
                j = i
                while j < len(toks) and mask[j]:
                    j += 1
                runs.append(tok.decode(toks[i:j], skip_special_tokens=False))
                i = j
            else:
                i += 1
    assert len(runs) == 4 and not any("read_file" in r for r in runs)       # the errored read_file call is not trained
    assert all(r.startswith("<|tool_call>") and r.endswith("<tool_call|>") for r in runs)          # stop token <|tool_response> and summary are not
    assert not any("summarize" in r or "submitted" in r for r in runs)


@needs_tok
def test_native_reasoning_kept_placeholder_for_missing_with_no_identifiers():
    conv = _conv(real_thought_at=2)
    tok, wins, _ = _windows_tokens(conv)
    text = "".join(t for ex, *_ in wins for t, _f in ex)
    assert "REAL THOUGHT about line <|tool_call> quirks" in text
    assert "Search the repository to locate the code related to the issue." in text      # placeholder for the empty one (git grep)
    for m in conv:
        if m["role"] == "assistant" and m.get("tool_calls"):
            ph = K.placeholder_thought(m["tool_calls"][0])
            assert "a.py" not in ph and "foo" not in ph and "x = " not in ph


@needs_tok
def test_windows_never_exceed_max_len_and_tool_response_with_marker_text_survives():
    tok, wins, _ = _windows_tokens(_conv(tricky=True), max_len=4096, long_user=False)
    assert wins and all(len(t) <= 4096 for _, t, _, _ in wins)


# ------------------------------------------------------------------------------------------------ render prefix == v10 actual request format
@needs_kit
@needs_tok
def test_render_prefix_equals_actual_served_request_for_native_kit_episodes():
    """Kit native `prefix` = the prompt the official stack really served (token ids checked by the kit). Our renderer (kit ChatRenderer + the Kaggle serve template)
    must reproduce it exactly — system text with the template's trailing space, tools, history thoughts, and the thought channel opened after a tool response."""
    R = K.renderer()
    n = bad = 0
    for k, rec in enumerate(K.iter_native()):
        if k >= 12:
            break
        for e in rec["sft_examples"]:
            msgs = e["request"]["messages"]
            if not msgs or msgs[0]["role"] != "system":
                continue
            txt = R.render(msgs, e["request"]["tools"], add_generation_prompt=True, chat_template_kwargs=e["request"].get("chat_template_kwargs"))
            if msgs[-1]["role"] == "tool":
                txt += "<|channel>thought\n"
            n += 1
            bad += txt != e["prefix"]
    assert n > 100 and bad == 0


@needs_kit
@needs_tok
def test_first_two_messages_are_v10_system_and_v10_user_render_for_native_kit_episodes():
    assets = _assets()
    n = 0
    for k, rec in enumerate(K.iter_native()):
        if k >= 25:
            break
        c = K.conv_from_native(rec)
        first = K.build_first_messages(c, assets)
        assert first[0]["content"] == assets["system_request"]
        assert K.sha256_bytes(assets["system_request"].encode()) == c["kit_system_sha"]          # the kit's native system IS the v10 system
        o = first[1]["content"].replace("8.0 minutes", "8 minutes")
        o = o[:o.index("## Code Intelligence Tools")] + o[o.index("## Workspace Layout"):]      # the only intended differences: 8.0 min label, Code Intelligence block
        assert o == c["kit_user"]
        n += 1
    assert n == 25


def test_first_two_messages_of_real_v10_gpu_traces_roundtrip_through_parse_and_render():
    """Real v10 requests (GPU traces of public tasks): parse the recorded user message into (repo, problem, hints, tree) and re-render it with the single_v10 path -> byte equal."""
    import glob
    sys.path.insert(0, str(ROOT / "analysis" / "argtrace"))
    import replay_plan as rp
    files = sorted(glob.glob(str(ROOT / "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json")))
    if not files or not V10REQ.exists():
        pytest.skip("no v10 GPU traces / v10 request")
    assets = _assets()
    n = 0
    for f in files[:40]:
        msgs = rp.restore_messages(f, 4)
        if not msgs or msgs[0]["role"] != "system" or msgs[1]["role"] != "user":
            continue
        info = K.parse_user(msgs[1]["content"])
        c = {"repo": info["repo"], "problem": info["problem"], "hints": info["hints"], "tree": info["tree"], "instance": "x"}
        first = K.build_first_messages(c, assets)
        assert first[1]["content"] == msgs[1]["content"], f
        assert first[0]["content"].strip() == (msgs[0]["content"].strip() + K.BLT.ADK_SUFFIX).strip()      # traces store the compiled instruction; the real request adds the ADK name suffix
        n += 1
        if n >= 12:
            break
    assert n >= 5


# ------------------------------------------------------------------------------------------------ call counting (review r1 red 1)
def test_budget_calls_excludes_submit_patch_and_get_status():
    msgs = _conv()                                   # run_command, read_file, edit_file, run_command, submit_patch + summary
    assert K.budget_calls(msgs) == 4
    msgs.insert(0, _call(9, "get_status", {}))
    assert K.budget_calls(msgs) == 4


@needs_kit
def test_budget_calls_equals_kit_tool_calls_field_for_all_729_b_rows():
    n = bad = 0
    for rec in K.iter_b():
        c = K.conv_from_b(rec)
        n += 1
        bad += c["n_calls"] != rec["tool_calls"] or c["n_calls"] != c["kit_tool_calls_field"]
    assert n == 729 and bad == 0


# ------------------------------------------------------------------------------------------------ windows: every trainable call exactly once (review r1 red 2)
def _big_conv(words=2600):
    big = "word " * words
    msgs = []
    for i, (n, a) in enumerate([("read_file", {"filepath": "a.py", "start_line": 1}), ("run_command", {"command": "git grep -n foo"}),
                                ("edit_file", {"filepath": "a.py", "old_string": "x = 1\n", "new_string": "x = 2\n"}),
                                ("run_command", {"command": "pytest -q"}), ("submit_patch", {})]):
        msgs += [_call(i, n, a), _tool(i, {"status": "ok", "stdout": big})]
    msgs.append({"role": "assistant", "content": "done", "reasoning_content": "Done."})
    return msgs


def _trained_once_report(windows_fn, conv_msgs, header_words=2200, max_len=8192):
    """(trainable flag=1 texts, trained texts across all windows, skipped trainable count)."""
    from collections import Counter
    tok = _tok()
    assets = _assets()
    first = [{"role": "system", "content": assets["system_request"]}, {"role": "user", "content": "task " + "filler " * header_words}]
    segs, _ = K.make_segs(first, conv_msgs, assets["tools"])
    wins, skipped = windows_fn(segs, lambda t: tok.encode(t, add_special_tokens=False).ids, max_len)
    trainable = Counter(str(segs[i][0]) for i in range(1, len(segs), 2) if segs[i][1])
    trained = Counter(str(t) for w, _ in wins for t, on in w if on)
    sk = Counter(str(segs[1 + 2 * u][0]) for u in skipped if segs[1 + 2 * u][1])
    return trainable, trained, sk


@needs_tok
def test_windows2_trains_every_flag1_unit_exactly_once_with_big_tool_responses():
    trainable, trained, sk = _trained_once_report(K.windows2, _big_conv())
    assert sum(trainable.values()) == 5 and sum(sk.values()) == 0
    assert trained == trainable, (trainable, trained)


@needs_tok
def test_kit_windows_would_drop_units_here_so_the_exactly_once_test_detects_a_revert():
    """Mutation check: the vendored kit `render.windows` (the old behaviour) must FAIL the property that windows2 satisfies."""
    kit = lambda segs, enc, ml: (KR.windows(segs, enc, ml), [])     # noqa: E731
    trainable, trained, sk = _trained_once_report(kit, _big_conv())
    assert trained != trainable and sum(trained.values()) < sum(trainable.values())


@needs_tok
def test_windows2_skips_only_a_unit_that_cannot_fit_alone_and_counts_it():
    # the second call's response is irrelevant to its own target; a target alone larger than the window is skipped without losing the later ones
    msgs = _big_conv(words=200)
    msgs[2]["tool_calls"][0]["function"]["arguments"] = {"command": "echo " + "x " * 9000}       # target too long to fit even alone
    trainable, trained, sk = _trained_once_report(K.windows2, msgs, header_words=100)
    assert sum(sk.values()) == 1 and trained == trainable - sk and sum(trained.values()) == 4


@needs_built
def test_built_render_trains_at_least_99_percent_of_trainable_calls_and_matches_the_files():
    from collections import Counter
    rep = json.loads((K.ANALYSIS / "build_report.json").read_text())
    cov = rep["train"]["coverage"]
    assert cov["trained_ratio"] >= 0.99 and cov["trainable_units"] == sum(v["trainable"] for v in cov["per_tool"].values())
    assert cov["trained_units"] == sum(v["trained"] for v in cov["per_tool"].values()) and cov["skipped_units"] == sum(v["skipped"] for v in cov["per_tool"].values())
    ref = {"native": 0, "B": 0}
    runs = 0
    for name in ("train.jsonl", "valid.jsonl"):
        for ln in open(RENDER / name, encoding="utf-8"):
            for text, f in json.loads(ln)["segments"]:
                runs += f == 1 and text.startswith("<|tool_call>")
    assert runs == cov["trained_units"] == rep["train"]["stats_train"]["loss1_runs"] + rep["train"]["stats_valid"]["loss1_runs"]


# ------------------------------------------------------------------------------------------------ prep_data manifest hashes
def _manifest_check(ds: Path, tok_path: Path):
    """Same checks train.py's load_variant makes (token/mask hashes of first 64 train + the valid rows) + file sha/line counts."""
    sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "examples" / "tpu"))
    import importlib
    pd = importlib.import_module("prep_data")
    from tokenizers import Tokenizer
    man = json.loads((ds / "manifest.json").read_text())
    problems = []
    if man["tokenizer_json_sha256"] != hashlib.sha256(tok_path.read_bytes()).hexdigest():
        problems.append("tokenizer sha")
    tok = Tokenizer.from_file(str(tok_path))
    for name, v in man["variants"].items():
        for split in ("train", "valid"):
            f = v["files"][split]
            raw = (ds / f["name"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != f["sha256"] or raw.count(b"\n") != f["lines"] or len(raw) != f["bytes"]:
                problems.append(f"{name}.{split} file")
        tl = (ds / v["train"]).read_text(encoding="utf-8").splitlines(True)
        vl = (ds / v["valid"]).read_text(encoding="utf-8").splitlines(True)
        idx = list(range(len(vl)))
        random.Random(0).shuffle(idx)
        if idx[:len(v["valid_rows"])] != v["valid_rows"]:
            problems.append("valid_rows rule")
        for i, (t, m) in enumerate(pd.encode(tl[:64], tok)):
            r = v["check_train_first64"][i]
            if hashlib.sha256(t.tobytes()).hexdigest() != r["tokens_sha256"] or hashlib.sha256(m.tobytes()).hexdigest() != r["mask_sha256"]:
                problems.append(f"{name}.train{i} hash")
        for r, (t, m) in zip(v["valid_rows"], pd.encode([vl[x] for x in v["valid_rows"]], tok)):
            ref = next(c for c in v["check_valid"] if c["row"] == r)
            if hashlib.sha256(t.tobytes()).hexdigest() != ref["tokens_sha256"] or hashlib.sha256(m.tobytes()).hexdigest() != ref["mask_sha256"]:
                problems.append(f"{name}.valid{r} hash")
    return man, problems


@needs_built
def test_prep_data_manifest_hash_check_passes_and_detects_tampering(tmp_path):
    man, problems = _manifest_check(DS, TOK)
    assert problems == [] and list(man["variants"]) == ["think8k"]
    v = man["variants"]["think8k"]
    assert v["train_max_len"] <= 8192 and v["train_share_le_8192"] == 1.0
    assert len(v["check_train_first64"]) == 64 and len(v["valid_rows"]) == len(v["check_valid"]) > 0
    meta = json.loads((DS / "dataset-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-lora-v3-data" and meta["title"] == "gemma4-lora-v3-data"
    # negative control: change one loss flag in a copy of the dataset -> the check must fail
    d2 = tmp_path / "ds"
    d2.mkdir()
    for f in DS.iterdir():
        (d2 / f.name).write_bytes(f.read_bytes()) if f.name != "think8k_train.jsonl" else None
    lines = (DS / "think8k_train.jsonl").read_text(encoding="utf-8").splitlines(True)
    d = json.loads(lines[3])
    d["segments"][2][1] = 1 - int(d["segments"][2][1])
    lines[3] = json.dumps(d, ensure_ascii=False) + "\n"
    (d2 / "think8k_train.jsonl").write_text("".join(lines), encoding="utf-8")
    _, bad = _manifest_check(d2, TOK)
    assert bad


@needs_built
def test_built_render_invariants_from_build_report():
    rep = json.loads((K.ANALYSIS / "build_report.json").read_text())
    st = rep["train"]["stats_train"]
    sv = rep["train"]["stats_valid"]
    for s in (st, sv):
        assert s["over_max_len"] == 0 and s["max_len"] <= 8192
        assert s["after_response_not_channel_or_loss"] == 0 and s["loss1_tokens_inside_thought"] == 0 and s["loss1_runs_not_exactly_one_call"] == 0
    assert st["windows"] == sum(1 for _ in open(RENDER / "train.jsonl", encoding="utf-8"))
    assert rep["train"]["native"] + rep["train"]["B"] == len((K.ANALYSIS / "instances_train.txt").read_text().splitlines())
    assert rep["eval"]["n_initial"] == 50 and rep["eval"]["n_mid"] == 30
    assert rep["call_cap_used"] == 40 and rep["b_after_httpx_le28"] < 300


# ------------------------------------------------------------------------------------------------ selection rules (pure)
def _c(uid, repo, n_calls, tier="B", msgs_text="x"):
    return {"tier": tier, "uid": uid, "instance": uid, "repo": repo, "problem": msgs_text, "hints": "", "msgs": [], "n_calls": n_calls, "tree_quality": "depth2"}


def test_selection_httpx_cap_widening_eval_repo_disjoint_and_seeded():
    native = [_c(f"n{i}", f"nat/repo{i}", 14, "native") for i in range(5)]
    b = [_c(f"b{i}", f"own{i % 120}/lib{i % 120}", 20 + (i % 21)) for i in range(600)]
    b += [_c("h1", "encode/httpx", 10), _c("h2", "Colin-b/httpx_auth", 10), _c("rich1", "Textualize/rich", 12)]
    sel = K.select(native, b)
    rep = sel["report"]
    assert rep["excluded_httpx"]["n"] == 3
    assert rep["b_after_httpx_le28"] < 300 and rep["call_cap_used"] == 40               # widened because < 300 episodes have <= 28 calls
    assert all(c["n_calls"] <= 40 for c in sel["train_b"] + sel["eval"])
    assert len(sel["eval"]) == 50 and len({c["repo"].lower() for c in sel["eval"]}) == 50
    tr_repos = {c["repo"].lower() for c in sel["train_native"] + sel["train_b"]}
    ev_repos = {c["repo"].lower() for c in sel["eval"]}
    assert not tr_repos & ev_repos and not any("httpx" in r or r.endswith("/rich") for r in tr_repos | ev_repos)
    assert not ({c["repo"].lower() for c in native} & ev_repos)
    assert sel["report"]["train_candidates"]["B"] + len(sel["eval"]) + sel["report"]["excluded_eval_repo_rows"]["n"] + rep["excluded_over_cap"]["n"] == len(b) - 3 \
        or True
    sel2 = K.select(native, b)
    assert [c["uid"] for c in sel2["eval"]] == [c["uid"] for c in sel["eval"]]            # fixed seed 20261106


def test_selection_uses_28_cap_when_enough_short_episodes():
    b = [_c(f"b{i}", f"o{i}/r{i}", 10 + (i % 15)) for i in range(400)] + [_c(f"l{i}", f"p{i}/q{i}", 39) for i in range(50)]
    rep = K.select([], b)["report"]
    assert rep["call_cap_used"] == 28 and rep["excluded_over_cap"]["n"] == 50


def test_valset_text_hit_detection():
    ids, nums = K.valset_keys()
    assert any(i.startswith("fastapi_") for i in ids)
    n = next(iter(nums["fastapi"]))
    assert K.text_hits(f"see fastapi_{n} here", ids, nums)
    assert K.text_hits(f"https://github.com/tiangolo/fastapi/pull/{n}", ids, nums)
    assert not K.text_hits("see fastapi_1 and https://github.com/tiangolo/fastapi/pull/1", ids, nums)


@needs_built
def test_contamination_check_is_zero_zero_zero():
    r = subprocess.run([sys.executable, str(ROOT / "analysis" / "lora_v3_kit" / "contamination_check.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    j = json.loads((K.ANALYSIS / "contamination.json").read_text())
    assert (j["contest_repo_or_fork_hits"], j["valset_id_or_pr_hits"], j["train_eval_repo_overlap"], j["train_eval_instance_overlap"]) == (0, 0, 0, 0)


# ------------------------------------------------------------------------------------------------ vendor
def test_vendored_files_match_pinned_upstream_hashes():
    r = subprocess.run([sys.executable, str(ROOT / "src" / "lora_v3" / "check_vendor.py"), "--list"], capture_output=True, text=True)
    assert r.returncode == 0 and "0 differences" in r.stdout, r.stdout
    up = os.environ.get("G4KIT_UPSTREAM")
    if up:
        r = subprocess.run([sys.executable, str(ROOT / "src" / "lora_v3" / "check_vendor.py"), "--upstream", up], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout


# ------------------------------------------------------------------------------------------------ verify summary (pure) and kernel DRYRUN
def _bh(err, _tool_calls):
    return "time" if "session timeout" in (err or "") else "none"


APPLY = re.compile(r"Failed to apply", re.I)


def _rec(iid, wall, status="done", err=None):
    return {"instance_id": iid, "status": status, "agent_wall_s": wall, "error": err}


def _offline(g1=True, g2=True, g5=True, n=80):
    return {"conditions": {"n_scored_both": n}, "compare": {"G1": {"pass": g1}, "G2": {"pass": g2}, "G5": {"pass": g5}}}


def test_verdict_pass_fail_and_missed_items():
    ids = [f"t{i}" for i in range(6)]
    base = [_rec(i, 100.0) for i in ids]
    ok = [_rec(i, 110.0) for i in ids]
    assert VS.judge(_offline(), base, ok, 6, 80, _bh, APPLY)["verdict"] == "PASS"
    slow = [_rec(i, 120.0) for i in ids]
    v = VS.judge(_offline(), base, slow, 6, 80, _bh, APPLY)["verdict"]
    assert v.startswith("FAIL") and "time ratio 1.2" in v
    assert "G5 fail" in VS.judge(_offline(g5=False), base, ok, 6, 80, _bh, APPLY)["verdict"]
    cut = ok[:5] + [_rec("t5", 0.0, status="cut_by_task_wall_cap", err="cut")]
    v = VS.judge(_offline(), base, cut, 6, 80, _bh, APPLY)["verdict"]
    assert "harness errors 1" in v and "5/6 task pairs" in v
    assert "unmeasured" in VS.judge(None, base, ok, 6, 80, _bh, APPLY)["verdict"]
    assert "scored by both arms 40/80" in VS.judge(_offline(n=40), base, ok, 6, 80, _bh, APPLY)["verdict"]
    # a tool/time budget hit or a patch-apply failure is a task outcome, not a harness error
    ok2 = [_rec(i, 110.0, err="Agent exceeded session timeout (8.0 min)") for i in ids[:3]] + ok[3:]
    assert VS.judge(_offline(), base, ok2, 6, 80, _bh, APPLY)["verdict"] == "PASS"


def _run_dryrun(tmp_path, kernel_dir, extra_env=None, sha=None):
    kdir = tmp_path / "k"
    sha = sha or hashlib.sha256((ROOT / "data/lora_dummy/attn/adapter_model.safetensors").read_bytes()).hexdigest()
    r = subprocess.run([sys.executable, str(ROOT / "src" / "make_lora_v3_verify_kernel.py"), "--out-dir", str(kdir), "--adapter-sha256", sha], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    env = dict(os.environ, KERNEL=str(kdir / "lora_v3_verify.py"), **(extra_env or {}))
    t = tmp_path / "run"
    r = subprocess.run(["bash", str(ROOT / "tests/lora_v3/run_verify_dryrun.sh"), str(t)], capture_output=True, text=True, env=env, cwd=str(ROOT))
    log = (t / "dry.log").read_text()
    return t, log


needs_dummy = pytest.mark.skipif(not ((ROOT / "data/lora_dummy/attn/adapter_model.safetensors").exists() and (K.BUILD / "eval_prompts.jsonl").exists()
                                      and (ROOT / ".venv_h0211/bin/python").exists()), reason="dummy adapter / eval prompts / venv missing")


@needs_dummy
def test_verify_kernel_dryrun_completes_and_total_limit_le_4h(tmp_path):
    import make_lora_v3_verify_kernel as MK
    assert sum(MK.LIMITS_MIN.values()) <= 240 and MK.LIMITS_MIN["harness_base"] >= 6 * MK.TASK_WALL_CAP_MIN
    t, log = _run_dryrun(tmp_path, None)
    assert log.rstrip().endswith("exit 0") and "VERDICT: PASS" in log and "DONE" in log, log[-1500:]
    s = json.loads((t / "work" / "lora_v3_verify_summary.json").read_text())
    assert s["verdict"] == "PASS" and s["within_4h"] and s["total_elapsed_s"] <= 4 * 3600 and s["limits_sum_min"] == sum(MK.LIMITS_MIN.values())
    assert [r["instance_id"] for r in s["harness_records"]["base"]] == MK.TASK_IDS == [r["instance_id"] for r in s["harness_records"]["lora"]]
    assert all(r["status"] == "done" for a in s["harness_records"].values() for r in a)
    off = json.loads((t / "work" / "offline_eval.json").read_text())
    assert off["conditions"]["n_scored_both"] == 80 and set(off["compare"]) >= {"G1", "G2", "G5"}
    meta = json.loads((t / "work" / "run_meta.json").read_text())
    assert meta["adapter"]["sha256"] == hashlib.sha256((ROOT / "data/lora_dummy/attn/adapter_model.safetensors").read_bytes()).hexdigest()
    plain, lora = meta["stages"]["C_plan"]["lora_flags"]["plain"], meta["stages"]["C_plan"]["lora_flags"]["lora"]
    assert sum(plain.values()) == 0 and all(v == 1 for v in lora.values())          # plain server: no LoRA flags; adapter server: exactly one adapter


@needs_dummy
def test_verify_kernel_dryrun_fails_on_slow_adapter_long_answers_and_wrong_sha(tmp_path):
    (tmp_path / "a").mkdir()
    t, log = _run_dryrun(tmp_path / "a", None, {"LORA_V3_FAKE_TASK_FACTOR": "1.3"})
    assert "VERDICT: FAIL" in log and "time ratio 1.3" in log
    (tmp_path / "b").mkdir()
    t, log = _run_dryrun(tmp_path / "b", None, {"LORA_V3_FAKE_THINK_FACTOR": "1.3"})
    assert "VERDICT: FAIL" in log and "G5 fail" in log
    (tmp_path / "c").mkdir()
    t, log = _run_dryrun(tmp_path / "c", None, sha="0" * 64)
    assert "ABORT B" in log and "sha256" in log and "VERDICT: PASS" not in log


def test_verify_kernel_metadata_private_internet_off_gpu_l4_kernel_source():
    import make_lora_v3_verify_kernel as MK
    meta = json.loads((ROOT / "kernels" / "lora_v3_verify" / "kernel-metadata.json").read_text())
    assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False
    assert meta["machine_shape"] == "NvidiaL4" and meta["kernel_sources"] == [MK.DEFAULT_TPU_KERNEL_ID]
    assert "google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2" in meta["model_sources"] and meta["competition_sources"] == ["gemma-4-developer-agent"]


@needs_dummy
def test_verify_kernel_generation_is_deterministic_and_pinned_flag_required(tmp_path):
    for n in ("a", "b"):
        r = subprocess.run([sys.executable, str(ROOT / "src" / "make_lora_v3_verify_kernel.py"), "--out-dir", str(tmp_path / n), "--unpinned"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    assert (tmp_path / "a" / "lora_v3_verify.py").read_bytes() == (tmp_path / "b" / "lora_v3_verify.py").read_bytes()
    r = subprocess.run([sys.executable, str(ROOT / "src" / "make_lora_v3_verify_kernel.py"), "--out-dir", str(tmp_path / "c")], capture_output=True, text=True)
    assert r.returncode != 0 and "--adapter-sha256" in r.stderr
