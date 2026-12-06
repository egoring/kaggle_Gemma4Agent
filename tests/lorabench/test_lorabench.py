"""analysis/lorabench_summary.py + src/lorabench/lorabench_lib.py 단위 시험 (t_3042a301). 실행: python3 -m pytest tests/lorabench -q"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
sys.path.insert(0, os.path.join(ROOT, "src", "lorabench"))
import lorabench_lib as LB  # noqa: E402
import lorabench_summary as LS  # noqa: E402

F = LS.F_ABV2
GOOD_ATTACH = {"server_started": True, "lora_loaded": True, "adapter_name_used": True, "harness_errors": 0, "tasks": [{"tool_calls": 12}, {"tool_calls": 9}]}
KEYS = [("t1", s) for s in range(1, 9)] + [("t2", s) for s in range(1, 9)]


def rec(arm, key, sec, rnd="m", comp=100, expect=100, ok=True, prompt=5000):
    return {"arm": arm, "round": rnd, "trace": key[0], "step": key[1], "ok": ok, "prompt_tokens": prompt, "completion_tokens": comp, "expect_completion": expect,
            "completion_match": bool(ok and comp == expect), "seconds": sec}


def make(r1, r2, base=None, **kw):
    """모든 요청 A0 = 10 s, A1 = 10·r1, A2 = 10·r2."""
    recs = []
    for k in KEYS:
        recs += [rec("A0", k, 10.0), rec("A1", k, 10.0 * r1), rec("A2", k, 10.0 * r2)]
        if base:
            recs.append(rec("S1base", k, 10.0 * base))
    return recs


def T(R, f=F):
    return 1 + f * (R - 1)


# ---- 결정 4가지 경로 ----
def test_both_pass_goes_a2():
    S = LS.summarize(make(1.05, 1.08), GOOD_ATTACH)
    assert S["decision"] == "A2" and abs(S["R"]["A1"] - 1.05) < 1e-12 and abs(S["T"]["A2"] - T(1.08)) < 1e-12
    assert S["T"]["A2"] <= 1.10 and "A2" in S["decision_text"]


def test_only_a1_passes():
    S = LS.summarize(make(1.05, 1.20), GOOD_ATTACH)
    assert S["decision"] == "A1" and S["T"]["A1"] <= 1.10 < S["T"]["A2"]


def test_both_exceed_ends_lora_v2():
    S = LS.summarize(make(1.18, 1.25), GOOD_ATTACH)
    assert S["decision"] == "END" and "LoRA v2 종료" in S["decision_text"]


def test_attach_failure_overrides_speed():
    bad = dict(GOOD_ATTACH, lora_loaded=False)
    S = LS.summarize(make(1.01, 1.01), bad)         # 속도는 통과여도
    assert S["decision"] == "ABORT_ATTACH" and not S["attach_ok"] and "LoRA 로드" in S["attach_reasons"][0]
    for patch in ({"adapter_name_used": False}, {"harness_errors": 1}, {"server_started": False, "server_error": "boom"}, {"tasks": []}, {"tasks": [{"tool_calls": 0}]}):
        assert LS.summarize(make(1.01, 1.01), dict(GOOD_ATTACH, **patch))["decision"] == "ABORT_ATTACH"
    assert LS.summarize(make(1.01, 1.01), None)["decision"] == "ABORT_ATTACH"


def test_gate_boundary_inclusive():
    # T == 1.10 정확히 통과: R = 1 + 0.10/f
    R = 1 + 0.10 / F
    S = LS.summarize(make(R, R), GOOD_ATTACH)
    assert S["decision"] == "A2"
    S = LS.summarize(make(R + 1e-6, R + 1e-6), GOOD_ATTACH)
    assert S["decision"] == "END"


def test_a2_only_flags_anomaly():
    S = LS.summarize(make(1.30, 1.05), GOOD_ATTACH)
    assert S["decision"] == "A2" and S["anomaly"] and any("이상" in w for w in S["warnings"])


# ---- completion 불일치 처리 ----
def test_completion_mismatch_pairs_excluded_from_R():
    recs = make(1.05, 1.05)
    # A1 의 첫 요청은 출력 길이가 다르고 시간이 극단적으로 길다 -> R 에서 빠져야 한다
    for r in recs:
        if r["arm"] == "A1" and (r["trace"], r["step"]) == KEYS[0]:
            r.update(completion_tokens=60, completion_match=False, seconds=500.0)
    S = LS.summarize(recs, GOOD_ATTACH)
    assert abs(S["R"]["A1"] - 1.05) < 1e-12                       # 제외
    assert S["pairs"]["A1"]["n_pairs"] == 15 and S["pairs"]["A1"]["n_excluded_mismatch"] == 1
    assert S["R_all"]["A1"] > 1.5                                 # 포함 참고값은 영향을 받음
    assert S["mismatch"]["A1"]["completion_mismatch"] == 1 and S["mismatch"]["A2"]["completion_mismatch"] == 0
    assert S["coverage"]["A1"] == 15 / 16 and any("커버리지" in w for w in S["warnings"])


def test_all_mismatch_is_invalid_not_a_gate_pass():
    recs = make(1.0, 1.0)
    for r in recs:
        if r["arm"] == "A1":
            r.update(completion_tokens=1, completion_match=False)
    S = LS.summarize(recs, GOOD_ATTACH)
    assert S["R"]["A1"] is None and S["decision"] == "ABORT_INVALID"


def test_failed_request_not_paired():
    recs = make(1.05, 1.05)
    for r in recs:
        if r["arm"] == "A2" and r["step"] == 3:
            r.update(ok=False, completion_match=False, completion_tokens=None, seconds=1.0)
    S = LS.summarize(recs, GOOD_ATTACH)
    assert S["pairs"]["A2"]["n_missing"] == 2 and S["pairs"]["A2"]["n_pairs"] == 14 and abs(S["R"]["A2"] - 1.05) < 1e-12


def test_warmup_records_ignored():
    recs = make(1.05, 1.05) + [dict(rec("A1", KEYS[0], 999.0), warmup=True)]
    assert abs(LS.summarize(recs, GOOD_ATTACH)["R"]["A1"] - 1.05) < 1e-12


# ---- 참고 출력 ----
def test_prompt_length_bins():
    recs = []
    for i, k in enumerate(KEYS):
        pt = 4000 if i < 6 else (9000 if i < 12 else 15000)
        r1 = 1.02 if pt < 6000 else (1.10 if pt < 12000 else 1.30)
        recs += [rec("A0", k, 10.0, prompt=pt), rec("A1", k, 10.0 * r1, prompt=pt), rec("A2", k, 10.0 * r1, prompt=pt)]
    S = LS.summarize(recs, GOOD_ATTACH)["by_prompt_len"]["A1"]
    assert abs(S["<6k"]["R"] - 1.02) < 1e-12 and abs(S["6~12k"]["R"] - 1.10) < 1e-12 and abs(S[">12k"]["R"] - 1.30) < 1e-12
    assert LS.bin_label(5999) == "<6k" and LS.bin_label(6000) == "6~12k" and LS.bin_label(12000) == ">12k"


def test_repeat_noise_flag():
    recs = make(1.05, 1.05)
    t1 = [k for k in KEYS if k[0] == "t1"]
    recs += [rec("A0", k, 10.0 * 1.02, rnd="r") for k in t1] + [rec("A1", k, 10.5 * 1.02, rnd="r") for k in t1]
    n = LS.summarize(recs, GOOD_ATTACH)["repeat_noise"]
    assert not n["noisy"] and "3% 이내" in n["text"] and abs(n["per_arm"]["A0"]["diff"] - 0.02) < 1e-9
    recs2 = recs + [rec("A0", k, 10.0 * 1.05, rnd="r") for k in t1]       # 같은 키 덮어씀 -> 5% 차이
    n2 = LS.summarize(recs2, GOOD_ATTACH)["repeat_noise"]
    assert n2["noisy"] and n2["text"] == "측정 잡음 큼"
    assert LS.summarize(make(1.05, 1.05), GOOD_ATTACH)["repeat_noise"]["per_arm"] == {}


def test_s1_base_vs_a0():
    S = LS.summarize(make(1.05, 1.05, base=1.03), GOOD_ATTACH)
    assert abs(S["s1_base_vs_a0"]["R"] - 1.03) < 1e-12 and LS.summarize(make(1.05, 1.05), GOOD_ATTACH)["s1_base_vs_a0"] is None


def test_print_report_runs(capsys):
    LS.print_report(LS.summarize(make(1.05, 1.2, base=1.02), GOOD_ATTACH))
    out = capsys.readouterr().out
    assert "결정: [A1]" in out and "R=1.0500" in out


# ---- lib ----
def trace_steps(llm_gaps):
    """llm_gaps: [(llm_s, tool_s)] -> ATIF 모양 steps."""
    steps = [{"source": "system", "extra": {"elapsed_s": 1.0}}, {"source": "user", "extra": {"elapsed_s": 1.0}}]
    t = 1.0
    for llm, tool in llm_gaps:
        t += llm
        end = t + tool
        steps.append({"source": "agent", "metrics": {"prompt_tokens": 1000 + 10 * len(steps), "completion_tokens": 50}, "extra": {"elapsed_s": t},
                      "observation": {"content": "x", "extra": {"elapsed_s": end}}})
        t = end
    return steps


def test_time_split_and_f():
    s = trace_steps([(10, 1), (20, 4), (30, 5)])        # 총 = 1 + 70 = 71 ; LLM 60
    llm, total, n = LB.time_split(s)
    assert (round(llm, 6), round(total, 6), n) == (60.0, 71.0, 3)
    r = LB.compute_f([s, trace_steps([(40, 0), (10, 0)])])        # (60+50)/(71+51)
    assert abs(r["f"] - 110 / 122) < 1e-12 and r["n_llm_calls"] == 5


def test_first_compaction_and_valid_steps():
    s = trace_steps([(1, 0)] * 6)
    assert LB.first_compaction_step(s) == 10 ** 9 and LB.valid_steps(s) == list(range(2, 8))
    s[5]["metrics"]["prompt_tokens"] = 500                  # 직전(약 1040)보다 10% 넘게 감소 -> 압축
    assert LB.first_compaction_step(s) == 5 and LB.valid_steps(s) == [2, 3, 4]


def cand(task, wall, nv):
    return dict(task=task, repo_group="fastapi" if task.startswith("fastapi") else "rich", agent_wall_s=wall, n_valid=nv)


def test_select_traces_rule():
    cs = [cand("rich_a", 264, 14), cand("rich_b", 270, 12), cand("rich_c", 240, 20), cand("rich_d", 300, 20), cand("fastapi_x", 325, 13),
          cand("rich_short", 199.9, 30), cand("rich_few", 265, 11), cand("fastapi_long", 330.1, 20)]
    sel = LB.select_traces(cs)
    assert sel == ["rich_a", "rich_b", "rich_c", "fastapi_x"] or set(sel) == {"rich_a", "rich_b", "rich_c", "fastapi_x"}   # fastapi 1개 보장: 가장 먼 rich 대신
    assert "rich_few" not in sel and "rich_short" not in sel and "fastapi_long" not in sel
    assert len(sel) == 4 and any(t.startswith("fastapi") for t in sel)
    with pytest.raises(ValueError):
        LB.select_traces([cand("rich_a", 264, 14)] * 4)       # fastapi 후보 없음


def test_request_body_and_tag():
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    b, n = LB.request_body("m", msgs, [{"type": "function"}], 12345, LB.tag_for("A1"))
    assert n == 8192 and b["max_tokens"] == b["min_tokens"] == 8192 and b["ignore_eos"] is True and b["temperature"] == 0
    assert b["messages"][0]["content"].startswith("[lorabench A1-m]\nS") and msgs[0]["content"] == "S"       # 원본 불변
    b2, n2 = LB.request_body("m", msgs, [], 85, LB.tag_for("A0", "r"))
    assert n2 == 85 and b2["messages"][0]["content"].split("\n")[0] == "[lorabench A0-r]"
    assert len(LB.tag_for("A0")) == len(LB.tag_for("A1")) == len(LB.tag_for("A2")) == len(LB.tag_for("S1base")) - 4


def test_guards_skip_s1_base_and_repeat_first():
    L, d0, t1 = 170 * 60, 1000.0, 270.0
    # 시간이 넉넉하면 모두 실행
    assert LB.guard_s0_repeat(L, 1500, d0, t1) and LB.guard_s1_base(L, 5000, d0, t1)
    # A1·A2 본 측정 직후 남은 시간이 적으면 S1-base 부터 건너뜀(반복 확인 몫은 더 작아서 남을 수 있음)
    el = L - LB.SAVE_RESERVE_S - (t1 * LB.GUARD_MARGIN + 10)
    assert not LB.guard_s1_base(L, el, d0, t1) and LB.guard_s1_repeat(L, el, t1)
    assert not LB.guard_s1_repeat(L, el + 20, t1)
    # S0 반복 확인은 이후 필수 단계 몫을 지킨다
    assert not LB.guard_s0_repeat(L, 100 * 60, d0, t1)
    assert not LB.guard_pair(L, L - 200, 1000)


ABV2_TRACES = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/v10_temp10/traces")


@pytest.mark.skipif(not os.path.isdir(ABV2_TRACES), reason="abv2 트레이스 없음")
def test_pinned_f_matches_abv2_traces():
    r = LS.recompute_f()
    assert r["n_traces"] == 34 and abs(r["f"] - LS.F_ABV2) < 1e-12 and round(r["f"], 3) == 0.992


# ---- 가짜 어댑터 (torch 가 있는 .venv_h0211 로 실행) ----
VENV_PY = os.path.join(ROOT, ".venv_h0211", "bin", "python")


@pytest.mark.skipif(not os.path.exists(VENV_PY), reason=".venv_h0211 없음")
def test_dummy_adapter_spec(tmp_path):
    script = os.path.join(tmp_path, "chk.py")
    open(script, "w").write(f"""
