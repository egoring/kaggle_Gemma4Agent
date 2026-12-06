"""check_bundle_h0211.py <bundle_dir>
Validator for harness swegemma 0.2.11 / adk_submission 0.2.13 (check_bundle.py targets 0.2.7/0.2.12 and is kept as-is).
  (a) adk_submission.validate_directory with swegemma.config.build_submission_limits()
  (b) adk_submission.compile_submission. Model registry = swegemma.cli._build_cli_model_registry
      (the registry the `swegemma eval` CLI builds; cli.py:37-107; server path equivalent is
      adk_submission/server.py create_model_registry:397). Offline: LiteLlm objects only, no server contacted.
  (c) unpacked size vs MAX_SUBMISSION_SIZE_BYTES, (d) extension whitelist
  (e) agent_runner._extract_declared_tools(compiled agent) listing + enable_thinking assert:
      compiled agent.model._additional_args.extra_body.chat_template_kwargs.enable_thinking is True
      (set by resolvers/generation.py apply_thinking_config_to_model, called from builders/llm.py:74-75),
      and thinking_token_budget equals sampling.yaml thinking_budget.
Exit 0 only if every check passes.
"""
import sys
import traceback
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

from adk_submission import compile_submission, validate_directory
from adk_submission.discovery import discover_adapters, discover_declared_models
from swegemma.cli import _build_cli_model_registry
from swegemma.config import (
    ALLOWED_SUBMISSION_EXTENSIONS,
    MAX_SUBMISSION_SIZE_BYTES,
    build_submission_limits,
)
from swegemma.harness.agent_runner import _extract_declared_tools
from swegemma.tools import create_tools


def walk_agents(a, depth=0):
    yield a, depth
    for s in getattr(a, "sub_agents", []) or []:
        yield from walk_agents(s, depth + 1)


def load_sampling(root):
    import yaml
    p = root / "configs" / "sampling.yaml"
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else {}


def main(bundle):
    root = Path(bundle).resolve()
    ok = True
    print(f"== bundle: {root}")
    print(f"versions: swegemma={version('swegemma')} adk_submission={version('adk_submission')}")
    limits, gen = build_submission_limits()

    try:
        sub = validate_directory(root, limits)
        print(f"(a) validate_directory: PASS  files={len(sub.all_files)} yaml={len(sub.yaml_files)} "
              f"prompts={len(sub.prompt_files)} adapter_files={len(sub.adapter_files)} root={sub.config_path.name}")
    except Exception as e:
        ok = False
        print(f"(a) validate_directory: FAIL  {type(e).__name__}: {e}")

    all_files = [p for p in root.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in all_files)
    c_ok = total < MAX_SUBMISSION_SIZE_BYTES
    ok &= c_ok
    print(f"(c) unpacked bytes={total:,} / limit {MAX_SUBMISSION_SIZE_BYTES:,} "
          f"({100 * total / MAX_SUBMISSION_SIZE_BYTES:.4f}%) -> {'PASS' if c_ok else 'FAIL'}")

    bad = [p for p in all_files if p.suffix.lower() not in ALLOWED_SUBMISSION_EXTENSIONS]
    ok &= not bad
    print(f"(d) disallowed-extension files: {len(bad)}")
    for p in bad[:20]:
        print(f"    {p.relative_to(root)}")

    agent = None
    try:
        print(f"(b0) declared models: {discover_declared_models(root)}")
        manifest = discover_adapters(root, limits.adapter_extensions)
        models = _build_cli_model_registry(submission_dir=root)
        tools = create_tools(SimpleNamespace())
        agent = compile_submission(
            submission_dir=root, tool_registry=tools, model_registry=models,
            limits=limits, generation_constraints=gen, adapter_manifest=manifest,
        )
        print(f"(b) compile_submission: PASS root_agent={agent.name!r} type={type(agent).__name__}")
        for a, d in walk_agents(agent):
            print(f"    {'  ' * d}agent={a.name!r}")
    except Exception as e:
        ok = False
        print(f"(b) compile_submission: FAIL {type(e).__name__}: {e}")
        traceback.print_exc(limit=3)

    # (e) declared tools + enable_thinking
    if agent is not None:
        try:
            declared = _extract_declared_tools(agent)
            print(f"(e1) _extract_declared_tools: {sorted(declared) if declared is not None else None}")
            if not declared:
                raise AssertionError("declared_tools empty/None")
            samp = (load_sampling(root).get("thinking_config") or {})
            budget = samp.get("thinking_budget")
            print(f"(e2) sampling.yaml thinking_config: {samp}")
            gc = getattr(agent, "generate_content_config", None)
            tc = getattr(gc, "thinking_config", None)
            print(f"     agent.generate_content_config.thinking_config: {tc}")
            args = getattr(agent.model, "_additional_args", {}) or {}
            eb = args.get("extra_body") or {}
            et = (eb.get("chat_template_kwargs") or {}).get("enable_thinking")
            ttb = eb.get("thinking_token_budget")
            inc = getattr(agent.model, "__dict__", {}).get("_adk_include_thoughts")
            print(f"     model._additional_args={args} _adk_include_thoughts={inc}")
            assert et is True, f"enable_thinking={et!r} (want True)"
            assert ttb == budget, f"thinking_token_budget={ttb!r} != sampling thinking_budget={budget!r}"
            assert inc is True, f"_adk_include_thoughts={inc!r} (want True)"
            print(f"(e) enable_thinking assert: PASS enable_thinking={et} thinking_token_budget={ttb} include_thoughts={inc}")
        except Exception as e:
            ok = False
            print(f"(e) FAIL {type(e).__name__}: {e}")
            traceback.print_exc(limit=3)
    else:
        ok = False
        print("(e) SKIPPED (compile failed) -> FAIL")

    print(f"== RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check_bundle_h0211.py <bundle_dir>")
    sys.exit(main(sys.argv[1]))
