"""C1 for the LoRA v6-B probe bundles (card t_8f650b51; design.md "판정" table: C1 compile).

Runs, per bundle B1/B2:
  1. src/check_bundle_h0211.py <bundle>      (official validate_directory + compile_submission + size/ext + (e) enable_thinking assert)
  2. analysis/l1_probe/check_tree.py <bundle> (same (a)-(e1) + (e2) enable_thinking assert on EVERY LlmAgent leaf; made because (1) asserts on root.model)
  3. structure checks of the compiled tree (compiled the way swegemma agent_runner does, incl. adapter_resolver_fn)
Pre-registered reading of C1 (fixed before any run):
  * C1 literal  = check_bundle_h0211.py exit code 0 for both bundles (design wording).
  * C1 official = (a) validate_directory, (b) compile_submission, (c) size, (d) extensions, (e1) declared tools from check_bundle_h0211
                  + check_tree.py exit 0 (per-leaf (e2)) + structure checks. check_bundle_h0211's own final (e) block reads `agent.model` of the root,
                  which a SequentialAgent root does not have (docs/l1_harness_check.md Q8) -> if (1) fails ONLY there, literal is reported as FAIL(script
                  limitation) and the official reading as PASS; both are printed, the reviewer decides which one counts.
usage: .venv_h0211/bin/python analysis/lora_v6b/c1_check.py [out.txt]
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

from common import BASE, BUNDLES, ROOT, compile_like_harness

import build_probe_bundles as BB

PY = str(ROOT / ".venv_h0211/bin/python")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=300)
    return r.returncode, (r.stdout + r.stderr)


def line_status(out: str, tag: str):
    for ln in out.splitlines():
        if ln.startswith(tag):
            return ln.strip()
    return None


def structure(form: str, bundle: Path):
    """returns list of (name, ok, detail)"""
    res = []
    agent, manifest = compile_like_harness(bundle)
    res.append(("root is SequentialAgent", type(agent).__name__ == "SequentialAgent", type(agent).__name__))
    subs = {a.name: a for a in agent.sub_agents}
    res.append(("sub_agents order explore,patch", [a.name for a in agent.sub_agents] == ["explore", "patch"], [a.name for a in agent.sub_agents]))
    ex, pa = subs["explore"], subs["patch"]
    tn = lambda a: [getattr(t, "name", None) or getattr(t, "__name__", str(t)) for t in a.tools]  # noqa: E731
    res.append(("explore tools == design list", tn(ex) == BB.EXPLORE_TOOLS, tn(ex)))
    res.append(("explore has NO edit_file/write_file/submit_patch", not ({"edit_file", "write_file", "submit_patch"} & set(tn(ex))), tn(ex)))
    res.append(("patch tools == v10 list", tn(pa) == BB.PATCH_TOOLS, tn(pa)))
    res.append(("explore model = base (no adapter)", getattr(ex.model, "model", ex.model) == f"openai/{BASE}", getattr(ex.model, "model", ex.model)))
    res.append(("patch model = adapter main_lora", getattr(pa.model, "model", pa.model) == "openai/main_lora", getattr(pa.model, "model", pa.model)))
    res.append(("adapter manifest = {main_lora}", sorted(manifest.adapters) == ["main_lora"], sorted(manifest.adapters)))
    inc_want = "default" if form == "B1" else "none"
    res.append((f"patch.include_contents == {inc_want}", str(pa.include_contents) == inc_want, str(pa.include_contents)))
    res.append(("explore.include_contents == default", str(ex.include_contents) == "default", str(ex.include_contents)))
    key_want = None if form == "B1" else "repair_plan"
    res.append((f"explore.output_key == {key_want}", ex.output_key == key_want, ex.output_key))
    res.append(("patch.output_key is None", pa.output_key is None, pa.output_key))
    sysmd = (BB.V10 / "prompts/system.md").read_text()
    res.append(("explore.instruction == system.md + paragraph", ex.instruction == (bundle / "prompts/explore.md").read_text()
                and ex.instruction.startswith(sysmd) and ex.instruction.rstrip().endswith(BB.EXPLORE_PARAGRAPH), len(ex.instruction)))
    if form == "B1":
        res.append(("patch.instruction == v10 system.md", pa.instruction == sysmd, len(pa.instruction)))
    else:
        res.append(("patch.instruction == system.md + tail({repair_plan})", pa.instruction == sysmd + BB.B2_TAIL, len(pa.instruction)))
    for f in ("eval_config.yaml", "configs/sampling.yaml", "prompts/system.md"):
        res.append((f"{f} byte-identical to v10", sha(bundle / f) == sha(BB.V10 / f), sha(bundle / f)[:12]))
    res.append(("adapter weights sha pinned", sha(bundle / "adapters/main_lora/adapter_model.safetensors") == BB.ADAPTER_SHA, BB.ADAPTER_SHA[:8]))
    res.append(("adapter config sha pinned", sha(bundle / "adapters/main_lora/adapter_config.json") == BB.ADAPTER_CFG_SHA, BB.ADAPTER_CFG_SHA[:8]))
    return res


def main(out_path):
    lines, summary = [], {}
    for form in ("B1", "B2"):
        b = BUNDLES / form
        lines.append(f"################ {form}: {b.relative_to(ROOT)}")
        rc1, o1 = run([PY, "src/check_bundle_h0211.py", str(b)])
        lines += [f"--- check_bundle_h0211.py rc={rc1}", o1.rstrip()]
        rc2, o2 = run([PY, "analysis/l1_probe/check_tree.py", str(b)])
        lines += [f"--- check_tree.py rc={rc2}", o2.rstrip()]
        st = structure(form, b)
        lines.append("--- structure checks (compiled like agent_runner: adapter_resolver_fn)")
        for name, ok, det in st:
            lines.append(f"  [{'PASS' if ok else 'FAIL'}] {name}  ({det})")
        a_ok = "PASS" in (line_status(o1, "(a) validate_directory") or "")
        b_ok = "PASS" in (line_status(o1, "(b) compile_submission") or "")
        c_ok = "PASS" in (line_status(o1, "(c)") or "")
        d_ok = (line_status(o1, "(d)") or "").endswith(": 0")
        e1_ok = bool(re.search(r"\(e1\) _extract_declared_tools: \[", o1))
        e_ok = "PASS" in (line_status(o1, "(e) enable_thinking assert") or "")
        only_e = (rc1 != 0) and a_ok and b_ok and c_ok and d_ok and e1_ok and not e_ok and ("AttributeError" in o1)
        tree_ok = rc2 == 0
        struct_ok = all(ok for _, ok, _ in st)
        literal = rc1 == 0
        official = a_ok and b_ok and c_ok and d_ok and e1_ok and tree_ok and struct_ok
        summary[form] = dict(literal=literal, official=official, only_e=only_e, a=a_ok, b=b_ok, c=c_ok, d=d_ok, e1=e1_ok, e=e_ok,
                             tree=tree_ok, struct=struct_ok, rc1=rc1, rc2=rc2)
        lines.append(f"==> {form}: (a) validate={a_ok} (b) compile={b_ok} (c) size={c_ok} (d) ext={d_ok} (e1) declared tools={e1_ok} | "
                     f"check_bundle_h0211 rc={rc1} (failed only at its root-model (e) block: {only_e}) | check_tree rc={rc2} | "
                     f"structure {sum(ok for _, ok, _ in st)}/{len(st)}")
        lines.append(f"==> C1[{form}] literal(check_bundle_h0211 rc==0) = {'PASS' if literal else 'FAIL'}; "
                     f"official(validate+compile+size+ext+e1+per-leaf e2+structure) = {'PASS' if official else 'FAIL'}")
        lines.append("")
    lines.append("C1 SUMMARY " + "  ".join(f"{f}: literal={'PASS' if s['literal'] else 'FAIL'} official={'PASS' if s['official'] else 'FAIL'}"
                                           for f, s in summary.items()))
    txt = "\n".join(lines) + "\n"
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(txt)
    print(txt)
    return 0 if all(s["official"] for s in summary.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "results/lora_v6b/c1.txt")))
