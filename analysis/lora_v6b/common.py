"""Shared helpers for the LoRA v6-B CPU probe (card t_8f650b51). Run with .venv_h0211/bin/python from the repo root."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")   # no network at import time
os.environ.setdefault("LITELLM_TELEMETRY", "False")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "analysis" / "l1_probe"))
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402
from adk_submission import ModelRegistry, compile_submission  # noqa: E402
from adk_submission.discovery import discover_adapters  # noqa: E402
from google.adk.models.lite_llm import LiteLlm  # noqa: E402
from swegemma.config import build_submission_limits  # noqa: E402
from swegemma.harness.agent_runner import resolve_swegemma_adapter  # noqa: E402
from swegemma.tools import create_tools  # noqa: E402

BASE = "gemma-4-31b-it-qat-w4a16-ct"
BUNDLES = HERE / "probe_bundles"


def make_registry(api_base: str, bundle_dir: Path) -> ModelRegistry:
    """Same shape as adk_submission.server.create_model_registry (base alias + adapter names / `adapter:<name>` -> LiteLlm('openai/<name>')),
    pointed at the fake server. num_retries=0 so a failure shows up instead of being retried."""
    models = ModelRegistry()
    models.register(BASE, LiteLlm(model=f"openai/{BASE}", api_base=api_base, api_key="EMPTY", num_retries=0))
    limits, _ = build_submission_limits()
    manifest = discover_adapters(bundle_dir, limits.adapter_extensions)
    for name in manifest.adapters:
        models.register(name, LiteLlm(model=f"openai/{name}", api_base=api_base, api_key="EMPTY", num_retries=0))
        models.register(f"adapter:{name}", LiteLlm(model=f"openai/{name}", api_base=api_base, api_key="EMPTY", num_retries=0))
    return models


def compile_like_harness(bundle_dir: Path, api_base: str = "http://127.0.0.1:9/v1"):
    """compile_submission exactly the way swegemma.harness.agent_runner calls it (adapter_resolver_fn = resolve_swegemma_adapter)."""
    limits, gen = build_submission_limits()
    manifest = discover_adapters(bundle_dir, limits.adapter_extensions)
    models = make_registry(api_base, bundle_dir)
    agent = compile_submission(
        submission_dir=bundle_dir, tool_registry=create_tools(SimpleNamespace()), model_registry=models,
        limits=limits, generation_constraints=gen, adapter_manifest=manifest,
        adapter_resolver_fn=lambda base, info: resolve_swegemma_adapter(base, info, models))
    return agent, manifest


def eval_numbers(bundle_dir: Path) -> dict:
    """timeout_seconds / max_tool_calls / max_time_minutes / max_turns from the bundle's own eval_config.yaml."""
    return (yaml.safe_load((bundle_dir / "eval_config.yaml").read_text()) or {})["evaluation"]
