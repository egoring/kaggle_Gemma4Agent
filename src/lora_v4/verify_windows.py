#!/usr/bin/env python3
"""verify_windows.py — independent C5'/C7 check of the LoRA v4 windows with the vendored trainer tokenizer (train_lib.tokenize_windows), R10/R11.

  .venv_h0211/bin/python src/lora_v4/verify_windows.py [--r1-dir DIR_WITH_r1_render_8192]

Checks (all counted, exit 0 only if every one holds):
  * loss-1 tokens = completion tokens + 3 x (k>0 windows); loss-1 is one contiguous tail run
  * the token right before the first loss-1 token is `<tool_response|>` (k>0) / the `<|turn>model\\n` tail (k=0)
  * the last token is `<|tool_response>` (call turn) or `<turn|>` (last turn)
  * with --r1-dir (the 702f83d build): same (instance, turn) set minus the skipped one-unit windows, identical token ids, mask differs at exactly 3 positions in every k>0 window
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor" / "gemma4_swe_kit_tpu" / "examples" / "tpu"))
import train_lib as TL  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

TOK = ROOT / "data" / "lora_p1" / "tok" / "serve_w4a16_ct" / "tokenizer.json"


def load(path: Path):
    return [json.loads(l) for l in open(path)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", type=Path, default=ROOT / "data" / "lora_v4_build" / "render_8192")
    ap.add_argument("--r1-dir", type=Path, default=None)
    a = ap.parse_args(argv)
    tok = Tokenizer.from_file(str(TOK))
    id_trc, id_tr, id_te = (tok.token_to_id(t) for t in ("<tool_response|>", "<|tool_response>", "<turn|>"))
    head0 = tok.encode("<|turn>model\n", add_special_tokens=False).ids
    out: Counter = Counter()
    r1 = {}
    if a.r1_dir:
        for split in ("train", "valid"):
            rows, tw = load(a.r1_dir / f"{split}.jsonl"), TL.tokenize_windows(a.r1_dir / f"{split}.jsonl", tok)
            r1.update({(r["instance_id"], r["turn"]): w for r, w in zip(rows, tw)})
    seen = set()
    for split in ("train", "valid"):
        rows, tw = load(a.render / f"{split}.jsonl"), TL.tokenize_windows(a.render / f"{split}.jsonl", tok)
        for r, (t, m) in zip(rows, tw):
            k, key = r["turn"], (r["instance_id"], r["turn"])
            seen.add(key)
            out["windows"] += 1
            f = np.flatnonzero(m)
            first = int(f[0])
            contiguous = bool(np.all(m[first:] == 1))
            # position 0 never contributes to the loss (make_batch drops m[0]); first loss token must be > 0
            out["loss1_contiguous_tail"] += contiguous
            n_loss = int(m[1:].sum())
            comp_n = len(tok.encode(r["segments"][-1][0], add_special_tokens=False).ids)
            n_head = len(tok.encode(r["segments"][-2][0], add_special_tokens=False).ids) if k > 0 else 0
            out["loss1_eq_comp_plus_3_if_k_gt0"] += n_loss == comp_n + (3 if k > 0 else 0)
            out["loss_extra_tokens"] += n_loss - comp_n
            out["k_gt0"] += k > 0
            if k > 0:
                out["first_loss_prev_is_tool_response_close"] += int(t[first - 1]) == id_trc
                out["loss1_segments_2"] += [fl for _, fl in r["segments"]] == [0, 0, 1, 1] and n_head == 3
            else:
                out["first_loss_prev_is_model_head"] += t[first - len(head0):first].tolist() == head0
                out["loss1_segments_1"] += [fl for _, fl in r["segments"]] == [0, 0, 1]
            last = int(t[-1])
            out["last_token_ok"] += last in (id_tr, id_te)
            out["last_is_tool_response"] += last == id_tr
            out["last_is_turn_end"] += last == id_te
            if r1:
                o = r1.get(key)
                if o is None:
                    out["not_in_r1"] += 1
                    continue
                ot, om = o
                out["r1_tokens_identical"] += bool(len(ot) == len(t) and np.all(ot == t))
                if k > 0:
                    diff = int(np.sum(om != m)) if len(om) == len(m) else -1
                    out["r1_k_gt0_mask_diff_exactly_3"] += diff == 3
                    # the 3 differing positions are the 3 gen-head tokens (before the completion)
                    out["r1_k_gt0_diff_positions_are_gen_head"] += bool(diff == 3 and np.all(m[np.flatnonzero(om != m)] == 1) and np.all(om[np.flatnonzero(om != m)] == 0))
                else:
                    out["r1_k0_mask_identical"] += bool(len(om) == len(m) and np.all(om == m))
    if r1:
        out["r1_windows"] = len(r1)
        out["r1_windows_dropped_now"] = len(set(r1) - seen)
        out["r1_dropped_are_k_gt0"] = sum(1 for k in set(r1) - seen if k[1] > 0)
    res = dict(out)
    print(json.dumps(res, indent=1, sort_keys=True))
    n, kg = res["windows"], res["k_gt0"]
    ok = (res["loss1_contiguous_tail"] == n and res["loss1_eq_comp_plus_3_if_k_gt0"] == n and res["last_token_ok"] == n and res["loss_extra_tokens"] == 3 * kg
          and res.get("first_loss_prev_is_tool_response_close", 0) == kg and res.get("first_loss_prev_is_model_head", 0) == n - kg
          and res.get("loss1_segments_2", 0) == kg and res.get("loss1_segments_1", 0) == n - kg)
    if r1:
        ok = ok and res.get("not_in_r1", 0) == 0 and res["r1_tokens_identical"] == n and res.get("r1_k_gt0_mask_diff_exactly_3", 0) == kg \
            and res.get("r1_k_gt0_diff_positions_are_gen_head", 0) == kg and res.get("r1_k0_mask_identical", 0) == n - kg
    print("ALL OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
