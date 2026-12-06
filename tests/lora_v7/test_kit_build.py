"""Tests for LoRA v7 data build (kanban t_1a5485f5): src/lora_v7/kit_build.py — the same 672 teacher fixing steps as v6, but the loss sits ONLY on the edit_file call arguments.
Needs the downloaded data (data/lora_v3_kit, data/lora_v5_src/{restored.jsonl,trajectories.parquet}, data/lora_v4_build) and the swegemma 0.2.11 venv; skipped otherwise.
Run: tests/lora_v7/run_tests.sh -q          (also runs the v5 alignment tests tests/lora_v5/test_restore.py: restore_thoughts.py is shared, unchanged)

What is checked (D1^7): the three v7 changes (1: a trained step's loss tokens are exactly the tokens after `<|tool_call>call:edit_file{` up to and including the closing `}`; the thought, the tool name,
`<tool_call|>` and the turn end are loss 0 and the split call has the same token ids as the unsplit call; 2: teacher windows x3 + native x1; 3: the checkpoint rule is final-first and is written into the manifest),
the v6 rules that stay (rule "나" selection: only edit_file on a file the final patch MODIFIES that is neither a test path nor a top-level file; write_file and submit_patch never trained; the teacher
budget line says 28; a teacher window without a loss token is not written), the v5 rules that stay (cleaning rules one by one, shell-wrapper removal, contamination checks that read the thoughts, native
windows copied byte for byte, two builds with identical sha). The mutation tests change one thing and require the checks to fail (tests/lora_v7/mutants.py runs the one-line-changed copies of kit_build.py
against this file), so a green result cannot be a vacuous check.
"""
import copy
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v7"))
KIT_BUILD_PATH = Path(os.environ.get("KIT_BUILD_V7", ROOT / "src" / "lora_v7" / "kit_build.py"))      # tests/lora_v7/mutants.py points this at a one-line-changed copy
_spec = importlib.util.spec_from_file_location("kit_build_v7", KIT_BUILD_PATH)
try:
    K = importlib.util.module_from_spec(_spec)
    sys.modules["kit_build_v7"] = K
    _spec.loader.exec_module(K)
except Exception as e:  # noqa: BLE001  (swegemma venv missing)
    pytest.skip(f"kit_build not importable: {e}", allow_module_level=True)
RT = K.RT

pytestmark = pytest.mark.skipif(not (K.RESTORED.exists() and (K.KIT / RT.B_FILES[0]).exists() and (K.V4_RENDER / "train.jsonl").exists() and RT.SRC.exists()), reason="kit / restored / source / v4 data missing")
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
    patches = K.load_model_patches({recs[i]["id"] for i in cands})
    convs = []
    for i in cands:
        c = K.conv_from_b(kit[i])
        c["model_patch"] = patches[recs[i]["id"]]
        convs.append((c, recs[i]))
    outs = [K.render_episode(copy.deepcopy(c), r["steps"], r["root"], tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"]) for c, r in convs]
    return {"convs": convs, "outs": outs, "recs": recs}


def call_msg(i, name, args):
    return {"role": "assistant", "content": "", "reasoning_content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": args}}]}


def tool_msg(i, content):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": json.dumps(content)}


ROOT_DIR = "/workspace/x__y__1.0"
CJK_TEXT = "我们先看看这个文件"
OK_RES = {"status": "success"}


def _hdr(a, b=None, mode=""):
    b = b or a
    return f"diff --git a/{a} b/{b}\n{mode}index 111..222 100644\n--- a/{a}\n+++ b/{b}\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"


# one file of every kind the rule "나" must tell apart (patch status | path kind):
#   pkg/a.py, pkg/b.py modified | nested  = the only trainable edit targets      top.py modified | top-level      tests/test_a.py modified | test path
#   repro.py new | top-level   pkg/c.py new | nested   pkg/before.py -> pkg/after.py renamed   pkg/gone.py deleted
PATCH = (_hdr("pkg/a.py") + _hdr("pkg/b.py") + _hdr("top.py") + _hdr("tests/test_a.py") + _hdr("repro.py", mode="new file mode 100644\n") + _hdr("pkg/c.py", mode="new file mode 100644\n")
         + "diff --git a/pkg/before.py b/pkg/after.py\nsimilarity index 90%\nrename from pkg/before.py\nrename to pkg/after.py\n" + _hdr("pkg/gone.py", mode="deleted file mode 100644\n"))
PATCH_FILES = {"pkg/a.py": "modified", "pkg/b.py": "modified", "top.py": "modified", "tests/test_a.py": "modified", "repro.py": "new", "pkg/c.py": "new",
               "pkg/before.py": "renamed", "pkg/after.py": "renamed", "pkg/gone.py": "deleted"}


def episode(specs, patch=PATCH, thought_hits_valset=False):
    """specs = [(tool, args, thought text or None, tool result)] -> (conv dict, restored steps)."""
    msgs, steps = [], []
    for i, (tool, args, thought, res) in enumerate(specs):
        msgs += [call_msg(i, tool, args), tool_msg(i, res)]
        steps.append({"parts": [{"src": "content", "by": "action", "text": thought}] if thought else []})
    c = {"tier": "B", "uid": "x__y-1", "instance": "x__y-1", "repo": "x/y", "problem": "Fix the bug in pkg/a.py.", "hints": "", "tree": "./pkg/a.py\n./setup.py", "tree_quality": "depth1",
         "msgs": msgs, "n_calls": K.budget_calls(msgs), "kit_id": "synthetic", "model_patch": patch}
    return c, steps


