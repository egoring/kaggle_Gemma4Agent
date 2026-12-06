"""Dump notebook cells (code+markdown+text outputs) to <nb>.txt for grepping."""
import json, glob, os
for nb in glob.glob("external_notebooks/*/*.ipynb"):
    j = json.load(open(nb))
    out = []
    for i, c in enumerate(j.get("cells", [])):
        out.append(f"\n##### CELL {i} [{c['cell_type']}]\n" + "".join(c["source"]))
        for o in c.get("outputs", []) or []:
            t = o.get("text") or (o.get("data", {}).get("text/plain")) or []
            if t:
                out.append(f"--- output of cell {i} ---\n" + "".join(t))
    open(nb[:-6] + ".txt", "w").write("\n".join(out))
print("ok")
