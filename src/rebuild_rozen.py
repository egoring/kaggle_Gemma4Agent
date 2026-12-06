"""Rebuild romanrozen's bundle from the pulled notebook's own code (CFG cell + prompt-builder cell + bundle-writer logic),
with defaults (all 9 verified tools, model alias = sample/fallback, !include style, analyzer+coder), write to
external_notebooks/bundles/romanrozen_top/, then compare per-file sha256 with the Black Cat ANCHOR."""
import json, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
nb = json.load(open(next((ROOT / "external_notebooks/romanrozen__gemma-eda-baseline-for-a-start-lb-top-1").glob("*.ipynb"))))
code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
cfg_src = next(s for s in code if s.lstrip().startswith("CFG = {"))
prompt_src = next(s for s in code if "def build_system_prompt" in s)
ns = {}
exec(cfg_src, ns)
ns["AVAILABLE_TOOLS"] = ["run_command", "submit_patch", "get_status", "read_file", "edit_file", "write_file",
                         "search_similar_code", "get_code_neighbors", "get_code_subgraph"]  # EXPECTED_TOOLS order (cell 14)
ns.update(details=lambda *a, **k: None, pre=lambda *a, **k: "")
exec(prompt_src, ns)
CFG = ns["CFG"]
MODEL_ALIAS = "gemma-4-31b-it-qat-w4a16-ct"
T = lambda n: n in ns["AVAILABLE_TOOLS"]
SAMPLING_YAML = f"""temperature: {CFG['temperature']}
top_p: {CFG['top_p']}
top_k: {CFG['top_k']}
max_output_tokens: {CFG['max_output_tokens']}
thinking_config:
  thinking_budget: {CFG['thinking_budget']}
  include_thoughts: false
"""
CODER_TOOLS = [t for t in ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"] if T(t)]
ANALYZER_TOOLS = [t for t in ["run_command", "read_file", "search_similar_code", "get_code_neighbors", "get_code_subgraph"] if T(t)]
out = ROOT / "external_notebooks/bundles/romanrozen_top"
files = {}
files["prompts/system.md"] = ns["SYSTEM_PROMPT"]
files["configs/sampling.yaml"] = SAMPLING_YAML
tools_yaml = "\n".join(f"  - {t}" for t in CODER_TOOLS)
files["prompts/analyzer.md"] = ns["ANALYZER_PROMPT"]
files["sub_agents/code_analyzer.yaml"] = "\n".join([
    "name: code_analyzer", f"model: {MODEL_ALIAS}",
    "description: Read-only code navigator. Given an issue, returns the exact location, root cause and a fix plan.",
    "instruction: !include ../prompts/analyzer.md", "generate_content_config: !include ../configs/sampling.yaml",
    "tools:", *[f"  - {t}" for t in ANALYZER_TOOLS]])
tools_yaml += "\n  - agent_tool:\n      config_path: sub_agents/code_analyzer.yaml\n      skip_summarization: true"
files["agent.yaml"] = "\n".join([
    "name: swe_coder", f"model: {MODEL_ALIAS}",
    "description: Autonomous software engineer that fixes repository issues with minimal, verified patches.",
    "instruction: !include prompts/system.md", "generate_content_config: !include configs/sampling.yaml",
    "tools:", tools_yaml])
for k, v in files.items():
    p = out / k
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(v.rstrip() + "\n", encoding="utf-8")

anchor_dir = ROOT / "external_notebooks/bundles/blackcat_anchor_v10"
rows = []
for k in sorted(set(files) | {str(p.relative_to(anchor_dir)) for p in anchor_dir.rglob('*') if p.is_file()}):
    a, r = anchor_dir / k, out / k
    ha = hashlib.sha256(a.read_bytes()).hexdigest() if a.exists() else "-"
    hr = hashlib.sha256(r.read_bytes()).hexdigest() if r.exists() else "-"
    rows.append((k, hr, ha, "같음" if ha == hr else "다름"))
    print(k, "rozen_rebuilt", hr[:16], "anchor", ha[:16], rows[-1][3], "| bytes", (r.stat().st_size if r.exists() else None), (a.stat().st_size if a.exists() else None))
json.dump(rows, open(ROOT / "analysis/rozen_vs_anchor_sha256.json", "w"), ensure_ascii=False, indent=1)
print("sampling rebuilt:\n" + SAMPLING_YAML)
print("sampling anchor:\n" + (anchor_dir / "configs/sampling.yaml").read_text())
