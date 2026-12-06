"""L1' probe: drive the REAL swegemma.run_agent_sandbox (nudge loop, plugins, fallback diff) over
real compile_submission output, with (a) a scripted fake OpenAI server instead of vLLM and
(b) a fake docker manager. Container-setup helpers are replaced by no-ops. No GPU, no network.

usage: l1_probe.py <scenario> <out.json>        # one scenario, one run
Run with .venv_h0211/bin/python from the repo root.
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
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fake_llm import FakeLLM  # noqa: E402

from adk_submission.registry import ModelRegistry  # noqa: E402
from google.adk.apps._configs import EventsCompactionConfig  # noqa: E402
from google.adk.apps.app import App, ResumabilityConfig  # noqa: E402
from google.adk.models.lite_llm import LiteLlm  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
import swegemma.harness.agent_runner as ar  # noqa: E402
from swegemma.budget import EvaluationBudget  # noqa: E402
from swegemma.config import EvalConfig  # noqa: E402
from swegemma.models import Task  # noqa: E402
from swegemma.sandbox.base import ExecResult  # noqa: E402

ALIAS = "gemma-4-31b-it-qat-w4a16-ct"
END = "<<END-OF-PROBLEM>>"
PROBLEM = ("PS-HEAD: Fix bug in foo.bar() when value is None. " + "Detail sentence. " * 60 + END)
FAKE_DIFF = ("diff --git a/pkg/foo.py b/pkg/foo.py\n--- a/pkg/foo.py\n+++ b/pkg/foo.py\n"
             "@@ -1,1 +1,1 @@\n-x = 1\n+x = 2\n")

# ---------------------------------------------------------------- bundle builder
SAMPLING = "temperature: 1.0\ntop_p: 1.0\nmax_output_tokens: 8192\nthinking_config:\n  thinking_budget: 4096\n  include_thoughts: true\n"
EVALCFG = "evaluation:\n  timeout_seconds: 240\n  max_tool_calls: 28\n  max_time_minutes: 8\n  max_turns: 80\n"
FIXER_TOOLS = ["run_command", "read_file", "edit_file"]            # NO submit_patch
COMPLETER_TOOLS = ["run_command", "read_file", "submit_patch"]


def _indent(s):
    return "\n".join("  " + ln for ln in s.splitlines())


def agent_yaml(name, instr, tools, output_key=None, include_contents=None, extra="", inc="../configs/sampling.yaml"):
    y = f"name: {name}\nmodel: {ALIAS}\ninstruction: |\n{_indent(instr)}\ntools:\n"
    y += "".join(f"  - {t}\n" for t in tools)
    if output_key:
        y += f"output_key: {output_key}\n"
    if include_contents:
        y += f"include_contents: {include_contents}\n"
    y += f"generate_content_config: !include {inc}\n" + extra
    return y


def write_bundle(d: Path, *, root="sequential", fixer_instr, completer_instr, fixer_tools=FIXER_TOOLS,
                 completer_tools=COMPLETER_TOOLS, fixer_key="fixer_notes", completer_inc="none", max_iter=2, skip_summ=False):
    if d.exists():
        shutil.rmtree(d)
    (d / "configs").mkdir(parents=True)
    (d / "sub_agents").mkdir()
    (d / "configs/sampling.yaml").write_text(SAMPLING)
    (d / "eval_config.yaml").write_text(EVALCFG)
    if root == "agenttool":   # Q9: parent LlmAgent with a sub-agent wrapped as AgentTool
        skip = "true" if skip_summ else "false"
        (d / "agent.yaml").write_text(
            f"name: parent\nmodel: {ALIAS}\ninstruction: |\n{_indent(fixer_instr)}\ntools:\n"
            "  - run_command\n  - read_file\n  - write_file\n  - submit_patch\n  - agent_tool:\n"
            f"      config_path: sub_agents/helper.yaml\n      skip_summarization: {skip}\n"
            "generate_content_config: !include configs/sampling.yaml\n")
        (d / "sub_agents/helper.yaml").write_text(
            f"name: helper\ndescription: Helper sub-agent that edits files and reports back.\nmodel: {ALIAS}\n"
            f"instruction: |\n{_indent(completer_instr)}\noutput_key: helper_out\ntools:\n"
            "  - run_command\n  - read_file\n  - write_file\n"
            "generate_content_config: !include ../configs/sampling.yaml\n")
        return
    if root == "single":      # control: one LlmAgent root (the shape of every shipped bundle)
        (d / "agent.yaml").write_text(agent_yaml("solo", fixer_instr, completer_tools + ["edit_file"], inc="configs/sampling.yaml"))
        return
    if root == "sequential":
        (d / "agent.yaml").write_text(
            "agent_class: SequentialAgent\nname: l1_seq\ndescription: fixer then completer\n"
            "sub_agents:\n  - config_path: sub_agents/fixer.yaml\n  - config_path: sub_agents/completer.yaml\n")
    elif root == "loop":
        (d / "agent.yaml").write_text(
            f"agent_class: LoopAgent\nname: l1_loop\nmax_iterations: {max_iter}\n"
            "sub_agents:\n  - config_path: sub_agents/fixer.yaml\n  - config_path: sub_agents/completer.yaml\n")
    (d / "sub_agents/fixer.yaml").write_text(agent_yaml("fixer", fixer_instr, fixer_tools, output_key=fixer_key))
    (d / "sub_agents/completer.yaml").write_text(
        agent_yaml("completer", completer_instr, completer_tools, include_contents=completer_inc))


FIXER_I = ("[AGENT:fixer] You are the FIXER.\nISSUE-BEGIN\n{problem_description}\nISSUE-END\n"
           "HINTS=[{hints?}] OPT=[{nokey?}]\n")
COMPL_I = ("[AGENT:completer] You are the COMPLETER.\nISSUE-BEGIN\n{problem_description}\nISSUE-END\n"
           "HINTS=[{hints?}]\nFIXER-NOTES=[{fixer_notes}]\n")
T = lambda name, **a: ("tool", name, a)          # noqa: E731
X = lambda s: ("text", s)                        # noqa: E731

# ---------------------------------------------------------------- scenarios
S: dict[str, dict] = {}


def scn(name, **kw):
    kw.setdefault("bundle", {})
    kw.setdefault("hints", "")
    kw.setdefault("budget", {})
    kw.setdefault("diff", FAKE_DIFF)
    kw.setdefault("compaction", None)
    kw.setdefault("resumable", False)
    S[name] = kw


# Q1/Q7: state keys, rendered system instruction, output_key hand-off
scn("q1_render", hints="HINT-TEXT-123",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [T("run_command", command="echo fix"), X("FIXER-NOTES-TEXT: edited pkg/foo.py")],
            "completer": [T("submit_patch"), X("COMPLETER-DONE")]})
# Q2: missing keys
scn("q2_nohints_optional", hints="",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X("FIXER-NOTES-TEXT: ok")], "completer": [T("submit_patch"), X("done")]})
scn("q2_hints_strict", hints="",
    bundle=dict(fixer_instr=FIXER_I.replace("{hints?}", "{hints}"), completer_instr=COMPL_I),
    script={"fixer": [X("never reached")], "completer": [T("submit_patch")]})
scn("q2_unknown_key_strict", hints="x",
    bundle=dict(fixer_instr=FIXER_I.replace("{nokey?}", "{nokey}"), completer_instr=COMPL_I),
    script={"fixer": [X("never reached")], "completer": [T("submit_patch")]})
scn("q2_braces_literal", hints="x",
    bundle=dict(fixer_instr=FIXER_I + 'JSON={"a": 1} PY={x for x in y} BAD={ not valid } E={}\n', completer_instr=COMPL_I),
    script={"fixer": [X("FIXER-NOTES-TEXT: ok")], "completer": [T("submit_patch"), X("done")]})
# Q3: Sequential progress + nudge restart
scn("q3_nudge_restart", hints="h",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X("A-run1-text"), X("A-run2-text"), X("A-run3-text"), X("A-run4-text")],
            "completer": [X("B-run1-text"), T("submit_patch"), X("B-run2-done"), X("B-extra")]})
scn("q3_resumable_hypothetical", hints="h", resumable=True,
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X("A-run1-text"), X("A-run2-text"), X("A-run3-text"), X("A-run4-text")],
            "completer": [X("B-run1-text"), T("submit_patch"), X("B-run2-done"), X("B-extra")]})
scn("q3_never_submit", hints="h",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X(f"A-run{i}-text") for i in range(1, 6)],
            "completer": [X(f"B-run{i}-text") for i in range(1, 6)]})
# Q4
scn("q4_A_calls_submit", hints="h",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [T("submit_patch"), X("FIXER-NOTES-TEXT: after the error")],
            "completer": [T("submit_patch"), X("COMPLETER-DONE")]})
scn("q4_no_submit_fallback_diff", hints="h", diff=FAKE_DIFF,
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X(f"A-run{i}") for i in range(1, 6)], "completer": [X(f"B-run{i}") for i in range(1, 6)]})
scn("q4_no_submit_empty_diff", hints="h", diff="",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X(f"A-run{i}") for i in range(1, 6)], "completer": [X(f"B-run{i}") for i in range(1, 6)]})
# Q5
scn("q5_tool_budget_shared", hints="h", budget=dict(tool_calls=3),
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [T("run_command", command="a1"), T("run_command", command="a2"), X("FIXER-NOTES-TEXT: two calls")],
            "completer": [T("run_command", command="b1"), T("run_command", command="b2"), T("submit_patch"), X("done")]})
scn("q5_turn_budget_shared", hints="h", budget=dict(turns=4),
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [T("run_command", command="a1"), X("FIXER-NOTES-TEXT: x")],
            "completer": [T("run_command", command="b1"), T("run_command", command="b2"), T("submit_patch"), X("done")]})
scn("q5_loopagent_vs_nudge", hints="h",
    bundle=dict(root="loop", max_iter=2, fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [X(f"A-run{i}") for i in range(1, 7)],
            "completer": [X("B1"), X("B2"), X("B3"), T("submit_patch"), X("B-done")]})
# Q6 (real compaction values 5/2/14336/5)
REAL_COMP = dict(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5)
scn("q6_token_threshold_cross_agent", hints="h", compaction=REAL_COMP,
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [("tool", "run_command", {"command": "a1"}, 20000), ("tool", "run_command", {"command": "a2"}, 20000),
                      ("text", "FIXER-NOTES-TEXT: big", None, 20000)],
            "completer": [("tool", "submit_patch", {}, 300), ("text", "done", None, 300)]})
scn("q6b_real_sliding_sequential_root", hints="h", compaction=REAL_COMP,
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I.replace("{fixer_notes}", "{fixer_notes?}")),
    script={"fixer": [X(f"A-run{i}") for i in range(1, 8)],
            "completer": [T("run_command", command="b") if j % 2 == 0 else X("B-text") for j in range(10)] + [T("submit_patch"), X("done")]})
scn("q6b_real_sliding_single_root_control", hints="h", compaction=REAL_COMP,
    bundle=dict(root="single", fixer_instr="[AGENT:solo] solo agent {problem_description}\n", completer_instr=""),
    script={"solo": [T("run_command", command="a") if j % 2 == 0 else X("t") for j in range(10)] + [T("submit_patch"), X("done")]})
# Q9: AgentTool context isolation
PAR_I = "[AGENT:parent] You are the PARENT. ISSUE: {problem_description}\n"
HELP_I = ("[AGENT:helper] You are the HELPER.\nISSUE-BEGIN\n{problem_description}\nISSUE-END\nHINTS=[{hints?}] PARENT_SEEN=[{helper_out?}]\n")
LONG = "HELPER-RESULT " + "long " * 400 + "END-OF-HELPER"
WR = T("write_file", filepath="pkg/new.py", content="x = 1\n")
Q9B = dict(root="agenttool", fixer_instr=PAR_I, completer_instr=HELP_I)
scn("q9_agenttool_basic", hints="HINT-H", needs_write=True, bundle=dict(Q9B),
    script={"parent": [T("helper", request="REQ-FROM-PARENT: please fix foo"), X("PARENT-TEXT-1"), X("PARENT-TEXT-2")],
            "helper": [WR, T("run_command", command="h1"), X(LONG)]})
scn("q9_agenttool_skip_summarization", hints="HINT-H", needs_write=True, bundle=dict(Q9B, skip_summ=True),
    script={"parent": [T("helper", request="REQ-FROM-PARENT: please fix foo"), X("PARENT-TEXT-1"), X("PARENT-TEXT-2")],
            "helper": [WR, T("run_command", command="h1"), X(LONG)]})
scn("q9_tool_budget_shared", hints="h", budget=dict(tool_calls=3), bundle=dict(Q9B),
    script={"parent": [T("run_command", command="p1"), T("helper", request="r"), T("run_command", command="p2"), T("submit_patch"), X("done")],
            "helper": [T("run_command", command="h1"), T("run_command", command="h2"), T("run_command", command="h3"), X("helper-done")]})
scn("q9_turn_budget_shared", hints="h", budget=dict(turns=4), bundle=dict(Q9B),
    script={"parent": [T("helper", request="r"), X("p-after"), X("p-extra")],
            "helper": [T("run_command", command="h1"), T("run_command", command="h2"), T("run_command", command="h3"), X("helper-done")]})
scn("q9_child_no_compaction", hints="h", compaction=REAL_COMP, bundle=dict(Q9B),
    script={"parent": [T("helper", request="r"), X("p-after"), X("p-extra")],
            "helper": [("tool", "run_command", {"command": f"h{i}"}, 20000) for i in range(8)] + [("text", "helper-done", None, 20000)]})
scn("q9_fallback_control_no_helper_write", hints="h", needs_write=True, bundle=dict(Q9B),
    script={"parent": [X("P1"), X("P2"), X("P3"), X("P4")], "helper": [WR, X(LONG)]})
scn("q9_child_context_400", hints="h", bundle=dict(Q9B),
    script={"parent": [T("helper", request="r"), X("p-after-error"), X("p-extra")],
            "helper": [T("run_command", command="h1"), ("http400",), ("http400",), ("http400",)]})
# Q7
scn("q7_empty_final_strict", hints="h",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I),
    script={"fixer": [T("run_command", command="a1"), ("empty",)], "completer": [T("submit_patch"), X("done")]})
scn("q7_empty_final_optional", hints="h",
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I.replace("{fixer_notes}", "{fixer_notes?}")),
    script={"fixer": [T("run_command", command="a1"), ("empty",)], "completer": [T("submit_patch"), X("done")]})
scn("q7_fixer_ends_on_tool_call", hints="h", budget=dict(turns=2),
    bundle=dict(fixer_instr=FIXER_I, completer_instr=COMPL_I.replace("{fixer_notes}", "{fixer_notes?}")),
    script={"fixer": [T("run_command", command="a1"), T("run_command", command="a2"), T("run_command", command="a3")],
            "completer": [T("submit_patch"), X("done")]})
# Q6 (review round 1): when does the Sequential-root compaction crash fire? (shared config.summarizer None + app.root_agent path)
_RB = dict(fixer_instr=FIXER_I, completer_instr=COMPL_I.replace("{fixer_notes}", "{fixer_notes?}"))
_fx = lambda: ([("tool", "run_command", {"command": f"a{i}"}, 100) for i in range(3)]  # noqa: E731
               + [("text", "A-run1", None, 100)] + [("text", f"A-run{i}", None, 100) for i in range(2, 6)])
# path (i): first invocation, no in-flow compaction yet, last prompt >= 14336, no submit -> post-invocation token compaction uses app.root_agent
scn("q6c_post_first_cross", hints="h", compaction=REAL_COMP, bundle=dict(_RB),
    script={"fixer": _fx(), "completer": [("text", "B-run1", None, 20000), ("tool", "submit_patch", {}, 100), ("text", "done", None, 100)]})
# control: completer reports 100 -> never crosses -> no crash
scn("q6c_post_control", hints="h", compaction=REAL_COMP, bundle=dict(_RB),
    script={"fixer": _fx(), "completer": [("text", "B-run1", None, 100), ("tool", "submit_patch", {}, 100), ("text", "done", None, 100)]})
# single LlmAgent root, same pattern -> summarizer built from the root LlmAgent, no crash
scn("q6c_post_single", hints="h", compaction=REAL_COMP,
    bundle=dict(root="single", fixer_instr="[AGENT:solo] solo {problem_description}\n", completer_instr=""),
    script={"solo": [("tool", "run_command", {"command": f"a{i}"}, 100) for i in range(3)]
            + [("text", "t1", None, 20000), ("tool", "submit_patch", {}, 100), ("text", "done", None, 100)]})
# in-flow token compaction fires first (shared summarizer set from the current LlmAgent) -> later sliding window on 5th invocation is safe
scn("q6c_token_first_then_sliding", hints="h", compaction=REAL_COMP, bundle=dict(_RB),
    script={"fixer": [("tool", "run_command", {"command": "a1"}, 20000), ("tool", "run_command", {"command": "a2"}, 20000),
                      ("tool", "run_command", {"command": "a3"}, 20000), ("text", "A-run1", None, 20000)] + [X(f"A-run{i}") for i in range(2, 8)],
            "completer": [T("run_command", command="b") if j % 2 == 0 else X("B-text") for j in range(10)] + [T("submit_patch"), X("done")]})
# none-agent's small usage masks the next fixer call's compaction check (_latest_prompt_token_count reads only the last usage)
scn("q6c_mask_by_none_agent", hints="h", compaction=REAL_COMP, bundle=dict(_RB),
    script={"fixer": [("tool", "run_command", {"command": "a1"}, 100), ("tool", "run_command", {"command": "a2"}, 100),
                      ("tool", "run_command", {"command": "a3"}, 100), ("text", "A-run1", None, 20000),
                      ("tool", "run_command", {"command": "a4"}, 20000), ("text", "A-run2", None, 20000), ("text", "A-run3", None, 20000)],
            "completer": [("text", "B-run1", None, 300), ("tool", "submit_patch", {}, 300), ("text", "done", None, 300)]})


# ---------------------------------------------------------------- fake docker
class FakeDocker:
    def __init__(self, diff, needs_write=False):
        self.diff = diff
        self.needs_write = needs_write
        self.dirty = False
        self.cmds = []

    def start(self):
        return "fake0"

    def stop(self, sid):
        pass

    def copy_to(self, sid, src, dest):
        # write_file/edit_file land here: marks the single shared container as modified
        self.dirty = True
        self.cmds.append(f"COPY_TO {sid}:{dest}")

    def exec(self, sid, command, timeout=None):
        self.cmds.append(command)
        if "git diff" in command:
            return ExecResult(0, self.diff if (self.dirty or not self.needs_write) else "", "")
        if "git add" in command:
            return ExecResult(0, "", "")
        return ExecResult(0, f"fake-output-of: {command[:40]}", "")


class RecSessions(InMemorySessionService):
    inst = []

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        RecSessions.inst.append(self)


class AppResumable(App):
    def __init__(self, **kw):
        kw["resumability_config"] = ResumabilityConfig(is_resumable=True)
        super().__init__(**kw)


async def run_one(name, out):
    sc = S[name]
    work = Path(tempfile.mkdtemp(prefix="l1probe_"))
    bundle_dir = work / "bundle"
    write_bundle(bundle_dir, **sc["bundle"])
    fake = FakeLLM({k: [tuple(x for x in st) for st in v] for k, v in sc["script"].items()})
    base = fake.start()
    models = ModelRegistry()
    models.register(ALIAS, LiteLlm(model="openai/fake", api_base=base, api_key="x", num_retries=0))
    comp = EventsCompactionConfig(**sc["compaction"]) if sc["compaction"] else None
    cfg = EvalConfig(tasks_path=work / "t.jsonl", snapshots_dir=work, results_dir=work / "res",
                     submission_dir=bundle_dir, models=models, display_mode="quiet",
                     budget=EvaluationBudget(time_minutes=5, **sc["budget"]), events_compaction_config=comp)
    docker = FakeDocker(sc["diff"], sc.get("needs_write", False))
    # no-op container setup (no docker image / wheels / snapshot involved)
    for fn in ("setup_container_wheels", "extract_snapshot", "setup_git_exclude", "install_editable_package",
               "install_test_dependencies", "setup_workspace_test_config", "setup_baseline_commit",
               "disable_test_runners_in_sandbox"):
        setattr(ar, fn, lambda *a, **k: None)
    ar.InMemorySessionService = RecSessions
    if sc["resumable"]:
        ar.App = AppResumable
    RecSessions.inst.clear()
    logs = []

    class H(logging.Handler):
        def emit(self, rec):
            m = rec.getMessage()
            if any(w in m for w in ("nudge", "budget", "Budget", "fallback", "Tool '", "unsubmitted", "without")):
                logs.append(f"{rec.levelname}: {m[:200]}")
    h = H()
    ar.logger.addHandler(h)
    ar.logger.setLevel(logging.DEBUG)
    task = Task(instance_id="probe__1", repo="test/probe", base_commit="abc", problem_statement=PROBLEM, hints_text=sc["hints"])
    err_exc = None
    try:
        patch, agent_error, trace = await ar.run_agent_sandbox(docker, cfg, task, work / "snap")
    except Exception as e:  # noqa: BLE001
        patch, agent_error, err_exc = "", None, f"{type(e).__name__}: {e}"
    fake.stop()
    ar.logger.removeHandler(h)

    state = {}
    for svc in RecSessions.inst:
        for (app, user, sid), sess in getattr(svc, "sessions", {}).items() if False else []:
            pass
    # read session state through the service API
    for svc in RecSessions.inst:
        for app_name, users in svc.sessions.items():
            for uid, sessions in users.items():
                for sid, sess in sessions.items():
                    st = {k: (v if len(str(v)) < 80 else f"<{len(str(v))} chars, startswith {str(v)[:30]!r}>") for k, v in sess.state.items()}
                    state = {"keys": sorted(sess.state), "values": st,
                             "event_authors": [e.author for e in sess.events],
                             "n_events": len(sess.events)}
    reqs = fake.log
    for r in reqs:
        r["system_has_end_sentinel"] = END in r["system_full"]
        del r["system_full"]
    res = {
        "scenario": name, "agent_patch_bytes": len(patch), "agent_patch_head": patch[:60],
        "agent_error": agent_error, "runner_exception": err_exc,
        "n_llm_requests": len(reqs), "docker_cmds": docker.cmds, "harness_logs": logs,
        "session": state, "requests": reqs,
        "sequence": [f"{r['agent']}#{r['agent_call_idx']}<-{(r['messages'][-1] if r['messages'] else '')[:60]}" for r in reqs],
    }
    fp = hashlib.sha256(json.dumps({k: res[k] for k in ("agent_patch_bytes", "agent_error", "runner_exception", "docker_cmds",
                                                         "harness_logs", "session", "requests")}, sort_keys=True, default=str).encode()).hexdigest()
    res["fingerprint"] = fp
    Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    shutil.rmtree(work, ignore_errors=True)
    print(name, "fp", fp[:12], "reqs", len(reqs), "patch", len(patch), "err", agent_error, "exc", err_exc)


if __name__ == "__main__":
    asyncio.run(run_one(sys.argv[1], sys.argv[2]))
