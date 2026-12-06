#!/usr/bin/env python3
"""check_tpu_kernel.py — LoRA v8 TPU kernel check (card t_3ade79a2; copy of src/lora_v7/check_tpu_kernel.py with v7 as the reference kernel). Reads only; nothing is pushed or uploaded.

  .venv_h0211/bin/python src/lora_v8/check_tpu_kernel.py [KERNEL_DIR] [DATASET_DIR]     (needs numpy + tokenizers; exit 0 only if every check passes)

The v8 kernel is the v7 kernel (itself v6 + slug, v5 + slug) with the dataset slug / kernel id changed and nothing else
(card: "v7 커널에서 이름과 dataset_sources만 v8로 바꾼다", training code and settings byte-equal):
  1. kernel.py differs from v7 by exactly the DATA_SLUG line; kernel-metadata.json differs from v7 by exactly id, title, dataset_sources.
  2. every other metadata key (TpuV5E8, private, internet, model, session_timeout_seconds 29400) equal to v7; embedded trainer files
     (train.py, train_lib.py) byte-equal to v7 and v5.
  3. kernel.py and the embedded files compile; the kernel's own glob finds manifest.json under the v8 slug and not under the v7 slug.
  4. plan of the kernel's own embedded trainer (train.load_variant / make_plan) on the v8 dataset: windows, steps, checkpoint schedule;
     the same function on the v7 dataset must reproduce the v7 run recorded in analysis/lora_v7_train/metrics.json (steps 3162 and ckpt schedule).
  5. time estimate from the v7 run's measured step/checkpoint seconds against the 8 h guard; horizon never cuts the plan.
v3-v7 files are only read (the v5 helper functions are imported from src/lora_v5/check_tpu_kernel.py).
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("v5chk", ROOT / "src" / "lora_v5" / "check_tpu_kernel.py")
V5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V5)      # only defines functions/constants (its __main__ block is not run)

V5_KERNEL = ROOT / "kernels" / "lora_v5_tpu_train"
V6_KERNEL = ROOT / "kernels" / "lora_v7_tpu_train"            # name kept from v7's script: here it is the REFERENCE kernel = v7
V6_DS = ROOT / "data" / "lora_v7_ds"
V6_METRICS = ROOT / "analysis" / "lora_v7_train" / "metrics.json"
KERNEL_ID, DATASET = "weense/gemma4-lora-v8-tpu-train", "weense/gemma4-lora-v8-data"
SLUG_V6_LINE = "DATA_SLUG = 'gemma4-lora-v7-data'  # noqa: F821"
SLUG_V7_LINE = "DATA_SLUG = 'gemma4-lora-v8-data'  # noqa: F821"
GUARD_H = 8.0


def check(kdir: Path, ds: Path) -> dict:
    out: dict = {}
    src, src6, src5 = (kdir / "kernel.py").read_text(), (V6_KERNEL / "kernel.py").read_text(), (V5_KERNEL / "kernel.py").read_text()
    meta, meta6 = json.loads((kdir / "kernel-metadata.json").read_text()), json.loads((V6_KERNEL / "kernel-metadata.json").read_text())
    out["kernel_py_sha256"] = V5.sha(src.encode())
    out["kernel_metadata_sha256"] = V5.sha((kdir / "kernel-metadata.json").read_bytes())
    out["v7_kernel_py_sha256"] = V5.sha(src6.encode())

    # 1-2. v8 vs v7 -------------------------------------------------------------------------------------------------
    out["files_same_names"] = sorted(p.name for p in kdir.iterdir()) == sorted(p.name for p in V6_KERNEL.iterdir()) == ["kernel-metadata.json", "kernel.py"]
    d = V5.changed_lines(src6, src)
    out["kernel_py_diff_vs_v7"] = d
    out["kernel_py_only_intended"] = d == ["-" + SLUG_V6_LINE, "+" + SLUG_V7_LINE]
    want_meta = dict(meta6, id=KERNEL_ID, title="gemma4-lora-v8-tpu-train", dataset_sources=[DATASET])
    out["metadata_changed_keys"] = sorted(k for k in set(meta) | set(meta6) if meta.get(k) != meta6.get(k))
    out["metadata_only_intended"] = meta == want_meta and out["metadata_changed_keys"] == ["dataset_sources", "id", "title"]
    keep = ("is_private", "enable_gpu", "enable_tpu", "enable_internet", "machine_shape", "kernel_type", "language", "code_file", "model_sources", "competition_sources", "kernel_sources", "session_timeout_seconds")
    out["metadata_kept_same_as_v7"] = {k: meta[k] for k in keep}
    out["metadata_kept_ok"] = (all(meta[k] == meta6[k] for k in keep) and meta["is_private"] is True and meta["machine_shape"] == "TpuV5E8"
                               and meta["enable_tpu"] is True and meta["enable_gpu"] is False and meta["session_timeout_seconds"] == int(GUARD_H * 3600 + 600))
    files, files6, files5 = V5.embedded_files(src), V5.embedded_files(src6), V5.embedded_files(src5)
    out["embedded_files_same_as_v7"] = files == files6
    out["embedded_files_same_as_v5"] = files == files5
    out["embedded_file_sha256"] = {k: V5.sha(v.encode()) for k, v in files.items()}
    guard_line = next(x for x in src.splitlines() if x.startswith("GUARD_S = "))
    out["guard_line"] = guard_line
    out["extra_env_line_same_as_v7"] = next(x for x in src.splitlines() if x.startswith("EXTRA_ENV = ")) == next(x for x in src6.splitlines() if x.startswith("EXTRA_ENV = "))
    out["extra_env"] = next(x for x in src.splitlines() if x.startswith("EXTRA_ENV = "))[:300]

    # 3. syntax + dataset path --------------------------------------------------------------------------------------
    comp = {}
    compile(src, "kernel.py", "exec"); comp["kernel.py"] = True
    for name, text in files.items():
        compile(text, name, "exec"); comp[name] = True
    out["compile_ok"] = comp
    import ast
    slug = ast.literal_eval(re.search(r"^DATA_SLUG = ('.*?')\s", src, re.M).group(1))
    out["data_slug"] = slug
    out["slug_matches_dataset_id_and_metadata"] = slug == DATASET.split("/")[1] and meta["dataset_sources"] == [DATASET]
    man = json.loads((ds / "manifest.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        tree = Path(td) / "input" / "datasets" / "weense" / slug
        tree.mkdir(parents=True)
        for p in ds.iterdir():
            (tree / p.name).symlink_to(p.resolve())
        pat = lambda s: f"{td}/input/**/{s}/**/manifest.json"  # noqa: E731 (same pattern as kernel.py)
        hit = sorted(glob.glob(pat(slug), recursive=True))
        hit_v6 = sorted(glob.glob(pat("gemma4-lora-v7-data"), recursive=True))
        out["glob_finds_manifest_dir_under_v8_slug"] = [os.path.relpath(os.path.dirname(h), td) for h in hit]
        out["glob_ok"] = len(hit) == 1 and os.path.dirname(hit[0]).endswith("/" + slug) and hit_v6 == []
    out["kernel_py_lines_naming_the_data_path"] = [ln[:200] for ln in src.splitlines() if "DATA_SLUG" in ln or "manifest.json" in ln or "_train.jsonl" in ln]

    # 4. exact plan of the kernel's embedded trainer ----------------------------------------------------------------
    with tempfile.TemporaryDirectory() as td:
        trainer = V5.load_trainer(files, dict(V5.WANT_ENV), Path(td))
        variant = trainer.CONFIGS[0]["variant"]
        v = man["variants"][variant]
        out["trainer_variant"] = variant
        out["variant_files_present"] = (ds / v["train"]).is_file() and (ds / v["valid"]).is_file() and v["train"] == "think8k_train.jsonl" and v["valid"] == "think8k_valid.jsonl"
        out["dataset_folder_files"] = sorted(p.name for p in ds.iterdir())
        p7 = V5.plan_for(trainer, ds)
        p6 = V5.plan_for(trainer, V6_DS)
        const = {"EVERY": trainer.EVERY, "BATCH": trainer.T.BATCH, "EPOCHS": trainer.EPOCHS, "RESERVE_S": float(trainer.RESERVE_S), "CKPT_EST_S": trainer.CKPT_EST_S}
    out["trainer_constants"] = const
    out["plan_v8"], out["plan_v7_recomputed"] = p7, p6
    m6 = json.loads(V6_METRICS.read_text())
    out["plan_function_reproduces_v7_run"] = (p6["steps"] == m6["plan"]["steps"] and p6["steps_per_epoch"] == m6["plan"]["steps_per_epoch"]
                                              and [(c["name"], c["step"], c["windows"]) for c in p6["checkpoints"]] + [("ckpt_final", p6["steps"], p6["windows_trained"])]
                                              == [(c["name"], c["step"], c["windows"]) for c in m6["checkpoints"] if c["name"] != "ckpt_00000_base"])

    # 5. time from the v7 measurements (same kernel code, config and 8,192 bucket) ----------------------------------
    S = m6["steps"]["step_s"]
    t_step = sorted(S)[len(S) // 2]
    ck = [c["s"] for c in m6["checkpoints"] if c["name"] != "ckpt_00000_base"]
    ck_mean = sum(ck) / len(ck)
    base_val = next(c["s"] for c in m6["checkpoints"] if c["name"] == "ckpt_00000_base")
    pre = m6["elapsed_s"] - sum(S) - sum(c["s"] for c in m6["checkpoints"])
    tok_extra = m6["data"]["s"] * (p7["train_tokens"] / m6["data"]["train_tokens"] - 1)
    steps7, n_ck7 = p7["steps"], len(p7["checkpoints"]) + 1
    total7 = pre + tok_extra + base_val + steps7 * t_step + n_ck7 * ck_mean
    guard_s, reserve = GUARD_H * 3600, float(trainer.RESERVE_S)
    stop_at = guard_s - reserve
    hz, worst = [], None
    pts = [(300, trainer.CKPT_EST_S, 0)] + [(c["step"], ck_mean, i + 1) for i, c in enumerate(p7["checkpoints"])]
    for step, ckc, nck in pts:
        elapsed = pre + tok_extra + base_val + step * t_step + nck * ck_mean
        left = stop_at - elapsed
        fit = int(0.97 * left / (t_step + trainer.T.BATCH * ckc / trainer.EVERY))
        new = min(steps7, step + max(fit, 0))
        hz.append({"step": step, "left_h": round(left / 3600, 2), "fit_steps": fit, "horizon": new})
        worst = new if worst is None else min(worst, new)
    adapter_bytes = m6["checkpoints"][-1]["bytes"]
    out["time"] = {"basis": "analysis/lora_v7_train/metrics.json (same kernel code, config and 8,192 bucket)", "t_step_s": t_step, "pre_train_overhead_s": round(pre, 1), "tokenize_extra_s": round(tok_extra, 1),
                   "base_val_s": round(base_val, 1), "ckpt_mean_s": round(ck_mean, 1), "v8_steps": steps7, "v8_adapter_checkpoints": n_ck7, "v8_steps_s": round(steps7 * t_step), "v8_ckpt_s": round(n_ck7 * ck_mean),
                   "v8_total_s": round(total7), "v8_total_h": round(total7 / 3600, 2), "guard_h": GUARD_H, "stop_at_h": round(stop_at / 3600, 3), "margin_h": round((stop_at - total7) / 3600, 2),
                   "ok": total7 <= stop_at, "horizon_replay": hz, "horizon_never_cuts_plan": worst == steps7,
                   "session_timeout_s": meta["session_timeout_seconds"], "quota_need_h_for_session_cap": round(meta["session_timeout_seconds"] / 3600, 2)}
    out["output_size"] = {"adapter_bytes_each": adapter_bytes, "v8_adapters": n_ck7, "v8_adapters_bytes": n_ck7 * adapter_bytes, "note": "+ resume state.npz (3 x lora_params x 4 B) + train_out/ (< 1 MB)"}
    out["ok"] = (out["files_same_names"] and out["kernel_py_only_intended"] and out["metadata_only_intended"] and out["metadata_kept_ok"] and out["embedded_files_same_as_v7"]
                 and out["embedded_files_same_as_v5"] and out["extra_env_line_same_as_v7"] and out["slug_matches_dataset_id_and_metadata"] and out["glob_ok"] and out["variant_files_present"]
                 and out["plan_function_reproduces_v7_run"] and p7["hash_mismatches"] == [] and p7["valid_rows_match_random0_rule"]
                 and out["time"]["ok"] and out["time"]["horizon_never_cuts_plan"])
    return out


if __name__ == "__main__":
    res = check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kernels" / "lora_v8_tpu_train", Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "lora_v8_ds")
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)
