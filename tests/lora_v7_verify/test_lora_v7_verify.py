"""tests/lora_v7_verify — LoRA v7 GPU check kernel + verdict (kanban t_d166296b; card t_cc8766a1 override: P0 is REPORT ONLY). Run: tests/lora_v7_verify/run_tests.sh -q   (.venv_h0211 + pytest shim).
Covers: verdict selftest + mutants (a changed gate constant must break the selftest, P0 constants included), kernel generator (deterministic, pinned, 12 tasks), DRYRUN of the generated kernel (fake server/evaluator): P0 pass path,
P0 miss path (override: the 12 tasks and both servers still run, verdict not changed by P0), the stage order (adapter server first), and the v6 gates still failing in the dryrun.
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
sys.path.insert(0, str(ROOT / "src" / "lora_v7"))
import make_lora_v7_verify_kernel as MK  # noqa: E402
import verify_summary as VS  # noqa: E402

_spec = importlib.util.spec_from_file_location("lora_v7_verify_verdict", ROOT / "analysis" / "lora_v7_verify_verdict.py")
AV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AV)

PY = str(ROOT / ".venv_h0211/bin/python")
PINNED = "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478"           # ckpt_final (parent card t_d3916b4f, reviewer comment 2026-11-25 20:20 KST)
PINNED_CONFIG = "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837"
OTHER_SHA = "70917d7d4841e66be1602d1057f9c57112505f62cee732309da4750c7c7d0297"       # ckpt_01000 of the same TPU output: the kernel must NOT pin this
DUMMY_ADAPTER = ROOT / "data/lora_dummy/attn/adapter_model.safetensors"


# ------------------------------------------------------------------------------------------------ verdict
def test_selftest_passes():
    assert AV.selftest() == 0


@pytest.mark.parametrize("const,val", [("G1_MARGIN_PP", 3.0), ("G2_RATE_MARGIN_PP", 8.0), ("G6_MARGIN_PP", 5.0), ("CALLS_MEAN_MAX", 1.3), ("TOOLCAP_PLUS", 4), ("SAFE_MIN", 5),
                                       ("TIME_MEAN_MAX", 1.15), ("CALLS_MEAN_MAX", 1.0), ("SAFE_MIN", 7), ("TIME_MEAN_MAX", 1.05), ("G6_MARGIN_PP", 1.0),
                                       ("P0_TV_MAX", 0.30), ("P0_TV_MAX", 0.10), ("P0_EDIT_PP_MAX", 8.0), ("P0_EDIT_PP_MAX", 2.0), ("P0_N", 49), ("P0_N", 51), ("P0_EDITLIKE", ("edit_file", "write_file"))])
def test_selftest_catches_mutated_gate_constants(monkeypatch, const, val):
    monkeypatch.setattr(VS, const, val)
    with pytest.raises(AssertionError):
        AV.selftest()


def test_gate_table_constants_are_the_card_values():
    assert (VS.G1_MARGIN_PP, VS.G2_RATE_MARGIN_PP, VS.G6_MARGIN_PP, VS.CALLS_MEAN_MAX, VS.TOOLCAP_PLUS, VS.SAFE_MIN, VS.TIME_MEAN_MAX) == (2.0, 5.0, 2.0, 1.15, 2, 6, 1.10)
    assert (VS.P0_N, VS.P0_TV_MAX, VS.P0_EDIT_PP_MAX, VS.P0_EDITLIKE) == (50, 0.15, 4.0, ("edit_file", "write_file", "submit_patch"))
    assert VS.GATE_KEYS == ("G1", "G2_initial", "G2_mid", "G6", "empty_patch", "non_english_text", "public_sft", "harness_errors", "calls_mean", "calls_toolcap", "SAFE")   # override: no P0 (report only), no TIME
    assert VS.REPORT_ONLY_KEYS == ("TIME", "P0")
    assert AV.ALWAYS_IDS == ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"]
    assert AV.TASK_IDS[7:] == ["rich_3063", "rich_3480", "rich_3521", "rich_3772", "rich_3777"] and len(AV.TASK_IDS) == 12


def test_gate_table_is_the_v6_table_p0_report_only():
    """v7 (override) = the v6 gates, P0 only reported. Compare the v6 and v7 verdict code on the same scenarios: every gate gives the same flag and numbers; P0 is an extra report-only entry."""
    spec = importlib.util.spec_from_file_location("verify_summary_v6_ref", ROOT / "src/lora_v6/verify_summary.py")
    v6 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v6)
    for const in ("G1_MARGIN_PP", "G2_RATE_MARGIN_PP", "G6_MARGIN_PP", "CALLS_MEAN_MAX", "TOOLCAP_PLUS", "SAFE_MIN", "TIME_MEAN_MAX", "MIN_OFFLINE_FRAC"):
        assert getattr(v6, const) == getattr(VS, const), const
    assert VS.GATE_KEYS == v6.GATE_KEYS
    s = AV._scenario()
    a = v6.judge(s["per"], s["base"], s["lora"], s["traces"], 12, 80, lambda e, _=None: "none", re.compile("apply"), AV.ALWAYS_IDS)
    b = AV._j(s)
    assert a["verdict"] == b["verdict"] == "PASS"
    for k in v6.GATE_KEYS:
        assert a["gates"][k] == b["gates"][k], k
    s["lora"][0]["agent_wall_s"] = 5000.0                                   # TIME blows up: v6 and v7 both PASS and report it
    a = v6.judge(s["per"], s["base"], s["lora"], s["traces"], 12, 80, lambda e, _=None: "none", re.compile("apply"), AV.ALWAYS_IDS)
    b = AV._j(s)
    assert a["verdict"] == b["verdict"] == "PASS" and b["gates"]["TIME"]["pass"] is False and b["gates"]["TIME"]["ratio_of_means"] > 1.1
    s = AV._scenario()
    for k in range(12):                                                    # a v6 gate miss gives the same message in v7 (P0 report only)
        s["lora"][k]["agent_patch_chars"] = 0
    a = v6.judge(s["per"], s["base"], s["lora"], s["traces"], 12, 80, lambda e, _=None: "none", re.compile("apply"), AV.ALWAYS_IDS)
    b = AV._j(s)
    assert a["missed"] == b["missed"] and b["gates"]["P0"]["pass"]


def test_p0_on_the_v6_raw_run_flags_the_known_shift_if_present():
    """power check: the known v6 first-tool shift (18 of 50 vs 1 of 50) must be caught by the P0 code (skipped when the raw results are not on this machine)."""
    p = ROOT / "results/lora_v6_verify/raw/offline_eval_per_prompt.jsonl"
    if not p.exists():
        pytest.skip("v6 raw results not present")
    g = VS.p0_gate([json.loads(l) for l in p.read_text().splitlines() if l.strip()])
    assert g["measured"] and not g["pass"] and not g["tv_pass"] and not g["edit_pass"], g
    assert g["editlike_lora"] >= 18 - 2 and g["editlike_base"] <= 3, g


def test_v4_replay_gates_are_stricter_than_v5_where_expected():
    """the v4 G6 5pp margin is replaced by 2pp (kept from v5/v6)."""
    s = AV._scenario()
    for k in range(4):                                         # 4 bare calls of 120 = 3.33pp: v4 (5pp) would pass, v5/v6/v7 (2pp) fails
        s["traces"]["lora"][s["ids"][k]][-1] = AV._bare()
    v = AV._j(s)
    assert not v["gates"]["G6"]["pass"] and v["gates"]["G6"]["diff_pp"] == 3.33


# ------------------------------------------------------------------------------------------------ kernel generator
def _build(out_dir, *flags):
    r = subprocess.run([PY, "src/make_lora_v7_verify_kernel.py", "--out-dir", str(out_dir), *flags], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out_dir / "lora_v7_verify.py"


def test_generator_deterministic(tmp_path):
    a, b = _build(tmp_path / "a"), _build(tmp_path / "b")
    assert a.read_bytes() == b.read_bytes()
    assert (tmp_path / "a/kernel-metadata.json").read_bytes() == (tmp_path / "b/kernel-metadata.json").read_bytes()


def test_committed_kernel_equals_fresh_build_and_is_pinned(tmp_path):
    k = _build(tmp_path / "x")
    assert k.read_bytes() == (ROOT / "kernels/lora_v7_verify/lora_v7_verify.py").read_bytes()
    assert (tmp_path / "x/kernel-metadata.json").read_bytes() == (ROOT / "kernels/lora_v7_verify/kernel-metadata.json").read_bytes()
    src = k.read_text()
    assert f"EXPECTED_ADAPTER_SHA = '{PINNED}'" in src and "EXPECTED_ADAPTER_SHA = None" not in src
    meta = json.loads((ROOT / "kernels/lora_v7_verify/kernel-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-lora-v7-verify" and meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True and meta["enable_tpu"] is False
    assert meta["kernel_sources"] == ["weense/gemma4-lora-v7-tpu-train"] and meta["machine_shape"] == "NvidiaL4" and meta["code_file"] == "lora_v7_verify.py"
    assert meta["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"] and meta["competition_sources"] == ["gemma-4-developer-agent"]


def test_pinned_sha_matches_the_downloaded_adapter_if_present():
    p = ROOT / "outputs/lora_v7/ckpt_final/adapter_model.safetensors"
    c = ROOT / "outputs/lora_v7/ckpt_final/adapter_config.json"
    o = ROOT / "outputs/lora_v7/ckpt_01000/adapter_model.safetensors"
    assert MK.PINNED_ADAPTER_SHA == PINNED and MK.ADAPTER_CONFIG_SHA == PINNED_CONFIG and MK.ADAPTER_SUBDIR == "ckpt_final" and PINNED != OTHER_SHA
    if p.exists():
        assert hashlib.sha256(p.read_bytes()).hexdigest() == PINNED
        assert p.stat().st_size == 108_980_640                                   # size the reviewer recorded
    if c.exists():
        assert hashlib.sha256(c.read_bytes()).hexdigest() == PINNED_CONFIG
    if o.exists():
        assert hashlib.sha256(o.read_bytes()).hexdigest() == OTHER_SHA          # the other adapter of the same output is a different file, and is not what the kernel pins
    k = (ROOT / "kernels/lora_v7_verify/lora_v7_verify.py").read_text()
    assert OTHER_SHA not in k and "ADAPTER_SUBDIR = 'ckpt_final'" in k and "ckpt_01000" not in re.sub(r"#.*", "", k.split("ADAPTER_SUBDIR = ")[1].split("\n")[0])


def test_no_unpinned_option_and_bad_sha_rejected(tmp_path):
    r = subprocess.run([PY, "src/make_lora_v7_verify_kernel.py", "--out-dir", str(tmp_path), "--unpinned"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0
    r = subprocess.run([PY, "src/make_lora_v7_verify_kernel.py", "--out-dir", str(tmp_path), "--adapter-sha256", "abc"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0


def test_kernel_content_tasks_limits_variants():
    src = (ROOT / "kernels/lora_v7_verify/lora_v7_verify.py").read_text()
    assert f"TASK_IDS = {MK.TASK_IDS!r}" in src and f"ALWAYS_IDS = {MK.ALWAYS_IDS!r}" in src
    assert f"LIMITS_MIN = {MK.LIMITS_MIN!r}" in src and sum(MK.LIMITS_MIN.values()) <= 240
    assert "ADAPTER_NAME = 'lora_v7'" in src and "TPU_KERNEL_SLUG = 'gemma4-lora-v7-tpu-train'" in src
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
    r = subprocess.run([str(ROOT / "tests/lora_v7_verify/run_verify_dryrun.sh"), str(tmp_path)], cwd=ROOT, capture_output=True, text=True, env=e)
    work = tmp_path / "work"
    sp = work / "lora_v7_verify_summary.json"
    return r, (json.loads(sp.read_text()) if sp.exists() else None), (tmp_path / "dry.log").read_text(), work


def test_dryrun_pass_and_outputs(tmp_path):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path))
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-2000:]
    assert summ["verdict"] == "PASS" and summ["dryrun"] is True, summ["verdict"]
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["adapter"]["pinned"] is True and meta["adapter"]["ok"] is True and meta["final"] == "completed"
    recs = [json.loads(l) for l in (work / "harness_records.jsonl").read_text().splitlines()]
    assert len(recs) == 24 and {r["bundle"] for r in recs} == {"base", "lora"} and [r["instance_id"] for r in recs if r["bundle"] == "base"] == MK.TASK_IDS
    # v7 stage ORDER: adapter server first (attach, P0, mid prompts, adapter arm), plain server and base arm second
    assert [r["bundle"] for r in recs] == ["lora"] * 12 + ["base"] * 12, [r["bundle"] for r in recs]
    st = meta["stages"]
    assert st["S2_server_lora"]["start_utc"] < st["P0_probe"]["start_utc"] <= st["P0_probe"]["end_utc"] <= st["H_lora"]["start_utc"] <= st["H_lora"]["end_utc"] <= st["S1_server_plain"]["start_utc"] < st["H_base"]["start_utc"]
    assert st["P0_probe"]["ok"] is True and meta["stop_after_p0"] is False and meta["stop_why"] is None
    texts = [json.loads(l) for l in (work / "offline_texts.jsonl").read_text().splitlines()]
    cnt = {}
    for t in texts:
        cnt[(t["variant"], t["arm"])] = cnt.get((t["variant"], t["arm"]), 0) + 1
    assert cnt == {("b28", "base"): 80, ("b28", "lora"): 80, ("b28_base2", "base2"): 50}, cnt          # no budget-40 copies in v7; base2 = the P0 noise control
    assert summ["extras"]["think"]["lora"]["first_response"]["n"] == 12 and summ["extras"]["tokens"]["n_pairs"] == 12
    assert (work / "think_stats.json").exists() and summ["budget40"] is None
    # P0 outputs
    p0j = json.loads((work / "p0_probe.json").read_text())
    assert p0j["passes"] is True and p0j["p0"]["tv"] == 0.0 and p0j["p0"]["n_base"] == p0j["p0"]["n_lora"] == 50
    assert p0j["noise_control_report_only"]["tv_base_vs_base2"] == 0.0 and p0j["noise_control_report_only"]["n_base2"] == 50
    assert summ["gates"]["P0"]["pass"] is True and summ["stopped_after_p0"] is False
    # the pulled-output analysis script re-computes the same verdict from the dryrun files and reports item 9/10
    res = AV.load_results(work)
    assert AV.judge(res)["verdict"] == "PASS" == (work / "VERDICT.txt").read_text().strip()
    text, v = AV.render(res)
    assert "match kernel: True" in text and "item 9" in text and "item 10" in text and "time ratio" in text
    # report sections: adapter lines, P0, tool sums, same-patch table, excluded view, user items, v6 comparison; the dummy adapter is NOT the pinned one and the report says so
    assert "== adapter / run ==" in text and "match False" in text and "no harness-error task" in text and "== user items" in text and "== v6 vs v7" in text
    assert "== P0 (first-tool probe, REPORT ONLY since the card t_cc8766a1 override) ==" in text and "edit-like split" in text and "noise control (report only" in text and "power check (same P0 code on the v6 raw run)" in text
    assert "== tool calls per tool, both arms" in text and "== final patch: same in both arms?" in text
    assert "REPORT ONLY, not a gate" in text and "time_only_miss" not in text


def test_dryrun_p0_miss_is_report_only_and_the_harness_still_runs(tmp_path):
    """override (card t_cc8766a1): the adapter's first call is edit_file on all 50 initial prompts. Old P0 would have stopped the kernel; now P0 is reported (pass False, gating False), both servers and all 24 harness runs happen."""
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V7_FAKE_FIRST_TOOL="edit_file")
    assert log.rstrip().endswith("exit 0") and "DONE" in log, log[-2000:]
    assert summ["verdict"] == "PASS" and "FAIL(P0)" not in summ["verdict"], summ["verdict"]
    assert (work / "VERDICT.txt").read_text().strip() == summ["verdict"]
    assert summ["stopped_after_p0"] is False and summ["stop_why"] is None and summ["detail"]["missed_gates"] == []
    p0 = summ["gates"]["P0"]
    assert p0["pass"] is False and p0["gating"] is False and p0["tv"] == 1.0 and p0["src_edit_submit_lora"] == 50 and p0["write_file_lora"] == 0 and p0["src_edit_submit_base"] == 0, p0
    assert set(summ["gates"]) >= {"P0", "G1", "G2_initial", "G2_mid", "G6", "SAFE", "TIME"}
    recs = [json.loads(l) for l in (work / "harness_records.jsonl").read_text().splitlines()]
    assert len(recs) == 24 and [r["bundle"] for r in recs] == ["lora"] * 12 + ["base"] * 12
    meta = json.loads((work / "run_meta.json").read_text())
    st = meta["stages"]
    assert st["P0_probe"]["ok"] is False and st["O_offline"]["ok"] is True and "stopped_after_p0" not in st["O_offline"]
    assert "H_lora" in st and "H_base" in st and not st["S1_server_plain"].get("skipped") and st["S1_server_plain"].get("ok") is True and meta["final"] == "completed" and meta["stop_after_p0"] is False
    per = [json.loads(l) for l in (work / "offline_eval_per_prompt.jsonl").read_text().splitlines()]
    assert len(per) == 80 and sum(1 for p in per if p["lora"]["first_call"] == "edit_file") == 50      # the 30 mid prompts were run too
    # the analysis script reproduces the verdict and prints the P0 section (report only)
    res = AV.load_results(work)
    assert AV.judge(res)["verdict"] == summ["verdict"]
    text, v = AV.render(res)
    assert "match kernel: True" in text and "REPORT ONLY" in text and "old rule would NOT pass" in text and "The kernel stopped after P0" not in text


