"""Tests for the LoRA v8 trajectory filter (kanban t_3ade79a2): src/lora_v8/kit_build.py = the v7 build + ONE change, calls_total <= 28.
Needs the downloaded data (see tests/lora_v7/test_kit_build.py) and the real build output data/lora_v8_build + analysis/lora_v8 (run `.venv_h0211/bin/python src/lora_v8/kit_build.py all` first); skipped otherwise.
Run: tests/lora_v8/run_tests.sh -q   (run 1 = the v7 test file against the v8 module; run 2 = this file)

Checked: calls_total counts EVERY assistant tool call (submit_patch / get_status included) and the boundary 28 is kept; the independent count straight from the raw kit rows equals the build's;
traj_calls.jsonl agrees with the filter rule row by row; the train file holds only kept trajectories (teacher windows x3 first, then the kept native windows, byte for byte from the v4 file, in order), the validation file is the v4 file;
the filter-off build (--max-calls 0) equals the v7 render byte for byte (the filter is the only change); the manifest source states the rule and the remaining counts; contamination / __public_sft / loss outside the edit_file argument region are 0.
tests/lora_v8/mutants.sh runs one-line-changed copies of kit_build.py (KIT_BUILD_V8) and requires this file to fail.
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v8"))
KIT_BUILD_PATH = Path(os.environ.get("KIT_BUILD_V8", ROOT / "src" / "lora_v8" / "kit_build.py"))
_spec = importlib.util.spec_from_file_location("kit_build_v8", KIT_BUILD_PATH)
try:
    K = importlib.util.module_from_spec(_spec)
    sys.modules["kit_build_v8"] = K
    _spec.loader.exec_module(K)
except Exception as e:  # noqa: BLE001
    pytest.skip(f"kit_build v8 not importable: {e}", allow_module_level=True)
RT = K.RT

BUILD = ROOT / "data" / "lora_v8_build"
ANALYSIS = ROOT / "analysis" / "lora_v8"
DS = ROOT / "data" / "lora_v8_ds"
V7_RENDER = ROOT / "data" / "lora_v7_build" / "render_8192"
needs_data = pytest.mark.skipif(not ((BUILD / "traj_calls.jsonl").exists() and (ANALYSIS / "build_report.json").exists() and K.RESTORED.exists() and (K.V4_RENDER / "train.jsonl").exists()), reason="v8 build output / kit data missing")


def call_msg(i, name):
    return {"role": "assistant", "content": "", "reasoning_content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": {}}}]}


def tool_msg(i):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": "ok"}


# ---------------------------------------------------------------- the counting rule and the boundary (no data needed)
def test_calls_total_counts_every_call_including_submit_patch_and_get_status():
    msgs = []
    for i, name in enumerate(["read_file", "edit_file", "get_status", "run_command", "submit_patch"]):
        msgs += [call_msg(i, name), tool_msg(i)]
    msgs.append({"role": "assistant", "content": "done", "reasoning_content": ""})        # final text turn: no call
    assert K.calls_total(msgs) == 5
    assert K.budget_calls(msgs) == 3                                                       # the v7 budget count leaves submit_patch / get_status out: the filter must NOT use it
    assert K.calls_total([]) == 0


def test_keep_traj_boundary_and_off_switch():
    assert K.keep_traj(28, 28) is True and K.keep_traj(29, 28) is False and K.keep_traj(1, 28) is True      # <= 28, the boundary itself is kept
    assert K.keep_traj(10_000, 0) is True                                                   # 0 = filter off
    assert K.keep_traj(None, 28) is False and K.keep_traj(None, 0) is False                  # unknown count (conversion failure) is never kept
    assert K.MAX_CALLS == 28


# ---------------------------------------------------------------- counts against independent sources
@needs_data
def test_teacher_calls_total_equals_an_independent_count_of_the_raw_kit_rows():
    rows = {r["id"]: r for r in map(json.loads, open(BUILD / "traj_calls.jsonl", encoding="utf-8")) if r["source"] == "teacher"}
    cands = sorted(RT.candidate_ids()[0])
    kit = RT.load_kit_rows(set(cands))
    assert len(rows) == 593 == len(kit)
    for inst in cands:
        raw = [m for m in kit[inst]["messages"] if m["role"] == "assistant" and m.get("tool_calls")]
        assert len(raw) == rows[inst]["calls_total"], inst
        assert rows[inst]["calls_total"] >= kit[inst]["tool_calls"], inst                   # the kit's own field leaves the two unbudgeted tools out (<=)


@needs_data
def test_native_calls_total_equals_an_independent_count_of_the_raw_kit_rows():
    tc = {r["id"]: r for r in map(json.loads, open(BUILD / "traj_calls.jsonl", encoding="utf-8")) if r["source"] in ("native", "native_valid")}
    assert len(tc) == 103
    for rec in map(json.loads, open(K.KIT / "lora_native_resolved.jsonl", encoding="utf-8")):
        main = [e for e in rec["sft_examples"] if e["request"]["messages"] and e["request"]["messages"][0]["role"] == "system"]
        n = sum(1 for e in main if e["response_message"].get("tool_calls"))
        assert tc[f"{rec['task_id']}#{rec['id'][:8]}"]["calls_total"] == n


@needs_data
def test_traj_calls_file_follows_the_rule_row_by_row():
    rows = [json.loads(l) for l in open(BUILD / "traj_calls.jsonl", encoding="utf-8")]
    assert [sum(1 for r in rows if r["source"] == s) for s in ("teacher", "native", "native_valid")] == [593, 87, 16]
    assert len({(r["source"], r["id"]) for r in rows}) == len(rows)
    for r in rows:
        assert set(r) == {"id", "source", "calls_total", "kept"}
        if r["source"] == "native_valid":
            assert r["kept"] is True                                                         # the validation file is never filtered
        else:
            assert r["kept"] == (r["calls_total"] <= 28), r


# ---------------------------------------------------------------- the written train / valid files
@needs_data
def test_train_file_holds_only_kept_trajectories_in_the_v7_layout():
    rows = [json.loads(l) for l in open(BUILD / "traj_calls.jsonl", encoding="utf-8")]
    kept_t = {r["id"] for r in rows if r["source"] == "teacher" and r["kept"]}
    kept_n = {r["id"] for r in rows if r["source"] == "native" and r["kept"]}
    drop_n = {r["id"] for r in rows if r["source"] == "native" and not r["kept"]}
    lines = (BUILD / "render_8192" / "train.jsonl").read_text(encoding="utf-8").split("\n")[:-1]
    nat_all = (K.V4_RENDER / "train.jsonl").read_text(encoding="utf-8").split("\n")[:-1]
    nat_keep = [l for l in nat_all if json.loads(l)["instance_id"] in kept_n]
    n_nat = len(nat_keep)
    assert 0 < n_nat < len(nat_all) and drop_n
    assert lines[len(lines) - n_nat:] == nat_keep                                            # the tail = the kept native windows, byte for byte, in the v4 order, once
    teacher = lines[:len(lines) - n_nat]
    n_t = len(teacher) // 3
    assert len(teacher) == 3 * n_t and teacher[:n_t] == teacher[n_t:2 * n_t] == teacher[2 * n_t:]
    ids = {json.loads(l)["instance_id"] for l in teacher}
    assert ids <= kept_t and ids.isdisjoint(drop_n)
    assert (BUILD / "render_8192" / "valid.jsonl").read_bytes() == (K.V4_RENDER / "valid.jsonl").read_bytes()


@needs_data
def test_report_numbers_and_every_invariant():
    rep = json.loads((ANALYSIS / "build_report.json").read_text())
    f = rep["filter"]
    rows = [json.loads(l) for l in open(BUILD / "traj_calls.jsonl", encoding="utf-8")]
    assert f["max_calls"] == 28 and f["teacher"]["kept"] == sum(1 for r in rows if r["source"] == "teacher" and r["kept"]) == rep["episodes"]["rendered"]
    assert f["native"]["kept"] == sum(1 for r in rows if r["source"] == "native" and r["kept"]) and f["native"]["train_episodes"] == 87
    assert rep["windows"]["per_epoch"] == 3 * rep["windows"]["teacher_unique"] + rep["windows"]["native_unique"] == rep["outputs"]["train_lines"]
    assert rep["trained_teacher_steps"]["total"] == f["edit_steps_trained"]["kept"] <= 672
    assert rep["stop_criteria"]["stop_steps"] == (f["edit_steps_trained"]["kept"] < K.MIN_TRAINED_STEPS_V8)
    assert rep["contamination"]["total_overlaps"] == 0                                        # AGENTS §1-5: V4 + V2 + V3b union
    assert rep["file_checks_all"] == {"train_file_public_sft_substring": 0, "valid_file_public_sft_substring": 0}
    assert rep["d1"]["D1_2_loss1_tokens_outside_edit_file_arg_region_zero"] and rep["d1"]["D1_3_thought_and_tool_name_loss_zero"] and rep["d1"]["mask_invariant_ok"] and rep["d1"]["train_file_layout_ok"]
    assert rep["d1"]["D1_6_contamination_zero"] and rep["d1"]["D1_6_public_sft_zero"]
    assert rep["windows"]["teacher_stats_one_copy"]["loss1_tokens_outside_arg_region"] == 0


@needs_data
def test_manifest_source_states_the_rule_and_the_remaining_counts():
    man = json.loads((DS / "manifest.json").read_text())
    rep = json.loads((ANALYSIS / "build_report.json").read_text())
    f = rep["filter"]
    src = man["source"]
    assert "calls_total <= 28" in src and f"teacher kept {f['teacher']['kept']}/593" in src and f"native train episodes kept {f['native']['kept']}/87" in src
    assert f"edit steps trained {f['edit_steps_trained']['kept']} of 672" in src
    assert man["checkpoint_rule"]["rule"] == "final_first"
    meta = json.loads((DS / "dataset-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-lora-v8-data"
    # private: `kaggle datasets create` is private unless --public is passed, and no script of v8 passes it (comments may name the flag, so look at non-comment lines)
    sh = [l for l in (ROOT / "src" / "lora_v8" / "make_tpu_dataset.sh").read_text().splitlines() if not l.lstrip().startswith("#")]
    assert not any("--public" in l for l in sh)


# ---------------------------------------------------------------- the filter is the only change
@pytest.mark.skipif(os.environ.get("SKIP_SLOW") == "1", reason="SKIP_SLOW")
@needs_data
def test_filter_off_build_equals_the_v7_render_byte_for_byte(tmp_path):
    if not (V7_RENDER / "train.jsonl").exists():
        pytest.skip("v7 render missing")
    out = subprocess.run([sys.executable, str(KIT_BUILD_PATH), "all", "--max-calls", "0", "--build-dir", str(tmp_path / "b"), "--analysis-dir", str(tmp_path / "a")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    for name in ("train.jsonl", "valid.jsonl"):
        assert (tmp_path / "b" / "render_8192" / name).read_bytes() == (V7_RENDER / name).read_bytes(), name
    rep = json.loads((tmp_path / "a" / "build_report.json").read_text())
    assert rep["filter"]["max_calls"] == 0 and rep["trained_teacher_steps"]["total"] == 672 and rep["stop_criteria"]["stop_steps"] is False
