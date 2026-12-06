"""Extract ANCHOR / CHALLENGER from the Black Cat notebook (cell 5 code), write ANCHOR files to
external_notebooks/bundles/blackcat_anchor_v10/ and build deterministic zip via the notebook's own package() (cell 7).
Does NOT eval arbitrary notebook code beyond the two dict literals + package()."""
import ast, json, hashlib, sys, zipfile, io
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
nb = json.load(open(ROOT / "external_notebooks/lucifer19__black-cat-swe-agent-pack-instinct/black-cat-swe-agent-pack-instinct.ipynb"))
cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
src = {}
for c in nb["cells"]:
    s = "".join(c["source"])
    if c["cell_type"] == "code" and "ANCHOR = " in s and "ANCHOR_SHA256" in s:
        src["c5"] = s
    if c["cell_type"] == "code" and "def package" in s:
        src["c7"] = s
tree = ast.parse(src["c5"])
vals = {}
for n in tree.body:
    if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("ANCHOR", "CHALLENGER", "ANCHOR_SHA256", "FALLBACK"):
        vals[n.targets[0].id] = ast.literal_eval(n.value)
ANCHOR = vals["ANCHOR"]
print("ANCHOR files:", sorted(ANCHOR), "expected sha:", vals["ANCHOR_SHA256"])
out = ROOT / "external_notebooks/bundles/blackcat_anchor_v10"
for k, v in ANCHOR.items():
    p = out / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(v, encoding="utf-8")
json.dump({k: hashlib.sha256(v.encode()).hexdigest() for k, v in ANCHOR.items()}, open(ROOT / "analysis/anchor_file_sha256.json", "w"), indent=1)
# show package() source verbatim
i = src["c7"].index("def package")
print(src["c7"][i:i + 1500])
