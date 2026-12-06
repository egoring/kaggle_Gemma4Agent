"""build_zip.py <bundle_dir> <out.zip> : deterministic zip identical to Black Cat package() (cell 7)."""
import sys, zipfile, hashlib
from pathlib import Path
d, out = Path(sys.argv[1]), Path(sys.argv[2])
files = {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}
with zipfile.ZipFile(out, "w") as z:
    for name, data in sorted(files.items()):
        i = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        i.compress_type = zipfile.ZIP_DEFLATED
        i.create_system = 3
        i.external_attr = 0o644 << 16
        z.writestr(i, data)
b = out.read_bytes()
print(out, len(b), "bytes", "sha256", hashlib.sha256(b).hexdigest(), "md5", hashlib.md5(b).hexdigest())