def synthetic(thought_hits_valset=False, patch=PATCH):
    """19 steps, every category: 0 run_command with a thought (not selected, path in the text) / 1 run_command without text / 2 read_file CJK / 3 read_file with an error observation /
    4 write_file of a file that is NOT in the patch / 5 edit_file pkg/a.py (modified nested: TRAINED) / 6 edit_file ./pkg/b.py (`./` form: TRAINED) / 7 write_file /workspace/pkg/c.py with only a heading /
    8 run_command with a thought / 9 edit_file pkg/a.py with an error observation / then one step per kind the rule excludes, each with a good thought:
    10 edit_file top.py (modified, top-level) / 11 edit_file tests/test_a.py (modified, test path) / 12 edit_file repro.py (new, top-level) / 13 edit_file pkg/c.py (new, nested) /
    14 edit_file pkg/after.py (renamed) / 15 edit_file pkg/gone.py (deleted) / 16 write_file pkg/a.py (modified nested file, rewritten whole) / 17 edit_file pkg/b.py (TRAINED) / 18 submit_patch."""
    first_text = f"Let me look at {ROOT_DIR}/pkg/a.py first."
    if thought_hits_valset:
        first_text += " This is like fastapi_14463."
    ed = lambda fp, o, n: {"filepath": fp, "old_string": o, "new_string": n}   # noqa: E731
    return episode([
        ("run_command", {"command": RT.wrapper("/workspace", "ls")}, first_text, {"status": "success", "stdout": "pkg"}),
        ("run_command", {"command": RT.wrapper("/workspace", "echo step1")}, None, {"status": "success", "stdout": "step1"}),
        ("read_file", {"filepath": "pkg/a.py"}, CJK_TEXT, {"status": "success", "content": "x = 1"}),
        ("read_file", {"filepath": "nope.py"}, "The file may not exist, let me try it.", {"status": "error", "error_message": "no such file"}),
        ("write_file", {"filepath": "scratch_repro.py", "content": "print(1)"}, "I write a reproduction script.", OK_RES),
        ("edit_file", ed("pkg/a.py", "x = 1", "x = 2"), "Now the fix in a.py.", OK_RES),
        ("edit_file", ed("./pkg/b.py", "y = 1", "y = 2"), "The same change in b.py.", OK_RES),
        ("write_file", {"filepath": "/workspace/pkg/c.py", "content": "z = 3"}, "## Phase 6. FIX IMPLEMENTATION", OK_RES),
        ("run_command", {"command": RT.wrapper("/workspace", "echo step8")}, "Run the tests.", {"status": "success", "stdout": "step8"}),
        ("edit_file", ed("pkg/a.py", "zzz", "x = 3"), "One more edit that fails.", {"status": "error", "error_message": "old_string not found"}),
        ("edit_file", ed("top.py", "a = 1", "a = 2"), "A change in the top-level module.", OK_RES),
        ("edit_file", ed("tests/test_a.py", "t = 1", "t = 2"), "Adjust the existing test.", OK_RES),
        ("edit_file", ed("repro.py", "r = 1", "r = 2"), "Tune my reproduction script.", OK_RES),
        ("edit_file", ed("pkg/c.py", "c = 1", "c = 2"), "Touch up the new module.", OK_RES),
        ("edit_file", ed("pkg/after.py", "m = 1", "m = 2"), "An edit in the renamed file.", OK_RES),
        ("edit_file", ed("pkg/gone.py", "g = 1", "g = 2"), "An edit before the file is deleted.", OK_RES),
        ("write_file", {"filepath": "pkg/a.py", "content": "x = 4"}, "Rewrite a.py as a whole.", OK_RES),
        ("edit_file", ed("pkg/b.py", "y = 2", "y = 5"), "Second fix in b.py.", OK_RES),
        ("submit_patch", {}, "## Phase 8. FINAL REVIEW\nAll set, submit.", {"status": "success", "patch_size": 10}),
    ], patch=patch)


EXPECTED_CATS = (["not_selected", "no_text", "cjk", "error_observation", "not_selected", "trained", "trained", "emptied_by_cleaning", "not_selected", "error_observation"]
                 + ["not_selected"] * 7 + ["trained", "not_selected"])
TRAINED_STEPS = (5, 6, 17)


def long_episode(trained_pattern):
    """Units alternate by `trained_pattern` (True = a trained edit_file on pkg/a.py with a thought, False = a run_command with a ~2,000-token output and no thought), so that the
    8,192-token windows are cut inside the episode."""
    big = {"status": "success", "stdout": "word " * 2000}
    specs = []
    for k, t in enumerate(trained_pattern):
        if t:
            specs.append(("edit_file", {"filepath": "pkg/a.py", "old_string": f"x = {k}", "new_string": f"x = {k + 1}"}, f"Fix number {k} in a.py.", OK_RES))
        else:
            specs.append(("run_command", {"command": RT.wrapper("/workspace", f"echo {k}")}, None, big))
    return episode(specs)


def render(env, c, steps, root=ROOT_DIR):
    return K.render_episode(c, steps, root, tok=env["tok"], assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])


def loss_runs(lines, tok):
    """The decoded text of every loss-1 run of the windows, tokenized per segment like the trainer (this is what the model is trained to produce)."""
    res = []
    for ln in lines:
        ids, mk = [], []
        for t, f in ln["segments"]:
            e = tok.encode(t, add_special_tokens=False).ids
            ids += e
            mk += [int(f)] * len(e)
        i = 1
        while i < len(ids):
            if mk[i] and not mk[i - 1]:
                j = i
                while j < len(ids) and mk[j]:
                    j += 1
                res.append(tok.decode(ids[i:j], skip_special_tokens=False))
                i = j
            else:
                i += 1
    return res


def args_text(fp, old, new):
    """The rendered argument region of an edit_file call (keys sorted: filepath, new_string, old_string), up to and including the closing brace."""
    return f'filepath:<|"|>{fp}<|"|>,new_string:<|"|>{new}<|"|>,old_string:<|"|>{old}<|"|>}}'


