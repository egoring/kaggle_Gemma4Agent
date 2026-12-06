"""nav_verify.py <out.json> : run find.py/view.py of submissions/v16_navskill through the official harness skill path
(.venv_h0211, Docker swebench-sandbox, AdkSandboxCodeExecutor) on V4 tasks (rich 5 + fastapi 5, random.seed(0)).
Queries = identifiers from the issue text (backtick spans, then CamelCase/snake_case words). View targets = first
def/use hit per find query. The result file keeps only sizes, times and a path-level hit flag (no patch or test text)."""
import asyncio, json, random, re, sys, time
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
from adk_eval_core.sandbox.base import AdkSandboxCodeExecutor
from adk_submission import compile_submission
from swegemma.budget import EvaluationBudget
from swegemma.cli import _build_cli_model_registry
from swegemma.config import build_submission_limits
from swegemma.context import SwegemmaContext
from swegemma.harness.agent_runner import _wrap_skill_toolset_tools
from swegemma.harness.container_setup import extract_snapshot, setup_baseline_commit, setup_git_exclude
from swegemma.sandbox.docker import ContainerManager
from swegemma.tools import create_tools

BUNDLE = ROOT / "submissions/v16_navskill"
out_path = Path(sys.argv[1])
ids = [l.strip() for l in open(ROOT / "data/valset/valset_v4.txt") if l.strip()]
rng = random.Random(0)
pick = rng.sample([i for i in ids if i.startswith("rich_")], 5) + rng.sample([i for i in ids if i.startswith("fastapi_")], 5)
tasks = {}
for l in open(ROOT / "data/raw/tasks.jsonl"):
    r = json.loads(l)
    if r["instance_id"] in pick:
        tasks[r["instance_id"]] = r

STOP = {"True", "False", "None", "self", "cls", "Python", "FastAPI", "GitHub", "Pydantic", "TypeError", "ValueError"}


def queries(text):
    qs = []
    for m in re.finditer(r"`([^`\n]{2,60})`", text):
        t = m.group(1).strip().rstrip("()").removeprefix("self.")
        if " " not in t and re.fullmatch(r"[A-Za-z_][\w.]*", t) and t not in STOP:
            qs.append(t)
    for m in re.finditer(r"\b([A-Za-z_]+_[A-Za-z0-9_]+|[A-Z][a-z]+[A-Z][A-Za-z]+)\b", text):
        if m.group(1) not in STOP:
            qs.append(m.group(1))
    for m in re.finditer(r"\b([A-Za-z_][\w]{2,})\(", text):  # call-like tokens: foo(
        if m.group(1) not in STOP:
            qs.append(m.group(1))
    for m in re.finditer(r"\b([A-Z][a-z]{3,}[A-Za-z]*)\b", text):  # capitalised words: Console, Table
        if m.group(1) not in STOP | {"This", "When", "With", "Here", "What", "There", "Expected", "Actual", "Steps", "Version", "Description", "Example", "Operating", "Traceback", "Python", "Describe", "Please", "Thanks"}:
            qs.append(m.group(1))
    seen, out = set(), []
    for q in qs:
        if q not in seen:
            seen.add(q); out.append(q)
    return out[:5]


def gold_files(patch):
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)))


async def run_task(iid):
    t = tasks[iid]
    mgr = ContainerManager(); cid = mgr.start()
    try:
        extract_snapshot(mgr, cid, ROOT / "data/raw/snapshots" / f"{iid}.tgz")
        setup_git_exclude(mgr, cid); setup_baseline_commit(mgr, cid, "baseline")
        ctx = SwegemmaContext(docker_manager=mgr, container_id=cid, problem_statement="x",
                              budget=EvaluationBudget(tool_calls=28, time_minutes=8))
        ex = AdkSandboxCodeExecutor(sandbox=ctx.sandbox, timeout_seconds=240, start_time=ctx.task_start_time,
                                    max_time_minutes=8, budget_check_fn=ctx.check_budget)
        limits, gen = build_submission_limits()
        agent = compile_submission(submission_dir=BUNDLE, tool_registry=create_tools(ctx),
                                   model_registry=_build_cli_model_registry(submission_dir=BUNDLE), code_executor=ex,
                                   script_timeout=240, limits=limits, generation_constraints=gen)
        _wrap_skill_toolset_tools(agent)
        st = [x for x in agent.tools if hasattr(x, "_tools") and hasattr(x, "_skills")][0]
        run = {x.name: x for x in st._tools}["run_skill_script"]
        tc = SimpleNamespace(invocation_id="i", agent_name="swe_agent", state={}, _invocation_context=SimpleNamespace(agent=agent))
        ctx.start_agent_session()
        qs = queries(t["problem_statement"])
        res = {"iid": iid, "queries": qs, "gold_files": gold_files(t["patch"])}
        t0 = time.time()
        r = await run.run_async(args={"skill_name": "nav", "file_path": "scripts/find.py", "args": qs}, tool_context=tc)
        res["find_s"] = round(time.time() - t0, 2)
        so = r.get("stdout", "") if isinstance(r, dict) else ""
        res["find_status"] = r.get("status") if isinstance(r, dict) else str(r)[:100]
        res["find_stderr"] = (r.get("stderr") or "")[:200] if isinstance(r, dict) else ""
        res["find_lines"], res["find_chars"] = len(so.splitlines()), len(so)
        res["find_max_line"] = max([len(x) for x in so.splitlines()] or [0])
        paths = set(re.findall(r"([\w./-]+\.py)", so))
        res["gold_in_find"] = [g in paths for g in res["gold_files"]]
        res["find_any_gold"] = any(res["gold_in_find"])
        tg, seen = [], set()
        for m in re.finditer(r"^\s{2}([\w./-]+\.py):(\d+):", so, re.M):
            k = (m.group(1))
            if k not in seen and len(tg) < 4:
                seen.add(k); tg.append(f"{m.group(1)}:{m.group(2)}")
        res["view_targets"] = tg
        t0 = time.time()
        r = await run.run_async(args={"skill_name": "nav", "file_path": "scripts/view.py", "args": tg}, tool_context=tc)
        res["view_s"] = round(time.time() - t0, 2)
        vo = r.get("stdout", "") if isinstance(r, dict) else ""
        res["view_status"] = r.get("status") if isinstance(r, dict) else str(r)[:100]
        res["view_stderr"] = (r.get("stderr") or "")[:200] if isinstance(r, dict) else ""
        res["view_lines"], res["view_chars"] = len(vo.splitlines()), len(vo)
        res["tool_calls_used"] = ctx.tool_calls_used
        res["_sample_find_head"] = "\n".join(so.splitlines()[:12])
        return res
    finally:
        mgr.stop(cid)


async def main():
    out = []
    for iid in pick:
        out.append(await run_task(iid))
        print(iid, {k: v for k, v in out[-1].items() if k.startswith(("find_", "view_")) and k != "view_targets"}, flush=True)
    return out


res = asyncio.run(main())
out_path.write_text(json.dumps(res, indent=1, ensure_ascii=False))
print("tasks", len(res), "max find lines/chars", max(r["find_lines"] for r in res), max(r["find_chars"] for r in res),
      "max view lines/chars", max(r["view_lines"] for r in res), max(r["view_chars"] for r in res),
      "max time", max(max(r["find_s"], r["view_s"]) for r in res),
      "gold-in-find", sum(r["find_any_gold"] for r in res), "/", len(res))
