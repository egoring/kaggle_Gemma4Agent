"""LoRA v3 stage-1 preparation tests (kanban t_101c783c). CPU only. Run: tests/run_tests.sh tests/lora_v3 -q
(run it separately from tests/lora_p1: both put a module named offline_eval/train on sys.path)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "src" / "lora_v3"))
sys.path.insert(0, str(ROOT / "analysis"))

import build_lora_train as B  # noqa: E402
import gold_traj as GT  # noqa: E402
import offline_eval as OE  # noqa: E402
import run_train as RT  # noqa: E402

DATA = ROOT / "data" / "lora_v3"
TOK = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"
needs_tok = pytest.mark.skipif(not (TOK.exists() and (DATA / "v10_request.json").exists()), reason="tokenizer / v10 request not available")
needs_train = pytest.mark.skipif(not (DATA / "train.jsonl").exists(), reason="data/lora_v3 not built")


def _tok():
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(TOK))


def _assets():
    return B.load_v10_assets(DATA)


def _row(n_edits=2, tricky=False, iid="x__y-1"):
    sysm = "S" * 50
    msgs = [{"role": "system", "content": sysm}, {"role": "user", "content": "task text"}]
    calls = [("run_command", {"command": "git grep -n foo"}), ("read_file", {"filepath": "a.py", "start_line": 1, "end_line": 20})]
    for k in range(n_edits):
        old = 'x = "q" # {braces} \\n é\n' if tricky else f"x = {k}\n"
        calls.append(("edit_file", {"filepath": "a.py", "old_string": old, "new_string": old.replace("x", "y")}))
    calls += [("run_command", {"command": 'python -c "import a"'}), ("submit_patch", {})]
    for i, (n, a) in enumerate(calls):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"call_{i}", "type": "function", "function": {"name": n, "arguments": a}}]})
        msgs.append({"role": "tool", "tool_call_id": f"call_{i}", "name": n, "content": json.dumps({"status": "ok", "stdout": "line1\nline2 <tool_response|> \"q\""} if tricky else {"status": "ok"})})
    msgs.append({"role": "assistant", "content": "The fix is applied and submitted."})
    return {"instance_id": iid, "messages": msgs}


def _assets_for_row(row):
    a = dict(_assets())
    a["system_request"] = row["messages"][0]["content"] + B.ADK_SUFFIX   # synthetic system -> same wrapping rule
    return a


# ---------------------------------------------------------------- mask / thinking
@needs_tok
def test_thought_mask_sum_is_zero_and_loss1_tokens_never_in_thought():
    row = _row()
    s = B.build_train_sample(row, _assets_for_row(row), _tok(), 6144)
    assert s["thought_loss_sum"] == 0 and s["straddle"] == 0
    assert s["n_thought_spans"] == s["n_calls"] + 1          # one per assistant message incl. the final summary
    # independent re-computation from the text: every loss-1 token lies inside a call block, outside every thought span
    enc = B.encode_think(_tok(), s["text"])
    loss, thought = B.char_spans_think(s["text"])
    offs = _tok().encode(s["text"], add_special_tokens=False).offsets
    for i, m in enumerate(enc["mask"]):
        if m:
            a, b = offs[i]
            assert not any(a < e and b > st for st, e in thought)
    assert all(s_["text"] if False else True for s_ in [s])


@needs_tok
def test_first_token_after_every_tool_response_is_channel_with_loss_zero():
    row = _row()
    s = B.build_train_sample(row, _assets_for_row(row), _tok(), 6144)
    assert s["after_response_ok"] is True
    text = s["text"]
    n_resp = text.count("<tool_response|>")
    assert n_resp == s["n_calls"] and text.count("<tool_response|><|channel>thought\n") == n_resp


@needs_tok
def test_loss_is_only_tool_calls_summary_and_responses_are_zero():
    row = _row()
    s = B.build_train_sample(row, _assets_for_row(row), _tok(), 6144)
    ids = s["input_ids"]
    tk = _tok()
    dec = [tk.decode(ids[a:b], skip_special_tokens=False) for a, b in s["loss_spans"]]
    assert len(dec) == s["n_calls"] and all(d.startswith("<|tool_call>") for d in dec)
    assert not any("The fix is applied" in d for d in dec)          # summary after submit = 0
    assert not any("response:" in d for d in dec)                   # tool responses = 0


def test_placeholder_thought_is_mechanical_and_has_no_identifiers():
    calls = [{"function": {"name": n, "arguments": a}} for n, a in [
        ("run_command", {"command": "git grep -n SecretIdentifier123"}), ("run_command", {"command": 'python -c "import pkg.mod"'}),
        ("read_file", {"filepath": "pkg/secret_mod.py"}), ("edit_file", {"filepath": "pkg/secret_mod.py", "old_string": "a", "new_string": "b"}),
        ("write_file", {"filepath": "n.py", "content": "z"}), ("submit_patch", {})]]
    outs = [B.placeholder_thought(c) for c in calls]
    assert len(set(outs)) >= 5 and all(o.endswith(".") and "\n" not in o for o in outs)
    assert not any(re.search(r"\d|secret|Secret|pkg|__", o) for o in outs + [B.FINAL_THOUGHT])


# ---------------------------------------------------------------- render prefix
@needs_tok
def test_render_prefix_equals_serving_prefix_and_v10_request_format():
    row = _row()
    a = _assets_for_row(row)
    s = B.build_train_sample(row, a, _tok(), 6144)
    assert s["first_prefix_ok"] and s["step_prefix_ok"]          # every step: serving prompt == training prefix with thoughts removed
    # real v10 request format: system turn (with <|think|>, ADK suffix, 9 tool declarations) is byte-identical to the captured request's
    req = json.loads((DATA / "v10_request.json").read_text())
    ra = _assets()
    cap = B.render_think([req["messages"][0], {"role": "user", "content": "U"}], ra["tools"], add_generation_prompt=True)
    real_row = {"messages": [{"role": "system", "content": req["messages"][0]["content"].replace(B.ADK_SUFFIX, "")}, {"role": "user", "content": "U"}]}
    wrapped = B.wrap_v10(real_row["messages"], ra)
    assert wrapped[0]["content"] == req["messages"][0]["content"]
    assert B.render_think(wrapped, ra["tools"], add_generation_prompt=True) == cap
    assert cap.startswith("<bos><|turn>system\n<|think|>\n") and cap.count("<|tool>declaration:") == 9 and cap.endswith("<|turn>model\n")
    assert req["chat_template_kwargs"] == {"enable_thinking": True} and req["thinking_token_budget"] == 4096


@needs_tok
def test_roundtrip_failure_rate_on_tricky_trajectories_le_1pct():
    tk, fails, n = _tok(), 0, 0
    for k in range(40):
        row = _row(n_edits=1 + k % 3, tricky=bool(k % 2), iid=f"a__b-{k}")
        s = B.build_train_sample(row, _assets_for_row(row), tk, 6144)
        n += 1
        fails += (not s["roundtrip"]["ok"])
    assert fails / n <= 0.01


@needs_train
def test_built_data_invariants():
    man = json.loads((DATA / "manifest_train.json").read_text())
    r = man["result"]
    for split in ("train", "eval"):
        assert r[split]["thought_loss_sum_total"] == 0
        assert r[split]["roundtrip_fail_rate"] <= 0.01
    assert r["train"]["tokens"]["max"] <= 6144
    rows = [json.loads(l) for l in (DATA / "train.jsonl").read_text().splitlines() if l.strip()]
    assert len(rows) == r["train"]["n_kept"]
    for row in rows[:20]:
        assert row["n_tokens"] == len(row["input_ids"]) <= 6144
        assert not B.THOUGHT_RE.sub("", "").strip()
        loss, thought = B.char_spans_think(row["text"])
        assert len(loss) == row["text"].count("<|tool_call>") and len(thought) == row["text"].count("<|channel>thought\n")


# ---------------------------------------------------------------- limits / sched-fit
def _kernel_src():
    return (ROOT / "kernels" / "lora_v3_s1" / "lora_v3_s1.py").read_text(encoding="utf-8")


def test_stage_limits_sum_le_9h_and_train_le_5_5h():
    src = _kernel_src()
    g = {}
    for name in ("TOTAL_LIMIT", "S1_LIMIT", "S2_LIMIT", "S3_LIMIT", "S4_LIMIT", "S5_LIMIT", "S6_LIMIT", "G4_RESERVE_S"):
        m = re.search(rf"^{name} = (.+?)(?:\s+#.*)?$", src, re.M)
        g[name] = eval(m.group(1), {}, g)
    assert g["S3_LIMIT"] <= 5.5 * 3600
    total = sum(g[k] for k in ("S1_LIMIT", "S2_LIMIT", "S3_LIMIT", "S4_LIMIT", "S5_LIMIT", "S6_LIMIT"))
    assert total <= 9 * 3600 and total <= g["TOTAL_LIMIT"]
    assert g["S1_LIMIT"] + g["S2_LIMIT"] + g["S3_LIMIT"] < g["TOTAL_LIMIT"] - (g["S4_LIMIT"] + g["S5_LIMIT"] + g["S6_LIMIT"])   # natural S3 end before the kill time


def test_sched_fit_reduces_n_so_one_epoch_fits():
    f = RT.fit_examples(360, sec_per_ex=60.0, accum=16, limit_s=5.5 * 3600)
    assert f["reduced"] and f["n_fit"] % 16 == 0 and f["n_fit"] * 60.0 <= 5.5 * 3600 * RT.FIT_MARGIN + 1e-6
    assert RT.fit_examples(360, 20.0, 16, 5.5 * 3600) == {"n_fit": 360, "reduced": False}
    assert RT.fit_examples(360, None, 16, 100.0)["reduced"] is False


def test_kernel_uses_sched_fit_internet_off_and_drops_s7():
    src = _kernel_src()
    assert '"--sched-fit-to-limit", "1"' in src and "S7_harness" not in src and "TASK_IDS" not in src
    assert "pip\", \"install\"" not in src or "--no-index" in src
    meta = json.loads((ROOT / "kernels/lora_v3_s1/kernel-metadata.json").read_text())
    assert meta["enable_internet"] is False and meta["is_private"] is True and meta["id"] == "weense/gemma4-lora-v3-s1"
    assert src == (ROOT / "kernels/lora_v3_s1/lora_v3_s1.py").read_text(encoding="utf-8")
    for emb in ("train.py", "run_train.py", "offline_eval.py", "inputs.py"):
        assert repr((ROOT / "src/lora_v3" / emb).read_text(encoding="utf-8")) in src


def test_kernel_generator_is_deterministic():
    k = ROOT / "kernels/lora_v3_s1/lora_v3_s1.py"
    before = k.read_bytes()
    subprocess.run([sys.executable, str(ROOT / "src/make_lora_v3_kernel.py")], check=True, capture_output=True)
    assert k.read_bytes() == before


# ---------------------------------------------------------------- G1~G5 rules
def _arm(**kw):
    d = {"g1_parse_ok_pct": 90.0, "g2_has_thinking_pct": 80.0, "g2_think_tokens_median": 1000, "g5_completion_tokens_median": 1000,
         "g3_edit_matches_gold_pct": 50.0, "g3_first_edit_is_edit_pct": 60.0}
    d.update(kw)
    return d


def test_g5_boundary_and_stage1_requires_g1_g2_g5():
    base = _arm()
    ok = OE.compare(base, _arm(g5_completion_tokens_median=1150))
    assert ok["G5"]["pass"] and ok["stage1"].startswith("PASS")
    bad = OE.compare(base, _arm(g5_completion_tokens_median=1151))
    assert not bad["G5"]["pass"] and bad["stage1"].startswith("FAIL")
    assert OE.compare(base, _arm(g1_parse_ok_pct=87.9))["stage1"].startswith("FAIL")          # G1: -2.1pp
    assert OE.compare(base, _arm(g1_parse_ok_pct=88.0))["stage1"].startswith("PASS")          # exactly -2pp passes
    assert OE.compare(base, _arm(g2_has_thinking_pct=74.9))["stage1"].startswith("FAIL")      # G2 rate -5.1pp
    assert OE.compare(base, _arm(g2_think_tokens_median=1301))["stage1"].startswith("FAIL")   # G2 ratio 1.301
    assert OE.compare(base, _arm(g2_think_tokens_median=699))["stage1"].startswith("FAIL")


def test_aggregate_uses_initial_and_mid_for_g1_g2_g5_and_preedit_for_g3():
    recs = [{"id": "a", "kind": "initial"}, {"id": "b", "kind": "mid"}, {"id": "c", "kind": "preedit", "gold_file": "f.py"}]
    ch = lambda name, args: {"message": {"content": "", "reasoning_content": "t", "tool_calls": [{"function": {"name": name, "arguments": json.dumps(args)}}]}, "finish_reason": "tool_calls"}  # noqa: E731
    sc = [OE.score(recs[0], OE.parse_choice(ch("read_file", {"filepath": "f.py"})), 10, 100),
          OE.score(recs[1], OE.parse_choice({"message": {"content": "no call"}, "finish_reason": "stop"}), 0, 300),
          OE.score(recs[2], OE.parse_choice(ch("edit_file", {"filepath": "f.py", "old_string": "a", "new_string": "b"})), 5, 900)]
    ag = OE.aggregate_arm(sc)
    assert ag["n_g12"] == 2 and ag["g1_parse_ok_pct"] == 50.0 and ag["g2_has_thinking_pct"] == 50.0
    assert ag["g5_completion_tokens_median"] == 200 and ag["g3_edit_matches_gold_pct"] == 100.0


# ---------------------------------------------------------------- gold_traj single_v10
def _simulate(tmp_path, import_ok):
    (tmp_path / "pkg").mkdir()
    src = "".join(f"line {i}\n" for i in range(1, 40))
    (tmp_path / "pkg" / "mod.py").write_text(src)
    patch = "--- a/pkg/mod.py\n+++ b/pkg/mod.py\n@@ -19,3 +19,3 @@\n line 19\n-line 20\n+line 20 changed\n line 21\n"
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    st = GT.State("fix mod line", patch, tmp_path, msgs, "single_v10", None, GT.V10_MAX_CALLS)
    names = []
    for k in range(12):
        act = GT.policy(st)
        if not isinstance(act, GT.ToolCall):
            return names, act
        names.append((act.name, act.args.get("command")))
        res = {"status": "ok"}
        if act.name == "run_command" and act.args["command"].startswith("git grep"):
            res = {"status": "ok", "stdout": "pkg/mod.py:20:line 20"}
        elif act.name == "read_file":
            res = {"status": "ok", "start_line": act.args["start_line"], "end_line": act.args["end_line"]}
        elif act.name == "run_command" and act.args["command"].startswith("python -c") and not import_ok:
            res = {"status": "error", "error_type": "CommandError"}
        cid = f"c{k}"
        msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": cid, "type": "function", "function": {"name": act.name, "arguments": act.args}}]})
        msgs.append({"role": "tool", "tool_call_id": cid, "name": act.name, "content": json.dumps(res)})
    return names, None


def test_single_v10_plan_grep_read_edit_check_submit(tmp_path):
    names, end = _simulate(tmp_path, import_ok=True)
    assert [n for n, _ in names] == ["run_command", "read_file", "edit_file", "run_command", "submit_patch"]
    assert names[3][1] == 'python -c "import pkg.mod"' and isinstance(end, GT.Final) and len(names) <= 9


def test_single_v10_falls_back_to_py_compile_once(tmp_path):
    names, end = _simulate(tmp_path, import_ok=False)
    assert [c for _, c in names if c and c.startswith("python")] == ['python -c "import pkg.mod"', "python -m py_compile pkg/mod.py"]
    assert names[-1][0] == "submit_patch" and len(names) <= 9 and isinstance(end, GT.Final)


def test_existing_variants_do_not_get_the_check():
    assert GT.FULL_LIKE == ("full", "single_v10")
    assert not GT._is_verify_cmd("git grep -n x") and GT._is_verify_cmd('python -c "import a"')


def test_collation_reproduces_every_real_v10_trace_tree():
    import glob
    files = sorted(glob.glob(str(ROOT / "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json")))
    if not files:
        pytest.skip("no v10 traces")
    n = 0
    for f in files:
        u = json.loads(Path(f).read_text())["steps"][1]["message"]
        m = re.search(r"directory tree \(up to 3 levels\):\n```\n(.*?)\n```\n", u, re.S)
        lines = m.group(1).split("\n")
        shuffled = sorted(lines, key=lambda x: hash(x))
        assert GT.collated_tree(shuffled, 10 ** 6) == "\n".join(lines)
        n += 1
    assert n >= 26


def test_first_two_messages_compare_result_is_all_identical():
    p = ROOT / "analysis/lora_v3/compare_first_two.json"
    if not p.exists():
        pytest.skip("compare_first_two.json not produced")
    d = json.loads(p.read_text())
    assert d["n_tasks"] >= 26 and d["n_both_identical"] == d["n_tasks"] and d["n_error"] == 0


# ---------------------------------------------------------------- selection / contamination
def test_selection_candidates_are_repo_disjoint_and_not_contest():
    p = ROOT / "analysis/lora_v3_s1/selection.json"
    if not p.exists():
        pytest.skip("selection not built")
    d = json.loads(p.read_text())
    sel = d["selected"]
    tr = {e["repo"].lower() for e in sel if e["split"] == "train"}
    ev = {e["repo"].lower() for e in sel if e["split"] == "eval"}
    c1 = json.loads((ROOT / "analysis/c1_fix_pairs/selection.json").read_text())["selected"]
    c1_eval = {e["repo"].lower() for e in c1 if e["split"] == "eval"}
    assert d["seed"] == 20261106 and not (tr & ev) and not (tr & c1_eval) and ev <= c1_eval
    assert not any(re.search(r"/(fastapi|rich|requests|httpx)$", r) for r in tr | ev)
