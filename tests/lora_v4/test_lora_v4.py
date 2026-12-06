"""tests/lora_v4 — LoRA v4 data prep + kernels (kanban t_cce6e649). Run: tests/lora_v4/run_tests.sh -q   (.venv_h0211 + pytest shim; needs the built data/ and analysis/lora_v4/ outputs)."""
import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_v4"))
sys.path.insert(0, str(ROOT / "src" / "abv2"))
import verify_summary as VS  # noqa: E402

REPORT = json.loads((ROOT / os.environ.get("LORA_V4_REPORT", "analysis/lora_v4/build_report.json")).read_text())
RENDER = ROOT / os.environ.get("LORA_V4_RENDER", "data/lora_v4_build/render_8192")   # env overrides: used to run the R10/R11 tests against mutant builds
APPLY_RE = re.compile("apply")
bh = lambda err, _=None: "none"   # noqa: E731


# ------------------------------------------------------------------------------------------------ build report (C1-C10)
def test_c1_input():
    assert REPORT["input"]["sha256"] == "2a4771640ed867adf273945f75e7392707d62427c6c3468c8ad46db8a19fc3ca"
    c1 = REPORT["c1"]
    assert (c1["episodes"], c1["tasks"], c1["main_turns"], c1["compaction_calls_excluded"]) == (103, 55, 1721, 45)


def test_c2_contamination():
    c2 = REPORT["c2"]
    for k in ("contest_repo_or_fork_hits", "id_pr_text_hits", "train_valid_uid_overlap", "train_valid_instance_overlap", "train_instances_in_valset_ids", "valid_instances_in_valset_ids",
              "eval_repos_cap_train_repos", "eval_repos_cap_valid_repos", "eval_uids_cap_train_valid_uids"):
        assert c2[k] == 0, k
    assert c2["eval_initial_n"] == 50 and c2["eval_initial_ids_match_instances_eval"]
    tr = {l.split("\t")[0] for l in (ROOT / "analysis/lora_v4/instances_train.txt").read_text().splitlines()}
    va = {l.split("\t")[0] for l in (ROOT / "analysis/lora_v4/instances_valid.txt").read_text().splitlines()}
    assert tr and va and not (tr & va) and len(tr | va) == 103


def test_c3_system_tools_user():
    c3 = REPORT["c3"]
    assert c3["system_equal"] == c3["tools_equal_first_request"] == c3["tools_equal_all_main_requests"] == c3["first_user_only_known_2_diffs"] == c3["main_requests_single_user"] == 103


def test_c4_verify_render():
    c4 = REPORT["c4"]
    assert c4["prefix_text_equal"] == c4["prompt_ids_equal"] == c4["turns"] == 1721
    assert c4["completion_ids_equal"] >= 1690
    assert sum(c4["completion_mismatch_by_served_ids_unchanged"].values()) == 1721 - c4["completion_ids_equal"]


def test_c5_window_tokens_equal_served_slices():
    c5 = REPORT["c5_verify_mode"]
    assert c5["windows"] > 1700 and c5["tokens_equal_slices"] == c5["windows"]
    assert c5["full_roundtrip"] > 0 and c5["full_roundtrip_equal_prompt_plus_completion"] == c5["full_roundtrip"]


def test_c6_targets_and_windows():
    c6 = REPORT["c6"]
    assert c6["targets"] == 1721 - c6["excluded_union_error_redacted"] and c6["targets_equal_windows_plus_skipped"] and c6["each_target_exactly_one_window"]
    assert c6["skipped_too_long"] <= 25 and c6["windows_len_le_8192"] == c6["windows"] and c6["max_window_len"] <= 8192
    assert c6["kind_full"] + c6["kind_truncated"] == c6["windows"]


def test_c7_c8_mask_and_composition():
    c7, c8 = REPORT["c7"], REPORT["c8"]
    n = c7["windows"]
    assert c7["loss1_eq_target_tokens"] == c7["ctx_ends_with_gen_head"] == c7["last_token_ok"] == c7["loss1_contiguous_tail"] == n
    # R10: loss-1 tokens = completion tokens + 3 x (k>0 windows)
    assert c7["loss1_tokens_total"] == c7["completion_tokens_total"] + 3 * c7["windows_k_gt0"] and c7["gen_head_loss1_tokens_total"] == 3 * c7["windows_k_gt0"]
    assert c7["loss1_segments_k_gt0_all_2"] and c7["loss1_segments_k0_all_1"] and c7["windows_k_gt0"] + c7["windows_k0"] == n
    assert c8["native_share"] == 1.0 and c8["placeholder_thought"] == c8["__public_sft_output"] == c8["cjk_hangul"] == c8["redacted"] == 0


