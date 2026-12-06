"""Tests for LoRA v5 stage 1 (kanban t_5400271f): src/lora_v5/kit_build.py — teacher trajectories with their restored thoughts -> training windows.
Needs the downloaded data (data/lora_v3_kit, data/lora_v5_src/restored.jsonl, data/lora_v4_build) and the swegemma 0.2.11 venv; skipped otherwise.
Run: tests/lora_v5/run_tests.sh -q

What is checked (D1): the mask invariant (steps without a thought, CJK steps, steps whose call ended in an error observation have 0 loss tokens; trained steps exactly one
loss-1 run `<|channel>thought\\n .. <channel|><|tool_call>..<tool_call|><|tool_response>` and are trained once), the cleaning rules one by one, the shell-wrapper removal, the budget lines
(teacher 40 / native 28), contamination checks that read the thoughts, native windows copied byte for byte, and two builds with identical sha. The mutation tests change one thing and
require the checks to fail, so a green result cannot be a vacuous check.
"""
import copy
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v5"))
KIT_BUILD_PATH = Path(os.environ.get("KIT_BUILD_V5", ROOT / "src" / "lora_v5" / "kit_build.py"))      # tests/lora_v5/mutants.py points this at a one-line-changed copy
_spec = importlib.util.spec_from_file_location("kit_build_v5", KIT_BUILD_PATH)
try:
    K = importlib.util.module_from_spec(_spec)
    sys.modules["kit_build_v5"] = K
    _spec.loader.exec_module(K)
except Exception as e:  # noqa: BLE001  (swegemma venv missing)
    pytest.skip(f"kit_build not importable: {e}", allow_module_level=True)
RT = K.RT

pytestmark = pytest.mark.skipif(not (K.RESTORED.exists() and (K.KIT / RT.B_FILES[0]).exists() and (K.V4_RENDER / "train.jsonl").exists()), reason="kit / restored / v4 data missing")
N_REAL = 4


@pytest.fixture(scope="module")
def env():
    from tokenizers import Tokenizer
    return {"tok": Tokenizer.from_file(str(K.TOK_PATH)), "assets": K.BLT.load_v10_assets(K.V3_ASSETS_DIR), "Scanner": RT.load_scanner_class(), "valset": K.valset_keys()}


@pytest.fixture(scope="module")
def real(env):
    recs = {r["instance"]: r for r in map(json.loads, open(K.RESTORED, encoding="utf-8"))}
    cands = sorted(RT.candidate_ids()[0])[:N_REAL]
    kit = RT.load_kit_rows(set(cands))
    convs = [(K.conv_from_b(kit[i]), recs[i]) for i in cands]
    outs = [K.render_episode(copy.deepcopy(c), r["steps"], r["root"], tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"]) for c, r in convs]
    return {"convs": convs, "outs": outs, "recs": recs}


def call_msg(i, name, args):
    return {"role": "assistant", "content": "", "reasoning_content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": args}}]}


def tool_msg(i, content):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": json.dumps(content)}


ROOT_DIR = "/workspace/x__y__1.0"
CJK_TEXT = "我们先看看这个文件"


def synthetic(thought_hits_valset=False):
    """6 steps: 0 trained (wrapped command, path in the text) / 1 no text / 2 CJK / 3 error observation with text / 4 only a heading (emptied by cleaning) / 5 trained submit."""
    msgs = [call_msg(0, "run_command", {"command": RT.wrapper("/workspace", "ls")}), tool_msg(0, {"status": "success", "stdout": "a.py"}),
            call_msg(1, "run_command", {"command": RT.wrapper("/workspace", "echo step1")}), tool_msg(1, {"status": "success", "stdout": "step1"}),
            call_msg(2, "read_file", {"filepath": "a.py"}), tool_msg(2, {"status": "success", "content": "x = 1"}),
            call_msg(3, "read_file", {"filepath": "nope.py"}), tool_msg(3, {"status": "error", "error_message": "no such file"}),
            call_msg(4, "run_command", {"command": RT.wrapper("/workspace", "echo step4")}), tool_msg(4, {"status": "success", "stdout": "step4"}),
            call_msg(5, "submit_patch", {}), tool_msg(5, {"status": "success", "patch_size": 10})]

    def part(t):
        return {"src": "content", "by": "action", "text": t}
    first_text = f"Let me look at {ROOT_DIR}/a.py first."
    if thought_hits_valset:
        first_text += " This is like fastapi_14463."
    steps = [{"parts": [part(first_text)]}, {"parts": []}, {"parts": [part(CJK_TEXT)]}, {"parts": [part("The file may not exist, let me try it.")]},
             {"parts": [part("## Phase 6. FIX IMPLEMENTATION")]}, {"parts": [part("## Phase 8. FINAL REVIEW\nAll set, submit.")]}]
    c = {"tier": "B", "uid": "x__y-1", "instance": "x__y-1", "repo": "x/y", "problem": "Fix the bug in a.py.", "hints": "", "tree": "./a.py\n./setup.py", "tree_quality": "depth1",
         "msgs": msgs, "n_calls": K.budget_calls(msgs), "kit_id": "synthetic"}
    return c, steps


