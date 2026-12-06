"""v10_temp10 vs probe bundles B1/B2: file table + unified diff of the files that differ (design checklist item 1: "v10 대비 diff를 표로").
usage (repo root): .venv_h0211/bin/python analysis/lora_v6b/bundle_diff.py   -> results/lora_v6b/bundle_diff.txt"""
import difflib
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V10 = ROOT / "submissions" / "v10_temp10"
B = ROOT / "analysis" / "lora_v6b" / "probe_bundles"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()[:12]  # noqa: E731

out = ["probe bundles vs submissions/v10_temp10  (probe bundles are NOT under submissions/)", ""]
for f in ("B1", "B2"):
    d = B / f
    files = sorted({p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()} | {p.relative_to(V10).as_posix() for p in V10.rglob("*") if p.is_file()})
    out.append(f"== {f}")
    out.append(f"{'file':52} {'v10':>16} {f:>16}  status")
    for rel in files:
        a, b = V10 / rel, d / rel
        sa = f"{a.stat().st_size}B {sha(a)[:6]}" if a.exists() else "-"
        sb = f"{b.stat().st_size}B {sha(b)[:6]}" if b.exists() else "-"
        st = "same (byte-identical)" if a.exists() and b.exists() and a.read_bytes() == b.read_bytes() else ("NEW" if not a.exists() else ("REMOVED" if not b.exists() else "CHANGED"))
        out.append(f"{rel:52} {sa:>16} {sb:>16}  {st}")
    out.append("")
    for rel in files:
        a, b = V10 / rel, d / rel
        if a.exists() and b.exists() and a.read_bytes() != b.read_bytes() and rel.endswith((".yaml", ".md")):
            out += list(difflib.unified_diff(a.read_text().splitlines(), b.read_text().splitlines(), f"v10/{rel}", f"{f}/{rel}", lineterm="", n=1))
            out.append("")
    out.append("-- NEW yaml files (full text) --")
    for rel in files:
        if not (V10 / rel).exists() and rel.endswith(".yaml"):
            out += [f"# {f}/{rel}", (d / rel).read_text()]
    out.append("")
out.append("== B1 vs B2 (the only differences between the two forms)")
for rel in sorted({p.relative_to(B / "B1").as_posix() for p in (B / "B1").rglob("*") if p.is_file()} | {p.relative_to(B / "B2").as_posix() for p in (B / "B2").rglob("*") if p.is_file()}):
    a, b = B / "B1" / rel, B / "B2" / rel
    if not (a.exists() and b.exists()):
        out.append(f"only in {'B1' if a.exists() else 'B2'}: {rel}")
    elif a.read_bytes() != b.read_bytes():
        out += list(difflib.unified_diff(a.read_text().splitlines(), b.read_text().splitlines(), f"B1/{rel}", f"B2/{rel}", lineterm="", n=0))
txt = "\n".join(out) + "\n"
(ROOT / "results" / "lora_v6b" / "bundle_diff.txt").write_text(txt)
print(txt)
