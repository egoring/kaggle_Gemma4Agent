#!/usr/bin/env python3
"""cpu_precheck.py — 학습 경로를 CPU 에서 미리 검증 (카드 t_9540641e §2-3). GPU·4bit 없음.

실제 Gemma 4 31B config(Kaggle 학습 베이스 사본) 를 num_hidden_layers=2 로 줄여(sliding 1 + full 1, 나머지 값·모듈 클래스·vision tower 유지)
무작위 초기화 모델을 만들고, **커널과 같은 함수**(src/lora_p1/train.py)로 다음을 돌린다.
  1 PEFT LoRA(r16 a32 d0.05, language_model q/k/v/o 만) 적용 -> 잡힌 모듈 수 == config 로 계산한 기대값, ClippableLinear/vision 0
  2 손실 동등성: 마스크 위치만 lm_head 를 거치는 masked_lm_loss == HF 표준 전체 로짓 손실
  3 2-2 데이터로 3 스텝 학습 -> loss 유한, grad 가 LoRA 파라미터에만 있음
  4 save_pretrained -> vLLM 허용 키 패턴(정규식 100%) + adapter_config 확인
  5 adk_submission discover_adapters + VllmServer.build_cmd 에 넣어 --max-loras 1 --max-lora-rank 16 --lora-modules coder_lora=… 확인
사용: .cache/venv_p1/bin/python src/lora_p1/cpu_precheck.py [--out results/lora_p1_cpu/precheck.json]
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_p1"))
import train as T  # noqa: E402

CFG_DIR = ROOT / "data" / "lora_p1" / "tok" / "train_q4_0_unq"
DATA = ROOT / "data" / "lora_p1" / "train.jsonl"


def small_model(n_layers=2):
    import torch
    from transformers import AutoConfig, Gemma4ForConditionalGeneration

    cfg = AutoConfig.from_pretrained(str(CFG_DIR))
    tc = cfg.text_config
    full_layers = tc.num_hidden_layers
    full_types = list(tc.layer_types)
    tc.num_hidden_layers = n_layers
    tc.layer_types = ["sliding_attention", "full_attention"][:n_layers]
    cfg._attn_implementation = "sdpa"
    torch.manual_seed(0)
    t = time.time()
    m = Gemma4ForConditionalGeneration(cfg).to(torch.float32)  # CPU 에서 bf16 행렬곱이 매우 느려 fp32 로 검증(경로·이름·키 검증이 목적)
    return m, cfg, {"orig_layers": full_layers, "orig_layer_types_head": full_types[:6], "build_seconds": round(time.time() - t, 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "lora_p1_cpu" / "precheck.json")
    ap.add_argument("--n-steps", type=int, default=3)
    a = ap.parse_args(argv)
    import torch
    from collections import Counter

    rep: dict = {"torch": torch.__version__}
    import transformers, peft
    rep["transformers"], rep["peft"] = transformers.__version__, peft.__version__

    model, cfg, info = small_model()
    tc = cfg.text_config
    rep["model"] = {**info, "text_layers": tc.num_hidden_layers, "layer_types": tc.layer_types, "attention_k_eq_v": getattr(tc, "attention_k_eq_v", None),
                    "has_vision_tower": hasattr(model.model, "vision_tower"),
                    "module_class_counts": dict(Counter(type(m).__name__ for m in model.modules()).most_common(8)),
                    "n_params": sum(p.numel() for p in model.parameters())}
    vis_clip = sum(1 for n, m in model.named_modules() if type(m).__name__ == "Gemma4ClippableLinear")
    rep["model"]["n_ClippableLinear_in_model"] = vis_clip

    print("[precheck] 1 LoRA", time.strftime("%H:%M:%S"), flush=True)
    # ---- 1 LoRA
    pm, lr = T.apply_lora(model)
    expected = T.expected_lora_modules(tc)
    got = lr.pop("module_names")
    rep["lora"] = {**lr, "expected_n": len(expected), "expected_names": expected,
                   "match_expected_exact": sorted(got) == sorted(expected),
                   "missing": sorted(set(expected) - set(got)), "unexpected": sorted(set(got) - set(expected))}

    print("[precheck] 데이터", time.strftime("%H:%M:%S"), flush=True)
    # ---- 데이터
    ex = T.load_examples(DATA)
    c1 = [e for e in ex if e["source"] == "c1_train"][:3]
    bb = [e for e in ex if e["source"] == "b_coder_only"][:3]
    batch = [c1[0], bb[0], c1[1], bb[1], c1[2], bb[2]]
    rep["data_used"] = [(e["instance_id"], e["source"], e["n_tokens"]) for e in batch]

    print("[precheck] 2 손실 동등성 (짧은 시퀀스: 마지막 도구 호출 구간이 들어가도록 앞부분 시스템 일부를 건너뛰지 않고 800 토큰 + 마스크 1구간을 가진 합성)", time.strftime("%H:%M:%S"), flush=True)
    # ---- 2 손실 동등성 (짧은 시퀀스: 마지막 도구 호출 구간이 들어가도록 앞부분 시스템 일부를 건너뛰지 않고 800 토큰 + 마스크 1구간을 가진 합성)
    e0 = c1[0]
    s, e = e0["loss_spans"][0]  # 첫 도구 호출(+정지 토큰) 구간
    end = e
    ids_short = e0["input_ids"][:end]
    lab_short = T.make_labels(e0["input_ids"], e0["loss_spans"])[:end]
    ids_t = torch.tensor([ids_short])
    lab_t = torch.tensor([lab_short])
    pm.eval()
    with torch.no_grad():
        l_masked, nt = T.masked_lm_loss(pm, ids_t, lab_t)
        l_full = T.full_logits_loss(pm, ids_t, lab_t)
    rep["loss_equivalence"] = {"seq_tokens": len(ids_short), "target_tokens": nt, "masked_path": float(l_masked), "full_logits_path": float(l_full),
                               "abs_diff": abs(float(l_masked) - float(l_full)), "ok": abs(float(l_masked) - float(l_full)) < 5e-3}
    pm.train()

    print("[precheck] 3 grad 보고 (1 샘플 backward)", time.strftime("%H:%M:%S"), flush=True)
    # ---- 3 grad 보고 (1 샘플 backward)
    ids = torch.tensor([batch[0]["input_ids"]])
    lab = torch.tensor([T.make_labels(batch[0]["input_ids"], batch[0]["loss_spans"])])
    pm.zero_grad(set_to_none=True)
    loss, nt = T.masked_lm_loss(pm, ids, lab)
    loss.backward()
    rep["grad_after_one_backward"] = {"loss": float(loss), "loss_finite": math.isfinite(float(loss)), "target_tokens": nt, **T.lora_param_report(pm)}
    pm.zero_grad(set_to_none=True)
    base_before = {n: p.detach().clone() for n, p in pm.named_parameters() if "lora_" not in n and p.numel() < 5_000_000}
    lora_before = {n: p.detach().clone() for n, p in pm.named_parameters() if "lora_" in n}

    print("[precheck] 3' 3 스텝 학습 (accum 2 -> 스텝당 샘플 2개)", time.strftime("%H:%M:%S"), flush=True)
    # ---- 3' 3 스텝 학습 (accum 2 -> 스텝당 샘플 2개)
    t = time.time()
    res = T.train(pm, batch, accum=2, lr=1e-4, warmup_ratio=0.34, max_steps=a.n_steps, save_every_steps=0, log_fn=lambda s: print(s, flush=True))
    base_changed = [n for n, p in pm.named_parameters() if n in base_before and not torch.equal(p.detach(), base_before[n])]
    lora_changed = sum(1 for n, p in pm.named_parameters() if n in lora_before and not torch.equal(p.detach(), lora_before[n]))
    rep["train3"] = {"steps_done": res["steps_done"], "stop_reason": res["stop_reason"], "curve": res["curve"], "seconds": round(time.time() - t, 1),
                     "all_loss_finite": all(math.isfinite(r["loss"]) and math.isfinite(r["grad_norm"]) for r in res["curve"]),
                     "non_lora_params_changed": base_changed[:5], "lora_tensors_changed": f"{lora_changed}/{len(lora_before)}"}

    print("[precheck] 4 저장 + 키 대조", time.strftime("%H:%M:%S"), flush=True)
    # ---- 4 저장 + 키 대조
    tmp = Path(tempfile.mkdtemp(prefix="p1_adapter_"))
    ad = tmp / "adapters" / "coder_lora"
    rep["export"] = T.export_adapter(pm, ad)
    rep["export"].update(T.check_adapter_dir(ad, tc))

    print("[precheck] 5 하네스 adapter discovery + VllmServer.build_cmd", time.strftime("%H:%M:%S"), flush=True)
    # ---- 5 하네스 adapter discovery + VllmServer.build_cmd
    from adk_submission import VllmConfig, VllmServer, discover_adapters
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS

    man = discover_adapters(str(tmp), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    cfgv = VllmConfig(model="/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2", port=8000, host="127.0.0.1",
                      tool_call_parser="gemma4", reasoning_parser="gemma4", default_chat_template_kwargs={"enable_thinking": True},
                      max_model_len=32768, dtype="bfloat16", gpu_memory_utilization=0.80, enable_auto_tool_choice=True, enable_lora=True,
                      max_loras=8, max_lora_rank=128, tensor_parallel_size=4, startup_timeout=1200)
    cmd = VllmServer(cfgv, adapter_manifest=man).build_cmd()
    rep["build_cmd"] = {"discovered": {k: {"rank": v.rank, "format": v.format, "bytes": v.size_bytes} for k, v in man.adapters.items()},
                        "cmd": cmd,
                        "has_enable_lora": "--enable-lora" in cmd,
                        "max_loras": cmd[cmd.index("--max-loras") + 1] if "--max-loras" in cmd else None,
                        "max_lora_rank": cmd[cmd.index("--max-lora-rank") + 1] if "--max-lora-rank" in cmd else None,
                        "lora_modules": [c for c in cmd[cmd.index("--lora-modules") + 1:] if "=" in c][:1] if "--lora-modules" in cmd else None}
    keep = ROOT / "results" / "lora_p1_cpu" / "adapter_small"
    if keep.exists():
        shutil.rmtree(keep)
    shutil.copytree(ad, keep)
    shutil.rmtree(tmp, ignore_errors=True)


    ok = (rep["lora"]["match_expected_exact"] and not rep["lora"]["vision_or_other_hit"] and rep["lora"]["base_layer_types"] == ["Linear"]
          and rep["loss_equivalence"]["ok"] and rep["grad_after_one_backward"]["loss_finite"] and not rep["grad_after_one_backward"]["non_lora_with_grad"]
          and rep["train3"]["all_loss_finite"] and not rep["train3"]["non_lora_params_changed"] and rep["export"]["key_pattern_match_pct"] == 100.0
          and rep["export"]["config_ok"] and not rep["export"].get("missing_vs_expected") and not rep["export"].get("unexpected_vs_expected")
          and rep["build_cmd"]["max_loras"] == "1" and rep["build_cmd"]["max_lora_rank"] == "16")
    rep["ALL_OK"] = bool(ok)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    slim = {k: v for k, v in rep.items() if k not in ("lora",)}
    slim["lora"] = {k: v for k, v in rep["lora"].items() if k != "expected_names"}
    print(json.dumps(slim, indent=1, ensure_ascii=False, default=str)[:7000])
    print("ALL_OK", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
