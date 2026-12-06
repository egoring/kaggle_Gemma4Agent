#!/usr/bin/env python3
"""check_vendor.py — vendored gemma4-swe-kit files vs the upstream commit (kanban t_b082510f). Exit 0 only if every vendored file is byte-identical.

  python3 src/lora_v3/check_vendor.py [--upstream PATH_TO_CLONE]      # clone of https://github.com/damsolanke/gemma4-swe-kit (needs commit a9270ed)
  python3 src/lora_v3/check_vendor.py --list                          # only verify against vendor/gemma4_swe_kit_tpu/UPSTREAM.sha256 (offline)

vendor/gemma4_swe_kit_tpu/UPSTREAM.sha256 holds `sha256  path-relative-to-vendor-dir` for every vendored file as read from the upstream commit.
"""
import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / "vendor" / "gemma4_swe_kit_tpu"
COMMIT = "a9270ed02964c0b42ef420fa1afec9bb03da7362"
# vendored path (relative to VENDOR) -> upstream path
FILES = {
    "LICENSE": "LICENSE", "NOTICE": "NOTICE",
    **{f"examples/tpu/{n}": f"examples/tpu/{n}" for n in ("README.md", "build_kernel.py", "launcher_template.py", "prep_data.py", "requirements.in", "requirements.lock.txt", "train.py", "train_lib.py")},
    **{f"src/gemma4_swe_kit/{n}": f"src/gemma4_swe_kit/{n}" for n in ("__init__.py", "assets.py", "chat.py", "toolcalls.py", "distill/__init__.py", "distill/curate.py", "distill/render.py",
                                                                      "lora/__init__.py", "lora/check_peft.py")},
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    bad = []
    on_disk = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file() and p.name not in ("UPSTREAM.sha256", "UPSTREAM.md") and "__pycache__" not in p.parts}
    extra, missing = sorted(on_disk - set(FILES)), sorted(set(FILES) - on_disk)
    if extra or missing:
        bad.append(f"file set differs: extra={extra} missing={missing}")
    pinned = {}
    pf = VENDOR / "UPSTREAM.sha256"
    if pf.exists():
        for ln in pf.read_text().splitlines():
            h, _, p = ln.partition("  ")
            pinned[p] = h
    for rel in sorted(set(FILES) & on_disk):
        got = sha((VENDOR / rel).read_bytes())
        if a.upstream and not a.list:
            r = subprocess.run(["git", "-C", a.upstream, "show", f"{COMMIT}:{FILES[rel]}"], capture_output=True)
            if r.returncode != 0:
                bad.append(f"{rel}: not in upstream commit")
                continue
            if sha(r.stdout) != got:
                bad.append(f"{rel}: differs from upstream {COMMIT[:7]}")
        elif pinned.get(rel) != got:
            bad.append(f"{rel}: sha {got[:12]} != pinned {str(pinned.get(rel))[:12]}")
    print(f"{len(on_disk)} vendored files, {len(bad)} differences" + (" vs upstream " + COMMIT[:7] if a.upstream and not a.list else " vs UPSTREAM.sha256"))
    for b in bad:
        print("  DIFF", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