@pytest.mark.parametrize("tool,k,passes", [("run_command", 7, True), ("run_command", 8, False), ("edit_file", 2, True), ("edit_file", 3, False), ("write_file", 2, True), ("write_file", 3, False),
                                           ("submit_patch", 2, True), ("submit_patch", 3, False)])
def test_dryrun_p0_boundaries(tmp_path, tool, k, passes):
    """TV 0.14 / 0.16 and +4pp / +6pp edit-like share, through the kernel's own code path: the old-rule flag follows the boundary, the verdict and the run never do (override)."""
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V7_FAKE_FIRST_TOOL=tool, LORA_V7_FAKE_FIRST_TOOL_K=str(k))
    assert log.rstrip().endswith("exit 0"), log[-2000:]
    assert summ["verdict"] == "PASS", summ["verdict"]
    assert summ["gates"]["P0"]["pass"] is passes and summ["gates"]["P0"]["gating"] is False
    assert summ["stopped_after_p0"] is False
    recs = (work / "harness_records.jsonl")
    assert recs.exists() and len(recs.read_text().splitlines()) == 24


@pytest.mark.parametrize("env,needle", [({"LORA_V7_FAKE_NOTHOUGHT_FRAC": "0.5"}, "G6 fail"),
                                        ({"LORA_V7_FAKE_CALLS_FACTOR": "1.3"}, "mean tool calls per task"), ({"LORA_V7_FAKE_UNSOLVED": "2"}, "SAFE lora solved 5/7"),
                                        ({"LORA_V7_FAKE_SFT": "1"}, "__public_sft in lora commands")])
