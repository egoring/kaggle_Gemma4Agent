#!/usr/bin/env python3
"""cpu_precheck_bf16.py — GPU 와 같은 dtype 구성(bf16 베이스 + LoRA + gradient checkpointing)의 학습 경로를 CPU 에서 확인한다.

cpu_precheck.py 는 fp32 로 돌린다(CPU 에서 262k 어휘 bf16 행렬곱이 너무 느려서). 이 스크립트는 **어휘 크기만 줄여**(임베딩/lm_head 크기만 바뀌고 모듈 구조·이름은 같다)
bf16 + gradient_checkpointing(use_reentrant=False) 로 train() 을 2 스텝 돌려 다음을 본다.
  - LoRA 파라미터 dtype(PEFT 는 기본적으로 어댑터를 fp32 로 올린다) / 베이스 dtype bf16
  - loss·grad 유한, 비-LoRA grad 0
  - export_adapter 후 저장 dtype 이 bfloat16 이고 키 패턴 100%
"""
from __future__ import annotations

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


def main() -> int:
    import torch
    from safetensors import safe_open
    from transformers import AutoConfig, Gemma4ForConditionalGeneration

    cfg = AutoConfig.from_pretrained(str(CFG_DIR))
    tc = cfg.text_config
    tc.num_hidden_layers = 2
    tc.layer_types = ["sliding_attention", "full_attention"]
    full_vocab = tc.vocab_size
    tc.vocab_size = 4096  # 시간 절약용: 임베딩/lm_head 크기만 줄인다
    tc.intermediate_size = 512  # MLP 폭만 줄인다(모듈 이름·구조·attention q/k/v/o 크기는 그대로). CPU bf16 gemm 이 느려서
    cfg._attn_implementation = "sdpa"
    torch.manual_seed(0)
    t_build = time.time()
    m = Gemma4ForConditionalGeneration(cfg)
    print(f"[bf16] built fp32 in {time.time() - t_build:.0f}s", flush=True)
    m = m.to(torch.bfloat16)
    print(f"[bf16] cast to bf16 {time.time() - t_build:.0f}s", flush=True)
    m.config.use_cache = False
    m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    pm, lrep = T.apply_lora(m)
    print(f"[bf16] lora applied {time.time() - t_build:.0f}s", flush=True)
    names = lrep.pop("module_names")
    exp = T.expected_lora_modules(tc)
    ex = T.load_examples(DATA, 4)
    short = []
    for e in ex[:2]:
        ids = [i % 4096 for i in e["input_ids"][:24]]  # 어휘 4096 으로 접어 넣는다(경로 검증용, 의미 없음). CPU bf16 은 매우 느려 24 토큰만
        short.append({"instance_id": e["instance_id"], "input_ids": ids, "loss_spans": [[16, 22]]})
    t0 = time.time()
    res = T.train(pm, short, accum=1, lr=1e-4, warmup_ratio=0.5, max_steps=2, save_every_steps=0, log_fn=lambda s: print(s, flush=True))
    gr = T.lora_param_report(pm)
    out = Path(tempfile.mkdtemp(prefix="p1_bf16_")) / "coder_lora"
    rep_e = T.export_adapter(pm, out)
    with safe_open(str(out / "adapter_model.safetensors"), "pt") as f:
        saved = sorted({str(f.get_tensor(k).dtype) for k in f.keys()})
    rep = {"full_vocab_size_in_real_config": full_vocab, "test_vocab_size": 4096, "n_lora_modules": lrep["n_lora_modules"], "expected_n": len(exp),
           "match_expected_exact": sorted(names) == sorted(exp), "base_layer_types": lrep["base_layer_types"],
           "lora_param_dtypes_before_train": sorted({str(p.dtype) for n, p in pm.named_parameters() if "lora_" in n}),
           "base_param_dtypes": sorted({str(p.dtype) for n, p in pm.named_parameters() if "lora_" not in n}),
           "steps_done": res["steps_done"], "curve": res["curve"], "oom": res["oom_skipped"], "seconds": round(time.time() - t0, 1),
           "all_finite": all(math.isfinite(r["loss"]) and math.isfinite(r["grad_norm"]) for r in res["curve"]),
           "grad_report": gr, "export": {k: rep_e[k] for k in ("n_keys", "key_pattern_match", "key_pattern_match_pct", "bytes", "rank_from_shapes")},
           "saved_dtypes": saved}
    rep["ALL_OK"] = bool(rep["match_expected_exact"] and rep["steps_done"] == 2 and rep["all_finite"] and not rep["oom"] and not gr["non_lora_with_grad"]
                         and saved == ["torch.bfloat16"] and rep["export"]["key_pattern_match_pct"] == 100.0 and rep["base_layer_types"] == ["Linear"])
    shutil.rmtree(out.parent, ignore_errors=True)
    p = ROOT / "results" / "lora_p1_cpu" / "precheck_bf16_gc.json"
    p.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(rep, indent=1, ensure_ascii=False))
    return 0 if rep["ALL_OK"] else 1


if __name__ == "__main__":
    sys.exit(main())