# ------------------------------------------------------------------------------------------------ cleaning rules (unit)
def test_clean_phase_heading_removes_only_that_line(env):
    S = env["Scanner"]
    p = lambda t: [{"src": "content", "by": "action", "text": t}]   # noqa: E731
    r = K.clean_step_text(p("## Phase 6. FIX IMPLEMENTATION\nNow I edit the file.\nWe are still in Phase 6 of the plan."), ROOT_DIR, S)
    assert r["text"] == "Now I edit the file.\nWe are still in Phase 6 of the plan." and r["heading_lines"] == 1
    r = K.clean_step_text(p("### Phase 2: x\n\n#Phase 4 y\nbody\nPhase 3 starts here\n# Phase  7"), ROOT_DIR, S)
    assert r["text"] == "body\nPhase 3 starts here" and r["heading_lines"] == 3
    r = K.clean_step_text(p("# Introduction\nA heading without a phase number stays."), ROOT_DIR, S)
    assert r["heading_lines"] == 0 and r["text"].startswith("# Introduction")
    r = K.clean_step_text(p("## Phase 6. FIX IMPLEMENTATION"), ROOT_DIR, S)
    assert r["text"] == "" and r["emptied"] is True


def test_clean_path_cjk_sanitize_order_and_strip(env):
    S = env["Scanner"]
    parts = [{"src": "content", "by": "action", "text": f"  See {ROOT_DIR}/src/a.py and {ROOT_DIR}\n"}, {"src": "think", "by": "planning", "text": "Second part. api_key=ABCDEFGHIJKLMNOP1234"}]
    r = K.clean_step_text(parts, ROOT_DIR, S)
    assert r["text"].startswith("See /workspace/src/a.py and /workspace\n\nSecond part.") and ROOT_DIR not in r["text"] and r["path_repl"] == 2
    assert "[REDACTED_" in r["text"] and r["sanitize"]            # lora_sanitize.py Scanner is applied, counts reported
    assert K.clean_step_text([{"src": "content", "by": "action", "text": CJK_TEXT}], ROOT_DIR, S)["cjk"] is True
    assert K.clean_step_text([{"src": "content", "by": "action", "text": "plain english"}], ROOT_DIR, S)["cjk"] is False
    assert K.clean_step_text([], ROOT_DIR, S)["raw_chars"] == 0


def test_openhands_tool_names_are_not_removed_but_counted(env):
    r = K.clean_step_text([{"src": "content", "by": "action", "text": "Use execute_bash to run it. Then continue."}], ROOT_DIR, env["Scanner"])
    assert r["text"] == "Use execute_bash to run it. Then continue." and r["openhands_tool_names"] == 1      # rule: no sentence deletion


def test_unwrap_removes_public_sft_and_keeps_inner_command():
    msgs = [call_msg(0, "run_command", {"command": RT.wrapper("/workspace", "ls -la\ncd src && pwd")}), call_msg(1, "run_command", {"command": RT.wrapper("/workspace/python", "ls")}),
            call_msg(2, "run_command", {"command": "echo plain"}), call_msg(3, "read_file", {"filepath": "a.py"})]
    n = K.unwrap_commands(msgs)
    assert n == {"wrapped": 2, "wrapped_with_cwd_other_than_workspace": 1}
    assert [m["tool_calls"][0]["function"]["arguments"].get("command") for m in msgs[:3]] == ["ls -la\ncd src && pwd", "ls", "echo plain"]
    assert "__public_sft" not in json.dumps(msgs)