# ------------------------------------------------------------------------------------------------ v6 change 1: the patch's file list and the step selection (unit)
def test_patch_files_reads_diff_headers():
    r = K.patch_files(PATCH)
    assert r["files"] == PATCH_FILES and r["headers"] == 8 and r["unparsed"] == 0
    p2 = ("diff --git a/src/my pkg/m.py b/src/my pkg/m.py\n--- a/x\n+++ b/x\n"
          "diff --git a/old/a b/x.py b/old/a b/x.py\n"                  # a path that contains ' b/'
          "diff --git a/gone.py b/gone.py\ndeleted file mode 100644\n"
          "diff --git a/before.py b/after.py\nsimilarity index 90%\nrename from before.py\nrename to after.py\n"
          "diff --git \"a/caf\\303\\251.py\" \"b/caf\\303\\251.py\"\n")    # git-quoted name: not read, counted
    r = K.patch_files(p2)
    assert r["files"] == {"src/my pkg/m.py": "modified", "old/a b/x.py": "modified", "gone.py": "deleted", "before.py": "renamed", "after.py": "renamed"}
    assert r["headers"] == 5 and r["unparsed"] == 1
    assert K.patch_files("")["files"] == {} and K.patch_files(None)["headers"] == 0
    assert "diff --git a/in_body.py b/in_body.py" not in K.patch_files("+++ b/x\n context diff --git a/in_body.py b/in_body.py\n")["files"]    # only lines that START with the header count


def test_norm_path_same_rule_as_the_calls():
    assert K.norm_path("a.py") == K.norm_path("./a.py") == K.norm_path("/workspace/a.py") == K.norm_path(f"{ROOT_DIR}/a.py", ROOT_DIR) == "a.py"
    assert K.norm_path("/workspace/pkg/m.py") == "pkg/m.py" and K.norm_path("/workspace") == "" and K.norm_path("./pkg/./m.py") == "pkg/./m.py"
    assert K.norm_path("/tmp/outside.py") == "/tmp/outside.py"                 # not under the workspace: kept as is, never equal to a repo-relative path


def test_step_selected_rule():
    """Rule "나": ONLY edit_file, on a file the final patch MODIFIES, that is neither a test path nor a top-level file."""
    files = PATCH_FILES
    ed = lambda fp: K.step_selected("edit_file", {"filepath": fp}, files)       # noqa: E731
    assert ed("pkg/a.py") and ed("./pkg/b.py") and ed("/workspace/pkg/a.py")                                         # modified + nested: trained, path in the call's three spellings
    assert K.step_selected("edit_file", {"filepath": f"{ROOT_DIR}/pkg/a.py"}, files, ROOT_DIR)                       # the original working folder is mapped to /workspace
    assert not ed("top.py") and not ed("repro.py")                                                                    # top-level: modified and new alike
    assert not ed("tests/test_a.py") and not ed("pkg/test_x.py") and not K.step_selected("edit_file", {"filepath": "pkg/conftest.py"}, {"pkg/conftest.py": "modified"})   # test paths
    assert not ed("pkg/c.py") and not ed("pkg/after.py") and not ed("pkg/before.py") and not ed("pkg/gone.py")        # new / renamed (both paths) / deleted
    assert not ed("pkg/unlisted.py") and not K.step_selected("edit_file", {"filepath": "/tmp/pkg/a.py"}, files) and not K.step_selected("edit_file", {}, files) and not K.step_selected("edit_file", {"filepath": 3}, files)
    assert not K.step_selected("edit_file", {"filepath": "pkg/a.py"}, {})                                              # an empty file list selects nothing
    for fp in ("pkg/a.py", "pkg/c.py", "top.py", "repro.py", "scratch.py"):
        assert not K.step_selected("write_file", {"filepath": fp, "content": "x"}, files)                              # write_file is never trained, whatever the file
    assert not K.step_selected("submit_patch", {}, files) and not K.step_selected("submit_patch", {}, {})              # submit_patch is never trained
    for tool, args in (("run_command", {"command": "ls"}), ("read_file", {"filepath": "pkg/a.py"}), ("get_status", {})):
        assert not K.step_selected(tool, args, files)                            # exploration is never selected, even on a patch file


def test_path_kind_is_part_of_the_selection_rule():
    assert K.path_kind("tests/test_a.py") == "test_path" and K.path_kind("pkg/test_x.py") == "test_path" and K.path_kind("reproduce_issue.py") == "top_level_file" and K.path_kind("pkg/m.py") == "other_nested"
    assert K.path_kind("pkg/tests/helpers.py") == "test_path" and K.path_kind("pkg/m_test.py") == "test_path" and K.path_kind("conftest.py") == "test_path" and K.path_kind("pkg/sub/deep/m.py") == "other_nested"
    assert K.path_kind("setup.py") == "top_level_file" and K.path_kind("docs/conf.py") == "other_nested"


def test_teacher_loss_share_and_the_d1_constants():
    # D1^7-4: teacher x3 / (teacher x3 + native x1)
    assert K.teacher_loss_share(209547, 352377) == pytest.approx(3 * 209547 / (3 * 209547 + 352377))
    assert K.teacher_loss_share(209547, 352377, 1, 1) == pytest.approx(209547 / (209547 + 352377)) and K.teacher_loss_share(209547, 352377, 3, 2) == pytest.approx(3 * 209547 / (3 * 209547 + 2 * 352377))
    assert K.teacher_loss_share(0, 0) is None and K.teacher_loss_share(10, 0) == 1.0 and K.teacher_loss_share(1, 1, 1, 1) == 0.5
    assert K.TRAINED_STEPS_RANGE == (672, 672) and K.MIN_TEACHER_LOSS_SHARE == 0.25 and K.MIN_ARG_LOSS_TOKENS_MEDIAN == 30 and K.ALLOWED_TRAINED_TOOLS == ("edit_file",)
    assert K.TEACHER_REPEAT == 3 and K.NATIVE_REPEAT == 1 and K.MAX_TPU_HOURS == 6.5 and K.TEACHER_CALLS == 28


def test_checkpoint_rule_is_final_first_and_goes_into_the_manifest(tmp_path):
    """Design change 3: the rule (final first, T1 limit 0.2398, NOT the v4/v6 1.05 x min rule) is a constant of the build and is written into the dataset folder's manifest.json."""
    r = K.CHECKPOINT_RULE
    assert r["rule"] == "final_first" and r["limit_native_valid_loss"] == 0.2398 == K.T1_VALID_LOSS_LIMIT
    assert "ckpt_final" in r["use"] and "last checkpoint" in r["if_final_over_limit"] and "1.05" in r["not_used"]
    man = {"source": "x", "format": "y", "tokenizer_json_sha256": "z", "variants": {"think8k": {"train": "a"}}}
    (tmp_path / "manifest.json").write_text(json.dumps(man, indent=1))
    import add_manifest_rule as AM                                             # src/lora_v7/add_manifest_rule.py (on sys.path)
    out = AM.add_rule(tmp_path)
    back = json.loads((tmp_path / "manifest.json").read_text())
    assert back["checkpoint_rule"]["rule"] == "final_first" and back["checkpoint_rule"]["limit_native_valid_loss"] == 0.2398 and back["variants"] == man["variants"] and out == back
    assert {k: v for k, v in back.items() if k != "checkpoint_rule"} == man                                      # nothing else in the manifest is touched


