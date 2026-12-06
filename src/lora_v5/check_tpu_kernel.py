#!/usr/bin/env python3
"""check_tpu_kernel.py — LoRA v5 TPU kernel check (card t_c991d176). Nothing is pushed or uploaded.

  .venv_h0211/bin/python src/lora_v5/check_tpu_kernel.py [KERNEL_DIR] [DATASET_DIR]      (needs numpy + tokenizers; exit 0 only if every check passes)

Checks (v4 files are only read):
  1. v5 kernel dir = v4 kernel dir + exactly the intended changes (kernel.py: guard line, DATA_SLUG line; kernel-metadata.json: id, title,
     dataset_sources, session_timeout_seconds = guard + 600 s as in v4); every other metadata key equal (TpuV5E8, private, internet, model).
  2. v5 kernel.py differs from a fresh vendored build_kernel.py build (v5 ids, same env) by the guard line only; v5 metadata == the fresh one.
  3. vendor files unchanged (src/lora_v3/check_vendor.py), kernel.py and the embedded trainer files compile.
  4. dataset path, statically: DATA_SLUG == dataset id slug == metadata dataset source; the kernel's own glob finds manifest.json in a
     tree laid out like /kaggle/input/datasets/<owner>/<slug>/ and does NOT find it under the v4 slug; the manifest variant the trainer
     asks for (think8k) names the files of the dataset folder.
  5. exact plan of the kernel's own embedded trainer code (train.load_variant / make_plan imported from the kernel.py text) on the v5
     dataset: windows, steps, checkpoint schedule, plus the same functions on the v4 dataset reproduce the v4 run recorded in
     analysis/lora_v4_train/metrics.json (steps 1368, [684, 684], ckpt at steps 500 / 1000).
  6. time estimate from the v4 measurements against the 8 h guard, horizon check, output size.
"""
from __future__ import annotations

import ast
import difflib
import glob
import hashlib
import importlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "examples" / "tpu"))
import build_kernel as BK  # noqa: E402

V4_KERNEL = ROOT / "kernels" / "lora_v4_tpu_train"
V4_DS = ROOT / "data" / "lora_v4_tpu_ds"
V4_METRICS = ROOT / "analysis" / "lora_v4_train" / "metrics.json"
TOK = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"

WANT_ENV = {"C2_CONFIGS": "d:q,o,down@30-59@8k", "SMOKE_RANK": "32", "SMOKE_ALPHA": "32", "C2_LR": "2e-4", "C2_SWEEP": "off", "C2_EPOCHS": "2", "SMOKE_EXPECT_DEVICES": "8"}
KERNEL_ID, DATASET = "weense/gemma4-lora-v5-tpu-train", "weense/gemma4-lora-v5-data"
GUARD_H = 8.0
SESSION_S = int(GUARD_H * 3600 + 600)          # v4 rule: session timeout = guard + 600 s
GUARD_V4_LINE = 'GUARD_S = float(os.environ.get("SMOKE_LAUNCHER_GUARD_S", 3.0 * 3600))'
GUARD_V5_LINE = 'GUARD_S = float(os.environ.get("SMOKE_LAUNCHER_GUARD_S", 8.0 * 3600))'
SLUG_V4_LINE = "DATA_SLUG = 'gemma4-lora-v4-data'  # noqa: F821"
SLUG_V5_LINE = "DATA_SLUG = 'gemma4-lora-v5-data'  # noqa: F821"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def changed_lines(a: str, b: str) -> list[str]:
    return [ln for ln in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]


def embedded_files(kernel_py: str) -> dict:
    for n in ast.parse(kernel_py).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "INNER_FILES":
            return ast.literal_eval(n.value)
    raise SystemExit("INNER_FILES not found")


def load_trainer(files: dict, env: dict, tmp: Path):
    """Import the kernel's embedded train.py (+ train_lib.py) from its own text, with the kernel's EXTRA_ENV, on CPU (numpy only)."""
    for k, v in files.items():
        (tmp / k).write_text(v)
    for k in [m for m in sys.modules if m in ("train", "train_lib")]:
        del sys.modules[k]
    os.environ.update(env)
    os.environ["SMOKE_OUT_DIR"] = str(tmp / "out")
    sys.path.insert(0, str(tmp))
    try:
        return importlib.import_module("train")
    finally:
        sys.path.remove(str(tmp))