def test_budget_lines_teacher_40_native_28(env, real):
    c = real["convs"][0][0]
    t, n = K.build_first_messages(c, env["assets"], 40), K.build_first_messages(c, env["assets"], 28)
    assert "- Tool calls allowance: 40 calls" in t[1]["content"] and "- Tool calls allowance: 28 calls" in n[1]["content"]
    a, b = t[1]["content"].split("\n"), n[1]["content"].split("\n")
    assert len(a) == len(b) and [i for i in range(len(a)) if a[i] != b[i]] == [next(i for i, x in enumerate(a) if "Tool calls allowance" in x)]
    assert t[0] == n[0]                                              # the v10 system prompt is unchanged
    nat = json.loads(open(K.V4_RENDER / "train.jsonl", encoding="utf-8").readline())["segments"][0][0]
    assert "- Tool calls allowance: 28 calls" in nat                 # native windows (v4) say 28
    teacher_window0 = real["outs"][0]["lines"][0]["segments"][0][0]
    assert "- Tool calls allowance: 40 calls" in teacher_window0 and "Tool calls allowance: 28" not in teacher_window0


# ------------------------------------------------------------------------------------------------ the mask invariant, synthetic episode with every category
def test_synthetic_every_category_and_mask(env):
    c, steps = synthetic()
    out = K.render_episode(c, steps, ROOT_DIR, tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])
    cats = [s["cat"] for s in out["steps"]]
    assert cats == ["trained", "no_text", "cjk", "error_observation", "emptied_by_cleaning", "trained"]
    loss = [s["loss_tokens"] for s in out["steps"]]
    assert loss[0] > 0 and loss[5] > 0 and loss[1] == loss[2] == loss[3] == loss[4] == 0           # the invariant, per step
    assert [s["on_windows"] for s in out["steps"]] == [1, 0, 0, 0, 0, 1]
    inv = K.mask_invariants([out["steps"]])
    assert inv["untrained_steps_with_loss"] == 0 and inv["trained_steps_more_than_once_or_without_loss"] == 0
    lines = out["lines"]
    chk = K.check_window_lines(lines, [ROOT_DIR])
    assert chk["trained_turns"] == 2 and chk["bad_shape"] == 0 and chk["public_sft_windows"] == 0 and chk.get("loss1_piece_outside_a_turn", 0) == 0
    assert chk.get("thought_has_original_root", 0) == 0 and chk.get("thought_phase_heading", 0) == 0 and chk.get("thought_cjk", 0) == 0
    st = K.window_stats(lines, env["tok"])
    assert st["loss1_runs"] == 2 and st["loss1_runs_not_exactly_one_thought_call_turn"] == 0
    text = "".join(t for ln in lines for t, _ in ln["segments"])
    loss_text = "".join(t for ln in lines for t, f in ln["segments"] if f)
    assert "Let me look at /workspace/a.py first." in loss_text and "All set, submit." in loss_text          # path replaced, heading line gone
    assert "Phase 6" not in text and "Phase 8" not in text and CJK_TEXT not in text                       # heading lines removed everywhere; CJK text is not even shown
    assert "The file may not exist, let me try it." in text and "The file may not exist" not in loss_text   # error step: history only
    assert "<tool_response|><|tool_call>call:run_command{command:<|\"|>echo step1" in text                 # empty thought: no channel, the call follows the response directly
    assert "<tool_response|><|tool_call>call:run_command{command:<|\"|>echo step4" in text
    assert "__public_sft" not in text and "echo step1" in text and "ls" in text
    assert out["wrap"]["wrapped"] == 3


def test_contamination_check_reads_the_thoughts(env):
    c, steps = synthetic(thought_hits_valset=True)
    out = K.render_episode(c, steps, ROOT_DIR, tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])
    assert any(h[1] == "fastapi_14463" for h in out["hits"])
    c, steps = synthetic()
    assert K.render_episode(c, steps, ROOT_DIR, tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])["hits"] == []
    assert K.contest_repo_hit("tiangolo/FastAPI") and K.contest_repo_hit("someone/rich") and K.contest_repo_hit("encode/httpx") and not K.contest_repo_hit("pallets/flask")