# ------------------------------------------------------------------------------------------------ cleaning rules (unit, v5)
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


# ------------------------------------------------------------------------------------------------ v6 change 2: the budget line is 28
def test_budget_line_is_28_for_teacher_and_native(env, real):
    assert K.TEACHER_CALLS == 28
    c = real["convs"][0][0]
    t, n = K.build_first_messages(c, env["assets"]), K.build_first_messages(c, env["assets"], 28)
    assert t == n and "- Tool calls allowance: 28 calls" in t[1]["content"]                       # the default IS 28
    f = K.build_first_messages(c, env["assets"], 40)
    a, b = f[1]["content"].split("\n"), t[1]["content"].split("\n")
    assert len(a) == len(b) and [i for i in range(len(a)) if a[i] != b[i]] == [next(i for i, x in enumerate(a) if "Tool calls allowance" in x)]      # only that line carries the value
    assert f[0] == t[0]                                                                                    # the v10 system prompt is unchanged
    nat = json.loads(open(K.V4_RENDER / "train.jsonl", encoding="utf-8").readline())["segments"][0][0]
    assert "- Tool calls allowance: 28 calls" in nat                 # native windows (v4) say 28
    for o in real["outs"]:
        head = o["lines"][0]["segments"][0][0]
        assert K.ALLOW_RE.findall(head) == ["28"] and "## Budget: 28 tool calls" in head


def test_window_check_counts_the_budget_line_and_the_tool_of_each_trained_turn():
    H = K.CALL_HEAD
    mk = lambda n, args="filepath:<|\"|>a.py<|\"|>,new_string:<|\"|>1<|\"|>,old_string:<|\"|>0<|\"|>}": [[f"- Tool calls allowance: {n} calls", 0], ["<|channel>thought\nx\n<channel|>", 0], [H, 0], [args, 1], [K.CALL_TAIL, 0], [K.STOP, 0]]   # noqa: E731
    chk = K.check_window_lines([{"segments": mk(28)}, {"segments": mk(40)}, {"segments": mk(28)}])
    assert chk["allowance_28_windows"] == 2 and chk["allowance_other_windows"] == 1
    assert chk["trained_tool_edit_file"] == chk["trained_turns"] == 3 and chk.get("bad_shape", 0) == 0 and chk.get("loss1_piece_outside_a_turn", 0) == 0
    bad = K.check_window_lines([{"segments": mk(28, "filepath:<|\"|>a.py<|\"|>,old_string:<|\"|>0<|\"|>")}])           # an argument piece that does not end with the closing brace
    assert bad["loss1_piece_outside_a_turn"] == 1 and bad["bad_shape"] == 1 and bad.get("trained_turns", 0) == 0