import sys, json
sys.path.insert(0, {os.path.join(ROOT, 'src', 'lora_dummy')!r})
import make_dummy_adapter as M
out = {{}}
for v in M.VARIANTS:
    M.write_adapter({str(tmp_path)!r} + '/' + v, v)
    out[v] = M.verify_adapter({str(tmp_path)!r} + '/' + v, v)
# 같은 seed -> 같은 바이트
M.write_adapter({str(tmp_path)!r} + '/again', 'attn')
out['again_sha'] = M.verify_adapter({str(tmp_path)!r} + '/again', 'attn')['sha256']
print(json.dumps(out))
""")
    out = json.loads(subprocess.run([VENV_PY, script], capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1])
    assert out["attn"]["modules"] == 230 and out["attnmlp"]["modules"] == 410
    for v in ("attn", "attnmlp"):
        assert out[v]["rank"] == 16 and out[v]["alpha"] == 32 and out[v]["lora_B_max_abs"] == 0.0 and out[v]["shapes_match_spec"]
    assert out["again_sha"] == out["attn"]["sha256"]


@pytest.mark.skipif(not os.path.exists(VENV_PY) or not os.path.exists(os.path.join(ROOT, "data", "lora_dummy", "attnmlp", "adapter_model.safetensors")), reason="어댑터 파일 없음")
def test_discover_adapters_sees_both(tmp_path):
    script = os.path.join(tmp_path, "disc.py")
    stage = tmp_path / "stage"
    (stage / "adapters").mkdir(parents=True)
    open(script, "w").write(f"""
import json, shutil, os
from adk_submission import discover_adapters
from adk_submission.discovery import infer_adapter_rank
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
st = {str(stage)!r}
for v in ('attn', 'attnmlp'):
    os.makedirs(st + '/adapters/' + v)
    for f in ('adapter_config.json',):
        shutil.copy({os.path.join(ROOT, 'data', 'lora_dummy')!r} + '/' + v + '/' + f, st + '/adapters/' + v + '/' + f)
    # 큰 safetensors 는 복사 대신 하드링크
    os.link({os.path.join(ROOT, 'data', 'lora_dummy')!r} + '/' + v + '/adapter_model.safetensors', st + '/adapters/' + v + '/adapter_model.safetensors')
m = discover_adapters(st, adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
print(json.dumps({{k: [a.rank, infer_adapter_rank(a.path)] for k, a in m.adapters.items()}}))
""")
    out = json.loads(subprocess.run([VENV_PY, script], capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1])
    assert out == {"attn": [16, 16], "attnmlp": [16, 16]}
