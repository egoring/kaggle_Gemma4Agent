"""nav_precheck.py <bundle_dir> <snapshot_instance> <out.json>
Model-free probe of the official harness (.venv_h0211, swegemma 0.2.11): compile bundle with the same
AdkSandboxCodeExecutor the runner uses (budget_check_fn=context.check_budget), run skill tools directly."""
import asyncio, json, sys
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
from adk_eval_core.sandbox.base import AdkSandboxCodeExecutor
from adk_submission import compile_submission
from swegemma.cli import _build_cli_model_registry
from swegemma.config import build_submission_limits
from swegemma.context import SwegemmaContext
from swegemma.budget import EvaluationBudget
from swegemma.harness.agent_runner import _wrap_skill_toolset_tools
from swegemma.harness.container_setup import extract_snapshot, setup_git_exclude, setup_baseline_commit
from swegemma.sandbox.docker import ContainerManager
from swegemma.tools import create_tools

bundle, iid, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
mgr = ContainerManager(); cid = mgr.start()
res = {}
try:
    extract_snapshot(mgr, cid, ROOT / "data/raw/snapshots" / f"{iid}.tgz")
    setup_git_exclude(mgr, cid); setup_baseline_commit(mgr, cid, "baseline")
    ctx = SwegemmaContext(docker_manager=mgr, container_id=cid, problem_statement="x",
                          budget=EvaluationBudget(tool_calls=28, time_minutes=8))
    ex = AdkSandboxCodeExecutor(sandbox=ctx.sandbox, timeout_seconds=240, start_time=ctx.task_start_time,
                                max_time_minutes=8, budget_check_fn=ctx.check_budget)
    limits, gen = build_submission_limits()
    agent = compile_submission(submission_dir=bundle, tool_registry=create_tools(ctx),
        model_registry=_build_cli_model_registry(submission_dir=bundle), code_executor=ex, script_timeout=240,
        limits=limits, generation_constraints=gen)
    _wrap_skill_toolset_tools(agent)
    st = [t for t in agent.tools if hasattr(t, "_tools") and hasattr(t, "_skills")][0]
    tools = {t.name: t for t in st._tools}
    res["tools"] = sorted(tools)
    tc = SimpleNamespace(invocation_id="inv1", agent_name="swe_agent", state={}, _invocation_context=SimpleNamespace(agent=agent))
    ctx.start_agent_session()

    async def call(name, args):
        before = ctx.tool_calls_used
        r = await tools[name].run_async(args=args, tool_context=tc)
        return r, ctx.tool_calls_used - before

    cases = {}
    r, d = await_ = None, None
    async def main():
        out_ = {}
        r, d = await call("load_skill", {"skill_name": "toy"}); out_["load_skill"] = {"delta": d, "res_keys": list(r)[:6] if isinstance(r, dict) else str(r)[:100]}
        r, d = await call("load_skill_resource", {"skill_name": "toy", "file_path": "references/r.md"}); out_["load_skill_resource"] = {"delta": d, "res": str(r)[:150]}
        r, d = await call("run_skill_script", {"skill_name": "toy", "file_path": "scripts/toy.py", "args": ["a", "b c"]})
        out_["run_list_args"] = {"delta": d, "res": r}
        r, d = await call("run_skill_script", {"skill_name": "toy", "file_path": "scripts/toy.py", "args": {"q": "x y", "n": "0"}})
        out_["run_dict_args"] = {"delta": d, "stdout": r.get("stdout") if isinstance(r, dict) else r}
        r, d = await call("run_skill_script", {"skill_name": "toy", "file_path": "scripts/toy.py", "args": {"n": "20000"}})
        so = r["stdout"] if isinstance(r, dict) else ""
        out_["run_big"] = {"delta": d, "keys": list(r), "stdout_len": len(so), "has_BIG_START": "BIG_START" in so,
                           "has_BIG_END": "BIG_END" in so, "has_truncated_marker": "[truncated]" in so,
                           "stderr": (r.get("stderr") or "")[:200] if isinstance(r, dict) else ""}
        r, d = await call("run_skill_script", {"skill_name": "toy", "file_path": "scripts/toy.py", "args": "notadict"})
        out_["run_bad_args_str"] = {"delta": d, "res": str(r)[:200]}
        out_["tool_calls_used_total"] = ctx.tool_calls_used
        return out_
    res["cases"] = asyncio.run(main())
finally:
    mgr.stop(cid)
out.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
print(json.dumps(res, indent=1, ensure_ascii=False, default=str)[:6000])