# ------------------------------------------------------------------------------------------------ the mask invariant, synthetic episode with every category
def test_synthetic_every_category_selection_and_mask(env):
    c, steps = synthetic()
    out = render(env, c, steps)
    cats = [s["cat"] for s in out["steps"]]
    assert cats == EXPECTED_CATS
    assert [i for i, s in enumerate(out["steps"]) if s["selected"]] == [5, 6, 9, 17]                  # by the path rule alone, before the thought / error filters (9 = pkg/a.py but an error observation)
    loss = [s["loss_tokens"] for s in out["steps"]]
    assert all(loss[i] > 0 for i in TRAINED_STEPS) and all(loss[i] == 0 for i in range(len(loss)) if i not in TRAINED_STEPS)
    assert [s["on_windows"] for s in out["steps"]] == [1 if i in TRAINED_STEPS else 0 for i in range(len(loss))]
    assert [(s["tool"], s["patch_status"], s["path_kind"]) for s in out["steps"] if s["cat"] == "trained"] == [("edit_file", "modified", "other_nested")] * 3
    inv = K.mask_invariants([out["steps"]])
    assert inv["untrained_steps_with_loss"] == 0 and inv["trained_steps_more_than_once_or_without_loss"] == 0
    lines = out["lines"]
    chk = K.check_window_lines(lines, [ROOT_DIR])
    assert chk["trained_turns"] == 3 and chk["bad_shape"] == 0 and chk["public_sft_windows"] == 0 and chk.get("loss1_piece_outside_a_turn", 0) == 0
    assert chk["trained_tool_edit_file"] == 3 and all(chk.get(f"trained_tool_{t}", 0) == 0 for t in ("submit_patch", "write_file", "run_command", "read_file"))
    assert chk["allowance_28_windows"] == len(lines) and chk.get("allowance_other_windows", 0) == 0
    assert chk.get("thought_has_original_root", 0) == 0 and chk.get("thought_phase_heading", 0) == 0 and chk.get("thought_cjk", 0) == 0
    st = K.window_stats(lines, env["tok"])
    assert st["loss1_runs"] == 3 and st["loss1_runs_not_exactly_one_edit_file_arg_region"] == 0 and st["windows_without_loss_tokens"] == 0
    assert st["loss1_tokens_outside_arg_region"] == 0 and st["loss1_tokens_in_thought_block"] == 0 and st["loss1_tokens_on_call_head_tool_name"] == 0       # D1^7-2 / -3
    assert st["loss1_tokens_on_call_close_token"] == 0 and st["loss1_tokens_on_turn_end_token"] == 0
    # token level: the loss-1 text of the three trained steps is EXACTLY their argument regions (keys sorted: filepath, new_string, old_string), nothing else
    assert loss_runs(lines, env["tok"]) == [args_text("pkg/a.py", "x = 1", "x = 2"), args_text("./pkg/b.py", "y = 1", "y = 2"), args_text("pkg/b.py", "y = 2", "y = 5")]
    assert st["loss1_tokens"] == sum(len(env["tok"].encode(a_, add_special_tokens=False).ids) for a_ in loss_runs(lines, env["tok"])) == sum(loss[i] for i in TRAINED_STEPS)
    text = "".join(t for ln in lines for t, _ in ln["segments"])
    loss_text = "".join(t for ln in lines for t, f in ln["segments"] if f)
    assert loss_text == "".join(loss_runs(lines, env["tok"]))                                                                                # the loss-1 pieces of the file are the argument regions
    for th in ("Now the fix in a.py.", "The same change in b.py.", "Second fix in b.py."):
        assert th in text and th not in loss_text                                                                                           # the thought of a fixing step is SHOWN, loss 0 (v7 change 1)
    assert "call:edit_file" not in loss_text and "<tool_call|>" not in loss_text and "<|tool_response>" not in loss_text and "<|channel>" not in loss_text   # tool name / closing token / turn end / thought: loss 0
    assert "x = 2" in loss_text and "y = 5" in loss_text                                                                                    # the fixing steps' content is trained
    assert "Let me look at /workspace/pkg/a.py first." in text and "Let me look at" not in loss_text                                  # exploration thought: shown in the history (path replaced), loss 0
    assert "I write a reproduction script." in text and "I write a reproduction script." not in loss_text                            # write_file of a file that is not in the patch: loss 0
    assert "Run the tests." in text and "Run the tests." not in loss_text and "The file may not exist, let me try it." in text and "The file may not exist" not in loss_text
    assert "One more edit that fails." in text and "One more edit that fails." not in loss_text                                      # selected but an error observation: history only
    for kept_out in ("A change in the top-level module.", "Adjust the existing test.", "Tune my reproduction script.", "Touch up the new module.", "An edit in the renamed file.",
                     "An edit before the file is deleted.", "Rewrite a.py as a whole.", "All set, submit."):
        assert kept_out in text and kept_out not in loss_text                                                                          # edits the rule excludes, write_file, submit_patch: in the history, loss 0
    assert "Phase 6" not in text and "Phase 8" not in text and CJK_TEXT not in text                                              # heading lines removed everywhere; CJK text is not even shown
    assert "<tool_response|><|tool_call>call:run_command{command:<|\"|>echo step1" in text                                       # empty thought: no channel, the call follows the response directly
    assert "__public_sft" not in text and "echo step1" in text and "echo step8" in text
    assert out["wrap"]["wrapped"] == 3
    assert out["match"]["counts"]["write_file_not_in_patch"] == 1 and out["match"]["counts"]["edit_file_in_patch"] == 10 and out["match"]["counts"]["write_file_in_patch"] == 2      # report only: path-in-patch counts


def test_synthetic_exploration_and_submit_only_trains_nothing(env):
    """run_command / read_file steps carry loss 0 even when their thought is the best thought in the episode and they read the patch file; submit_patch carries no loss either (rule "나")."""
    c, steps = episode([("run_command", {"command": RT.wrapper("/workspace", "cat pkg/a.py")}, "I look at a.py.", {"status": "success", "stdout": "x"}),
                        ("read_file", {"filepath": "pkg/a.py"}, "I read a.py.", {"status": "success", "content": "x"}),
                        ("write_file", {"filepath": "pkg/a.py", "content": "x = 2"}, "I rewrite a.py.", OK_RES),
                        ("submit_patch", {}, "Done.", {"status": "success"})])
    out = render(env, c, steps)
    assert [s["cat"] for s in out["steps"]] == ["not_selected"] * 4 and all(s["loss_tokens"] == 0 and s["on_windows"] == 0 for s in out["steps"])
    assert out["lines"] == []                                                                  # no trained step: no window at all, and no error


def test_episode_without_any_trained_step_gives_no_window_and_no_error(env):
    c, steps = episode([("run_command", {"command": RT.wrapper("/workspace", "ls")}, "I look around.", {"status": "success", "stdout": "a.py"}),
                        ("read_file", {"filepath": "pkg/a.py"}, "I read a.py.", {"status": "success", "content": "x"})])
    out = render(env, c, steps)
    assert out["lines"] == [] and [s["cat"] for s in out["steps"]] == ["not_selected", "not_selected"] and all(s["loss_tokens"] == 0 for s in out["steps"])
    c, steps = episode([("edit_file", {"filepath": "pkg/a.py", "old_string": "x", "new_string": "y"}, None, OK_RES)])          # a fixing step without a thought: nothing to train
    assert render(env, c, steps)["lines"] == []
    c, steps = synthetic()
    del c["model_patch"]
    with pytest.raises(K.ConvError):
        render(env, c, steps)


def test_no_window_without_a_loss_token_and_trained_once(env):
    """Design change 3 + the v5 rule that a unit is trained once: a long episode is cut into several 8,192-token windows; the windows that hold no loss are not written."""
    c, steps = long_episode([True, False, False, False, False, False, False, False])           # one fixing step at the start, then a long exploration tail of ~16k tokens
    out = render(env, c, steps)
    assert len(out["lines"]) == 1 and K.window_stats(out["lines"], env["tok"])["windows_without_loss_tokens"] == 0 and out["steps"][0]["on_windows"] == 1
    c, steps = long_episode([True, False] * 8)                                                  # fixing steps all along: several windows, every one with loss, no step twice
    out = render(env, c, steps)
    assert len(out["lines"]) >= 3
    st = K.window_stats(out["lines"], env["tok"])
    assert st["windows_without_loss_tokens"] == 0 and st["over_max_len"] == 0 and st["loss1_runs"] == 8
    assert all(s["on_windows"] == 1 for s in out["steps"] if s["cat"] == "trained") and K.mask_invariants([out["steps"]])["trained_steps_more_than_once_or_without_loss"] == 0


