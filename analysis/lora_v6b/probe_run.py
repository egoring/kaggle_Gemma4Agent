"""One fake-model run of a LoRA v6-B probe bundle (card t_8f650b51). REAL harness (swegemma.harness.agent_runner.run_agent_sandbox, real
adk_submission compile, real ADK Runner/App, real nudge loop, real budget gating), scripted fake OpenAI server instead of vLLM, fake docker.
Nothing in .venv_h0211 or in analysis/l1_probe is modified. No GPU, no network.

usage (repo root): .venv_h0211/bin/python analysis/lora_v6b/probe_run.py <B1|B2> <S1|S2|S2x|S3|S4> <out_dir>
writes <out_dir>/runs/<form>_<scn>.json and <out_dir>/requests_dump/<form>_<scn>_{patch,explore}_req0.json (verbatim request JSON, first request of each stage).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import sys
import tempfile
from pathlib import Path

from common import BUNDLES, ROOT, eval_numbers, make_registry

import l1_probe as L
import metrics as M
import scenarios as SC
from fake_llm_v6b import FakeLLMV6b
from adk_submission.discovery import discover_adapters
from swegemma.config import EvalConfig, build_submission_limits
from swegemma.models import Task
from swegemma.sandbox.base import ExecResult

ar = L.ar


class Docker(L.FakeDocker):
    """FakeDocker + read side: read_file / edit_file copy the file out of the container; every path 'exists' with 3 fixed lines."""

    def copy_from(self, sid, src, dest):
        self.cmds.append(f"COPY_FROM {sid}:{src}")
        Path(dest).write_text("line1 = 1\nline2 = 2\nline3 = 3\n")

    def exec(self, sid, command, timeout=None):
        self.cmds.append(command)
        if "git diff" in command:
            return ExecResult(0, self.diff if self.dirty else "", "")
        if "git add" in command:
            return ExecResult(0, "", "")
        return ExecResult(0, f"fake-output-of: {command[:40]}", "")


_CTX = []


class Ctx(ar.SwegemmaContext):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        _CTX.append(self)


def load_task(instance_id: str) -> dict:
    for ln in (ROOT / "data/raw/tasks.jsonl").open():
        r = json.loads(ln)
        if r["instance_id"] == instance_id:
            return r
    raise KeyError(instance_id)


def slim_trace(entries):
    out = []
    for e in entries:
        d = {k: v for k, v in e.to_dict().items() if k not in ("timestamp", "elapsed_s")}
        if d.get("type") in ("system_instruction", "task_prompt"):
            c = d.get("content") or ""
            d["content"] = f"<{len(c)} chars sha256 {hashlib.sha256(c.encode()).hexdigest()[:12]}>"
        out.append(d)
    return out


BUNDLE_OVERRIDE = {"CTRL": ROOT / "submissions" / "v10_temp10"}   # post-hoc measurement control only (single LlmAgent, read-only use)


async def run_one(form: str, scn: str, out_dir: Path) -> dict:
    bundle = BUNDLE_OVERRIDE.get(form, BUNDLES / form)
    ev = eval_numbers(bundle)
    row = load_task(SC.SCENARIO_TASK[scn])
    work = Path(tempfile.mkdtemp(prefix="v6bprobe_"))
    fake = FakeLLMV6b({k: [tuple(s) for s in v] for k, v in SC.SCRIPTS[scn].items()})
    base = fake.start()
    models = make_registry(base, bundle)
    limits, _ = build_submission_limits()
    manifest = discover_adapters(bundle, limits.adapter_extensions)
    cfg = EvalConfig(tasks_path=work / "t.jsonl", snapshots_dir=work, results_dir=work / "res", submission_dir=bundle, models=models,
                     display_mode="quiet", timeout_seconds=ev["timeout_seconds"], max_time_minutes=ev["max_time_minutes"],
                     max_tool_calls=ev["max_tool_calls"], max_turns=ev["max_turns"], adapter_manifest=manifest)
    docker = Docker(L.FAKE_DIFF, needs_write=True)
    for fn in ("setup_container_wheels", "extract_snapshot", "setup_git_exclude", "install_editable_package", "install_test_dependencies",
               "setup_workspace_test_config", "setup_baseline_commit", "disable_test_runners_in_sandbox"):
        setattr(ar, fn, lambda *a, **k: None)
    ar.InMemorySessionService = L.RecSessions
    ar.SwegemmaContext = Ctx
    L.RecSessions.inst.clear()
    _CTX.clear()
    logs = []

    class H(logging.Handler):
        def emit(self, rec):
            m = rec.getMessage()
            if any(w in m for w in ("nudge", "udget", "fallback", "Tool '", "unsubmitted", "without", "not found", "exceeded", "ompaction")):
                logs.append(f"{rec.levelname}: {m[:220]}")
    h = H()
    ar.logger.addHandler(h)
    ar.logger.setLevel(logging.DEBUG)
    task = Task(instance_id=row["instance_id"], repo=row["repo"], base_commit=row["base_commit"], problem_statement=row["problem_statement"],
                hints_text=row.get("hints_text") or "")
    exc = None
    try:
        patch, agent_error, trace = await ar.run_agent_sandbox(docker, cfg, task, work / "snap")
    except Exception as e:  # noqa: BLE001
        patch, agent_error, trace, exc = "", None, None, f"{type(e).__name__}: {e}"
    fake.stop()
    ar.logger.removeHandler(h)

    sess = {}
    for svc in L.RecSessions.inst:
        for _app, users in svc.sessions.items():
            for _uid, sessions in users.items():
                for _sid, s in sessions.items():
                    sess = {"state_keys": sorted(s.state), "event_authors": [e.author for e in s.events], "n_events": len(s.events)}
    ctx = _CTX[-1] if _CTX else None
    final = SC.FINAL.get(scn)
    reqs = []
    for r in fake.log:
        a = M.analyze(r.get("raw_messages") or [], problem=task.problem_statement, explore_final=final)
        reqs.append({"n": r["n"], "agent": r["agent"], "agent_call_idx": r["agent_call_idx"], "model": r.get("model"),
                     "tools_offered": r["tools_offered"], "step": r["step"], **a})
    entries = slim_trace(trace.entries) if trace is not None else []
    res = {
        "form": form, "scenario": scn, "task": row["instance_id"], "bundle": str(bundle.relative_to(ROOT)), "eval_numbers": ev,
        "agent_patch_bytes": len(patch), "agent_error": agent_error, "runner_exception": exc,
        "ctx": {"tool_calls_used": getattr(ctx, "tool_calls_used", None), "llm_calls_used": getattr(ctx, "llm_calls_used", None),
                "patch_submitted": getattr(ctx, "patch_submitted", None)},
        "n_requests": len(reqs), "requests_by_agent": {a: sum(1 for q in reqs if q["agent"] == a) for a in sorted({q["agent"] for q in reqs})},
        "requests": reqs, "trace_entries": entries, "trace_summary": trace.summarize() if trace is not None else None,
        "docker_cmds": docker.cmds, "harness_logs": logs, "session": sess,
    }
    res["fingerprint"] = hashlib.sha256(json.dumps({k: res[k] for k in ("agent_patch_bytes", "agent_error", "runner_exception", "ctx", "requests",
                                                                            "trace_entries", "docker_cmds", "harness_logs", "session")},
                                                   sort_keys=True, default=str).encode()).hexdigest()
    (out_dir / "runs").mkdir(parents=True, exist_ok=True)
    (out_dir / "requests_dump").mkdir(parents=True, exist_ok=True)
    (out_dir / "runs" / f"{form}_{scn}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    for stage in ("patch", "explore"):
        first = next((r for r in fake.log if r["agent"] == stage), None)
        if first is not None:
            dump = {"form": form, "scenario": scn, "stage": stage, "request_n": first["n"], "model": first.get("model"),
                    "tools_offered": first["tools_offered"], "messages": first.get("raw_messages"),
                    "analysis": next(q for q in reqs if q["n"] == first["n"])}
            (out_dir / "requests_dump" / f"{form}_{scn}_{stage}_req0.json").write_text(json.dumps(dump, indent=1, ensure_ascii=False))
    shutil.rmtree(work, ignore_errors=True)
    print(f"{form} {scn} task={row['instance_id']} reqs={len(reqs)} {res['requests_by_agent']} patch={len(patch)}B err={agent_error!r} exc={exc} "
          f"tool_calls_used={res['ctx']['tool_calls_used']} submitted={res['ctx']['patch_submitted']} fp={res['fingerprint'][:12]}")
    return res


if __name__ == "__main__":
    form, scn, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    asyncio.run(run_one(form, scn, out))
