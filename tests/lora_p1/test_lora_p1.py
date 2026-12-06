"""P1 LoRA 준비 코드 테스트 (카드 t_9540641e). CPU, 모델 가중치 없음. 실행: /opt/anaconda3/bin/python 이 아니라 P1 venv(.cache/venv_p1)로 돌린다:
    .cache/venv_p1/bin/python -m pytest tests/lora_p1 -q
(.venv 에는 pytest 가 없고 anaconda python 에는 swegemma/peft 가 없다.) 가중치/큰 데이터가 필요한 항목은 파일이 없으면 skip.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "sft"))
sys.path.insert(0, str(ROOT / "src" / "lora_p1"))
sys.path.insert(0, str(ROOT / "analysis"))

import build_lora_train as B  # noqa: E402
import offline_eval as OE  # noqa: E402
import train as T  # noqa: E402

DATA = ROOT / "data" / "lora_p1"
TOK = DATA / "tok" / "serve_w4a16_ct" / "tokenizer.json"
needs_data = pytest.mark.skipif(not (DATA / "train.jsonl").exists(), reason="data/lora_p1 not built")
needs_tok = pytest.mark.skipif(not TOK.exists(), reason="tokenizer not fetched")


# ---------------------------------------------------------------- templates
def test_serve_template_pinned():
    # Kaggle 서빙 모델 w4a16-ct v2 가 싣고 있는 chat_template.jinja (vLLM 이 실제로 쓰는 것)
    assert hashlib.sha256(B.SERVE_TEMPLATE.read_bytes()).hexdigest() == "94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413"


def _msgs(wrap):
    return B.with_wrap([
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "USER"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "call_0", "type": "function", "function": {"name": "read_file", "arguments": {"filepath": "a.py"}}}]},
        {"role": "tool", "tool_call_id": "call_0", "name": "read_file", "content": "{\"status\": \"ok\"}"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "edit_file", "arguments": {"filepath": "a.py", "old_string": "x = 1\n", "new_string": "x = 2\n"}}}]},
        {"role": "tool", "tool_call_id": "call_1", "name": "edit_file", "content": "{\"status\": \"ok\"}"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "call_2", "type": "function", "function": {"name": "submit_patch", "arguments": {}}}]},
        {"role": "tool", "tool_call_id": "call_2", "name": "submit_patch", "content": "{\"status\": \"ok\"}"},
        {"role": "assistant", "content": "The fix is applied and submitted."},
    ], wrap)


WRAP = {"pre": "", "post": "\n\nTAIL"}
TOOLS = [{"type": "function", "function": {"name": n, "description": "d", "parameters": {"type": "object", "properties": {}}}} for n in B.EXPECTED_TOOLS]


def test_render_train_prefix_equals_serving_prefix():
    msgs = _msgs(WRAP)
    text = B.render_train(msgs, TOOLS)
    assert B.gen_prompt_prefix_ok(msgs, TOOLS, text)
    k = next(i for i, m in enumerate(msgs) if m["role"] == "assistant")
    gp = B.render(msgs[:k], TOOLS, add_generation_prompt=True)
    assert gp.endswith("<|turn>model\n<|channel>thought\n<channel|>")  # enable_thinking=False 의 서빙 입력 끝
    assert text.startswith(gp)


def test_tools_rendered_in_system_turn():
    text = B.render_train(_msgs(WRAP), TOOLS)
    assert text.count("<|tool>declaration:") == len(TOOLS)
    assert text.index("<|tool>declaration:") < text.index("<|turn>user")


# ---------------------------------------------------------------- mask
@needs_tok
def test_mask_equals_assistant_content_exactly():
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(TOK))
    msgs = _msgs(WRAP)
    text = B.render_train(msgs, TOOLS)
    e = B.encode_with_mask(tok, text)
    assert e["straddle"] == 0
    dec = B.decode_masked(tok, e["ids"], e["tspans"])
    # 도구 호출 3개(+생성 정지 토큰) + 마지막 문장(+<turn|>)
    assert len(dec) == 4
    assert dec[0] == '<|tool_call>call:read_file{filepath:<|"|>a.py<|"|>}<tool_call|><|tool_response>'
    assert dec[1].startswith("<|tool_call>call:edit_file{") and dec[1].endswith("<tool_call|><|tool_response>")
    assert dec[2] == "<|tool_call>call:submit_patch{}<tool_call|><|tool_response>"
    assert dec[3] == "The fix is applied and submitted.<turn|>"
    # 마스크 0: system/user/tool 결과 안의 글자는 어느 마스크 구간에도 없다
    masked_text = "".join(dec)
    for must_not in ("SYS", "USER", "TAIL", "response:read_file", "<|turn>user", "<|tool>declaration"):
        assert must_not not in masked_text
    # 토큰 id 로도: 마스크 1 토큰 수 = 구간 길이 합
    assert sum(e["mask"]) == sum(b - a for a, b in e["tspans"])
    # system/user 구간 전체가 0
    first_model = e["ids"].index(tok.token_to_id("<|turn>"), e["ids"].index(tok.token_to_id("<|turn>"), 1) + 1)  # system, user, model 순
    assert sum(e["mask"][:first_model]) == 0


@needs_tok
def test_tool_response_block_is_zero_but_its_open_token_is_one():
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(TOK))
    e = B.encode_with_mask(tok, B.render_train(_msgs(WRAP), TOOLS))
    id_resp = tok.token_to_id("<|tool_response>")
    ids, mask = e["ids"], e["mask"]
    pos = [i for i, t in enumerate(ids) if t == id_resp]
    assert len(pos) == 3
    assert all(mask[p] == 1 for p in pos)            # vLLM 은 이 토큰(eos 50)에서 생성을 멈춘다
    assert all(mask[p + 1] == 0 for p in pos)        # 이어지는 `response:NAME{...}` 는 도구 결과 = 0
    last = max(i for i, m in enumerate(mask) if m)
    assert ids[last] == tok.token_to_id("<turn|>") and mask[last + 1:] == [0] * (len(mask) - last - 1)   # `<turn|>` 은 1, 뒤의 개행은 0


def test_roundtrip_expected_calls():
    msgs = _msgs(WRAP)
    text = B.render_train(msgs, TOOLS)
    rt = B.roundtrip_text(text, B.expected_calls_of(msgs))
    assert rt["ok"] and rt["matched"] == 3


def test_roundtrip_detects_a_mismatch():
    msgs = _msgs(WRAP)
    text = B.render_train(msgs, TOOLS)
    bad = B.expected_calls_of(msgs)
    bad[1] = ("edit_file", {"filepath": "a.py", "old_string": "x = 1\n", "new_string": "DIFFERENT"})
    assert not B.roundtrip_text(text, bad)["ok"]


# ---------------------------------------------------------------- data on disk
@needs_data
def test_train_jsonl_invariants():
    man = json.loads((DATA / "manifest.json").read_text())
    rows = [json.loads(l) for l in (DATA / "train.jsonl").read_text().splitlines()]
    assert len(rows) == man["train"]["n_included"] == 802
    assert man["train"]["n_included"] + man["train"]["n_excluded"] == man["train"]["n_candidates"] == 853
    assert all(r["n_tokens"] <= 8192 for r in rows)
    assert all(r["n_tokens"] == len(r["input_ids"]) for r in rows)
    assert all(r["text"].count("<|tool>declaration:") == 9 for r in rows)
    ids = {r["instance_id"] for r in rows}
    ev = {json.loads(l)["instance_id"] for l in (DATA / "eval.jsonl").read_text().splitlines()}
    assert not ids & ev
    assert man["v2_overlap_recheck"]["hits_total"] == 0
    assert man["checks"]["roundtrip_calls"]["expected"] == man["checks"]["roundtrip_calls"]["matched"]
    assert man["checks"]["mask_structure_fail"] == []


@needs_data
def test_no_v2_instance_in_train_or_eval():
    v2 = {l.strip() for l in (ROOT / "data/valset/valset_v2.txt").read_text().splitlines() if l.strip()}
    assert len(v2) == 47
    for fn in ("train.jsonl", "eval.jsonl"):
        for l in (DATA / fn).read_text().splitlines():
            assert json.loads(l)["instance_id"] not in v2


@needs_data
def test_eval_records_have_originals_and_gold_applies():
    rows = [json.loads(l) for l in (DATA / "eval.jsonl").read_text().splitlines()]
    assert len(rows) == 206
    assert all(r["gold_edits_apply_ok"] for r in rows)
    assert all(v is not None for r in rows for v in r["original_files"].values())
    # 프롬프트는 첫 edit_file 직전에서 끝나고 마지막 메시지는 도구 결과다
    assert all(r["prompt_messages"][-1]["role"] == "tool" for r in rows)
    assert all(not any(c["function"]["name"] == "edit_file" for m in r["prompt_messages"] for c in (m.get("tool_calls") or [])) for r in rows)


# ---------------------------------------------------------------- adapter keys
GOOD = "base_model.model.model.language_model.layers.12.self_attn.q_proj.lora_A.weight"


def test_key_regex_accepts_vllm_form_and_rejects_others():
    assert T.KEY_RE.match(GOOD)
    assert T.KEY_RE.match(GOOD.replace("q_proj", "o_proj").replace("lora_A", "lora_B"))
    for bad in (GOOD.replace("model.language_model", "language_model"),                      # 접두 하나 빠짐
                GOOD.replace("lora_A.weight", "lora_A.default.weight"),                      # PEFT 어댑터 이름이 낀 형태
                GOOD.replace("language_model", "vision_tower"), GOOD.replace("self_attn", "mlp"),
                GOOD.replace("q_proj", "gate_proj")):
        assert not T.KEY_RE.match(bad)
    assert GOOD.startswith(T.EXPECTED_VLLM_KEY_PREFIX)


def test_convert_key_strips_default_adapter_name():
    assert T.convert_key(GOOD.replace("lora_A.weight", "lora_A.default.weight")) == GOOD
    assert T.convert_key(GOOD) == GOOD


def test_vllm_reference_adapter_keys_match_regex():
    ref = Path.home() / ".hermes/profiles/reviewer-bot/cache/scratch/traj12_out3/lora_adapter/check_lora/adapter_model.safetensors"
    if not ref.exists():
        pytest.skip("traj12 reference adapter not present")
    from safetensors import safe_open

    with safe_open(str(ref), "pt") as f:
        keys = list(f.keys())
    assert len(keys) == 460 and all(T.KEY_RE.match(k) for k in keys)   # 230 모듈 x (A,B): vLLM 이 이미 받아들인 형식


def test_expected_modules_for_real_31b_config():
    from types import SimpleNamespace

    cfgp = DATA / "tok" / "train_q4_0_unq" / "config.json"
    if not cfgp.exists():
        pytest.skip("config not fetched")
    tc = json.loads(cfgp.read_text())["text_config"]
    names = T.expected_lora_modules(SimpleNamespace(layer_types=tc["layer_types"], num_hidden_layers=tc["num_hidden_layers"], attention_k_eq_v=tc["attention_k_eq_v"]))
    assert tc["num_hidden_layers"] == 60 and tc["layer_types"].count("full_attention") == 10
    assert len(names) == 230            # 60*4 - 10(full_attention 층 v_proj 없음) = traj12 에서 vLLM 이 받은 어댑터와 같은 수
    assert sum(n.endswith("v_proj") for n in names) == 50


def test_cosine_lr_schedule():
    assert T.cosine_lr(0, 100, 3, 1e-4) == pytest.approx(1e-4 / 3)
    assert T.cosine_lr(2, 100, 3, 1e-4) == pytest.approx(1e-4)
    assert T.cosine_lr(100, 100, 3, 1e-4) == pytest.approx(0.0, abs=1e-12)
    assert 0 < T.cosine_lr(50, 100, 3, 1e-4) < 1e-4


def test_make_labels():
    assert T.make_labels([5, 6, 7, 8, 9], [[1, 3], [4, 5]]) == [-100, 6, 7, -100, 9]


# ---------------------------------------------------------------- offline eval metrics
def _rec():
    orig = "def f():\n    return 1\n\ndef g():\n    return 1\n"
    gold = "def f():\n    return 2\n\ndef g():\n    return 1\n"
    first = {"filepath": "m.py", "old_string": "def f():\n    return 1\n", "new_string": "def f():\n    return 2\n"}
    return {"instance_id": "t1", "original_files": {"m.py": orig}, "gold_after": {"m.py": gold}, "gold_first_edit": first, "gold_edits": [first]}


def _choice(name, args, content=""):
    tc = [{"function": {"name": name, "arguments": json.dumps(args)}}] if name else []
    return {"message": {"content": content, "tool_calls": tc}, "finish_reason": "tool_calls" if tc else "stop"}


def test_metrics_exact_gold_edit():
    r = _rec()
    s = OE.score_record(r, OE.parse_choice(_choice("edit_file", r["gold_first_edit"])))
    assert s["parse_ok"] and s["first_edit"] and s["old_exact1"] and s["edit_applied"] and s["similarity"] == 1.0


def test_metrics_non_unique_old_string_not_exact1():
    r = _rec()
    s = OE.score_record(r, OE.parse_choice(_choice("edit_file", {"filepath": "m.py", "old_string": "    return 1\n", "new_string": "    return 2\n"})))
    assert s["first_edit"] and not s["old_exact1"]        # 두 번 나온다


def test_metrics_missing_old_string_applies_nothing():
    r = _rec()
    s = OE.score_record(r, OE.parse_choice(_choice("edit_file", {"filepath": "m.py", "old_string": "def nope():\n", "new_string": "x\n"})))
    assert s["first_edit"] and not s["old_exact1"] and not s["edit_applied"]
    assert s["similarity"] == pytest.approx(OE.line_ratio(r["original_files"]["m.py"], r["gold_after"]["m.py"]))   # 원본 그대로 = noop 값


def test_metrics_first_call_not_edit_and_no_call():
    r = _rec()
    s = OE.score_record(r, OE.parse_choice(_choice("read_file", {"filepath": "m.py"})))
    assert s["parse_ok"] and not s["first_edit"] and s["first_call"] == "read_file"
    s2 = OE.score_record(r, OE.parse_choice(_choice(None, None, content="I will edit now.")))
    assert not s2["parse_ok"] and s2["parse_reason"] == "no_tool_call"


def test_parse_flags_unknown_tool_bad_json_and_unclosed_text():
    r = _rec()
    assert OE.parse_choice(_choice("rm_rf", {}))["reason"].startswith("bad_call")
    bad = {"message": {"content": "", "tool_calls": [{"function": {"name": "edit_file", "arguments": "{not json"}}]}, "finish_reason": "tool_calls"}
    assert not OE.parse_choice(bad)["parse_ok"]
    leak = _choice("read_file", {"filepath": "m.py"}, content="<|tool_call>call:edit_file{")
    assert OE.parse_choice(leak)["reason"] == "unparsed_tool_call_text"


def test_d2_diff_similarity_discriminates_where_d_saturates():
    r = _rec()
    gold = OE.score_record(r, OE.parse_choice(_choice("edit_file", r["gold_first_edit"])))
    noop = OE.score_record(r, OE.parse_choice(_choice("read_file", {"filepath": "m.py"})))
    wrong = OE.score_record(r, OE.parse_choice(_choice("edit_file", {"filepath": "m.py", "old_string": "def g():\n    return 1\n", "new_string": "def g():\n    return 9\n"})))
    assert gold["d2_diff_similarity"] == 1.0 and noop["d2_diff_similarity"] == 0.0 and 0.0 <= wrong["d2_diff_similarity"] < 1.0
    # 파일 전체 유사도 d 는 noop 도 높게 나온다(실제 평가셋에서 noop 평균 0.989 — 포화): 그래서 d2 가 보조로 필요하다
    assert noop["similarity"] >= 0.8 and noop["d2_diff_similarity"] == 0.0


def test_compare_decision_rules():
    base = {"a_parse_ok": 0.90, "b_first_edit": 0.80, "c_old_exact1": 0.50, "d_similarity_mean": 0.80, "d2_diff_similarity_mean": 0.20}
    assert OE.compare(base, {**base, "a_parse_ok": 0.84})["verdict"].startswith("DO_NOT_SUBMIT")
    assert OE.compare(base, {**base, "b_first_edit": 0.74})["verdict"].startswith("DO_NOT_SUBMIT")
    assert OE.compare(base, {**base, "c_old_exact1": 0.61})["verdict"].startswith("PROPOSE_V8")
    assert OE.compare(base, {**base, "d2_diff_similarity_mean": 0.31})["verdict"].startswith("PROPOSE_V8")   # reviewer 규칙: d2 +0.10 이상
    assert OE.compare(base, {**base, "d_similarity_mean": 0.86})["verdict"].startswith("HOLD")               # (d)는 기록만
    assert OE.compare(base, {**base, "c_old_exact1": 0.61, "a_parse_ok": 0.89})["verdict"].startswith("HOLD")     # a 하락 있음 -> 제안 안 함
    assert OE.compare(base, {**base, "c_old_exact1": 0.55})["verdict"].startswith("HOLD")


def test_openai_message_conversion_keeps_json_string_args():
    msgs = OE.to_openai_messages(_msgs(WRAP))
    calls = [c for m in msgs for c in (m.get("tool_calls") or [])]
    assert all(isinstance(c["function"]["arguments"], str) for c in calls)
    assert json.loads(calls[1]["function"]["arguments"])["old_string"] == "x = 1\n"


# ---------------------------------------------------------------- kernel generator
def test_kernel_embeds_exact_sources():
    k = ROOT / "kernels" / "lora_p1" / "lora_p1.py"
    if not k.exists():
        pytest.skip("kernel not generated")
    text = k.read_text()
    assert repr((ROOT / "src/lora_p1/train.py").read_text()) in text
    assert repr((ROOT / "src/lora_p1/run_train.py").read_text()) in text
    assert repr((ROOT / "src/lora_p1/offline_eval.py").read_text()) in text
    meta = json.loads((ROOT / "kernels/lora_p1/kernel-metadata.json").read_text())
    assert meta["enable_gpu"] and meta["enable_internet"] is False and meta["machine_shape"] == "NvidiaL4"
    assert meta["docker_image"].startswith("gcr.io/kaggle-private-byod/python@sha256:37c64f7d")
    assert "weense/gemma4-lora-p1-data" in meta["dataset_sources"] and "metric/gemma-4-developer-agent-wheelhouse" in meta["dataset_sources"]
    assert meta["competition_sources"] == ["gemma-4-developer-agent"] and meta["is_private"] is True
    assert any("q4_0-unquantized" in s for s in meta["model_sources"]) and any("w4a16-ct" in s for s in meta["model_sources"])


def test_stage_limits_fit_total_limit():
    k = ROOT / "kernels" / "lora_p1" / "lora_p1.py"
    if not k.exists():
        pytest.skip("kernel not generated")
    text = k.read_text()
    g = lambda name: eval(re.search(rf"^{name} = (.+?)(?:\s+#.*)?$", text, re.M).group(1))  # noqa: E731
    lim = {n: g(n) for n in ("TOTAL_LIMIT", "S1_LIMIT", "S2_LIMIT", "S3_LIMIT", "S4_LIMIT", "S5_LIMIT", "S6_LIMIT", "S7_LIMIT")}
    assert lim["TOTAL_LIMIT"] == 9 * 3600 and lim["S2_LIMIT"] == 45 * 60 and lim["S3_LIMIT"] == 5 * 3600
    assert lim["S5_LIMIT"] == 30 * 60 and lim["S6_LIMIT"] == 45 * 60 and lim["S7_LIMIT"] == 50 * 60
    assert sum(v for n, v in lim.items() if n != "TOTAL_LIMIT") <= lim["TOTAL_LIMIT"]


# ---------------------------------------------------------------- fable 🟡 4건 반영 (t_5bc556fb)
def _run_train_mod():
    import importlib
    return importlib.import_module("run_train")


def test_sched_fit_to_limit_shrinks_planned_steps_and_lr_reaches_zero():
    """🟡-1: 가짜 샘플당 시간을 크게 주면 planned_total_steps 가 줄고, 마지막 스텝 lr 이 0 근처까지 떨어진다. 데이터는 줄이지 않는다."""
    RT = _run_train_mod()
    full_steps, accum, limit_s = 51, 16, 5 * 3600
    # 샘플당 60s -> 상한 안 처리 가능 step = int(18000 / (60*16)) = 18
    plan = RT.plan_schedule(full_steps, 60.0, accum, limit_s, True)
    assert plan["est_steps_within_limit"] == 18 and plan["planned_steps"] == 18 < full_steps
    assert plan["max_steps"] == 18          # cosine 끝난 뒤 헛도는 step 방지
    warmup = max(1, round(0.03 * plan["planned_steps"]))
    last_lr = T.cosine_lr(plan["planned_steps"] - 1, plan["planned_steps"], warmup, 1e-4)
    assert last_lr < 1e-4 * 0.02            # 마지막 step lr ≈ 0
    # fit 끄면 기존 동작(전체 epoch 스케줄, 상한에서 끊김)
    off = RT.plan_schedule(full_steps, 60.0, accum, limit_s, False)
    assert off["planned_steps"] == full_steps and off["max_steps"] is None
    # 상한 안에 다 끝나면 줄이지 않는다
    fast = RT.plan_schedule(full_steps, 5.0, accum, limit_s, True)
    assert fast["planned_steps"] == full_steps and fast["max_steps"] is None


def test_sched_fit_train_loop_stops_at_planned_steps_with_cosine_finished():
    """T.train 에 planned/max_steps 를 같이 주면 데이터 앞쪽만 처리하고 cosine 이 끝난다(torch 최소 모델)."""
    torch = pytest.importorskip("torch")
    RT = _run_train_mod()

    class Tiny(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w = torch.nn.Parameter(torch.zeros(1))

    ex = [{"instance_id": str(i), "input_ids": [1, 2, 3], "loss_spans": [[1, 3]], "n_tokens": 3} for i in range(100)]
    orig_loss, orig_first = T.masked_lm_loss, T.first_device

    T.masked_lm_loss = lambda m, ids, lab: (((m.w - 1.0) ** 2).sum(), 1)
    T.first_device = lambda m: "cpu"
    try:
        plan = RT.plan_schedule(full_steps=25, sec_per_ex=10.0, accum=4, limit_s=400.0, fit=True)   # int(400/(10*4)) = 10
        assert plan["planned_steps"] == 10
        res = T.train(Tiny(), ex, accum=4, lr=1e-2, planned_total_steps=plan["planned_steps"], max_steps=plan["max_steps"], save_every_steps=0, log_fn=lambda s: None)
    finally:
        T.masked_lm_loss, T.first_device = orig_loss, orig_first
    assert res["steps_done"] == 10 and res["micro_done"] == 40 < res["micro_total"] == 100
    assert res["schedule"]["total_steps"] == 10 and res["schedule"]["cosine_completed"] is True
    assert res["curve"][-1]["lr"] < 1e-2 * 0.05 and res["curve"][0]["lr"] > 0


def _kernel_text():
    k = ROOT / "kernels" / "lora_p1" / "lora_p1.py"
    if not k.exists():
        pytest.skip("kernel not generated")
    return k.read_text()


def test_kernel_passes_sched_fit_flag_and_kill_margin():
    """🟡-1·2: 커널이 --sched-fit-to-limit 1 을 넘기고, 강제 종료는 TOTAL_LIMIT - 2.5h 이며 S3 자연 종료 시점보다 늦다."""
    text = _kernel_text()
    assert '"--sched-fit-to-limit", "1"' in text
    assert "elapsed() > TOTAL_LIMIT - 2.5 * 3600" in text and "TOTAL_LIMIT - 3 * 3600" not in text
    g = lambda name: eval(re.search(rf"^{name} = (.+?)(?:\s+#.*)?$", text, re.M).group(1))  # noqa: E731
    total, s1, s2, s3 = g("TOTAL_LIMIT"), g("S1_LIMIT"), g("S2_LIMIT"), g("S3_LIMIT")
    kill_at = total - 2.5 * 3600
    natural_end = s1 + s2 + s3                      # S1 20분 + S2 45분 + S3 5시간 = 365분 = 21,900s
    assert kill_at == 23400 and natural_end == 21900
    assert natural_end + 20 * 60 <= kill_at         # 여유 25분(=1,500s) >= 20분: S3 가 자연 종료되기 전에 킬이 오지 않는다
    assert "TRAIN_KILL_AT_S = TOTAL_LIMIT - 2.5 * 3600" in text


def test_smoke_overtime_does_not_abort_but_hard_limit_does():
    """🟡-4: smoke_ok 에서 시간 조건 제거(경고만), 로드+스모크 75분 초과는 중단."""
    src = (ROOT / "src/lora_p1/run_train.py").read_text()
    assert "smoke_deadline + 5" not in src
    assert 'smoke_overtime = smoke_elapsed > a.smoke_limit_s' in src and '"smoke_overtime": bool(smoke_overtime)' in src
    assert "and not smoke_over_hard)" in src
    RT = _run_train_mod()
    import argparse  # noqa: F401
    ap_default = [a for a in re.findall(r'--smoke-hard-limit-s", type=float, default=([^,]+),', src)]
    assert ap_default == ["75 * 60"]
    # 시간 외 중단 조건(loss·grad 유한, OOM, 비-LoRA grad)은 그대로
    assert 'finite and not res["oom_skipped"] and not rep["non_lora_with_grad"]' in src


def test_compare_boundaries_reviewer_rule():
    """🟡-3: 경계값. d2 정확히 +0.10 → PROPOSE, 0.0999 → HOLD, (a/b) 정확히 -5%p → DO_NOT 아님, -5.01%p 이하 → DO_NOT. (d)는 기록만."""
    base = {"a_parse_ok": 0.90, "b_first_edit": 0.80, "c_old_exact1": 0.50, "d_similarity_mean": 0.80, "d2_diff_similarity_mean": 0.20}
    v = lambda **kw: OE.compare(base, {**base, **kw})  # noqa: E731
    assert v(d2_diff_similarity_mean=0.30)["verdict"].startswith("PROPOSE_V8")
    assert v(d2_diff_similarity_mean=0.2999)["verdict"].startswith("HOLD")
    assert v(c_old_exact1=0.60)["verdict"].startswith("PROPOSE_V8")          # c +10%p 정확히
    assert v(c_old_exact1=0.5999)["verdict"].startswith("HOLD")
    assert v(d_similarity_mean=0.95)["verdict"].startswith("HOLD")           # (d) 만 크게 올라도 기록만
    assert v(d_similarity_mean=0.95)["diff"]["d_abs"] == 0.15
    assert v(a_parse_ok=0.85)["verdict"].startswith("HOLD")                   # 정확히 -5%p: 경계 포함 안 함(더 나빠야 DO_NOT)
    assert v(b_first_edit=0.75)["verdict"].startswith("HOLD")
    assert v(a_parse_ok=0.8499)["verdict"].startswith("DO_NOT_SUBMIT")
    assert v(b_first_edit=0.7499)["verdict"].startswith("DO_NOT_SUBMIT")
    assert v(c_old_exact1=0.60, a_parse_ok=0.85)["verdict"].startswith("HOLD")  # a 하락 → 제안 안 함
    assert v(d2_diff_similarity_mean=0.30, a_parse_ok=0.89)["verdict"].startswith("HOLD")
    assert v(d2_diff_similarity_mean=0.30, a_parse_ok=0.80)["verdict"].startswith("DO_NOT_SUBMIT")
    # d2 가 없으면(구형 입력) d2 조건은 성립하지 않는다
    nod2 = {k: x for k, x in base.items() if k != "d2_diff_similarity_mean"}
    assert OE.compare(nod2, {**nod2, "d_similarity_mean": 0.95})["verdict"].startswith("HOLD")


def test_effective_train_limit_keeps_s3_end_before_kill_and_hard_deadline():
    """리뷰 round1 🔴: 스모크가 75분까지 걸려도 S3 종료 시점 <= min(킬, hard_deadline) - 5분."""
    RT = _run_train_mod()
    text = _kernel_text()
    g = lambda name: eval(re.search(rf"^{name} = (.+?)(?:\s+#.*)?$", text, re.M).group(1))  # noqa: E731
    s1, s2, s3, total = g("S1_LIMIT"), g("S2_LIMIT"), g("S3_LIMIT"), g("TOTAL_LIMIT")
    kill_at = total - 2.5 * 3600
    for smoke_elapsed in (0.0, 30 * 60.0, 45 * 60.0, 60 * 60.0, 75 * 60.0):
        eff = RT.effective_train_limit(s2, s3, smoke_elapsed)
        assert eff <= s3
        s2_start = s1                                   # 최악: S1 이 상한까지 쓰고 S2 시작
        s3_end = s2_start + smoke_elapsed + eff
        hard_deadline = s2_start + s2 + s3 + 20 * 60
        assert s3_end <= min(kill_at, hard_deadline) - 5 * 60, (smoke_elapsed, s3_end)
    assert RT.effective_train_limit(s2, s3, 10 * 60) == s3              # 스모크가 짧으면 5h 그대로
    assert RT.effective_train_limit(s2, s3, 75 * 60) == s3 - 30 * 60    # 75분이면 4.5h
    # 최악 S3 종료 = S1 20분 + 로드·스모크 75분 + S3 4.5h = 21,900s = s3_natural_end_max_s
    assert s1 + 75 * 60 + RT.effective_train_limit(s2, s3, 75 * 60) == s1 + s2 + s3 == 21900
    assert "S3_NATURAL_END_MAX_S = S1_LIMIT + S2_LIMIT + S3_LIMIT" in text


def test_run_train_uses_effective_limit_for_deadline_and_plan():
    src = (ROOT / "src/lora_p1/run_train.py").read_text()
    assert "train_deadline = train_t0 + eff_limit_s" in src
    assert "plan_schedule(full_steps, sec_per_ex, a.accum, eff_limit_s," in src
    assert '"effective_train_limit_s"' in src
    assert 'st["smoke"].get("seconds_per_1k_tokens")' in src     # 샘플당 시간을 토큰 비례로 추정


# ---------------------------------------------------------------- 오프라인 설치 전환 (t_bbfa69f0)
def test_kernel_has_no_online_pip_install():
    k = ROOT / "kernels" / "lora_p1" / "lora_p1.py"
    if not k.exists():
        pytest.skip("kernel not generated")
    text = k.read_text()
    # pip(...) 헬퍼 호출 중 "install" 을 쓰는 곳은 전부 --no-index 를 포함해야 한다. 인터넷 폴백(-U bitsandbytes, 버전 지정 설치)은 없다.
    calls = re.findall(r'pip\(\s*"install"[^\n]*', text) + re.findall(r'pip_args = \["install"[^\n]*', text)
    assert len(calls) == 2, calls   # wheelhouse 설치 + peft/accelerate 설치
    assert [c for c in calls if "--no-index" not in c] == [], calls
    # 인터넷 폴백·버전 지정 설치 흔적 없음
    assert not re.search(r'pip\([^\n]*(peft==|accelerate==|"-U"|"bitsandbytes")', text)
    assert "pip install -U" not in text


def test_kernel_meta_internet_off_and_only_that_line_differs():
    meta = json.loads((ROOT / "kernels/lora_p1/kernel-metadata.json").read_text())
    assert meta["enable_internet"] is False


def test_kernel_generator_is_deterministic():
    import subprocess
    gen = ROOT / "src" / "make_lora_p1_kernel.py"
    k = ROOT / "kernels" / "lora_p1"
    files = [k / "lora_p1.py", k / "kernel-metadata.json"]
    before = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    for _ in range(2):
        subprocess.run([sys.executable, str(gen)], check=True, capture_output=True)
    after = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    assert before == after


def test_upload_dir_has_two_top_level_wheels_and_no_subdirs():
    # Kaggle CLI datasets version/create 는 --dir-mode 기본 skip 이라 하위 폴더는 올라가지 않는다 -> 휠은 최상위에 있어야 한다.
    up = ROOT / "data" / "lora_p1_upload"
    assert sorted(p.name.split("-")[0] for p in up.glob("*.whl")) == ["accelerate", "peft"]
    assert [p.name for p in up.iterdir() if p.is_dir()] == []
    assert 'p1_pre.glob("*.whl")' in (ROOT / "src/make_lora_p1_kernel.py").read_text()