def test_contamination_check_reads_the_thoughts(env):
    c, steps = synthetic(thought_hits_valset=True)
    out = render(env, c, steps)
    assert any(h[1] == "fastapi_14463" for h in out["hits"])             # the hit sits in a thought that is shown (loss 0): still found
    c, steps = synthetic()
    assert render(env, c, steps)["hits"] == []
    assert K.contest_repo_hit("tiangolo/FastAPI") and K.contest_repo_hit("someone/rich") and K.contest_repo_hit("encode/httpx") and not K.contest_repo_hit("pallets/flask")


# ------------------------------------------------------------------------------------------------ mutations: the checks must fail
def test_mutation_flag_on_a_step_without_thought_is_refused(env):
    c, steps = synthetic()
    msgs = c["msgs"]
    K.unwrap_commands(msgs)
    calls = [m["tool_calls"][0]["function"] for m in msgs if m["role"] == "assistant"]
    selected = [K.step_selected(f["name"], f["arguments"], K.patch_files(c["model_patch"])["files"], ROOT_DIR) for f in calls]
    infos, cats, shown = K.classify_steps(msgs, steps, ROOT_DIR, env["Scanner"], selected)
    cm = K.apply_thoughts(msgs, shown)
    first = K.build_first_messages(c, env["assets"])
    good = [1 if x == "trained" else 0 for x in cats]
    K.make_segs(first, cm, env["assets"]["tools"], good)                                    # control: accepted
    for bad_step in (1, 2, 7):                                                              # no text / CJK (text not shown) / emptied by cleaning: no thought to train
        flags = list(good)
        flags[bad_step] = 1
        with pytest.raises(K.ConvError):
            K.make_segs(first, cm, env["assets"]["tools"], flags)
    assert cats[3] == "error_observation" and good[3] == 0 and cats[9] == "error_observation" and good[9] == 0           # error steps HAVE a shown thought; classify_steps (not make_segs) keeps their flag at 0
    for non_edit in (0, 4, 8, 16, 18):                                                       # run_command / write_file / submit_patch WITH a shown thought: no edit_file argument region -> refused, never trained
        flags = list(good)
        flags[non_edit] = 1
        with pytest.raises(K.ConvError):
            K.make_segs(first, cm, env["assets"]["tools"], flags)


def test_mutation_loss_on_untrained_step_is_detected(env):
    c, steps = synthetic()
    out = render(env, c, steps)
    lines = copy.deepcopy(out["lines"])
    n = 0
    for ln in lines:                                          # switch loss on for every loss-0 segment that is a bare call (a step without thought)
        for seg in ln["segments"]:
            if seg[0].startswith("<|tool_call>call:run_command{command:<|\"|>echo step1"):
                seg[1] = 1
                n += 1
    assert n >= 1
    chk = K.check_window_lines(lines)
    st = K.window_stats(lines, env["tok"])
    assert chk.get("loss1_piece_outside_a_turn", 0) >= 1 or chk.get("bad_shape", 0) >= 1
    assert st["loss1_runs_not_exactly_one_edit_file_arg_region"] >= 1 and st["loss1_tokens_outside_arg_region"] >= 1
    # step-level audit: a fake audit row with loss on an untrained step must be counted as a violation
    for cat in ("no_text", "cjk", "error_observation", "emptied_by_cleaning", "not_selected"):
        bad = [{"cat": cat, "loss_tokens": 5, "on_windows": 1}]
        assert K.mask_invariants([bad])["untrained_steps_with_loss"] == 1
    assert K.mask_invariants([[{"cat": "trained", "loss_tokens": 0, "on_windows": 1}]])["trained_steps_more_than_once_or_without_loss"] == 1
    assert K.mask_invariants([[{"cat": "trained", "loss_tokens": 9, "on_windows": 2}]])["trained_steps_more_than_once_or_without_loss"] == 1
    # a window that holds no loss token is counted
    assert K.window_stats([{"segments": [["x", 0], ["<|tool_response>", 0]]}], env["tok"])["windows_without_loss_tokens"] == 1


def _trained_turn_indices(lines):
    """(line index, index of the argument piece) of every trained turn of the windows: the loss-1 pieces."""
    return [(a, i) for a, ln in enumerate(lines) for i, (t, f) in enumerate(ln["segments"]) if f]


def test_mutation_loss_on_thought_tool_name_closing_token_or_turn_end_is_detected(env):
    """D1^7 mutation (a) and (b) at the file level: switch loss ON for the thought, the call head (tool name), the closing `<tool_call|>` or the turn end of a trained turn -> the counters must see it;
    and move the region's start or end by one token (the `{`, the closing `}`) -> the argument region is no longer exact."""
    c, steps = synthetic()
    out = render(env, c, steps)
    base = out["lines"]
    st0, chk0 = K.window_stats(base, env["tok"]), K.check_window_lines(base)
    assert st0["loss1_tokens_outside_arg_region"] == 0 and chk0.get("loss1_piece_outside_a_turn", 0) == 0                    # control
    spots = {"thought": (-2, "loss1_tokens_in_thought_block"), "tool_name": (-1, "loss1_tokens_on_call_head_tool_name"), "closing_token": (1, "loss1_tokens_on_call_close_token"), "turn_end": (2, "loss1_tokens_on_turn_end_token")}
    for name, (off, counter) in spots.items():
        lines = copy.deepcopy(base)
        for a, i in _trained_turn_indices(lines):
            lines[a]["segments"][i + off][1] = 1
        st, chk = K.window_stats(lines, env["tok"]), K.check_window_lines(lines)
        assert st[counter] > 0, name                                                                                          # the dedicated counter sees the loss
        assert st["loss1_tokens_outside_arg_region"] > 0 and st["loss1_runs_not_exactly_one_edit_file_arg_region"] > 0, name   # and so does the region check
        assert chk.get("loss1_piece_outside_a_turn", 0) > 0 or chk.get("bad_shape", 0) > 0, name
    for name in ("brace_dropped_from_region", "open_brace_taken_into_region"):
        lines = copy.deepcopy(base)
        for a, i in reversed(_trained_turn_indices(lines)):
            segs = lines[a]["segments"]
            if name == "brace_dropped_from_region":                                  # the closing `}` is not trained
                segs[i:i + 2] = [[segs[i][0][:-1], 1], ["}" + K.CALL_TAIL, 0]]
            else:                                                                    # the `{` of the call head is trained
                segs[i - 1:i + 1] = [[K.CALL_HEAD[:-1], 0], ["{" + segs[i][0], 1]]
        st, chk = K.window_stats(lines, env["tok"]), K.check_window_lines(lines)
        assert st["loss1_tokens_outside_arg_region"] > 0 and st["loss1_runs_not_exactly_one_edit_file_arg_region"] > 0, name
        assert chk.get("loss1_piece_outside_a_turn", 0) > 0 or chk.get("bad_shape", 0) > 0, name