def plan_for(train_mod, ds: Path) -> dict:
    from tokenizers import Tokenizer
    man = json.loads((ds / "manifest.json").read_text())
    variant = train_mod.CONFIGS[0]["variant"]
    buckets = train_mod.CONFIGS[0]["buckets"]
    train_w, val_w, info = train_mod.load_variant(ds, man, variant, Tokenizer.from_file(str(TOK)))
    plan, no_target = train_mod.make_plan(train_w, buckets)
    # checkpoint schedule of main(): base validation, then a checkpoint whenever windows >= next_ckpt and step < len(plan); ckpt_final at the end
    windows, nxt, ckpts = 0, train_mod.EVERY, []
    for step, (_, idxs, _) in enumerate(plan, 1):
        windows += sum(i is not None for i in idxs)
        if windows >= nxt and step < len(plan):
            ckpts.append({"name": f"ckpt_{windows:05d}", "step": step, "windows": windows})
            nxt += train_mod.EVERY
    return {"variant": variant, "buckets": buckets, "train_windows": info["train_windows"], "valid_windows_used": info["valid_windows"], "valid_rows_match_random0_rule": info["valid_rows_match_random0_rule"],
            "hash_mismatches": info["hash_mismatches"], "hash_checked": info["hash_checked"], "train_tokens": info["train_tokens"],
            "steps": len(plan), "steps_per_epoch": [sum(1 for x in plan if x[2] == e) for e in range(train_mod.EPOCHS)], "no_target_dropped": no_target,
            "windows_trained": windows, "checkpoints": ckpts, "final": {"name": "ckpt_final", "step": len(plan), "windows": windows}}


