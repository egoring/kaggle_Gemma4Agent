"""tests/lora_v5_verify — LoRA v5 GPU check kernel + verdict (kanban t_80d29f36). Run: tests/lora_v5_verify/run_tests.sh -q   (.venv_h0211 + pytest shim).
Covers: verdict selftest + mutants (a changed gate constant must break the selftest), kernel generator (deterministic, pinned, 12 tasks, variants), DRYRUN of the generated kernel (fake server/evaluator).
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "abv2"))
sys.path.insert(0, str(ROOT / "src" / "lora_v5"))
import make_lora_v5_verify_kernel as MK  # noqa: E402
import verify_summary as VS  # noqa: E402

_spec = importlib.util.spec_from_file_location("lora_v5_verify_verdict", ROOT / "analysis" / "lora_v5_verify_verdict.py")
AV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AV)

PY = str(ROOT / ".venv_h0211/bin/python")
PINNED = "e2c664a07e4908a8ad3c2739eb33a24b0de66c9e9aafba723ade0d1b1903b542"
DUMMY_ADAPTER = ROOT / "data/lora_dummy/attn/adapter_model.safetensors"


# ------------------------------------------------------------------------------------------------ verdict
def test_selftest_passes():
    assert AV.selftest() == 0


@pytest.mark.parametrize("const,val", [("G1_MARGIN_PP", 3.0), ("G2_RATE_MARGIN_PP", 8.0), ("G6_MARGIN_PP", 5.0), ("CALLS_MEAN_MAX", 1.3), ("TOOLCAP_PLUS", 4), ("SAFE_MIN", 5),
                                       ("TIME_MEAN_MAX", 1.15), ("CALLS_MEAN_MAX", 1.0), ("SAFE_MIN", 7), ("TIME_MEAN_MAX", 1.05), ("G6_MARGIN_PP", 1.0)])
def test_selftest_catches_mutated_gate_constants(monkeypatch, const, val):
    monkeypatch.setattr(VS, const, val)
    with pytest.raises(AssertionError):
        AV.selftest()


def test_gate_table_constants_are_the_card_values():
    assert (VS.G1_MARGIN_PP, VS.G2_RATE_MARGIN_PP, VS.G6_MARGIN_PP, VS.CALLS_MEAN_MAX, VS.TOOLCAP_PLUS, VS.SAFE_MIN, VS.TIME_MEAN_MAX) == (2.0, 5.0, 2.0, 1.15, 2, 6, 1.10)
    assert AV.ALWAYS_IDS == ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"]
    assert AV.TASK_IDS[7:] == ["rich_3063", "rich_3480", "rich_3521", "rich_3772", "rich_3777"] and len(AV.TASK_IDS) == 12


def test_v4_replay_gates_are_stricter_than_v5_where_expected():
    """the v4 time rule (median/mean of ratios <= 1.15) is report-only in v5; the v4 G6 5pp margin is replaced by 2pp."""
    s = AV._scenario()
    for k in range(4):                                         # 4 bare calls of 120 = 3.33pp: v4 (5pp) would pass, v5 (2pp) fails
        s["traces"]["lora"][s["ids"][k]][-1] = AV._bare()
    v = AV._j(s)
    assert not v["gates"]["G6"]["pass"] and v["gates"]["G6"]["diff_pp"] == 3.33


# ------------------------------------------------------------------------------------------------ kernel generator
def _build(out_dir, *flags):
    r = subprocess.run([PY, "src/make_lora_v5_verify_kernel.py", "--out-dir", str(out_dir), *flags], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out_dir / "lora_v5_verify.py"


def test_generator_deterministic(tmp_path):
    a, b = _build(tmp_path / "a"), _build(tmp_path / "b")
    assert a.read_bytes() == b.read_bytes()
    assert (tmp_path / "a/kernel-metadata.json").read_bytes() == (tmp_path / "b/kernel-metadata.json").read_bytes()


def test_committed_kernel_equals_fresh_build_and_is_pinned(tmp_path):
    k = _build(tmp_path / "x")
    assert k.read_bytes() == (ROOT / "kernels/lora_v5_verify/lora_v5_verify.py").read_bytes()
    assert (tmp_path / "x/kernel-metadata.json").read_bytes() == (ROOT / "kernels/lora_v5_verify/kernel-metadata.json").read_bytes()
    src = k.read_text()
    assert f"EXPECTED_ADAPTER_SHA = '{PINNED}'" in src and "EXPECTED_ADAPTER_SHA = None" not in src
    meta = json.loads((ROOT / "kernels/lora_v5_verify/kernel-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-lora-v5-verify" and meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False
    assert meta["kernel_sources"] == ["weense/gemma4-lora-v5-tpu-train"] and meta["machine_shape"] == "NvidiaL4" and meta["code_file"] == "lora_v5_verify.py"
    assert meta["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"] and meta["competition_sources"] == ["gemma-4-developer-agent"]


def test_pinned_sha_matches_the_downloaded_adapter_if_present():
    p = ROOT / "outputs/lora_v5/ckpt_final/adapter_model.safetensors"
    if p.exists():
        assert hashlib.sha256(p.read_bytes()).hexdigest() == PINNED


def test_no_unpinned_option_and_bad_sha_rejected(tmp_path):
    r = subprocess.run([PY, "src/make_lora_v5_verify_kernel.py", "--out-dir", str(tmp_path), "--unpinned"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0
    r = subprocess.run([PY, "src/make_lora_v5_verify_kernel.py", "--out-dir", str(tmp_path), "--adapter-sha256", "abc"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0


def test_kernel_content_tasks_limits_variants():
    src = (ROOT / "kernels/lora_v5_verify/lora_v5_verify.py").read_text()
    assert f"TASK_IDS = {MK.TASK_IDS!r}" in src and f"ALWAYS_IDS = {MK.ALWAYS_IDS!r}" in src
    assert f"LIMITS_MIN = {MK.LIMITS_MIN!r}" in src and sum(MK.LIMITS_MIN.values()) <= 240
    assert "ADAPTER_NAME = 'lora_v5'" in src and "TPU_KERNEL_SLUG = 'gemma4-lora-v5-tpu-train'" in src
    assert f"BUDGET_VARIANTS = {MK.BUDGET_VARIANTS!r}" in src
    left = [x for x in re.findall(r"\b__[A-Z0-9_]+__\b", src) if x not in ("__NOTEBOOK__",)]
    assert not left, left                                                  # no template placeholder left (dunder names such as __name__ are lower-case)
    tv = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert all(t in tv for t in MK.TASK_IDS)


def test_variants_change_only_the_budget_wording():
    recs = [json.loads(l) for l in (ROOT / "data/lora_v4_build/eval_prompts.jsonl").read_text().splitlines() if l.strip()]
    init = [r for r in recs if r["kind"] == "initial"]
    assert len(init) == 50
    for v in MK.BUDGET_VARIANTS:
        for r in init:
            new = json.loads(json.dumps(r))
            for role, old, nw, cnt in v["replacements"]:
                hits = 0
                for m in new["prompt_messages"]:
                    if m["role"] == role:
                        hits += m["content"].count(old)
                        m["content"] = m["content"].replace(old, nw)
                assert hits == cnt, (v["name"], old, hits)
            a = json.dumps(r["prompt_messages"], ensure_ascii=False)
            b = json.dumps(new["prompt_messages"], ensure_ascii=False)
            assert a != b and len(a) == len(b)
            diffs = [(x, y) for x, y in zip(a, b) if x != y]
            assert len(diffs) <= 2 * len(v["replacements"]) and all(x in "28" and y in "40" for x, y in diffs)     # only the digits 2,8 -> 4,0 differ
    v_all, v_user = MK.BUDGET_VARIANTS
    assert v_all["name"] == "b40a" and v_user["name"] == "b40u" and v_user["replacements"] == [v_all["replacements"][2]]


# ------------------------------------------------------------------------------------------------ DRYRUN of the generated kernel
def _dummy_sha():
    return hashlib.sha256(DUMMY_ADAPTER.read_bytes()).hexdigest()


def _dummy_kernel(tmp_path):
    return str(_build(tmp_path / "kernel_dummy", "--adapter-sha256", _dummy_sha()))


def _dry(tmp_path, **env):
    e = dict(os.environ, **env)
    r = subprocess.run([str(ROOT / "tests/lora_v5_verify/run_verify_dryrun.sh"), str(tmp_path)], cwd=ROOT, capture_output=True, text=True, env=e)
    work = tmp_path / "work"
    sp = work / "lora_v5_verify_summary.json"
    return r, (json.loads(sp.read_text()) if sp.exists() else None), (tmp_path / "dry.log").read_text(), work


def test_dryrun_pass_and_outputs(tmp_path):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path))
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-2000:]
    assert summ["verdict"] == "PASS" and summ["dryrun"] is True, summ["verdict"]
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["adapter"]["pinned"] is True and meta["adapter"]["ok"] is True and meta["final"] == "completed"
    recs = [json.loads(l) for l in (work / "harness_records.jsonl").read_text().splitlines()]
    assert len(recs) == 24 and {r["bundle"] for r in recs} == {"base", "lora"} and [r["instance_id"] for r in recs if r["bundle"] == "base"] == MK.TASK_IDS
    texts = [json.loads(l) for l in (work / "offline_texts.jsonl").read_text().splitlines()]
    cnt = {}
    for t in texts:
        cnt[(t["variant"], t["arm"])] = cnt.get((t["variant"], t["arm"]), 0) + 1
    assert cnt == {("b28", "base"): 80, ("b28", "lora"): 80, ("b40a", "lora"): 50, ("b40u", "lora"): 50, ("b40a", "base"): 50, ("b40u", "base"): 50}, cnt
    assert summ["extras"]["think"]["lora"]["first_response"]["n"] == 12 and summ["extras"]["tokens"]["n_pairs"] == 12
    assert (work / "think_stats.json").exists() and summ["budget40"]["jobs"]["b40a/lora"]["status"] == "done"
    # the pulled-output analysis script re-computes the same verdict from the dryrun files and reports item 9/10
    res = AV.load_results(work)
    assert AV.judge(res)["verdict"] == "PASS" == (work / "VERDICT.txt").read_text().strip()
    text, v = AV.render(res)
    assert "match kernel: True" in text and "item 9" in text and "item 10" in text and "time ratio" in text


@pytest.mark.parametrize("env,needle", [({"LORA_V5_FAKE_NOTHOUGHT_FRAC": "0.5"}, "G6 fail"), ({"LORA_V5_FAKE_TASK_FACTOR": "1.12"}, "TIME mean agent seconds ratio"),
                                        ({"LORA_V5_FAKE_CALLS_FACTOR": "1.3"}, "mean tool calls per task"), ({"LORA_V5_FAKE_UNSOLVED": "2"}, "SAFE lora solved 5/7"),
                                        ({"LORA_V5_FAKE_SFT": "1"}, "__public_sft in lora commands")])
def test_dryrun_negative_gates(tmp_path, env, needle):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), **env)
    assert summ["verdict"].startswith("FAIL") and needle in summ["verdict"], summ["verdict"]


def test_dryrun_time_only_miss_flag(tmp_path):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V5_FAKE_TASK_FACTOR="1.12")
    assert summ["detail"]["time_only_miss"] is True and summ["detail"]["missed_gates"] == ["TIME"]


def test_dryrun_extras_skipped_when_offline_stage_has_no_time(tmp_path):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V5_FAKE_OFFLINE_S="1700")
    assert summ["verdict"] == "PASS"                                   # report-only extras never touch the verdict
    jobs = summ["budget40"]["jobs"]
    assert all(j["status"].startswith("not_run") for j in jobs.values()) and set(jobs) == {"b40a/lora", "b40u/lora", "b40a/base", "b40u/base"}
    text, v = AV.render(AV.load_results(work))
    assert "NOT RUN" in text


def test_committed_pinned_kernel_aborts_on_wrong_adapter(tmp_path):
    r, summ, log, work = _dry(tmp_path)                                  # committed kernel is pinned to the real adapter; the dryrun feeds the dummy one
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B: adapter sha256") and f"!= expected {PINNED[:8]}" in meta["final"]
