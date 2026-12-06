"""check_bundle.py <bundle_dir>
Official-function-only submission check (no custom rules):
  (a) adk_submission.validate_directory with swegemma.config.build_submission_limits()
  (b) adk_submission.compile_submission with swegemma.tools.create_tools(stub ctx) and
      swegemma.models.registry.setup_gemma_model_registry (offline; no server contacted)
      + swegemma.models.discovery.validate_single_declared_model
  (c) unpacked total bytes vs swegemma.config.MAX_SUBMISSION_SIZE_BYTES
  (d) files whose extension is not in swegemma.config.ALLOWED_SUBMISSION_EXTENSIONS
Exit code 0 only if (a),(b)(compile),(c),(d) all pass.
"""
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

from adk_submission import compile_submission, validate_directory
from adk_submission.discovery import discover_adapters
from swegemma.config import (
    ALLOWED_SUBMISSION_EXTENSIONS,
    MAX_SUBMISSION_SIZE_BYTES,
    build_submission_limits,
)
from swegemma.models.discovery import validate_single_declared_model
from swegemma.models.registry import setup_gemma_model_registry
from swegemma.tools import create_tools


def walk_agents(a, depth=0):
    yield a, depth
    for s in getattr(a, "sub_agents", []) or []:
        yield from walk_agents(s, depth + 1)


def tool_name(t):
    return getattr(t, "name", None) or getattr(t, "__name__", None) or type(t).__name__


def main(bundle):
    root = Path(bundle).resolve()
    ok = True
    print(f"== bundle: {root}")
    limits, gen = build_submission_limits()

    # (a) validate
    sub = None
    try:
        sub = validate_directory(root, limits)
        print(f"(a) validate_directory: PASS  files={len(sub.all_files)} yaml={len(sub.yaml_files)} "
              f"prompts={len(sub.prompt_files)} adapter_files={len(sub.adapter_files)} root={sub.config_path.name}")
    except Exception as e:
        ok = False
        print(f"(a) validate_directory: FAIL  {type(e).__name__}: {e}")

    # (c) size
    all_files = [p for p in root.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in all_files)
    pct = 100 * total / MAX_SUBMISSION_SIZE_BYTES
    c_ok = total < MAX_SUBMISSION_SIZE_BYTES
    ok &= c_ok
    print(f"(c) unpacked bytes={total:,} / limit {MAX_SUBMISSION_SIZE_BYTES:,} ({pct:.4f}%) -> {'PASS' if c_ok else 'FAIL'}")

    # (d) extensions
    bad = [p for p in all_files if p.suffix.lower() not in ALLOWED_SUBMISSION_EXTENSIONS]
    ok &= not bad
    print(f"(d) disallowed-extension files: {len(bad)} (allowed={sorted(ALLOWED_SUBMISSION_EXTENSIONS)})")
    for p in bad[:20]:
        print(f"    {p.relative_to(root)}")

    # (b) compile
    try:
        model = validate_single_declared_model(root)
        print(f"(b0) validate_single_declared_model: {model}")
    except Exception as e:
        ok = False
        print(f"(b0) validate_single_declared_model: FAIL {type(e).__name__}: {e}")
    try:
        manifest = discover_adapters(root, limits.adapter_extensions)
        models = setup_gemma_model_registry(adapter_manifest=manifest)
        tools = create_tools(SimpleNamespace())
        agent = compile_submission(
            submission_dir=root, tool_registry=tools, model_registry=models,
            limits=limits, generation_constraints=gen, adapter_manifest=manifest,
        )
        print(f"(b) compile_submission: PASS root_agent={agent.name!r} type={type(agent).__name__}")
        for a, d in walk_agents(agent):
            names = [tool_name(t) for t in (getattr(a, "tools", []) or [])]
            print(f"    {'  ' * d}agent={a.name!r} tools={names}")
        print(f"    adapters discovered: {sorted(manifest.adapters)}")
    except Exception as e:
        ok = False
        print(f"(b) compile_submission: FAIL {type(e).__name__}: {e}")
        traceback.print_exc(limit=3)

    print(f"== RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check_bundle.py <bundle_dir>")
    sys.exit(main(sys.argv[1]))