def test_a_split_that_changes_the_token_ids_is_an_error_not_a_guess(env):
    """The region is only defined if head + arguments + tail tokenize to the same ids as the whole call; a tokenizer that merged across the split must stop the build (ConvError)."""
    from types import SimpleNamespace

    class MergingTok:
        def __init__(self, tok):
            self.tok = tok

        def encode(self, text, add_special_tokens=False):
            e = self.tok.encode(text, add_special_tokens=add_special_tokens)
            if text.startswith(K.CALL_HEAD + "filepath") and text.endswith("}" + K.CALL_TAIL):      # the unsplit call only
                return SimpleNamespace(ids=list(e.ids) + [3])
            return e
    c, steps = synthetic()
    render(env, copy.deepcopy(c), steps)                                                                                         # control: accepted
    with pytest.raises(K.ConvError, match="split_changes_token_ids"):
        K.render_episode(c, steps, ROOT_DIR, tok=MergingTok(env["tok"]), assets=env["assets"], scanner_cls=env["Scanner"], valset=env["valset"])


def test_mutation_public_sft_and_leftover_cleaning_are_detected():
    def turn(th, args):          # the exact five-piece shape of a trained turn (+ a header piece)
        return [["x", 0], [th, 0], [K.CALL_HEAD, 0], [args, 1], [K.CALL_TAIL, 0], [K.STOP, 0]]
    seg = turn("<|channel>thought\n## Phase 3. X\nread /workspace/a__b__1.0/x.py 我们\n<channel|>", 'filepath:<|"|>a.py<|"|>,new_string:<|"|>__public_sft_output=1<|"|>,old_string:<|"|>0<|"|>}')
    chk = K.check_window_lines([{"segments": seg}], ["/workspace/a__b__1.0"])
    assert chk["public_sft_windows"] == 1 and chk["thought_phase_heading"] == 1 and chk["thought_cjk"] == 1 and chk["thought_has_original_root"] == 1 and chk["thought_leftover_root_like"] == 1
    seg2 = turn("<|channel>thought\n\n<channel|>", 'filepath:<|"|>a.py<|"|>,new_string:<|"|>1<|"|>,old_string:<|"|>0<|"|>}')
    assert K.check_window_lines([{"segments": seg2}])["empty_thought"] == 1


# ------------------------------------------------------------------------------------------------ real episodes
def test_real_episodes_invariants_windows_and_selection(env, real):
    inv = K.mask_invariants([o["steps"] for o in real["outs"]])
    assert inv["untrained_steps_with_loss"] == 0 and inv["trained_steps_more_than_once_or_without_loss"] == 0
    assert inv["steps_by_category"].get("trained", 0) >= 4 and inv["steps_by_category"].get("no_text", 0) > 0 and inv["steps_by_category"].get("not_selected", 0) > 20
    lines = [ln for o in real["outs"] for ln in o["lines"]]
    chk = K.check_window_lines(lines, [r["root"] for _, r in real["convs"]])
    assert chk["bad_shape"] == chk["empty_thought"] == chk["public_sft_windows"] == chk.get("loss1_piece_outside_a_turn", 0) == 0
    assert chk.get("thought_cjk", 0) == chk.get("thought_phase_heading", 0) == chk.get("thought_has_original_root", 0) == chk.get("thought_leftover_root_like", 0) == 0
    assert chk["allowance_28_windows"] == len(lines) and chk.get("allowance_other_windows", 0) == 0
    assert all(chk.get(f"trained_tool_{t}", 0) == 0 for t in ("run_command", "read_file", "write_file", "submit_patch"))          # only edit_file is ever trained
    st = K.window_stats(lines, env["tok"])
    assert st["over_max_len"] == 0 and st["max_len"] <= K.MAX_LEN and st["loss1_runs_not_exactly_one_edit_file_arg_region"] == 0 and st["windows_without_loss_tokens"] == 0
    assert st["loss1_tokens_outside_arg_region"] == st["loss1_tokens_in_thought_block"] == st["loss1_tokens_on_call_head_tool_name"] == st["loss1_tokens_on_call_close_token"] == st["loss1_tokens_on_turn_end_token"] == 0
    trained = sum(1 for o in real["outs"] for s in o["steps"] if s["cat"] == "trained")
    assert st["loss1_runs"] == trained == chk["trained_turns"]            # one loss-1 run per trained step, nothing else carries loss
    runs = loss_runs(lines, env["tok"])
    assert len(runs) == trained and all(r.startswith('filepath:<|"|>') and r.endswith("}") for r in runs)          # every loss-1 run decodes to `filepath:...}`
    assert st["loss1_run_tokens"]["min"] >= 1 and st["loss1_tokens"] == sum(s["loss_tokens"] for o in real["outs"] for s in o["steps"])
    for o in real["outs"]:
        assert not o["skipped_trainable"]
        assert all(s["on_windows"] == 1 for s in o["steps"] if s["cat"] == "trained")