def test_dryrun_negative_gates(tmp_path, env, needle):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), **env)
    assert summ["verdict"].startswith("FAIL") and needle in summ["verdict"], summ["verdict"]


def test_dryrun_time_is_report_only(tmp_path):
    """adapter arm 1.12x slower: PASS, TIME never listed as missed, the ratio is still reported."""
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V7_FAKE_TASK_FACTOR="1.12")
    assert summ["verdict"] == "PASS" and summ["detail"]["time_only_miss"] is False and summ["detail"]["missed_gates"] == []
    t = summ["detail"]["gates"]["TIME"]
    assert t["gating"] is False and t["pass"] is False and t["ratio_of_means"] > 1.10
    assert (work / "VERDICT.txt").read_text().strip() == "PASS"
    text, v = AV.render(AV.load_results(work))
    assert "would NOT pass" in text and "VERDICT (recomputed): PASS" in text


def test_dryrun_adapter_only_under_another_checkpoint_aborts(tmp_path):
    """the TPU output also holds ckpt_01000..06000: a kernel looking for ckpt_final must NOT take another one (no candidate -> ABORT B)."""
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V7_FAKE_SUBDIR="ckpt_01000")
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B: adapter not found in kernel_sources") and "ckpt_final" in meta["final"], meta["final"]