def test_c9_error_masks():
    c9 = REPORT["c9"]
    assert c9["tool_error_rule"] > 0 and c9["mandatory_rule"] > 0 and len(c9["examples_10"]) == 10
    assert c9["union"] == c9["tool_error_rule"] + c9["mandatory_rule"] - c9["both"]


def test_c10_split():
    c10 = REPORT["c10"]
    assert c10["n_valid_repos"] == 6 and c10["repo_overlap"] == 0 and c10["windows_train"] >= 1300
    assert c10["train"]["windows"] == c10["windows_train"] and c10["valid"]["windows"] == c10["windows_valid"]


def _windows():
    for split in ("train", "valid"):
        for line in open(RENDER / f"{split}.jsonl"):
            yield split, json.loads(line)


def test_windows_jsonl_structure_and_mask():
    n = {"train": 0, "valid": 0}
    for split, r in _windows():
        segs = r["segments"]
        assert r["kind"] in ("full", "truncated") and isinstance(r["turn"], int) and r["instance_id"]
        assert segs[0][0].endswith("<|turn>model\n")
        if r["turn"] == 0:
            assert [f for _, f in segs] == [0, 0, 1] and segs[1][0] == ""
        else:
            assert [f for _, f in segs] == [0, 0, 1, 1]
        n[split] += 1
    assert n == {"train": REPORT["c10"]["windows_train"], "valid": REPORT["c10"]["windows_valid"]}


def test_r10_gen_head_is_loss1_segment_and_context_ends_with_tool_response():
    """R10: k>0 -> [[head,0],[tail minus H,0],[H,1],[completion,1]]; the context ends with `<tool_response|>`, H is not in the loss-0 tail."""
    k_gt0 = 0
    for _, r in _windows():
        if r["turn"] == 0:
            continue
        k_gt0 += 1
        segs = r["segments"]
        assert segs[2][0] == "<|channel>thought\n" and segs[2][1] == 1
        assert segs[1][0].endswith("<tool_response|>") and not segs[1][0].endswith("<|channel>thought\n")
        assert not segs[3][0].startswith("<|channel>")      # the served completion continues after H (0/1515 start with the channel token)
    assert k_gt0 == REPORT["c7"]["windows_k_gt0"] > 1400


def test_r11_no_zero_history_unit_windows():
    """R11: every k>0 window keeps >= 1 history unit (a tool_response in the loss-0 tail); the 14 zero-unit windows are skipped (21 = 7 + 14)."""
    for _, r in _windows():
        if r["turn"] > 0:
            assert "<tool_response|>" in r["segments"][1][0] and "<|channel>" in r["segments"][1][0], (r["instance_id"], r["turn"])
    hu = REPORT["c6"]["history_units_k_gt0"]
    assert hu["min"] >= 1 and hu["zero_unit_windows"] == 0
    assert REPORT["c6"]["skipped_too_long"] == 21 and REPORT["c10"]["windows_train"] == 1368 and REPORT["c10"]["windows_valid"] == 232


def test_verify_windows_vendor_tokenize_windows():
    """independent check with the vendored trainer tokenizer (loss-1 = comp + 3 per k>0 window, contexts end right, last tokens right)."""
    r = _run([str(ROOT / ".venv_h0211/bin/python"), "src/lora_v4/verify_windows.py", "--render", str(RENDER)])
    assert r.returncode == 0 and "ALL OK" in r.stdout, r.stdout + r.stderr


def test_pick_j_smallest_fitting(monkeypatch):
    import build_native_rft as B
    monkeypatch.setattr(B, "_enc", lambda t: list(range(len(t))))
    tails = ["a" * 50, "a" * 30, "a" * 10, "a" * 3]
    # totals per j: 65, 45, 25, 18
    for limit, want in ((100, 0), (65, 0), (64, 1), (45, 1), (44, 2), (25, 2), (24, 3), (18, 3), (17, None)):
        assert B.pick_j(10, tails, 5, limit) == want, limit


def test_known_user_diff():
    import build_native_rft as B
    sec = ["## Code Intelligence Tools", "a", "b", "c", "d", ""]
    a = "\n".join(["x", "- Time allowance: 8.0 minutes", "y"] + sec + ["z"])
    b = "\n".join(["x", "- Time allowance: 8 minutes", "y", "z"])
    assert B.known_user_diff(a, b)
    assert not B.known_user_diff(a, b.replace("y", "w"))
    assert not B.known_user_diff(a, a)