def test_real_trained_steps_are_the_modified_nested_edits_by_an_independent_reading(env, real):
    """Re-derive the selection from the raw `model_patch` text with a different parser (regex on a == b header blocks, `new file mode` before the first hunk) and its own
    reading of the path kind, and compare with what the build selected and trained: only edit_file on a modified, nested, non-test file."""
    import re
    for (c, r), o in zip(real["convs"], real["outs"]):
        status = {}
        for blk in re.split(r"(?m)^diff --git ", c["model_patch"])[1:]:
            head, _, rest = blk.partition("\n")
            m = re.match(r"a/(.+?) b/\1$", head)
            if m:
                pre = re.split(r"(?m)^@@", rest, maxsplit=1)[0]
                status[m[1]] = "new" if re.search(r"(?m)^new file mode", pre) else "deleted" if re.search(r"(?m)^deleted file mode", pre) else "modified"
        assert status and set(K.patch_files(c["model_patch"])["files"]) == set(status)
        calls = [m["tool_calls"][0]["function"] for m in c["msgs"] if m["role"] == "assistant"]

        def nested_non_test(q):
            parts = q.split("/")
            return len(parts) > 1 and not any(x in ("tests", "test") for x in parts[:-1]) and not (parts[-1].startswith("test_") or parts[-1].endswith("_test.py") or parts[-1] == "conftest.py")
        for s, fn in zip(o["steps"], calls):
            q = re.sub(r"^(\./)+", "", fn["arguments"].get("filepath", "")) if fn["name"] in ("edit_file", "write_file") else None
            should = fn["name"] == "edit_file" and status.get(q) == "modified" and nested_non_test(q)
            assert s["selected"] == should
            if s["cat"] == "trained":
                assert should and s["tool"] == "edit_file" and (s["patch_status"], s["path_kind"]) == ("modified", "other_nested")
        assert o["match"]["patch_headers_unparsed"] == 0 and o["match"]["patch_files"] == len(status)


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
    rep = json.loads(outs[0][2].read_text())
    n_t = rep["windows"]["teacher_unique"]
    # v7 change 2: the train file = the teacher windows x3 (identical blocks, first) + the v4 native windows x1 (last, byte for byte)
    assert n_t > 0 and train.endswith(v4) and not train.endswith(v4 + v4) and train.count(b"\n") == K.TEACHER_REPEAT * n_t + 1368 == rep["outputs"]["train_lines"]
    tl = train[:len(train) - len(v4)].split(b"\n")[:-1]
    assert len(tl) == 3 * n_t and tl[:n_t] == tl[n_t:2 * n_t] == tl[2 * n_t:]
    assert valid == (K.V4_RENDER / "valid.jsonl").read_bytes() and K.sha256_bytes(valid) == K.EXPECTED_V4_VALID_SHA
    assert train.count(b"__public_sft") == 0
    assert rep["episodes"]["rendered"] == 3 and rep["d1"]["mask_invariant_ok"] and rep["d1"]["D1_6_contamination_zero"] and rep["d1"]["D1_6_public_sft_zero"] and rep["d1"]["train_file_layout_ok"]
    assert rep["d1"]["D1_6_teacher_windows_allowance_28_all"] and rep["d1"]["no_run_command_read_file_trained"] and rep["budget_note"]["teacher_windows_allowance_other"] == 0
    assert rep["d1"]["D1_2_loss1_tokens_outside_edit_file_arg_region_zero"] and rep["d1"]["D1_3_thought_and_tool_name_loss_zero"] and rep["d1"]["D1_5_arg_loss_tokens_per_step_median_ge_30"]
    ts = rep["windows"]["teacher_stats_one_copy"]
    assert ts["windows_without_loss_tokens"] == 0 and ts["loss1_tokens_outside_arg_region"] == 0 and set(rep["trained_teacher_steps"]["by_tool"]) <= set(K.ALLOWED_TRAINED_TOOLS)
    assert rep["trained_teacher_steps"]["by_tool_patch_status_and_path_kind"] == {"edit_file|modified|other_nested": rep["trained_teacher_steps"]["total"]} and rep["trained_teacher_steps"]["total"] > 0
    assert rep["d1"]["no_write_file_submit_patch_trained"] and rep["d1"]["no_test_path_or_top_level_trained"]
    w = rep["windows"]
    assert w["teacher_repeat"] == 3 and w["native_repeat"] == 1 and w["loss1_tokens_teacher_x_repeat"] == 3 * w["loss1_tokens_teacher_one_copy"] and w["loss1_tokens_native_x_repeat"] == w["loss1_tokens_native_one_copy"]
    assert w["teacher_loss_share"] == pytest.approx(K.teacher_loss_share(w["loss1_tokens_teacher_one_copy"], w["loss1_tokens_native_one_copy"]))
    assert w["teacher_loss_share"] == pytest.approx(w["loss1_tokens_teacher_x_repeat"] / (w["loss1_tokens_teacher_x_repeat"] + w["loss1_tokens_native_x_repeat"]))
    assert rep["checkpoint_rule"]["rule"] == "final_first" and rep["inputs"]["source_parquet_sha256"] == K.EXPECTED_SRC_SHA
    tsv = [ln.split("\t") for ln in outs[0][3].parent.joinpath("trained_steps.tsv").read_text().splitlines()]
    assert len(tsv) == rep["trained_teacher_steps"]["total"] and all(len(r) == 3 and int(r[2]) > 0 for r in tsv)


def test_tpu_estimate_model_reproduces_v3_and_v4_numbers():
    v4 = K.tpu_estimate(1368)                          # v4: 1,368 windows per epoch, 2 epochs, 2 windows per step
    assert v4["steps"] == 1368 and abs(v4["total_hours_conservative_0.75"] - 1.814) < 0.001        # docs/lora_v4_prep.md C12: 1,368 x 2.80 s + 0.75 h = 1.814 h
    assert K.tpu_estimate(4513)["steps"] == 4514       # v3: 4,513 windows -> 2,257 steps per epoch, 4,514 steps in total (docs 작업총정리 'LoRA v3 TPU 학습 완료')
    assert K.MAX_TPU_HOURS == 6.5 and K.tpu_estimate(3334)["total_hours_conservative_0.75"] == pytest.approx(3.343, abs=0.001)         # v6: 3,334 windows -> 3,334 steps
    assert K.tpu_estimate(3 * 598 + 1368)["steps"] == 3162 and K.tpu_estimate(3162)["total_hours_conservative_0.75"] == pytest.approx(3.209, abs=0.001)   # v7: 598 x 3 + 1,368 windows -> 3,162 steps
