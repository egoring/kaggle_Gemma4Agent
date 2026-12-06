"""make_dummy_adapter.py : 가짜 LoRA 어댑터 2종 생성 (kanban t_3042a301, G-1 속도 측정 전용). 학습 데이터·학습 코드 아님.

  attn     = q/k/v/o_proj                    (31B 실제 config 기준 230 모듈 = 60x4 - 10, full 층 v_proj 없음(attention_k_eq_v))
  attnmlp  = q/k/v/o + gate/up/down_proj     (230 + 180 = 410 모듈)
공통: rank 16, alpha 32, lora_A = N(0, 0.02) (고정 seed, bf16), lora_B = 0 (bf16). lora_B=0 이므로 출력 분포는 기본 모델과 같고 어댑터 오버헤드만 남는다.
모듈 이름·shape 규칙은 v8/P1 어댑터(submissions/v8_lora_c1/adapters/coder_lora)와 같다:
  base_model.model.model.language_model.layers.<N>.self_attn.<q|k|v|o>_proj.lora_{A,B}.weight   ([16, in] / [out, 16])
  MLP 는 같은 접두사 + layers.<N>.mlp.<gate|up|down>_proj  (Gemma 표준 이름; vLLM Gemma4 가 MLP LoRA 를 받는지는 GPU 에서 처음 확인한다)
shape 는 data/gemma4_31b_config.json (hidden 5376, intermediate 21504, 60층, 5번째마다 full_attention)에서 나온 상수이고,
v8 어댑터 파일이 있으면 attention 4종 shape 를 그 파일과 대조한다(--check-v8, 기본 켜짐).

이 파일은 Kaggle 커널에 그대로 내장되어(어댑터 파일 자체는 내장하지 않음) 커널 안에서 같은 어댑터를 다시 만든다.
numpy(PCG64)로 난수를 만든 뒤 bf16 로 저장한다 -> torch 버전에 상관없이 같은 바이트(numpy 가 같으면).
사용법: .venv_h0211/bin/python src/lora_dummy/make_dummy_adapter.py [out_root]   (기본 data/lora_dummy)
"""
import hashlib
import json
import sys
from pathlib import Path

RANK, ALPHA, SEED = 16, 32, 20261101
PREFIX = "base_model.model.model.language_model.layers"
N_LAYERS, HIDDEN, INTER = 60, 5376, 21504
FULL_EVERY = 6          # layer_types: 5, 11, ..., 59 가 full_attention (6번째마다)
BASE_NAME = "gemma-4-31b-it-qat-w4a16-ct"
VARIANTS = {"attn": ("q_proj", "k_proj", "v_proj", "o_proj"),
            "attnmlp": ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")}
EXPECTED_MODULES = {"attn": 230, "attnmlp": 410}


def is_full(layer):
    return layer % FULL_EVERY == FULL_EVERY - 1


def module_shapes(variant):
    """{모듈 접두사: (out, in)} — 순서 고정."""
    leaves = VARIANTS[variant]
    out = {}
    for n in range(N_LAYERS):
        full = is_full(n)
        q_out, kv_out, o_in = (32 * 512, 4 * 512, 32 * 512) if full else (32 * 256, 16 * 256, 32 * 256)
        for leaf in leaves:
            if leaf == "q_proj":
                out[f"{PREFIX}.{n}.self_attn.q_proj"] = (q_out, HIDDEN)
            elif leaf == "k_proj":
                out[f"{PREFIX}.{n}.self_attn.k_proj"] = (kv_out, HIDDEN)
            elif leaf == "v_proj":
                if not full:          # full 층은 attention_k_eq_v 라 v_proj 없음
                    out[f"{PREFIX}.{n}.self_attn.v_proj"] = (kv_out, HIDDEN)
            elif leaf == "o_proj":
                out[f"{PREFIX}.{n}.self_attn.o_proj"] = (HIDDEN, o_in)
            elif leaf in ("gate_proj", "up_proj"):
                out[f"{PREFIX}.{n}.mlp.{leaf}"] = (INTER, HIDDEN)
            elif leaf == "down_proj":
                out[f"{PREFIX}.{n}.mlp.down_proj"] = (HIDDEN, INTER)
    return out


def structure_digest(variant):
    """키 이름 + shape 만의 sha256 (난수 값과 무관) — 커널 안에서 재생성한 어댑터를 로컬과 대조하는 용도."""
    h = hashlib.sha256()
    for pref, (o, i) in module_shapes(variant).items():
        h.update(f"{pref}.lora_A.weight {RANK} {i}\n{pref}.lora_B.weight {o} {RANK}\n".encode())
    return h.hexdigest()


def build_tensors(variant, seed=SEED, rank=RANK):
    import numpy as np
    import torch

    rng = np.random.Generator(np.random.PCG64(seed))
    tensors = {}
    for pref, (o, i) in module_shapes(variant).items():
        a = (rng.standard_normal((rank, i), dtype=np.float32) * 0.02)
        tensors[f"{pref}.lora_A.weight"] = torch.from_numpy(a).to(torch.bfloat16).contiguous()
        tensors[f"{pref}.lora_B.weight"] = torch.zeros((o, rank), dtype=torch.bfloat16)
    return tensors


def write_adapter(out_dir, variant, seed=SEED):
    from safetensors.torch import save_file

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tensors = build_tensors(variant, seed)
    save_file(tensors, str(out_dir / "adapter_model.safetensors"), metadata={"format": "pt"})
    (out_dir / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "r": RANK, "lora_alpha": ALPHA, "lora_dropout": 0.0, "bias": "none",
        "target_modules": sorted(VARIANTS[variant]), "base_model_name_or_path": BASE_NAME, "inference_mode": True,
        "use_rslora": False, "fan_in_fan_out": False,
    }, indent=2), encoding="utf-8")
    return tensors