# ------------------------------------------------------------------------------------------------ dataset / kernel (C11, C12)
def _run(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, **kw)


def test_c11_dataset_manifest_rehash():
    r = _run([str(ROOT / ".venv_h0211/bin/python"), "src/lora_v4/check_dataset.py"])
    assert r.returncode == 0, r.stdout + r.stderr
    j = json.loads(r.stdout)
    assert j["ok"] and j["n_train"] == REPORT["c10"]["windows_train"]
    assert j["sha256"]["train"] == REPORT["outputs"]["train_sha256"] and j["sha256"]["valid"] == REPORT["outputs"]["valid_sha256"]


def test_c12_tpu_kernel():
    r = _run([sys.executable, "src/lora_v4/check_tpu_kernel.py"])
    assert r.returncode == 0, r.stdout + r.stderr
    j = json.loads(r.stdout)
    assert j["only_guard_line_differs"] and j["guard_hours"] == 3.0 and j["env_ok"] and j["time_estimate"]["hours"] <= 3.0


# ------------------------------------------------------------------------------------------------ mid prompts (C13)
def test_c13_mid_prompts():
    m = json.loads((ROOT / "analysis/lora_v4/mid_report.json").read_text())
    assert m["n_mid"] == 30 and m["channels_equal_expected"] == 30
    assert m["abs_delta_median_new"] <= m["abs_delta_median_old_same_steps"]
    assert m["old_format_channels_same_steps"] == 0 and m["v3_file_mid"]["channel_blocks_total"] == 0
    rows = [json.loads(l) for l in open(ROOT / "data/lora_v4_build/eval_prompts.jsonl")]
    assert sum(r["kind"] == "initial" for r in rows) == 50 and sum(r["kind"] == "mid" for r in rows) == 30


def test_restore_messages_v4_thinking_goes_to_reasoning(tmp_path):
    import mid_prompts as MP
    steps = [{"source": "system", "message": "s"}, {"source": "user", "message": "u"},
             {"source": "agent", "message": "think", "extra": {"event_type": "thinking"}, "tool_calls": [{"tool_call_id": "c1", "function_name": "read_file", "arguments": {"filepath": "a"}}],
              "observation": {"content": "ok"}},
             {"source": "agent", "message": "done", "extra": {"event_type": "final"}}]
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"steps": steps}))
    ms = MP.restore_messages_v4(str(p), 4)
    a = ms[2]
    assert a["content"] == "" and a["reasoning_content"] == "think" and a["reasoning"] == "think" and a["tool_calls"][0]["function"]["name"] == "read_file"
    assert MP.restore_messages_v4(str(p), 4)[3]["role"] == "tool"
    ms2 = MP.restore_messages_v4(str(p), 4) + [{"role": "assistant", "content": "x"}]
    assert MP.to_old_format(ms2)[2]["content"] == "think" and "reasoning" not in MP.to_old_format(ms2)[2]


def test_build_mid_prompts_default_restore_unchanged():
    import inspect
    sys.path.insert(0, str(ROOT / "src" / "sft"))
    import build_lora_train as BLT
    sig = inspect.signature(BLT.build_mid_prompts)
    assert sig.parameters["restore_fn"].default is None


# ------------------------------------------------------------------------------------------------ verdict function (C14)
def _score(kind, think=100, comp=200, has=True, parse=True, ne=False):
    return {"id": "x", "kind": kind, "parse_ok": parse, "has_thinking": has, "think_tokens": think if has else 0, "completion_tokens": comp, "non_english": ne}


def _scenario():
    per = [{"id": f"i{k}", "base": _score("initial"), "lora": _score("initial")} for k in range(50)] + [{"id": f"m{k}", "base": _score("mid"), "lora": _score("mid")} for k in range(30)]
    ids = [f"t{k}" for k in range(6)]

    def rec(i, arm, wall=100.0):
        return {"instance_id": i, "bundle": arm, "status": "done", "error": None, "budget_hit": "none", "agent_wall_s": wall, "agent_patch_chars": 50, "total_llm_calls": 11}

    steps = [{"source": "agent", "message": "t", "extra": {"event_type": "thinking"}, "tool_calls": [{"x": 1}]} for _ in range(11)]
    return {"per": per, "base": [rec(i, "base") for i in ids], "lora": [rec(i, "lora") for i in ids],
            "traces": {a: {i: copy.deepcopy(steps) for i in ids} for a in ("base", "lora")}, "ids": ids}


