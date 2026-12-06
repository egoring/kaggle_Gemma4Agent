#!/usr/bin/env python3
"""dump_trained_steps.py — the (trajectory, step number) list of the trained teacher steps of a build, produced by ANY kit_build.py (v6 or v7): LoRA v7 D1^7-1 (kanban t_1a5485f5).

  .venv_h0211/bin/python src/lora_v7/dump_trained_steps.py src/lora_v6 analysis/lora_v7/trained_steps_v6.tsv

Imports `kit_build` from the given folder (read-only; nothing in v3..v6 is changed), re-renders the 593 teacher episodes with that file's own `render_episode` (the same job list as its main()),
and writes `uid<TAB>k` for every step with category `trained` that sits in exactly one window. Sorted by (uid, k) as the build writes them. CPU only (~3 min).
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

MOD_DIR = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
if MOD_DIR is not None:
    sys.path.insert(0, str(MOD_DIR))
import kit_build as K  # noqa: E402  (v6's or v7's, by the folder given; the worker processes inherit sys.path)


def main() -> int:
    out = Path(sys.argv[2])
    recs = {r["instance"]: r for r in map(json.loads, open(K.RESTORED, encoding="utf-8"))}
    cands, _ = K.RT.candidate_ids()
    cands = sorted(cands)
    kit_rows = K.RT.load_kit_rows(set(cands))
    patches = K.load_model_patches({recs[i]["id"] for i in cands})
    jobs = []
    for inst in cands:
        c = K.conv_from_b(kit_rows[inst])
        c["model_patch"] = patches[recs[inst]["id"]]
        jobs.append((c, recs[inst]["steps"], recs[inst]["root"]))
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2), initializer=K._init_worker) as ex:
        results = list(ex.map(K._render_job, jobs, chunksize=2))
    bad = [r for r in results if "error" in r]
    assert not bad, bad[:3]
    ok = sorted(results, key=lambda r: r["uid"])
    out.write_text("".join(f"{r['uid']}\t{s['k']}\n" for r in ok for s in r["steps"] if s["cat"] == K.CAT_TRAINED and s["on_windows"] == 1), encoding="utf-8")
    print(f"{MOD_DIR}: {len(ok)} episodes, {sum(1 for r in ok for s in r['steps'] if s['cat'] == K.CAT_TRAINED and s['on_windows'] == 1)} trained steps -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