def verify_adapter(adapter_dir, variant):
    """디스크의 파일을 다시 읽어 검증 결과 dict (rank, 모듈 수, lora_B 최대 절댓값, 크기, 구조 digest 일치)."""
    from safetensors import safe_open

    adapter_dir = Path(adapter_dir)
    sf = adapter_dir / "adapter_model.safetensors"
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    b_max, n_a, n_b, shapes_ok = 0.0, 0, 0, True
    exp = module_shapes(variant)
    with safe_open(str(sf), "pt") as f:
        keys = list(f.keys())
        for k in keys:
            if k.endswith(".lora_B.weight"):
                n_b += 1
                b_max = max(b_max, float(f.get_tensor(k).float().abs().max()))
                pref = k[: -len(".lora_B.weight")]
                shapes_ok &= tuple(f.get_slice(k).get_shape()) == (exp[pref][0], RANK)
            elif k.endswith(".lora_A.weight"):
                n_a += 1
                pref = k[: -len(".lora_A.weight")]
                shapes_ok &= tuple(f.get_slice(k).get_shape()) == (RANK, exp[pref][1])
    return {"variant": variant, "rank": cfg["r"], "alpha": cfg["lora_alpha"], "modules": n_a, "modules_B": n_b,
            "modules_expected": EXPECTED_MODULES[variant], "lora_B_max_abs": b_max, "shapes_match_spec": bool(shapes_ok),
            "bytes": sf.stat().st_size, "sha256": hashlib.sha256(sf.read_bytes()).hexdigest(), "structure_digest": structure_digest(variant),
            "target_modules": cfg["target_modules"]}


def check_against_v8(v8_file):
    """attention 4종의 shape 가 v8 어댑터 파일과 같은지 (모듈 접두사 -> (A shape, B shape))."""
    from safetensors import safe_open

    exp = module_shapes("attn")
    with safe_open(str(v8_file), "pt") as f:
        keys = set(f.keys())
        ok = {f"{p}.lora_A.weight" for p in exp} | {f"{p}.lora_B.weight" for p in exp} == keys
        for p, (o, i) in exp.items():
            ok &= tuple(f.get_slice(f"{p}.lora_A.weight").get_shape()) == (RANK, i) and tuple(f.get_slice(f"{p}.lora_B.weight").get_shape()) == (o, RANK)
    return bool(ok)


def main(out_root="data/lora_dummy", check_v8=True):
    root = Path(__file__).resolve().parent.parent.parent
    out_root = Path(out_root) if Path(out_root).is_absolute() else root / out_root
    reports = {}
    v8 = root / "submissions/v8_lora_c1/adapters/coder_lora/adapter_model.safetensors"
    if check_v8 and v8.exists():
        reports["v8_key_and_shape_match_attn"] = check_against_v8(v8)
        print("v8 어댑터와 attn 키·shape 대조:", reports["v8_key_and_shape_match_attn"])
    for variant in VARIANTS:
        write_adapter(out_root / variant, variant)
        reports[variant] = verify_adapter(out_root / variant, variant)
        print(json.dumps(reports[variant], ensure_ascii=False))
    (out_root / "report.json").write_text(json.dumps(reports, indent=1, ensure_ascii=False), encoding="utf-8")
    return reports


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/lora_dummy")