def _judge(s):
    return VS.judge(s["per"], s["base"], s["lora"], s["traces"], 6, 80, bh, APPLY_RE)


def test_judge_baseline_pass_and_unmeasured():
    s = _scenario()
    assert _judge(s)["verdict"] == "PASS"
    assert _judge({**s, "per": None})["verdict"].startswith("FAIL") and "unmeasured" in _judge({**s, "per": None})["verdict"]
    assert "G6 unmeasured" in _judge({**s, "traces": {"base": {}, "lora": {}}})["verdict"]
    assert "6" in _judge({**s, "lora": s["lora"][:5]})["verdict"] and _judge({**s, "lora": s["lora"][:5]})["verdict"].startswith("FAIL")


def test_judge_g1_boundary():
    for n_bad, ok in ((1, True), (2, True), (3, False)):         # 80 prompts: 1 prompt = 1.25pp; -2pp limit -> 1 bad passes, 2 bad (-2.5) fails
        s = _scenario()
        for k in range(n_bad):
            s["per"][k]["lora"]["parse_ok"] = False
        assert _judge(s)["gates"]["G1"]["pass"] == (n_bad <= 1), n_bad


def test_judge_g2_rate_and_ratio_boundary_each_kind():
    for kind, sl in (("initial", slice(0, 50)), ("mid", slice(50, 80))):
        s = _scenario()
        for r in s["per"][sl][:2]:                                  # 2/50 = 4pp  (initial) | 2/30 = 6.7pp (mid)
            r["lora"]["has_thinking"], r["lora"]["think_tokens"] = False, 0
        g = _judge(s)["gates"][f"G2_{kind}"]
        assert g["rate_pass"] == (kind == "initial"), kind
        s = _scenario()
        for r in s["per"][sl]:
            r["lora"]["think_tokens"] = 131
        assert not _judge(s)["gates"][f"G2_{kind}"]["ratio_pass"]
        for tok, okk in ((130, True), (70, True), (69, False)):
            s = _scenario()
            for r in s["per"][sl]:
                r["lora"]["think_tokens"] = tok
            assert _judge(s)["gates"][f"G2_{kind}"]["ratio_pass"] == okk, (kind, tok)


def test_judge_g5_boundary_each_kind():
    for kind, sl in (("initial", slice(0, 50)), ("mid", slice(50, 80))):
        for comp, ok in ((230, True), (231, False)):                # 200 * 1.15 = 230
            s = _scenario()
            for r in s["per"][sl]:
                r["lora"]["completion_tokens"] = comp
            assert _judge(s)["gates"][f"G5_{kind}"]["pass"] == ok, (kind, comp)


def test_judge_g6_boundary():
    # 6 tasks x (11-1) = 60 calls after the first per arm; 3 bare calls = 5.0pp passes, 4 = 6.67pp fails
    for n_bare, ok in ((3, True), (4, False)):
        s = _scenario()
        for i, st in zip(s["ids"], range(6)):
            pass
        bare = n_bare
        for i in s["ids"]:
            if bare <= 0:
                break
            s["traces"]["lora"][i][-1] = {"source": "agent", "message": None, "extra": {}, "tool_calls": [{"x": 1}]}
            bare -= 1
        assert _judge(s)["gates"]["G6"]["pass"] == ok, n_bare
    s = _scenario()
    s["traces"]["lora"]["t0"][5] = {"source": "agent", "message": None, "extra": {}, "tool_calls": [{"x": 1}]}
    v = _judge(s)
    assert v["gates"]["G6"]["lora"]["thoughtless"] == 1 and v["gates"]["G6"]["lora"]["calls_after_first"] == 60
    s["traces"]["lora"]["t0"][0] = {"source": "agent", "message": None, "extra": {}, "tool_calls": [{"x": 1}]}      # the first call is not counted
    assert _judge(s)["gates"]["G6"]["lora"]["thoughtless"] == 1


