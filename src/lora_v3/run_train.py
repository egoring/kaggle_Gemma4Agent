#!/usr/bin/env python3
"""run_train.py — Kaggle 커널(LoRA v3 1단계) S2(스모크)+S3(본 학습)를 한 프로세스에서 수행한다 (31B 4bit + LoRA). 카드 t_9540641e §2-4.

별도 프로세스로 돌리는 이유: (1) 31B 를 두 번 읽지 않는다(스모크와 본 학습이 같은 로드를 쓴다) (2) 끝나면 프로세스가 종료돼 GPU 메모리가 완전히 비워진다
(3) 여기서 죽어도 노트북(부모)은 앞 단계 산출물을 보존하고 계속/종료할 수 있다.

흐름
  load(4bit nf4 + double quant + bf16 compute, device_map=auto 4장) -> gradient checkpointing -> LoRA(r16 a32 d0.05)
  S2 스모크: 가장 긴 샘플 4개 + 무작위 16개로 10 optimizer step(accum 2). 통과 조건 = 10 step 모두 loss/grad 유한, OOM 0, 비-LoRA grad 0.
             상한 smoke_limit_s(기본 45분, 로드 포함): 초과해도 중단하지 않고 smoke_overtime 경고만. 로드+스모크 합 smoke_hard_limit_s(75분) 초과 시 중단. 실패 -> status=ABORT 로 종료(이후 단계 없음).
  LoRA 재초기화(스모크 학습 흔적 제거) -> S3 본 학습: 1 epoch, lr 1e-4 cosine, warmup 3%, accum 16, max_len 8192(이미 데이터에서 제외), seed 0
             상한 train_limit_s(기본 5시간): 넘으면 데이터를 줄이지 않고 그 시점에서 멈추고 저장. 50 step 마다 + 30분마다 체크포인트.
  최종 어댑터 -> vLLM 형식으로 out_dir/adapters/coder_lora 에 저장.
상태는 status_path(json)에 계속 갱신한다(부모가 읽는다).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train as T  # noqa: E402


def write_status(path: Path, st: dict) -> None:
    st["updated_epoch"] = time.time()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False, default=str))
    tmp.replace(path)


def cuda_ok() -> bool:
    import torch

    return torch.cuda.is_available()


def load_model(model_dir: str, n_gpu: int, max_gib: int, tiny_config_dir: str | None = None):
    import torch
    from transformers import AutoConfig, BitsAndBytesConfig, Gemma4ForConditionalGeneration

    if tiny_config_dir:  # CPU 드라이런/테스트: 4bit·device_map 없이 2-layer 무작위 모델 (실제 config 에서 레이어만 줄임)
        cfg = AutoConfig.from_pretrained(tiny_config_dir)
        tc = cfg.text_config
        tc.num_hidden_layers = 2
        tc.layer_types = ["sliding_attention", "full_attention"]
        cfg._attn_implementation = "sdpa"
        torch.manual_seed(0)
        m = Gemma4ForConditionalGeneration(cfg).to(torch.float32)
        m.config.use_cache = False
        return m
    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                             bnb_4bit_compute_dtype=torch.bfloat16,
                             llm_int8_skip_modules=["vision_tower", "embed_vision", "lm_head"])
    max_memory = {i: f"{max_gib}GiB" for i in range(n_gpu)}
    model = Gemma4ForConditionalGeneration.from_pretrained(model_dir, quantization_config=bnb, device_map="auto", max_memory=max_memory,
                                                           dtype=torch.bfloat16, attn_implementation="sdpa")
    model.config.use_cache = False
    return model


def plan_schedule(full_steps: int, sec_per_ex: float | None, accum: int, limit_s: float, fit: bool) -> dict:
    """cosine 스케줄 길이 결정. fit=True 면 스모크 샘플당 시간으로 '상한 안에 처리할 수 있는 step 수'를 구해 스케줄을 거기서 끝낸다.

    데이터는 줄이지 않는다(순서는 seed 고정 셔플). 상한에 걸리면 앞에서부터 처리한 만큼만 학습한 어댑터가 된다.
    planned < full_steps 이면 max_steps 도 planned 로 걸어, cosine 이 끝난 뒤(lr=0) 헛도는 step 이 없게 한다.
    """
    est_steps = int(limit_s / (sec_per_ex * accum)) if sec_per_ex else None
    planned = full_steps
    if fit and est_steps:
        planned = max(1, min(full_steps, est_steps))
    return {"planned_steps": planned, "est_steps_within_limit": est_steps, "max_steps": planned if (fit and planned < full_steps) else None}


FIT_MARGIN = 0.92   # use at most 92% of the S3 limit for the planned epoch (estimate comes from a smoke that contains the 4 longest samples)


def fit_examples(n: int, sec_per_ex: float | None, accum: int, limit_s: float, margin: float = FIT_MARGIN) -> dict:
    """LoRA v3: reduce the NUMBER of samples (multiple of accum) so that ONE epoch with a completed cosine fits the limit."""
    if not sec_per_ex:
        return {"n_fit": n, "reduced": False}
    cap = int(margin * limit_s / sec_per_ex) // accum * accum
    n_fit = max(accum, min(n, cap))
    return {"n_fit": n_fit, "reduced": n_fit < n}


def effective_train_limit(smoke_limit_s: float, train_limit_s: float, elapsed_before_train_s: float) -> float:
    """S3 에 쓸 수 있는 시간. S2(로드+스모크)가 smoke_limit_s 를 넘긴 만큼 S3 를 줄여 S2+S3 가 smoke_limit_s+train_limit_s(45분+5시간) 안에 들게 한다.

    smoke_overtime 으로 S3 로 넘어가도 전체 시간표(자연 종료 <= 킬 시점)가 깨지지 않게 하는 장치다. 최소 60초는 남긴다.
    """
    return max(60.0, min(train_limit_s, smoke_limit_s + train_limit_s - elapsed_before_train_s))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--train-jsonl", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--status", required=True)
    ap.add_argument("--smoke-limit-s", type=float, default=45 * 60)
    ap.add_argument("--train-limit-s", type=float, default=int(5.5 * 3600))
    ap.add_argument("--smoke-hard-limit-s", type=float, default=75 * 60, help="로드+스모크 합 상한(초과 시 중단). smoke-limit-s 초과는 경고(smoke_overtime)만")
    ap.add_argument("--smoke-steps", type=int, default=10)
    ap.add_argument("--smoke-accum", type=int, default=2)
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-gib", type=int, default=19)
    ap.add_argument("--n-gpu", type=int, default=4)
    ap.add_argument("--sched-fit-to-limit", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0, help="(테스트) 학습 데이터 앞 N개만")
    ap.add_argument("--tiny-config-dir", default=None, help="(CPU 드라이런) 이 폴더의 config 로 2-layer 무작위 모델을 만든다. 4bit 없음")
    a = ap.parse_args(argv)
    import torch

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    status_path = Path(a.status)
    t0 = time.time()
    st: dict = {"phase": "start", "started_epoch": t0, "args": vars(a), "smoke": {}, "train": {}, "events": []}

    def ev(msg):
        st["events"].append({"t": round(time.time() - t0, 1), "msg": msg})
        print(f"[run_train {time.time() - t0:7.1f}s] {msg}", flush=True)
        write_status(status_path, st)

    try:
        st["torch"] = torch.__version__
        import peft, transformers  # noqa: F401
        st["versions"] = {"transformers": transformers.__version__, "peft": peft.__version__}
        if not a.tiny_config_dir:
            import bitsandbytes
            st["versions"]["bitsandbytes"] = bitsandbytes.__version__
        ev(f"versions {st['versions']} gpus={torch.cuda.device_count()}")
        examples = T.load_examples(a.train_jsonl, a.limit)
        st["n_examples"] = len(examples)
        st["tokens_total"] = sum(e["n_tokens"] for e in examples)
        ev(f"loaded {len(examples)} examples, {st['tokens_total']} tokens, max {max(e['n_tokens'] for e in examples)}")

        # ---------------- 로드
        st["phase"] = "load"
        tl = time.time()
        model = load_model(a.model_dir, a.n_gpu, a.max_gib, a.tiny_config_dir)
        st["load_seconds"] = round(time.time() - tl, 1)
        st["hf_device_map_summary"] = {}
        for k, v in getattr(model, "hf_device_map", {}).items():
            st["hf_device_map_summary"].setdefault(str(v), []).append(k)
        st["hf_device_map_summary"] = {d: len(v) for d, v in st["hf_device_map_summary"].items()}
        st["mem_after_load_gib"] = [round(torch.cuda.memory_allocated(i) / 2**30, 2) for i in range(torch.cuda.device_count())]
        ev(f"model loaded in {st['load_seconds']}s; device_map counts {st['hf_device_map_summary']}; mem {st['mem_after_load_gib']}")
        n_bnb = sum(1 for m in model.modules() if type(m).__name__ in ("Linear4bit",))
        st["n_linear4bit"] = n_bnb
        ev(f"Linear4bit modules: {n_bnb}")
        if not a.tiny_config_dir and n_bnb < 200:
            raise RuntimeError(f"4bit 로드 실패 의심: Linear4bit {n_bnb}개 (31B 텍스트 디코더 선형층은 360개 이상이어야 함)")

        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        pm, lrep = T.apply_lora(model)
        names = lrep.pop("module_names")
        exp = T.expected_lora_modules(model.config.get_text_config())
        st["lora"] = {**lrep, "expected_n": len(exp), "match_expected_exact": sorted(names) == sorted(exp)}
        ev(f"LoRA modules {lrep['n_lora_modules']} (expected {len(exp)}) exact={st['lora']['match_expected_exact']} types={lrep['base_layer_types']}")
        if not st["lora"]["match_expected_exact"] or lrep["vision_or_other_hit"]:
            raise RuntimeError("LoRA 대상 모듈이 기대와 다름")

        # ---------------- S2 스모크
        st["phase"] = "smoke"
        if cuda_ok():
            torch.cuda.reset_peak_memory_stats()
        rng = random.Random(0)
        n_smoke = a.smoke_steps * a.smoke_accum
        longest = sorted(examples, key=lambda e: -e["n_tokens"])[: min(4, n_smoke)]
        rest = [e for e in examples if e not in longest]
        smoke_set = longest + rng.sample(rest, max(0, min(len(rest), n_smoke - len(longest))))
        # 가장 긴 것을 앞에 둔다(메모리 최악 조건을 먼저 본다). train() 은 순서를 섞으므로 order_examples 를 일시 무력화
        orig_order = T.order_examples
        T.order_examples = lambda ex, seed=0: ex
        smoke_deadline = t0 + a.smoke_limit_s
        smoke_hard_deadline = t0 + a.smoke_hard_limit_s
        res = T.train(pm, smoke_set, accum=a.smoke_accum, lr=a.lr, warmup_ratio=0.1, max_steps=a.smoke_steps, deadline_ts=smoke_hard_deadline,
                      save_every_steps=0, log_fn=lambda s: ev("smoke " + s))
        T.order_examples = orig_order
        rep = T.lora_param_report(pm)
        finite = all(map(lambda r: r["loss"] == r["loss"] and r["grad_norm"] == r["grad_norm"] and abs(r["loss"]) < 1e6, res["curve"]))
        # 시간 초과(smoke_limit_s)만으로는 중단하지 않는다: 경고로 남기고 S3 로 넘어간다. 로드+스모크 합이 smoke_hard_limit_s(75분)를 넘으면 중단.
        smoke_elapsed = time.time() - t0
        smoke_overtime = smoke_elapsed > a.smoke_limit_s
        smoke_over_hard = smoke_elapsed > a.smoke_hard_limit_s
        smoke_ok = (res["steps_done"] == a.smoke_steps and finite and not res["oom_skipped"] and not rep["non_lora_with_grad"]
                    and not smoke_over_hard)
        st["smoke"] = {"ok": bool(smoke_ok), "steps_done": res["steps_done"], "stop_reason": res["stop_reason"], "oom": res["oom_skipped"],
                       "finite": finite, "curve": res["curve"], "grad_report": rep, "mean_step_seconds": res["mean_step_seconds"],
                       "seconds_total": res["seconds_total"], "gpu_peak_gib": res["gpu_peak_gib"],
                       "samples_per_step": a.smoke_accum, "longest_tokens": [e["n_tokens"] for e in longest],
                       "elapsed_since_start_s": round(time.time() - t0, 1), "smoke_overtime": bool(smoke_overtime),
                       "smoke_overtime_s": round(max(0.0, smoke_elapsed - a.smoke_limit_s), 1), "smoke_over_hard_limit": bool(smoke_over_hard)}
        if smoke_overtime:
            st["smoke"]["warning"] = f"smoke 가 상한 {a.smoke_limit_s:.0f}s 를 {smoke_elapsed - a.smoke_limit_s:.0f}s 초과(로드 포함 {smoke_elapsed:.0f}s). S3 로 진행"
        # 샘플당 평균 초 (토큰 비례 외삽용)
        smoke_tokens = sum(e["n_tokens"] for e in smoke_set[: res["samples_trained"] or 0]) if res.get("samples_trained") else 0
        if res["curve"] and smoke_tokens:
            st["smoke"]["seconds_per_1k_tokens"] = round(res["seconds_total"] / (smoke_tokens / 1000), 2)
        ev(f"SMOKE ok={smoke_ok} steps={res['steps_done']} mean_step={res['mean_step_seconds']}s peak={res['gpu_peak_gib']} oom={len(res['oom_skipped'])}")
        if not smoke_ok:
            st["phase"] = "ABORT"
            st["abort_reason"] = f"smoke failed: steps={res['steps_done']} finite={finite} oom={res['oom_skipped']} stop={res['stop_reason']} non_lora_grad={rep['non_lora_with_grad']} over_hard_limit={smoke_over_hard} elapsed={smoke_elapsed:.0f}s"
            ev(st["abort_reason"])
            return 3

        # ---------------- S3 본 학습
        for m in pm.modules():  # 스모크 흔적 제거: LoRA 재초기화(A kaiming, B zeros)
            if hasattr(m, "reset_lora_parameters") and hasattr(m, "lora_A"):
                m.reset_lora_parameters("default", True)
        if cuda_ok():
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
        st["phase"] = "train"
        train_t0 = time.time()
        eff_limit_s = effective_train_limit(a.smoke_limit_s, a.train_limit_s, train_t0 - t0)
        train_deadline = train_t0 + eff_limit_s
        full_steps = -(-len(examples) // a.accum)
        # 스모크에는 가장 긴 4개가 들어 있어 샘플 평균은 과대추정된다 -> seconds_per_1k_tokens × 데이터 평균 토큰으로 추정(없으면 샘플 평균)
        sec_per_ex_smoke = (res["seconds_total"] / max(1, res["samples_trained"] or 1)) if res["curve"] else None
        sec_per_ex = sec_per_ex_smoke
        spk = st["smoke"].get("seconds_per_1k_tokens")
        if spk:
            sec_per_ex = spk / 1000.0 * (sum(e["n_tokens"] for e in examples) / len(examples))
        est_total_s = sec_per_ex * len(examples) if sec_per_ex else None
        est_steps_in_limit = int(eff_limit_s / (sec_per_ex * a.accum)) if sec_per_ex else None
        st["train"] = {"full_epoch_steps": full_steps, "smoke_seconds_per_sample": sec_per_ex_smoke, "est_seconds_per_sample": sec_per_ex,
                       "est_full_epoch_seconds": est_total_s, "est_steps_within_limit": est_steps_in_limit, "limit_s": a.train_limit_s,
                       "effective_train_limit_s": round(eff_limit_s, 1),
                       "will_hit_limit_est": bool(est_total_s and est_total_s > eff_limit_s), "sched_fit_to_limit": bool(a.sched_fit_to_limit)}
        ev(f"TRAIN start: full_epoch_steps={full_steps}, est sec/sample={sec_per_ex}, est full epoch {est_total_s}s vs effective limit {eff_limit_s:.0f}s (train_limit {a.train_limit_s:.0f}s)")
        plan = plan_schedule(full_steps, sec_per_ex, a.accum, eff_limit_s, False)   # v3: never cut the cosine; the DATA is cut instead (below)
        n_all = len(examples)
        fit = fit_examples(n_all, sec_per_ex, a.accum, eff_limit_s) if a.sched_fit_to_limit else {"n_fit": n_all, "reduced": False}
        if fit["reduced"]:
            examples = T.order_examples(examples, seed=0)[: fit["n_fit"]]   # seed-fixed shuffle prefix; then 1 full epoch with a completed cosine
            full_steps = -(-len(examples) // a.accum)
            plan = plan_schedule(full_steps, sec_per_ex, a.accum, eff_limit_s, False)
        st["train"].update({"n_examples_available": n_all, "n_examples_used": len(examples), "n_reduced_by_sched_fit": fit["reduced"],
                            "full_epoch_steps_used": full_steps, "sched_fit_margin": FIT_MARGIN})
        ev(f"SCHED-FIT: N {n_all} -> {len(examples)} (reduced={fit['reduced']}), steps {full_steps}")
        planned = plan["planned_steps"]
        st["train"]["planned_steps"] = planned
        ck_dir = out / "adapters_ckpt"
        saved = []

        def save_fn(step, tag):
            d = ck_dir / tag
            if d.exists():
                shutil.rmtree(d)
            r = T.export_adapter(pm, d)
            saved.append({"tag": tag, "step": step, "key_match": r["key_pattern_match"], "bytes": r["bytes"], "t": round(time.time() - train_t0, 1)})
            for old in saved[:-2]:  # 최신 2개만 유지
                shutil.rmtree(ck_dir / old["tag"], ignore_errors=True)
            st["train"]["checkpoints"] = saved
            ev(f"checkpoint {tag}: {r['key_pattern_match']} keys, {r['bytes']} B")

        def log_fn(s):
            ev("train " + s)
            if st["train"].get("progress_curve") is None:
                st["train"]["progress_curve"] = []

        tres = T.train(pm, examples, accum=a.accum, lr=a.lr, warmup_ratio=0.03, epochs=1, deadline_ts=train_deadline, seed=0, max_steps=plan["max_steps"],
                       save_every_steps=50, save_every_seconds=1800, save_fn=save_fn, log_fn=log_fn, planned_total_steps=planned)
        st["train"].update({"stop_reason": tres["stop_reason"], "steps_done": tres["steps_done"], "micro_done": tres["micro_done"], "micro_total": tres["micro_total"],
                            "samples_trained": tres["samples_trained"], "oom_skipped": tres["oom_skipped"], "curve": tres["curve"],
                            "seconds_total": tres["seconds_total"], "mean_step_seconds": tres["mean_step_seconds"], "schedule": tres["schedule"],
                            "gpu_peak_gib": tres["gpu_peak_gib"], "partial": tres["stop_reason"] != "completed" or tres["micro_done"] < tres["micro_total"]})
        # 데이터를 줄이지 않는 대신, 상한/스케줄로 앞에서부터 처리한 만큼만 학습했으면 그 양과 비율을 남긴다
        st["train"]["samples_processed"] = tres["micro_done"]
        st["train"]["samples_processed_ratio"] = round(tres["micro_done"] / max(1, tres["micro_total"]), 4)
        st["train"]["sched_fit_applied"] = plan["max_steps"] is not None
        ev(f"TRAIN end: {tres['stop_reason']} steps {tres['steps_done']}/{full_steps}, samples {tres['samples_trained']}/{tres['micro_total']}")
        if tres["steps_done"] < 1:
            st["phase"] = "ABORT"
            st["abort_reason"] = "본 학습이 1 step 도 완료하지 못함"
            return 4

        # ---------------- 최종 어댑터 저장 (vLLM 형식)
        st["phase"] = "export"
        final = out / "adapters" / "coder_lora"
        if final.exists():
            shutil.rmtree(final)
        rep_e = T.export_adapter(pm, final)
        rep_e.update(T.check_adapter_dir(final, model.config.get_text_config()))
        st["export"] = rep_e
        ev(f"export: keys {rep_e['key_pattern_match']}, modules {rep_e['n_modules']}, bytes {rep_e['bytes']}, missing={rep_e.get('missing_vs_expected')}")
        st["phase"] = "done"
        write_status(status_path, st)
        return 0
    except BaseException as e:  # noqa: BLE001
        st["phase"] = "ERROR"
        st["error"] = repr(e)
        st["traceback"] = traceback.format_exc()[-4000:]
        print(st["traceback"], flush=True)
        write_status(status_path, st)
        return 2


if __name__ == "__main__":
    sys.exit(main())
