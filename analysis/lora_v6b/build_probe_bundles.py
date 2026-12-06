"""LoRA v6-B probe bundles B1/B2 (design: ~/.hermes/profiles/reviewer-bot/outbox/gemma4_lora_v6b/design.md, card t_8f650b51).

NOT submission bundles: they live only under analysis/lora_v6b/probe_bundles/ (nothing is written to submissions/).
Both are SequentialAgent[explore, patch] built from submissions/v10_temp10 (prompt, sampling, eval_config copied byte for byte)
plus the v6 adapter submissions/v77_lora_v6/adapters/main_lora (sha pinned, copied from there).

  explore: base model (no adapter), tools run_command/read_file/get_code_neighbors/search_similar_code/get_code_subgraph,
           instruction = v10 prompts/system.md + one fixed paragraph (design text, not changed)
  patch  : adapter main_lora, v10's full tool list, instruction = v10 system.md
  B1     : patch.include_contents default, explore has no output_key
  B2     : explore.output_key repair_plan, patch.include_contents none, patch instruction = system.md + the fixed tail with {repair_plan}

usage (repo root): .venv_h0211/bin/python analysis/lora_v6b/build_probe_bundles.py   (rebuilds both from scratch; refuses if sources differ from the pinned shas)
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "probe_bundles"
V10 = ROOT / "submissions" / "v10_temp10"
V77_AD = ROOT / "submissions" / "v77_lora_v6" / "adapters" / "main_lora"

ADAPTER_SHA = "8156ed9fab786d05a0b6d5c282aec74858203ea665508a8325cf2adb3b479a9c"
ADAPTER_CFG_SHA = "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837"
BASE_MODEL = "gemma-4-31b-it-qat-w4a16-ct"

# fixed design text (design.md) -- do not edit
EXPLORE_PARAGRAPH = ("In this stage you only investigate. Do not edit files. When you have identified the file(s) and the change needed, "
                     "reply in plain text with: the file path(s), the function(s), and the exact change you plan. "
                     "Do not call any tool in that final reply.")
B2_TAIL = "\n\nInvestigation result from the previous stage:\n{repair_plan}"

EXPLORE_TOOLS = ["run_command", "read_file", "get_code_neighbors", "search_similar_code", "get_code_subgraph"]
PATCH_TOOLS = ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch",
               "get_code_neighbors", "search_similar_code", "get_code_subgraph"]   # = v10_temp10/agent.yaml order


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _tools(names):
    return "tools:\n" + "".join(f"  - {t}\n" for t in names)


def explore_yaml(form: str) -> str:
    y = (f"name: explore\nmodel: {BASE_MODEL}\n"
         "description: Read-only investigation; ends with a plain-text plan (no edits).\n"
         "instruction: !include ../prompts/explore.md\n"
         "generate_content_config: !include ../configs/sampling.yaml\n")
    if form == "B2":
        y += "output_key: repair_plan\n"
    return y + _tools(EXPLORE_TOOLS)


def patch_yaml(form: str) -> str:
    instr = "../prompts/system.md" if form == "B1" else "../prompts/patch.md"
    inc = "default" if form == "B1" else "none"
    return (f"name: patch\nmodel: {BASE_MODEL}\nadapter: main_lora\n"
            "description: Edit, verify and submit the patch.\n"
            f"instruction: !include {instr}\n"
            "generate_content_config: !include ../configs/sampling.yaml\n"
            f"include_contents: {inc}\n") + _tools(PATCH_TOOLS)


ROOT_YAML = ("name: swe_workflow\nagent_class: SequentialAgent\n"
             "description: Read-only investigation by the base model, then one patch stage with the v6 adapter.\n"
             "sub_agents:\n  - config_path: sub_agents/explore.yaml\n  - config_path: sub_agents/patch.yaml\n")


def build(form: str) -> Path:
    d = OUT / form
    if d.exists():
        shutil.rmtree(d)
    for sub in ("sub_agents", "prompts", "configs", "adapters/main_lora"):
        (d / sub).mkdir(parents=True)
    # byte copies from v10 (sampling, eval_config, system prompt)
    shutil.copyfile(V10 / "configs/sampling.yaml", d / "configs/sampling.yaml")
    shutil.copyfile(V10 / "eval_config.yaml", d / "eval_config.yaml")
    shutil.copyfile(V10 / "prompts/system.md", d / "prompts/system.md")
    sysmd = (V10 / "prompts/system.md").read_bytes()
    # explore instruction = v10 system.md in full + one paragraph (one blank line between)
    sep = b"\n" if sysmd.endswith(b"\n") else b"\n\n"
    (d / "prompts/explore.md").write_bytes(sysmd + sep + EXPLORE_PARAGRAPH.encode() + b"\n")
    if form == "B2":   # tail appended literally after the system.md bytes (design: "instruction 끝에 붙인다")
        (d / "prompts/patch.md").write_bytes(sysmd + B2_TAIL.encode())
    (d / "agent.yaml").write_text(ROOT_YAML)
    (d / "sub_agents/explore.yaml").write_text(explore_yaml(form))
    (d / "sub_agents/patch.yaml").write_text(patch_yaml(form))
    for f in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copyfile(V77_AD / f, d / "adapters/main_lora" / f)
    return d


def main() -> int:
    if sha(V77_AD / "adapter_model.safetensors") != ADAPTER_SHA or sha(V77_AD / "adapter_config.json") != ADAPTER_CFG_SHA:
        print("ADAPTER SHA MISMATCH -> abort")
        return 2
    for form in ("B1", "B2"):
        d = build(form)
        assert sha(d / "adapters/main_lora/adapter_model.safetensors") == ADAPTER_SHA
        print(form, "->", d.relative_to(ROOT))
        for p in sorted(d.rglob("*")):
            if p.is_file():
                print(f"   {p.relative_to(d)}  {p.stat().st_size} B  sha256 {sha(p)[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