def test_judge_time_boundaries_and_cap_exclusion():
    for f, ok in ((1.15, True), (1.16, False)):
        s = _scenario()
        for r in s["lora"]:
            r["agent_wall_s"] = 100.0 * f
        assert _judge(s)["gates"]["time"]["pass"] == ok, f
    s = _scenario()                       # median ok (3 tasks 1.0, 3 tasks 1.15), mean of non-capped tasks fails when the capped tasks are the cheap ones
    for k, r in enumerate(s["lora"]):
        r["agent_wall_s"] = 100.0 if k < 3 else 115.0
    assert _judge(s)["gates"]["time"]["pass"]
    s = _scenario()
    ratios = [1.0, 1.0, 1.4, 1.4, 1.4, 1.4]
    for r, f in zip(s["lora"], ratios):                              # median 1.4 -> fails the median rule
        r["agent_wall_s"] = 100.0 * f
    t = _judge(s)["gates"]["time"]
    assert not t["median_pass"]
    s = _scenario()
    ratios = [1.0, 1.0, 1.0, 1.2, 1.2, 1.2]                          # median 1.1 ok, mean 1.1 ok
    for r, f in zip(s["lora"], ratios):
        r["agent_wall_s"] = 100.0 * f
    assert _judge(s)["gates"]["time"]["pass"]
    ratios = [1.0, 1.0, 1.1, 1.2, 1.3, 1.3]                          # median 1.15 ok, mean 1.1.. 1.15 -> 1.15 ok ; cap the cheap ones -> mean 1.25 fails
    s = _scenario()
    for r, f in zip(s["lora"], ratios):
        r["agent_wall_s"] = 100.0 * f
    assert _judge(s)["gates"]["time"]["pass"]
    for k in (0, 1, 2):
        s["base"][k]["budget_hit"] = "time"
    t = _judge(s)["gates"]["time"]
    assert t["capped_tasks"] == ["t0", "t1", "t2"] and t["median_pass"] and not t["mean_pass"] and not t["pass"]


def test_judge_behaviour_and_errors():
    s = _scenario()
    s["lora"][0]["agent_patch_chars"] = 0
    assert not _judge(s)["gates"]["empty_patch"]["pass"]
    s["base"][0]["agent_patch_chars"] = 0
    assert _judge(s)["gates"]["empty_patch"]["pass"]
    s = _scenario()
    s["traces"]["lora"]["t1"].append({"source": "agent", "message": "수정했습니다", "extra": {"event_type": "final"}})
    assert not _judge(s)["gates"]["non_english_text"]["pass"]
    s["traces"]["base"]["t1"].append({"source": "agent", "message": "Привет", "extra": {"event_type": "final"}})
    assert _judge(s)["gates"]["non_english_text"]["pass"]
    s = _scenario()
    s["lora"][2]["status"] = "exception"
    v = _judge(s)
    assert not v["gates"]["harness_errors"]["pass"] and v["verdict"].startswith("FAIL")
    s = _scenario()
    s["lora"][2]["budget_hit"], s["lora"][2]["error"] = "time", "time limit"
    s["base"][2]["error"] = None
    bh2 = lambda err, _=None: "time" if "time" in err else "none"   # noqa: E731
    v = VS.judge(s["per"], s["base"], s["lora"], s["traces"], 6, 80, bh2, APPLY_RE)
    assert v["gates"]["harness_errors"]["pass"] and v["gates"]["harness_errors"]["budget_exhausted"]["lora"] == ["t2"]


def test_has_thinking_is_strip_length():
    import importlib.util
    spec = importlib.util.spec_from_file_location('offline_eval_v4', ROOT / 'src/lora_v4/offline_eval.py')
    OE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(OE)
    p = {"calls": [], "content": "", "reasoning": "  \n ", "finish": "stop", "parse_ok": False, "reason": "no_tool_call"}
    assert OE.score({"id": "a", "kind": "initial"}, p, 3, 5)["has_thinking"] is False
    p["reasoning"] = " x "
    assert OE.score({"id": "a", "kind": "initial"}, p, 1, 5)["has_thinking"] is True
    p.update(content="변경 완료", reasoning="")
    assert OE.score({"id": "a", "kind": "initial"}, p, 0, 5)["non_english"] is True


def test_c14_replay_v3_raw_fails_with_expected_numbers():
    import replay_v3 as RP
    v = RP.run()
    g = v["gates"]
    assert v["verdict"].startswith("FAIL")
    assert abs(g["G2_initial"]["think_median_ratio"] - 1.387) <= 0.01 and abs(g["G5_initial"]["completion_median_ratio"] - 1.290) <= 0.01
    assert abs(g["time"]["median_of_ratios"] - 1.464) <= 0.01
    assert (g["G6"]["lora"]["thoughtless"], g["G6"]["lora"]["calls_after_first"], g["G6"]["base"]["thoughtless"], g["G6"]["base"]["calls_after_first"]) == (23, 150, 3, 133)
    text = " ".join(v["missed"])
    for needle in ("G2-initial", "1.387", "G5-initial", "1.29", "1.464", "lora 23/150 vs base 3/133"):
        assert needle in text, needle


