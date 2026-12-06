"""Tests for LoRA v5 step 0 (kanban t_5b7289de): the alignment of the kit's external-B calls with the source trajectories (src/lora_v5/restore_thoughts.py).
Needs the downloaded data (data/lora_v3_kit, data/lora_v5_src); skipped otherwise. Run: tests/lora_v5/run_tests.sh -q
The mutation tests change one thing in a real kit row and require the alignment to refuse it, so a 593/593 result cannot be a vacuous check.
"""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v5"))
import restore_thoughts as RT  # noqa: E402

pytestmark = pytest.mark.skipif(not (RT.SRC.exists() and (RT.KIT / RT.B_FILES[0]).exists()), reason="kit / source data not downloaded")
N = 6


@pytest.fixture(scope="module")
def data():
    cands, _ = RT.candidate_ids()
    pick = cands[:N]
    kit = RT.load_kit_rows(set(pick))
    src = RT.load_source_rows({k["id"] for k in kit.values()})
    return {"kit": [kit[i] for i in pick], "src": src, "Scanner": RT.load_scanner_class()}


def run(d, kit, src=None):
    return RT.align(kit, src or d["src"][kit["id"]], d["Scanner"])


def kit_calls(kit):
    return [m for m in kit["messages"][2:] if m["role"] == "assistant"]


def test_candidates_593_and_native_validation_removed():
    cands, info = RT.candidate_ids()
    assert info["v3_teacher_rows"] == 612 and info["removed_in_native_validation_repos"] == 19 and len(cands) == 593 == len(set(cands))
    assert len(info["native_validation_repos"]) == 6


def test_wrapper_roundtrip():
    for cwd, cmd in [("/workspace", "ls"), ("/workspace/a b", "echo 'x'\ncd .. && pwd"), ("/workspace/src", "python - <<'EOF'\nprint(1)\nEOF")]:
        assert RT.unwrap(RT.wrapper(cwd, cmd)) == (cwd, cmd)
    assert RT.unwrap("ls -la") is None


def test_real_rows_align_and_totals_are_exact(data):
    for kit in data["kit"]:
        src = data["src"][kit["id"]]
        r = run(data, kit)
        assert r["n_steps"] == len(kit_calls(kit)) == kit["tool_calls"] + sum(1 for s in r["steps"] if s["tool"] == "submit_patch")
        assert r["omitted_src"] == r["omitted_kit"]                  # content of every assistant message + finish message = the kit's number, exactly
        assert r["planning_counts_equal"]
        assert RT.hashlib.sha256(RT.js({k: src[k] for k in RT.SRC_COLS}).encode()).hexdigest() == kit["source_row_sha256"]


def test_think_text_is_part_of_the_steps(data):
    n_think_text = chars_parts = chars_total = 0
    for kit in data["kit"]:
        r = run(data, kit)
        n_think_text += sum(1 for s in r["steps"] for p in s["parts"] if p["src"] == "think")
        chars_parts += sum(len(p["text"]) for s in r["steps"] for p in s["parts"] if p["src"] == "think")
        chars_total += r["think_thought_chars"]
    assert n_think_text > 0
    assert chars_parts <= chars_total and chars_parts >= 0.95 * chars_total      # blank thoughts are not kept as parts


def mutate_arg(kit, tool, key, fn):
    kit = copy.deepcopy(kit)
    for m in kit_calls(kit):
        f = m["tool_calls"][0]["function"]
        if f["name"] == tool:
            a = json.loads(f["arguments"])
            if key in a:
                a[key] = fn(a[key])
                f["arguments"] = json.dumps(a, ensure_ascii=False)
                return kit
    pytest.skip(f"no {tool}.{key} in this row")


def first_with(data, tool, key):
    for kit in data["kit"]:
        for m in kit_calls(kit):
            f = m["tool_calls"][0]["function"]
            if f["name"] == tool and key in json.loads(f["arguments"]):
                return kit
    pytest.skip(f"no {tool}.{key} in the first rows")


def test_mutation_command_string_refused(data):
    kit = first_with(data, "run_command", "command")
    bad = mutate_arg(kit, "run_command", "command", lambda c: c.replace("\nprintf", "\n#x\nprintf", 1) if "\nprintf" in c else c + " ")
    with pytest.raises(RT.AlignError, match="args_mismatch"):
        run(data, bad, data["src"][kit["id"]])


def test_mutation_file_path_refused(data):
    kit = first_with(data, "read_file", "filepath")
    bad = mutate_arg(kit, "read_file", "filepath", lambda p: p + "x")
    with pytest.raises(RT.AlignError, match="read_file_path_mismatch"):
        run(data, bad, data["src"][kit["id"]])


def test_mutation_edit_strings_refused(data):
    kit = first_with(data, "edit_file", "new_string")
    bad = mutate_arg(kit, "edit_file", "new_string", lambda s: s + "\n")
    with pytest.raises(RT.AlignError, match="args_mismatch"):
        run(data, bad, data["src"][kit["id"]])


def test_mutation_tool_name_refused(data):
    kit = copy.deepcopy(data["kit"][0])
    for m in kit_calls(kit):
        f = m["tool_calls"][0]["function"]
        if f["name"] == "read_file":
            f["name"] = "write_file"
            break
    with pytest.raises(RT.AlignError, match="tool_mismatch"):
        run(data, kit, data["src"][kit["id"]])


def test_mutation_dropped_and_extra_call_refused(data):
    kit = copy.deepcopy(data["kit"][0])
    msgs = kit["messages"]
    del msgs[-2:]                                      # the last call and its result
    with pytest.raises(RT.AlignError, match="source_has_more_calls_than_kit|call_count_mismatch"):
        run(data, kit, data["src"][kit["id"]])
    kit2 = copy.deepcopy(data["kit"][0])
    kit2["messages"][2:2] = kit2["messages"][2:4]      # a duplicated first call
    with pytest.raises(RT.AlignError):
        run(data, kit2, data["src"][kit2["id"]])


def test_mutation_wrong_row_refused(data):
    a, b = data["kit"][0], data["kit"][1]
    with pytest.raises(RT.AlignError, match="id_mismatch"):
        RT.align(a, data["src"][b["id"]], data["Scanner"])


def test_removed_think_call_changes_the_planning_count(data):
    kit = next(k for k in data["kit"] if (k["planning_calls_dropped"] or {}).get("think"))
    src = copy.deepcopy(data["src"][kit["id"]])
    tr = src["trajectory"]
    i = next(i for i, m in enumerate(tr) if m["role"] == "assistant" and m["tool_calls"][0]["function"]["name"] == "think")
    del tr[i:i + 2]                                    # the think message and its tool result
    r = RT.align(kit, src, data["Scanner"])
    assert not r["planning_counts_equal"]


def test_d0_report_matches_a_recount():
    rep = json.loads((RT.ANALYSIS / "d0_report.json").read_text())["d0"]
    recs = [json.loads(l) for l in open(RT.OUT, encoding="utf-8")]
    assert rep["aligned"] == len(recs) == 593
    assert rep["steps_total"] == sum(len(r["steps"]) for r in recs)
    assert rep["all_steps_with_thought"] == sum(1 for r in recs for s in r["steps"] if any(p["text"].strip() for p in s["parts"]))
    assert rep["D0_pass"] == (rep["aligned_ge_534"] and rep["thought_share_ge_80"])