# ------------------------------------------------------------------------------------------------ mutations: the checks must fail
def test_mutation_flag_on_a_step_without_thought_is_refused(env):
    c, steps = synthetic()
    msgs = c["msgs"]
    K.unwrap_commands(msgs)
    infos, cats, shown = K.classify_steps(msgs, steps, ROOT_DIR, env["Scanner"])
    cm = K.apply_thoughts(msgs, shown)
    first = K.build_first_messages(c, env["assets"])
    good = [1 if x == "trained" else 0 for x in cats]
    K.make_segs(first, cm, env["assets"]["tools"], good)                                    # control: accepted
    for bad_step in (1, 2, 4):                                                              # no text / CJK (text not shown) / emptied by cleaning: no thought to train
        flags = list(good)
        flags[bad_step] = 1
        with pytest.raises(K.ConvError):
            K.make_segs(first, cm, env["assets"]["tools"], flags)
    assert cats[3] == "error_observation" and good[3] == 0                                  # the error step HAS a shown thought; classify_steps (not make_segs) keeps its flag at 0


def test_mutation_loss_on_untrained_step_is_detected(env):
    c, steps = synthetic()
    out = K.render_episode(c, steps, ROOT_DIR, tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])
    lines = copy.deepcopy(out["lines"])
    n = 0
    for ln in lines:                                          # switch loss on for every loss-0 segment that is a bare call (a step without thought)
        for seg in ln["segments"]:
            if seg[0].startswith("<|tool_call>call:run_command{command:<|\"|>echo step1") or seg[0].startswith("<|tool_call>call:run_command{command:<|\"|>echo step4"):
                seg[1] = 1
                n += 1
    assert n >= 1
    chk = K.check_window_lines(lines)
    st = K.window_stats(lines, env["tok"])
    assert chk.get("loss1_piece_outside_a_turn", 0) >= 1 or chk.get("bad_shape", 0) >= 1
    assert st["loss1_runs_not_exactly_one_thought_call_turn"] >= 1
    # step-level audit: a fake audit row with loss on a CJK / error / no-text step must be counted as a violation
    for cat in ("no_text", "cjk", "error_observation", "emptied_by_cleaning"):
        bad = [{"cat": cat, "loss_tokens": 5, "on_windows": 1}]
        assert K.mask_invariants([bad])["untrained_steps_with_loss"] == 1
    assert K.mask_invariants([[{"cat": "trained", "loss_tokens": 0, "on_windows": 1}]])["trained_steps_more_than_once_or_without_loss"] == 1
    assert K.mask_invariants([[{"cat": "trained", "loss_tokens": 9, "on_windows": 2}]])["trained_steps_more_than_once_or_without_loss"] == 1


def test_mutation_public_sft_and_leftover_cleaning_are_detected():
    seg = [["<|channel>thought\n## Phase 3. X\nread /workspace/a__b__1.0/x.py 我们\n<channel|>", 1], ["<|tool_call>call:run_command{command:<|\"|>__public_sft_output=1<|\"|>}<tool_call|>", 1], ["<|tool_response>", 1]]
    chk = K.check_window_lines([{"segments": seg}], ["/workspace/a__b__1.0"])
    assert chk["public_sft_windows"] == 1 and chk["thought_phase_heading"] == 1 and chk["thought_cjk"] == 1 and chk["thought_has_original_root"] == 1 and chk["thought_leftover_root_like"] == 1
    seg2 = [["<|channel>thought\n\n<channel|>", 1], ["<|tool_call>call:run_command{command:<|\"|>ls<|\"|>}<tool_call|>", 1], ["<|tool_response>", 1]]
    assert K.check_window_lines([{"segments": seg2}])["empty_thought"] == 1


