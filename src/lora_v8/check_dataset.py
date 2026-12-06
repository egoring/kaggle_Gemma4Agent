#!/usr/bin/env python3
"""check_dataset.py — LoRA v8 dataset folder check (D1 manifest): recompute the manifest hashes the way the TPU trainer does (vendored train_lib.tokenize_windows).
Same checks as src/lora_v5/check_dataset.py (copied; v3-v5 code untouched), default folder data/lora_v8_ds.

  .venv_h0211/bin/python src/lora_v8/check_dataset.py [DATASET_DIR]
Exit 0 only if file sha/line counts, the valid-row rule (random.Random(0) shuffle, first 64), the first-64 train and valid token/mask hashes and the tokenizer sha all match manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "examples" / "tpu"))
import train_lib as TL  # noqa: E402  (numpy only)
from tokenizers import Tokenizer  # noqa: E402

TOK = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def check(ds: Path, variant: str = "think8k") -> dict:
    man = json.loads((ds / "manifest.json").read_text())
    v = man["variants"][variant]
    tok = Tokenizer.from_file(str(TOK))
    out: dict = {"tokenizer_sha_ok": sha(TOK.read_bytes()) == man["tokenizer_json_sha256"]}
    cr = man.get("checkpoint_rule") or {}
    out["checkpoint_rule_in_manifest_final_first"] = cr.get("rule") == "final_first" and cr.get("limit_native_valid_loss") == 0.2398      # v7 design change 3
    files_ok = True
    for split in ("train", "valid"):
        raw = (ds / v["files"][split]["name"]).read_bytes()
        files_ok &= sha(raw) == v["files"][split]["sha256"] and raw.count(b"\n") == v["files"][split]["lines"]
    out["files_sha_and_lines_ok"] = files_ok
    tw = TL.tokenize_windows(ds / v["train"], tok)
    vw = TL.tokenize_windows(ds / v["valid"], tok)
    idx = list(range(len(vw)))
    random.Random(0).shuffle(idx)
    out["valid_rows_rule_ok"] = idx[:len(v["valid_rows"])] == v["valid_rows"]
    tr_ok = all(sha(t.tobytes()) == r["tokens_sha256"] and sha(m.tobytes()) == r["mask_sha256"] for (t, m), r in zip(tw[:64], v["check_train_first64"])) and len(v["check_train_first64"]) == min(64, len(tw))
    va_ok = all(sha(vw[r["row"]][0].tobytes()) == r["tokens_sha256"] and sha(vw[r["row"]][1].tobytes()) == r["mask_sha256"] for r in v["check_valid"]) and len(v["check_valid"]) == len(v["valid_rows"])
    out.update({"train_first64_hash_ok": tr_ok, "valid_hash_ok": va_ok, "n_train": len(tw), "n_valid": len(vw), "valid_rows": len(v["valid_rows"]),
                "train_tokens": int(sum(len(t) for t, _ in tw)), "train_loss1_tokens": int(sum(int(m[1:].sum()) for _, m in tw)), "valid_loss1_tokens": int(sum(int(m[1:].sum()) for _, m in vw)),
                "train_max_len": int(max(len(t) for t, _ in tw)), "manifest_train_tokens": v["train_tokens"], "manifest_train_max_len": v["train_max_len"]})
    out["ok"] = all(out[k] for k in ("tokenizer_sha_ok", "checkpoint_rule_in_manifest_final_first", "files_sha_and_lines_ok", "valid_rows_rule_ok", "train_first64_hash_ok", "valid_hash_ok")) and out["train_tokens"] == v["train_tokens"]
    out["sha256"] = {"train": v["files"]["train"]["sha256"], "valid": v["files"]["valid"]["sha256"], "manifest": sha((ds / "manifest.json").read_bytes())}
    return out


if __name__ == "__main__":
    res = check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "lora_v8_ds")
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)