# ------------------------------------------------------------------------------------------------ verify kernel (C14)
PINNED_SHA = "53e83235145e9b6f8a1778c73c33ad8a7343a35900307f1998ca948c175c1b90"
DUMMY_ADAPTER = ROOT / "data/lora_dummy/attn/adapter_model.safetensors"


def _build_kernel(out_dir, *flags):
    r = subprocess.run([str(ROOT / ".venv_h0211/bin/python"), "src/make_lora_v4_verify_kernel.py", "--out-dir", str(out_dir), *flags],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out_dir / "lora_v4_verify.py"


def _dummy_sha():
    import hashlib
    return hashlib.sha256(DUMMY_ADAPTER.read_bytes()).hexdigest()


def test_verify_kernel_committed_is_pinned_and_private(tmp_path):
    meta = json.loads((ROOT / "kernels/lora_v4_verify/kernel-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-lora-v4-verify" and meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is True
    assert meta["kernel_sources"] == ["weense/gemma4-lora-v4-tpu-train"]
    src = (ROOT / "kernels/lora_v4_verify/lora_v4_verify.py").read_text()
    assert PINNED_SHA in src
    # an --unpinned build differs from the committed kernel only in the EXPECTED_ADAPTER_SHA line; metadata identical
    up = tmp_path / "unpinned"
    _build_kernel(up, "--unpinned")
    a = src.splitlines()
    b = (up / "lora_v4_verify.py").read_text().splitlines()
    assert len(a) == len(b)
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(diff) == 1 and diff[0][0].startswith("EXPECTED_ADAPTER_SHA") and PINNED_SHA in diff[0][0] and diff[0][1].startswith("EXPECTED_ADAPTER_SHA = None")
    assert diff[0][0].replace(f"'{PINNED_SHA}'", "None") == diff[0][1]   # nothing else on the line differs
    assert (up / "kernel-metadata.json").read_text() == (ROOT / "kernels/lora_v4_verify/kernel-metadata.json").read_text()


def _dry(tmp_path, **env):
    import os
    e = dict(os.environ, **env)
    r = subprocess.run([str(ROOT / "tests/lora_v4/run_verify_dryrun.sh"), str(tmp_path)], cwd=ROOT, capture_output=True, text=True, env=e)
    work = tmp_path / "work"
    sp = work / "lora_v4_verify_summary.json"
    return r, (json.loads(sp.read_text()) if sp.exists() else None), (tmp_path / "dry.log").read_text()


def _dummy_pinned_kernel(tmp_path):
    return str(_build_kernel(tmp_path / "kernel_dummy", "--adapter-sha256", _dummy_sha()))


def _adapter_meta(meta):
    if "adapter" in meta:
        return meta["adapter"]
    for v in meta.values():
        if isinstance(v, dict) and "adapter" in v:
            return v["adapter"]
    raise AssertionError("no adapter entry in run_meta")


def test_verify_dryrun_completes_pass(tmp_path):
    r, summ, log = _dry(tmp_path / "run", KERNEL=_dummy_pinned_kernel(tmp_path))
    assert log.rstrip().endswith("exit 0") and "DONE" in log
    assert summ["verdict"] == "PASS" and summ["dryrun"] is True and "G6" in summ["gates"]
    ad = _adapter_meta(json.loads((tmp_path / "run" / "work" / "run_meta.json").read_text()))
    assert ad["pinned"] is True and ad["ok"] is True


def test_verify_dryrun_negative_g6_and_time(tmp_path):
    k = _dummy_pinned_kernel(tmp_path)
    r, summ, log = _dry(tmp_path / "a", KERNEL=k, LORA_V4_FAKE_NOTHOUGHT_FRAC="0.5")
    assert summ["verdict"].startswith("FAIL") and "G6 fail" in summ["verdict"]
    r, summ, log = _dry(tmp_path / "b", KERNEL=k, LORA_V4_FAKE_TASK_FACTOR="1.4")
    assert summ["verdict"].startswith("FAIL") and "time median" in summ["verdict"]


def test_committed_pinned_kernel_aborts_on_wrong_adapter(tmp_path):
    # committed kernel (pinned to the real ckpt_final sha) + dummy adapter -> must stop at stage B
    r, summ, log = _dry(tmp_path)
    meta = json.loads((tmp_path / "work" / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B: adapter sha256")
    assert f"!= expected {PINNED_SHA[:8]}" in meta["final"]
