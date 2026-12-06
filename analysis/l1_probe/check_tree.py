"""check_bundle_h0211.py equivalent that accepts a non-LlmAgent root (src/check_bundle_h0211.py asserts on
root.model and therefore cannot pass for a SequentialAgent root). Checks (a)(b)(c)(d)(e1) as in that script,
runs the (e2) enable_thinking/thinking_budget assertion on EVERY LlmAgent leaf, and prints the compiled tree.
usage: .venv_h0211/bin/python analysis/l1_probe/check_tree.py <bundle_dir>"""
import sys
import traceback
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import yaml
from adk_submission import compile_submission, validate_directory
from adk_submission.discovery import discover_adapters, discover_declared_models
from swegemma.cli import _build_cli_model_registry
from swegemma.config import ALLOWED_SUBMISSION_EXTENSIONS, MAX_SUBMISSION_SIZE_BYTES, build_submission_limits
from swegemma.harness.agent_runner import _extract_declared_tools
from swegemma.tools import create_tools


def walk(a, d=0):
    yield a, d
    for s in getattr(a, "sub_agents", []) or []:
        yield from walk(s, d + 1)
    for t in getattr(a, "tools", []) or []:   # agent_tool: the wrapped agent is not in sub_agents, list it under its parent (v28_reviewtool)
        inner = getattr(t, "agent", None)
        if inner is not None:
            yield from walk(inner, d + 1)


def main(bundle):
    root = Path(bundle).resolve()
    ok = True
    print(f"== bundle: {root}\nversions: swegemma={version('swegemma')} adk_submission={version('adk_submission')} google-adk={version('google-adk')}")
    limits, gen = build_submission_limits()
    try:
        sub = validate_directory(root, limits)
        print(f"(a) validate_directory: PASS files={len(sub.all_files)} yaml={len(sub.yaml_files)} prompts={len(sub.prompt_files)} root={sub.config_path.name}")
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"(a) validate_directory: FAIL {type(e).__name__}: {e}")
    files = [p for p in root.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    c_ok = total < MAX_SUBMISSION_SIZE_BYTES
    ok &= c_ok
    print(f"(c) unpacked bytes={total:,} / limit {MAX_SUBMISSION_SIZE_BYTES:,} -> {'PASS' if c_ok else 'FAIL'}")
    bad = [p for p in files if p.suffix.lower() not in ALLOWED_SUBMISSION_EXTENSIONS]
    ok &= not bad
    print(f"(d) disallowed-extension files: {len(bad)}")
    agent = None
    try:
        print(f"(b0) declared models: {discover_declared_models(root)}")
        manifest = discover_adapters(root, limits.adapter_extensions)
        models = _build_cli_model_registry(submission_dir=root)
        agent = compile_submission(submission_dir=root, tool_registry=create_tools(SimpleNamespace()), model_registry=models,
                                   limits=limits, generation_constraints=gen, adapter_manifest=manifest)
        print(f"(b) compile_submission: PASS root={agent.name!r} type={type(agent).__name__}")
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"(b) compile_submission: FAIL {type(e).__name__}: {e}")
        traceback.print_exc(limit=3)
    if agent is not None:
        declared = _extract_declared_tools(agent)
        print(f"(e1) _extract_declared_tools (union over tree): {sorted(declared) if declared else declared}")
        ok &= bool(declared)
        samp = (yaml.safe_load((root / "configs/sampling.yaml").read_text()) or {}).get("thinking_config") or {}
        print("compiled agent tree:")
        for a, d in walk(agent):
            pad = "  " * d
            line = f"{pad}- {a.name} [{type(a).__name__}]"
            if hasattr(a, "model"):
                args = getattr(a.model, "_additional_args", {}) or {}
                eb = args.get("extra_body") or {}
                et = (eb.get("chat_template_kwargs") or {}).get("enable_thinking")
                ttb = eb.get("thinking_token_budget")
                inc = getattr(a.model, "__dict__", {}).get("_adk_include_thoughts")
                good = et is True and ttb == samp.get("thinking_budget") and inc is True
                ok &= good
                tools = [getattr(t, "name", None) or getattr(t, "__name__", str(t)) for t in a.tools]
                line += (f" model={getattr(a.model, 'model', a.model)} include_contents={a.include_contents} output_key={a.output_key}"
                         f" tools={tools} | (e2) enable_thinking={et} thinking_token_budget={ttb} include_thoughts={inc} -> {'PASS' if good else 'FAIL'}")
                line += f"\n{pad}    instruction[:70]={str(a.instruction)[:70]!r}"
            print(line)
    print(f"== RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