def test_dryrun_offline_budget_does_not_depend_on_budget40(tmp_path):
    """RUN_BUDGET40 is False: a long offline stage (virtual 1700 s) still passes and nothing runs the budget-40 copies."""
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path), LORA_V7_FAKE_OFFLINE_S="1700")
    assert summ["verdict"] == "PASS" and summ["budget40"] is None
    text, v = AV.render(AV.load_results(work))
    assert "NOT RUN" in text


def test_committed_pinned_kernel_aborts_on_wrong_adapter(tmp_path):
    r, summ, log, work = _dry(tmp_path)                                  # committed kernel is pinned to the real adapter; the dryrun feeds the dummy one
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B: adapter sha256") and f"!= expected {PINNED[:8]}" in meta["final"]


def test_v7_dryrun_stage_records_the_adapter_config_sha(tmp_path):
    r, summ, log, work = _dry(tmp_path / "run", KERNEL=_dummy_kernel(tmp_path))
    meta = json.loads((work / "run_meta.json").read_text())
    cfg = ROOT / "data/lora_dummy/attn/adapter_config.json"
    assert meta["adapter"]["config_sha256"] == hashlib.sha256(cfg.read_bytes()).hexdigest() and meta["stages"]["B_adapter"]["config_sha256"] == meta["adapter"]["config_sha256"]