def check(kdir: Path, ds: Path) -> dict:
    out: dict = {}
    src, src4 = (kdir / "kernel.py").read_text(), (V4_KERNEL / "kernel.py").read_text()
    meta, meta4 = json.loads((kdir / "kernel-metadata.json").read_text()), json.loads((V4_KERNEL / "kernel-metadata.json").read_text())
    out["kernel_py_sha256"] = sha(src.encode())
    out["kernel_metadata_sha256"] = sha((kdir / "kernel-metadata.json").read_bytes())
    out["v4_kernel_py_sha256"] = sha(src4.encode())

    # 1. v5 vs v4 --------------------------------------------------------------------------------------------------
    out["files_same_names"] = sorted(p.name for p in kdir.iterdir()) == sorted(p.name for p in V4_KERNEL.iterdir())
    d = changed_lines(src4, src)
    out["kernel_py_diff_vs_v4"] = [ln[:200] for ln in d]
    out["kernel_py_only_intended"] = d == ["-" + GUARD_V4_LINE, "+" + GUARD_V5_LINE, "-" + SLUG_V4_LINE, "+" + SLUG_V5_LINE]
    want_meta = dict(meta4, id=KERNEL_ID, title="gemma4-lora-v5-tpu-train", dataset_sources=[DATASET], session_timeout_seconds=SESSION_S)
    out["metadata_changed_keys"] = sorted(k for k in set(meta) | set(meta4) if meta.get(k) != meta4.get(k))
    out["metadata_only_intended"] = meta == want_meta and out["metadata_changed_keys"] == ["dataset_sources", "id", "session_timeout_seconds", "title"]
    out["metadata_kept_same_as_v4"] = {k: meta[k] for k in ("is_private", "enable_gpu", "enable_tpu", "enable_internet", "machine_shape", "kernel_type", "language", "code_file", "model_sources", "competition_sources", "kernel_sources")}
    out["metadata_kept_ok"] = all(meta[k] == meta4[k] for k in out["metadata_kept_same_as_v4"]) and meta["is_private"] is True and meta["machine_shape"] == "TpuV5E8" and meta["enable_tpu"] is True and meta["enable_gpu"] is False

    # 2. v5 vs fresh vendor build ---------------------------------------------------------------------------------------
    with tempfile.TemporaryDirectory() as td:
        BK.build(td, KERNEL_ID, DATASET, env=dict(WANT_ENV), session_timeout_s=SESSION_S)
        fresh, fresh_meta = (Path(td) / "kernel.py").read_text(), json.loads((Path(td) / "kernel-metadata.json").read_text())
    fd = changed_lines(fresh, src)
    out["diff_vs_fresh_vendor_build_lines"] = [ln[:160] for ln in fd]
    fresh_guard = next(x for x in fresh.splitlines() if x.startswith("GUARD_S = "))
    out["only_guard_line_differs_from_fresh_vendor"] = fd == ["-" + fresh_guard, "+" + GUARD_V5_LINE]
    out["metadata_equals_fresh_vendor_metadata"] = meta == fresh_meta

    # 3. vendor + syntax ---------------------------------------------------------------------------------------------------
    r = subprocess.run([sys.executable, str(ROOT / "src" / "lora_v3" / "check_vendor.py"), "--list"], capture_output=True, text=True)
    out["check_vendor"] = {"rc": r.returncode, "last_line": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""}
    files = embedded_files(src)
    comp = {"kernel.py": True}
    compile(src, "kernel.py", "exec")
    for name, text in files.items():
        compile(text, name, "exec")
        comp[name] = True
    out["compile_ok"] = comp
    out["embedded_files_same_as_v4"] = files == embedded_files(src4)
    pat_names = re.compile(r'data_dir|DATA_DIR|\["variants"\]|v\["train"\]|v\["valid"\]|manifest\.json')
    out["embedded_train_py_lines_naming_the_data_files"] = [f"train.py:{i}: {ln.strip()[:150]}" for i, ln in enumerate(files["train.py"].splitlines(), 1) if pat_names.search(ln)]

    # 4. dataset path, statically -----------------------------------------------------------------------------------------------
    m = re.search(r"^DATA_SLUG = ('.*?')\s", src, re.M)
    slug = ast.literal_eval(m.group(1))
    out["data_slug"] = slug
    out["slug_matches_dataset_id_and_metadata"] = slug == DATASET.split("/")[1] and meta["dataset_sources"] == [DATASET]
    man = json.loads((ds / "manifest.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        tree = Path(td) / "input" / "datasets" / "weense" / slug
        tree.mkdir(parents=True)
        for p in ds.iterdir():
            (tree / p.name).symlink_to(p.resolve())
        pat = lambda s: f"{td}/input/**/{s}/**/manifest.json"  # noqa: E731  (same pattern as kernel.py: f"{INPUT}/**/{DATA_SLUG}/**/manifest.json")
        hit = sorted(glob.glob(pat(slug), recursive=True))
        hit_v4 = sorted(glob.glob(pat("gemma4-lora-v4-data"), recursive=True))
        out["glob_finds_manifest_dir_under_v5_slug"] = [os.path.relpath(os.path.dirname(h), td) for h in hit]
        out["glob_ok"] = len(hit) == 1 and os.path.dirname(hit[0]).endswith("/" + slug) and hit_v4 == []
    grep = [ln for ln in src.splitlines() if "DATA_SLUG" in ln or "manifest.json" in ln or "_train.jsonl" in ln]
    out["kernel_py_lines_naming_the_data_path"] = [ln[:200] for ln in grep]
    files_env = {k: v for k, v in WANT_ENV.items()}
    with tempfile.TemporaryDirectory() as td:
        trainer = load_trainer(files, files_env, Path(td))
        variant = trainer.CONFIGS[0]["variant"]
        v = man["variants"][variant]
        out["trainer_variant"] = variant
        out["variant_files_present"] = (ds / v["train"]).is_file() and (ds / v["valid"]).is_file() and v["train"] == "think8k_train.jsonl" and v["valid"] == "think8k_valid.jsonl"
        out["dataset_folder_files"] = sorted(p.name for p in ds.iterdir())
        # 5. exact plan ----------------------------------------------------------------------------------------------------------
        p5 = plan_for(trainer, ds)
        p4 = plan_for(trainer, V4_DS)
    out["plan_v5"], out["plan_v4_recomputed"] = p5, p4
    m4 = json.loads(V4_METRICS.read_text())
    out["plan_function_reproduces_v4_run"] = (p4["steps"] == m4["plan"]["steps"] and p4["steps_per_epoch"] == m4["plan"]["steps_per_epoch"]
                                              and [(c["name"], c["step"], c["windows"]) for c in p4["checkpoints"]] + [("ckpt_final", p4["steps"], p4["windows_trained"])]
                                              == [(c["name"], c["step"], c["windows"]) for c in m4["checkpoints"] if c["name"] != "ckpt_00000_base"])

    # 6. time ---------------------------------------------------------------------------------------------------------------------
    S = m4["steps"]["step_s"]
    t_step = sorted(S)[len(S) // 2]                              # median, 2.803 s: every window is padded to the one 8,192 bucket
    ck = [c["s"] for c in m4["checkpoints"] if c["name"] != "ckpt_00000_base"]
    ck_mean = sum(ck) / len(ck)
    base_val = next(c["s"] for c in m4["checkpoints"] if c["name"] == "ckpt_00000_base")
    pre_v4 = m4["elapsed_s"] - sum(S) - sum(c["s"] for c in m4["checkpoints"])      # launcher guard + install + load + LoRA + probe + data (everything before step 1)
    tok_extra = m4["data"]["s"] * (p5["train_tokens"] / m4["data"]["train_tokens"] - 1)
    steps5, n_ck5 = p5["steps"], len(p5["checkpoints"]) + 1
    total5 = pre_v4 + tok_extra + base_val + steps5 * t_step + n_ck5 * ck_mean
    guard_s, reserve = GUARD_H * 3600, float(trainer.RESERVE_S)
    stop_at = guard_s - reserve
    break_even = (stop_at - (total5 - steps5 * t_step)) / steps5
    # horizon rule of train.update_horizon replayed at step 300 (CKPT_EST_S first guess) and at every later checkpoint (measured ckpt cost)
    hz, worst = [], None
    pts = [(300, trainer.CKPT_EST_S, 0)] + [(c["step"], ck_mean, i + 1) for i, c in enumerate(p5["checkpoints"])]
    for step, ckc, nck in pts:
        elapsed = pre_v4 + tok_extra + base_val + step * t_step + nck * ck_mean
        left = stop_at - elapsed
        fit = int(0.97 * left / (t_step + trainer.T.BATCH * ckc / trainer.EVERY))
        new = min(steps5, step + max(fit, 0))
        hz.append({"step": step, "left_h": round(left / 3600, 2), "fit_steps": fit, "horizon": new})
        worst = new if worst is None else min(worst, new)
    adapter_bytes = m4["checkpoints"][-1]["bytes"]
    params = m4["lora"]["lora_params"]
    resume = 3 * params * 4                                                   # fp32 LoRA + Adam mu + nu (state.npz, overwritten at every checkpoint)
    out["time"] = {"basis": "analysis/lora_v4_train/metrics.json (kernel, config and 8,192 bucket identical in v5)", "t_step_s": t_step, "v4_steps": len(S), "v4_elapsed_s": round(m4["elapsed_s"], 1),
                   "pre_train_overhead_s": round(pre_v4, 1), "tokenize_extra_s": round(tok_extra, 1), "base_val_s": round(base_val, 1), "ckpt_mean_s": round(ck_mean, 1), "v4_ckpt_s": [round(x, 1) for x in ck],
                   "v5_steps": steps5, "v5_adapter_checkpoints": n_ck5, "v5_steps_s": round(steps5 * t_step), "v5_ckpt_s": round(n_ck5 * ck_mean),
                   "v5_total_s": round(total5), "v5_total_h": round(total5 / 3600, 2), "guard_h": GUARD_H, "stop_at_h": round(stop_at / 3600, 3), "margin_h": round((stop_at - total5) / 3600, 2),
                   "break_even_s_per_step": round(break_even, 2), "break_even_vs_v4_step": round(break_even / t_step, 2), "d1_estimate_h": 6.19, "ok": total5 <= stop_at,
                   "horizon_replay": hz, "horizon_never_cuts_plan": worst == steps5, "session_timeout_s": meta["session_timeout_seconds"], "session_minus_guard_s": meta["session_timeout_seconds"] - int(guard_s)}
    out["output_size"] = {"adapter_bytes_each": adapter_bytes, "lora_params": params,
                          "v4": {"adapters": 3, "adapters_bytes": 3 * adapter_bytes, "resume_bytes": resume, "total_bytes": 3 * adapter_bytes + resume},
                          "v5": {"adapters": n_ck5, "adapters_bytes": n_ck5 * adapter_bytes, "resume_bytes": resume, "total_bytes": n_ck5 * adapter_bytes + resume},
                          "note": "+ train_out/{metrics.json, inner.log, launcher.json, pip_list.txt} (v4: metrics 122,507 B, inner.log 66,114 B; v5 about 5x, < 1 MB)"}
    out["ok"] = (out["files_same_names"] and out["kernel_py_only_intended"] and out["metadata_only_intended"] and out["metadata_kept_ok"] and out["only_guard_line_differs_from_fresh_vendor"]
                 and out["metadata_equals_fresh_vendor_metadata"] and out["check_vendor"]["rc"] == 0 and out["embedded_files_same_as_v4"] and out["slug_matches_dataset_id_and_metadata"] and out["glob_ok"]
                 and out["variant_files_present"] and out["plan_function_reproduces_v4_run"] and p5["hash_mismatches"] == [] and p5["valid_rows_match_random0_rule"]
                 and out["time"]["ok"] and out["time"]["horizon_never_cuts_plan"])
    return out


if __name__ == "__main__":
    res = check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kernels" / "lora_v5_tpu_train", Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "lora_v5_ds")
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)
