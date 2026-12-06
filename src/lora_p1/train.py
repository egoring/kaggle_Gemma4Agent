"""P1 LoRA 학습 라이브러리 (카드 t_9540641e §2-3/§2-4).

같은 함수를 (1) CPU 2-layer 소형 모델 사전검증(src/lora_p1/cpu_precheck.py)과 (2) Kaggle 커널(S2 스모크·S3 본 학습, 31B 4bit)이 쓴다.
커널에는 이 파일의 소스가 그대로 내장된다(src/make_lora_p1_kernel.py).

설계 요점
  * 모델 클래스: Gemma4ForConditionalGeneration(=vLLM 이 기대하는 `model.language_model.layers.*` 이름). AutoModelForCausalLM 은 쓰지 않는다.
  * LoRA 대상: language_model 안의 q/k/v/o_proj 만(정규식). vision tower 의 Gemma4ClippableLinear 는 제외.
  * 손실: 전체 로짓(8192 x 262144)을 만들지 않고 **마스크 1인 위치의 은닉 상태에만** lm_head + softcapping + CE 를 적용한다(메모리). 수학적으로 전체 로짓 CE 와 같다(테스트로 확인).
  * 저장: PEFT save_pretrained 후 vLLM 허용 형식(키 접두 `base_model.model.model.language_model.layers.`)으로 검사하고 adapter_config 를 vLLM 에서 이미 확인된 최소 형식으로 정리한다.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
from pathlib import Path
from typing import Any

LORA_R = 16
LORA_ALPHA = 32
LORA_DROPOUT = 0.05
LEAVES = ("q_proj", "k_proj", "v_proj", "o_proj")
TARGET_REGEX = r".*language_model.*\.self_attn\.(q_proj|k_proj|v_proj|o_proj)"
ADAPTER_BASE_NAME = "gemma-4-31b-it-qat-w4a16-ct"  # adapter_config.base_model_name_or_path (traj12 에서 vLLM 이 받아들인 값)
KEY_RE = re.compile(r"^base_model\.model\.model\.language_model\.layers\.(\d+)\.self_attn\.(q|k|v|o)_proj\.lora_(A|B)\.weight$")
EXPECTED_VLLM_KEY_PREFIX = "base_model.model.model.language_model.layers."


# ---------------------------------------------------------------- data
def load_examples(path: str | Path, limit: int = 0) -> list[dict[str, Any]]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                out.append(json.loads(line))
                if limit and len(out) >= limit:
                    break
    return out


def make_labels(input_ids: list[int], loss_spans: list[list[int]], ignore: int = -100) -> list[int]:
    labels = [ignore] * len(input_ids)
    for s, e in loss_spans:
        labels[s:e] = input_ids[s:e]
    return labels


def order_examples(examples: list[dict], seed: int = 0) -> list[dict]:
    idx = list(range(len(examples)))
    random.Random(seed).shuffle(idx)
    return [examples[i] for i in idx]


# ---------------------------------------------------------------- model / LoRA
def expected_lora_modules(text_config) -> list[str]:
    """config 에서 계산한 기대 모듈 이름(접미 제외). full_attention 층은 attention_k_eq_v 이면 v_proj 가 없다."""
    names = []
    k_eq_v = bool(getattr(text_config, "attention_k_eq_v", False))
    for i, lt in enumerate(text_config.layer_types[: text_config.num_hidden_layers]):
        for leaf in LEAVES:
            if leaf == "v_proj" and lt == "full_attention" and k_eq_v:
                continue
            names.append(f"model.language_model.layers.{i}.self_attn.{leaf}")
    return names


def apply_lora(model, r: int = LORA_R, alpha: int = LORA_ALPHA, dropout: float = LORA_DROPOUT, seed: int = 0):
    """PEFT LoRA 적용. 반환: (peft_model, report). report 에 잡힌 모듈 수/이름 예시/ClippableLinear 포함 여부."""
    import torch
    from peft import LoraConfig, get_peft_model

    torch.manual_seed(seed)
    cfg = LoraConfig(r=r, lora_alpha=alpha, lora_dropout=dropout, bias="none", target_modules=TARGET_REGEX, task_type="CAUSAL_LM")
    pm = get_peft_model(model, cfg)
    lora_mods = [n for n, m in pm.named_modules() if hasattr(m, "lora_A") and hasattr(m, "lora_B")]
    base_names = [n.replace("base_model.model.", "", 1) for n in lora_mods]
    types = sorted({type(m.base_layer).__name__ for n, m in pm.named_modules() if hasattr(m, "lora_A") and hasattr(m, "base_layer")})
    n_train = sum(p.numel() for p in pm.parameters() if p.requires_grad)
    n_total = sum(p.numel() for p in pm.parameters())
    rep = {"n_lora_modules": len(lora_mods), "examples": base_names[:4] + base_names[-2:], "base_layer_types": types,
           "vision_or_other_hit": [n for n in base_names if "language_model" not in n],
           "trainable_params": n_train, "total_params": n_total, "module_names": base_names}
    return pm, rep


def inner_model(model):
    """PeftModel -> Gemma4ForConditionalGeneration."""
    m = model
    if hasattr(m, "base_model") and hasattr(m.base_model, "model"):
        m = m.base_model.model
    return m


def first_device(model):
    return inner_model(model).get_input_embeddings().weight.device


def masked_lm_loss(model, input_ids, labels):
    """마스크 1 위치에서만 lm_head + softcap + CE. (input_ids, labels: LongTensor [1, T]). 반환: (loss, n_target_tokens)."""
    import torch
    import torch.nn.functional as F

    inner = inner_model(model)
    out = inner.model(input_ids=input_ids, use_cache=False, return_dict=True)
    h = out.last_hidden_state[0, :-1]
    tgt = labels[0, 1:].to(h.device)
    sel = tgt != -100
    if int(sel.sum()) == 0:
        return h.sum() * 0.0, 0
    logits = inner.lm_head(h[sel])
    cap = inner.config.get_text_config().final_logit_softcapping
    if cap is not None:
        logits = torch.tanh(logits / cap) * cap
    # device_map 으로 나뉜 모델에서는 tied lm_head 가 임베딩 쪽 GPU 에 있어 logits 의 장치가 h 와 다를 수 있다
    loss = F.cross_entropy(logits.float(), tgt[sel].to(logits.device))
    return loss, int(sel.sum())


def full_logits_loss(model, input_ids, labels):
    """검증용: HF 표준 경로(전체 로짓)로 같은 손실을 계산."""
    out = inner_model(model)(input_ids=input_ids, labels=labels, use_cache=False)
    return out.loss


def lora_param_report(model) -> dict[str, Any]:
    """grad 가 어디에 있는지: 학습 가능 파라미터가 전부 lora_ 인지, 비-LoRA 에 grad 가 없는지."""
    trainable = [n for n, p in model.named_parameters() if p.requires_grad]
    with_grad = [n for n, p in model.named_parameters() if p.grad is not None and float(p.grad.abs().sum()) > 0]
    return {"n_trainable_tensors": len(trainable), "non_lora_trainable": [n for n in trainable if "lora_" not in n][:5],
            "n_with_grad": len(with_grad), "non_lora_with_grad": [n for n in with_grad if "lora_" not in n][:5],
            "lora_A_grad_nonzero": sum(1 for n in with_grad if "lora_A" in n), "lora_B_grad_nonzero": sum(1 for n in with_grad if "lora_B" in n)}


# ---------------------------------------------------------------- training loop
def cosine_lr(step: int, total: int, warmup: int, base: float) -> float:
    if step < warmup:
        return base * (step + 1) / max(1, warmup)
    p = (step - warmup) / max(1, total - warmup)
    return base * 0.5 * (1.0 + math.cos(math.pi * min(1.0, p)))


def gpu_peak_gib() -> list[float]:
    import torch

    if not torch.cuda.is_available():
        return []
    return [round(torch.cuda.max_memory_allocated(i) / 2**30, 2) for i in range(torch.cuda.device_count())]


def train(model, examples: list[dict], *, accum: int = 16, lr: float = 1e-4, warmup_ratio: float = 0.03, epochs: int = 1,
          max_steps: int | None = None, deadline_ts: float | None = None, seed: int = 0, grad_clip: float = 1.0,
          save_every_steps: int = 50, save_every_seconds: float | None = None, save_fn=None, log_fn=print,
          planned_total_steps: int | None = None, max_oom_frac: float = 0.1) -> dict[str, Any]:
    """examples: build_lora_train.py 의 train.jsonl 행(input_ids, loss_spans). 반환: 곡선·시간·중단 사유.

    * 한 번에 샘플 1개(패딩 없음), accum 개를 모아 optimizer step 1회.
    * deadline_ts 를 넘기면 **데이터를 줄이지 않고** 그 시점에서 멈추고 save_fn 으로 저장한다.
    * 스케줄은 planned_total_steps(기본: 전체 에폭 스텝 수) 기준 cosine + warmup 3%. 일찍 멈추면 cosine 이 끝까지 가지 않는다(기록).
    * CUDA OOM 은 그 샘플을 건너뛰고 기록한다(oom 비율이 max_oom_frac 를 넘으면 중단).
    """
    import torch

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0, betas=(0.9, 0.999))
    order = []
    for ep in range(epochs):
        order += order_examples(examples, seed + ep)
    n_micro = len(order)
    full_steps = math.ceil(n_micro / accum)
    total_steps = planned_total_steps or full_steps
    warmup = max(1, round(warmup_ratio * total_steps))
    dev = first_device(model)
    model.train()
    curve, step_times, ooms = [], [], []
    t_start = time.time()
    last_save_t = t_start
    stop_reason = "completed"
    micro = 0
    step = 0
    while micro < n_micro:
        if max_steps is not None and step >= max_steps:
            stop_reason = f"max_steps={max_steps}"
            break
        if deadline_ts is not None and time.time() >= deadline_ts:
            stop_reason = "deadline"
            break
        t0 = time.time()
        group = order[micro: micro + accum]
        cur_lr = cosine_lr(step, total_steps, warmup, lr)
        for g in opt.param_groups:
            g["lr"] = cur_lr
        # OOM 이 나면 이 스텝에 쌓인 (불완전할 수 있는) grad 를 모두 버리고, 실패한 샘플을 뺀 그룹을 처음부터 다시 돌린다(스텝당 최대 3회).
        bad: set[str] = set()
        for attempt in range(4):
            losses, ntoks, used, hit_oom = [], 0, 0, False
            opt.zero_grad(set_to_none=True)
            run = [ex for ex in group if ex["instance_id"] not in bad]
            denom = max(1, len(run))
            for ex in run:
                if deadline_ts is not None and time.time() >= deadline_ts and used > 0:
                    break
                ids = torch.tensor([ex["input_ids"]], dtype=torch.long, device=dev)
                lab = torch.tensor([make_labels(ex["input_ids"], ex["loss_spans"])], dtype=torch.long)
                try:
                    loss, nt = masked_lm_loss(model, ids, lab)
                    (loss / denom).backward()
                    losses.append(float(loss.detach()))
                    ntoks += nt
                    used += 1
                except torch.cuda.OutOfMemoryError:
                    ooms.append(ex["instance_id"])
                    bad.add(ex["instance_id"])
                    hit_oom = True
                    del ids, lab
                    torch.cuda.empty_cache()
                    break
            if not hit_oom:
                break
        micro += len(group)
        if len(ooms) > max(3, max_oom_frac * max(1, micro)):
            stop_reason = f"too_many_oom({len(ooms)})"
            break
        if used == 0:
            continue
        gn = float(torch.nn.utils.clip_grad_norm_(params, grad_clip))
        opt.step()
        step += 1
        dt = time.time() - t0
        step_times.append(dt)
        row = {"step": step, "loss": round(sum(losses) / len(losses), 5), "lr": cur_lr, "grad_norm": round(gn, 4), "n_samples": used,
               "loss_tokens": ntoks, "seconds": round(dt, 1), "elapsed_s": round(time.time() - t_start, 1)}
        curve.append(row)
        log_fn(f"step {step}/{full_steps} loss {row['loss']} lr {cur_lr:.2e} gn {gn:.3f} {dt:.0f}s samples {used}")
        due = (save_every_steps and step % save_every_steps == 0) or (save_every_seconds and time.time() - last_save_t >= save_every_seconds)
        if save_fn is not None and due:
            save_fn(step, f"step{step}")
            last_save_t = time.time()
    res = {"stop_reason": stop_reason, "steps_done": step, "steps_planned_full_epoch": full_steps, "micro_done": micro, "micro_total": n_micro,
           "samples_trained": len(curve) and sum(r["n_samples"] for r in curve), "oom_skipped": ooms, "curve": curve,
           "seconds_total": round(time.time() - t_start, 1), "mean_step_seconds": round(sum(step_times) / len(step_times), 1) if step_times else None,
           "schedule": {"total_steps": total_steps, "warmup_steps": warmup, "lr": lr, "cosine_completed": step >= total_steps},
           "gpu_peak_gib": gpu_peak_gib()}
    return res


# ---------------------------------------------------------------- adapter export / checks
def export_adapter(peft_model, out_dir: str | Path, dtype: str = "bfloat16") -> dict[str, Any]:
    """PEFT save_pretrained -> vLLM 형식 정리. 반환: 검사 보고(check_adapter_dir)."""
    import torch
    from safetensors.torch import load_file, save_file

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    peft_model.save_pretrained(str(out), safe_serialization=True)
    raw_cfg = json.loads((out / "adapter_config.json").read_text())
    st = load_file(str(out / "adapter_model.safetensors"))
    raw_keys = sorted(st.keys())
    st = {convert_key(k): v.to(getattr(torch, dtype)).contiguous() for k, v in st.items()}
    save_file(st, str(out / "adapter_model.safetensors"), metadata={"format": "pt"})
    readme = out / "README.md"  # PEFT 가 쓰는 모델 카드: 번들에 필요 없다(traj12 에서 vLLM 이 받은 어댑터는 파일 2개뿐)
    if readme.exists():
        readme.unlink()
    cfg = {"peft_type": "LORA", "task_type": "CAUSAL_LM", "r": raw_cfg["r"], "lora_alpha": raw_cfg["lora_alpha"],
           "lora_dropout": raw_cfg["lora_dropout"], "bias": "none", "target_modules": sorted(LEAVES),
           "base_model_name_or_path": ADAPTER_BASE_NAME, "inference_mode": True, "use_rslora": False, "fan_in_fan_out": False}
    (out / "adapter_config.json").write_text(json.dumps(cfg, indent=2))
    rep = check_adapter_dir(out)
    rep["raw_key_examples"] = raw_keys[:2]
    rep["raw_target_modules"] = raw_cfg.get("target_modules")
    rep["raw_keys_all_match_before_convert"] = all(KEY_RE.match(k) for k in raw_keys)
    return rep


def convert_key(k: str) -> str:
    """PEFT 저장 키 -> vLLM 허용 키. 어댑터 이름(.default)이 끼어 있으면 제거한다."""
    k = re.sub(r"\.lora_(A|B)\.default\.weight$", r".lora_\1.weight", k)
    return k


def check_adapter_dir(path: str | Path, text_config=None) -> dict[str, Any]:
    from safetensors import safe_open

    p = Path(path)
    cfg = json.loads((p / "adapter_config.json").read_text())
    keys, shapes = [], {}
    with safe_open(str(p / "adapter_model.safetensors"), "pt") as f:
        for k in f.keys():
            keys.append(k)
            shapes[k] = list(f.get_slice(k).get_shape())
    ok = [bool(KEY_RE.match(k)) for k in keys]
    mods = sorted({k.rsplit(".lora_", 1)[0] for k in keys})
    rep = {"n_keys": len(keys), "key_pattern_match": f"{sum(ok)}/{len(ok)}", "key_pattern_match_pct": round(100 * sum(ok) / max(1, len(ok)), 2),
           "n_modules": len(mods), "adapter_config": cfg,
           "config_ok": cfg.get("r") == LORA_R and cfg.get("lora_alpha") == LORA_ALPHA and sorted(cfg.get("target_modules", [])) == sorted(LEAVES),
           "rank_from_shapes": sorted({min(s) for k, s in shapes.items()}),
           "bytes": (p / "adapter_model.safetensors").stat().st_size, "first_keys": sorted(keys)[:2]}
    if text_config is not None:
        exp = {f"base_model.model.{n}" for n in expected_lora_modules(text_config)}
        rep["expected_modules"] = len(exp)
        rep["missing_vs_expected"] = sorted(exp - set(mods))[:5]
        rep["unexpected_vs_expected"] = sorted(set(mods) - exp)[:5]
    return rep