# ------------------------------------------------------------------------------------------------ real episodes
def test_real_episodes_invariants_and_windows(env, real):
    inv = K.mask_invariants([o["steps"] for o in real["outs"]])
    assert inv["untrained_steps_with_loss"] == 0 and inv["trained_steps_more_than_once_or_without_loss"] == 0
    assert inv["steps_by_category"].get("trained", 0) > 20 and inv["steps_by_category"].get("no_text", 0) > 0
    lines = [ln for o in real["outs"] for ln in o["lines"]]
    chk = K.check_window_lines(lines, [r["root"] for _, r in real["convs"]])
    assert chk["bad_shape"] == chk["empty_thought"] == chk["public_sft_windows"] == chk.get("loss1_piece_outside_a_turn", 0) == 0
    assert chk.get("thought_cjk", 0) == chk.get("thought_phase_heading", 0) == chk.get("thought_has_original_root", 0) == chk.get("thought_leftover_root_like", 0) == 0
    st = K.window_stats(lines, env["tok"])
    assert st["over_max_len"] == 0 and st["max_len"] <= K.MAX_LEN and st["loss1_runs_not_exactly_one_thought_call_turn"] == 0
    trained = sum(1 for o in real["outs"] for s in o["steps"] if s["cat"] == "trained")
    assert st["loss1_runs"] == trained == chk["trained_turns"]            # one loss-1 run per trained step, nothing else carries loss
    for o in real["outs"]:
        assert not o["skipped_trainable"] and sum(1 for s in o["steps"] if s["cat"] == "trained") > 0
        assert all(s["on_windows"] == 1 for s in o["steps"] if s["cat"] == "trained")


def test_real_steps_without_text_get_no_thought_channel(env, real):
    """For a step the restored text is empty the history shows no thought channel at all (serving template with empty reasoning), and it carries no loss."""
    c, rec = real["convs"][0]
    empty_steps = [i for i, s in enumerate(rec["steps"]) if not any(p["text"].strip() for p in s["parts"])]
    assert empty_steps
    out = real["outs"][0]
    assert all(out["steps"][i]["cat"] == "no_text" and out["steps"][i]["loss_tokens"] == 0 for i in empty_steps)
    text = "".join(t for ln in out["lines"] for t, _ in ln["segments"])
    assert "<tool_response|><|tool_call>" in text


# ------------------------------------------------------------------------------------------------ whole build twice (small), native copied byte for byte
def test_two_small_builds_are_identical_and_native_is_copied(tmp_path):
    import subprocess
    outs = []
    for i in range(2):
        b, a = tmp_path / f"b{i}", tmp_path / f"a{i}"
        # a real CLI run (the worker processes re-import the file by its path, so it cannot be driven through the renamed test module)
        r = subprocess.run([sys.executable, str(KIT_BUILD_PATH), "all", "--limit", "3", "--workers", "2", "--build-dir", str(b), "--analysis-dir", str(a)],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append((b / "render_8192" / "train.jsonl", b / "render_8192" / "valid.jsonl", a / "build_report.json", a / "instances_train.txt"))
    for x, y in zip(*outs):
        assert K.sha256_file(x) == K.sha256_file(y)
    train, valid = outs[0][0].read_bytes(), outs[0][1].read_bytes()
    v4 = (K.V4_RENDER / "train.jsonl").read_bytes()
    assert train.endswith(v4 + v4) and valid == (K.V4_RENDER / "valid.jsonl").read_bytes() and K.sha256_bytes(valid) == K.EXPECTED_V4_VALID_SHA
    assert train.count(b"__public_sft") == 0
    rep = json.loads(outs[0][2].read_text())
    assert rep["episodes"]["rendered"] == 3 and rep["d1"]["mask_invariant_ok"] and rep["d1"]["contamination_zero"] and rep["d1"]["public_sft_zero"]


def test_tpu_estimate_model_reproduces_v3_and_v4_numbers():
    v4 = K.tpu_estimate(1368)                          # v4: 1,368 windows per epoch, 2 epochs, 2 windows per step
    assert v4["steps"] == 1368 and abs(v4["total_hours_conservative_0.75"] - 1.814) < 0.001        # docs/lora_v4_prep.md C12: 1,368 x 2.80 s + 0.75 h = 1.814 h
    assert K.tpu_estimate(4513)["steps"] == 4514       # v3: 4,513 windows -> 2,257 steps per epoch, 4,514 steps in total (docs 작업총정리 'LoRA v3 TPU 학습 완료')
