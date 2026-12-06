#!/usr/bin/env python3
"""check_tpu_kernel.py — LoRA v4 TPU kernel check (C12): vendor identical, only the guard line differs from a fresh vendor build, settings, time estimate.

  python3 src/lora_v4/check_tpu_kernel.py [KERNEL_DIR]      (stdlib + vendored build_kernel; exit 0 only if every check passes)
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "examples" / "tpu"))
import build_kernel as BK  # noqa: E402

WANT_ENV = {"C2_CONFIGS": "d:q,o,down@30-59@8k", "SMOKE_RANK": "32", "SMOKE_ALPHA": "32", "C2_LR": "2e-4", "C2_SWEEP": "off", "C2_EPOCHS": "2", "SMOKE_EXPECT_DEVICES": "8"}
KERNEL_ID, DATASET = "weense/gemma4-lora-v4-tpu-train", "weense/gemma4-lora-v4-data"
GUARD_H = 3.0
SEC_PER_WINDOW = 2.80        # v3 smoke measurement: 2 windows per step
LOAD_H, TAIL_H = 0.5, 0.25


def estimate_hours(train_windows: int, epochs: int = 2) -> float:
    return train_windows * epochs / 2 * SEC_PER_WINDOW / 3600 + LOAD_H + TAIL_H


def check(kdir: Path, train_windows: int | None = None) -> dict:
    src = (kdir / "kernel.py").read_text()
    meta = json.loads((kdir / "kernel-metadata.json").read_text())
    out: dict = {"kernel_py_sha256": hashlib.sha256(src.encode()).hexdigest()}
    # vendor files unchanged
    r = subprocess.run([sys.executable, str(ROOT / "src" / "lora_v3" / "check_vendor.py"), "--list"], capture_output=True, text=True)
    out["check_vendor"] = {"rc": r.returncode, "stdout": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""}
    # fresh vendor build with the same arguments, then diff
    with tempfile.TemporaryDirectory() as td:
        BK.build(td, KERNEL_ID, DATASET, env=dict(WANT_ENV), session_timeout_s=int(GUARD_H * 3600 + 600))
        fresh = (Path(td) / "kernel.py").read_text()
    diff = [ln for ln in difflib.unified_diff(fresh.splitlines(), src.splitlines(), lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    out["diff_vs_fresh_vendor_build_lines"] = [ln[:160] for ln in diff]
    out["only_guard_line_differs"] = (len(diff) == 2 and diff[0].startswith("-") and diff[1].startswith("+")
                                      and diff[0][1:].replace("8.5 * 3600", f"{GUARD_H} * 3600") == diff[1][1:])
    m = re.search(r"^GUARD_S = float\(os\.environ\.get\(\"SMOKE_LAUNCHER_GUARD_S\", ([\d.]+) \* 3600\)\)", src, re.M)
    out["guard_hours"] = float(m.group(1)) if m else None
    env = ast.literal_eval(re.search(r"^EXTRA_ENV = (\{.*?\})\s+# noqa", src, re.M).group(1))
    out["extra_env"] = env
    out["data_slug"] = ast.literal_eval(re.search(r"^DATA_SLUG = ('.*?')\s", src, re.M).group(1))
    out["env_ok"] = env == WANT_ENV
    out["metadata"] = meta
    out["metadata_ok"] = (meta["id"] == KERNEL_ID and meta["dataset_sources"] == [DATASET] and meta["is_private"] is True and meta["enable_tpu"] is True and meta["machine_shape"] == "TpuV5E8"
                          and meta["session_timeout_seconds"] == GUARD_H * 3600 + 600 and meta["enable_gpu"] is False)
    if train_windows is None:
        train_windows = sum(1 for _ in open(ROOT / "data/lora_v4_tpu_ds/think8k_train.jsonl"))
    est = estimate_hours(train_windows, int(env["C2_EPOCHS"]))
    out["time_estimate"] = {"train_windows": train_windows, "epochs": int(env["C2_EPOCHS"]), "sec_per_window": SEC_PER_WINDOW, "load_h": LOAD_H, "tail_h": TAIL_H, "hours": round(est, 3),
                            "guard_hours": GUARD_H, "ok": est <= GUARD_H}
    out["ok"] = (out["check_vendor"]["rc"] == 0 and out["only_guard_line_differs"] and out["guard_hours"] == GUARD_H and out["env_ok"] and out["metadata_ok"] and out["time_estimate"]["ok"])
    return out


if __name__ == "__main__":
    res = check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "kernels" / "lora_v4_tpu_train")
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)
