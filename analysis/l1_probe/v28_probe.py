"""v28_reviewtool CPU checks P1-P5 (t_e4478a4c). Fake model + fake docker, REAL harness/ADK/compile of the real
submissions/v28_reviewtool bundle (prompts are NOT modified; agents are told apart by a phrase in the system text).

usage (repo root, .venv_h0211/bin/python):
  analysis/l1_probe/v28_probe.py run <scenario> <out.json>      # one run
  analysis/l1_probe/v28_probe.py all                            # every scenario twice in fresh processes, compare fingerprints
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import fake_llm  # noqa: E402
import l1_probe as L  # noqa: E402

BUNDLE = ROOT / "submissions" / "v28_reviewtool"
DETECT = {"reviewer": "You are a senior reviewer", "parent": "You are an expert autonomous software engineer"}


def _write_bundle(d: Path, **_):
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(BUNDLE, d, ignore=shutil.ignore_patterns("__pycache__"))


class _Fake(fake_llm.FakeLLM):
    def __init__(self, script):
        super().__init__(script, detect=DETECT)


L.write_bundle = _write_bundle
L.FakeLLM = _Fake

_orig_run = L.ar.run_agent_sandbox
_TRACE = {}


async def _run_capture(*a, **k):
    res = await _orig_run(*a, **k)
    _TRACE["entries"] = [e.to_dict() for e in res[2].entries]
    _TRACE["summary"] = res[2].summarize()
    _TRACE["atif"] = res[2].to_dict()   # the format the harness saves as trace_<id>.json
    return res


L.ar.run_agent_sandbox = _run_capture

T, X = L.T, L.X
WF = T("write_file", filepath="pkg/foo.py", content="x = 2\n")
REQ = "REQ-FROM-PARENT: changed pkg/foo.py bar() to handle None; why: issue says so."
REV = T("reviewer", request=REQ)
GITDIFF = T("run_command", command="git diff")
SUB = T("submit_patch")

S = L.S


def scn(name, **kw):
    kw.setdefault("hints", "h")
    L.scn(name, bundle={}, needs_write=True, **kw)


# P1: submit inside the reviewer -> does the task end, how many parent LLM calls follow?
scn("p1_reviewer_submits",
    script={"parent": [WF, REV, X("PARENT-AFTER-REVIEWER-1"), X("PARENT-AFTER-REVIEWER-2")],
            "reviewer": [GITDIFF, T("write_file", filepath="pkg/bar.py", content="y = 1\n"), SUB, X("REVIEW: added pkg/bar.py")]})
# P1b: reviewer ends WITHOUT submitting (text only)
scn("p1b_reviewer_no_submit",
    script={"parent": [WF, REV, X("PARENT-AFTER-1"), X("PARENT-AFTER-2"), X("PARENT-AFTER-3"), X("PARENT-AFTER-4")],
            "reviewer": [GITDIFF, X("REVIEW: no change")]})
# P2a: the root calls submit_patch itself, then reviewer
scn("p2a_root_calls_submit",
    script={"parent": [WF, SUB, REV, X("PARENT-AFTER-REVIEWER")],
            "reviewer": [GITDIFF, SUB, X("REVIEW: no change")]})
# P2b: root never calls the reviewer (text only) after a source edit
scn("p2b_root_never_reviewer",
    script={"parent": [WF] + [X(f"PARENT-TEXT-{i}") for i in range(1, 7)], "reviewer": [GITDIFF, SUB, X("unused")]})
# P2c: root ignores the first end of turn, calls reviewer after the first nudge
scn("p2c_reviewer_after_nudge",
    script={"parent": [WF, X("PARENT-TEXT-1"), REV, X("PARENT-AFTER-REVIEWER")], "reviewer": [GITDIFF, SUB, X("REVIEW: no change")]})
# P4a: reviewer context > 32k (emulated vLLM 400) -> the root calls reviewer again
scn("p4a_ctx400_root_retries",
    script={"parent": [WF, REV, X("PARENT-AFTER-ERROR"), REV, X("PARENT-AFTER-REVIEWER-2")],
            "reviewer": [GITDIFF, ("http400",), GITDIFF, SUB, X("REVIEW: no change")]})
# P4b: reviewer context > 32k and the root does not retry -> fallback git diff
scn("p4b_ctx400_root_gives_up",
    script={"parent": [WF, REV] + [X(f"PARENT-TEXT-{i}") for i in range(1, 7)], "reviewer": [GITDIFF, ("http400",)]})
# P5: shared tool budget (28) and the low-budget warning. parent 1 write + 14 run_command = 15 calls, reviewer 14 run_command
scn("p5_budget_shared", budget=dict(tool_calls=28),
    script={"parent": [WF] + [T("run_command", command=f"p{i}") for i in range(14)] + [REV, X("PARENT-AFTER-REVIEWER")],
            "reviewer": [T("run_command", command=f"r{i}") for i in range(14)] + [SUB, X("REVIEW: no change")]})


def run_all():
    out = {}
    for n in [k for k in S if k.startswith("p")]:
        fps = []
        for k in (1, 2):
            p = HERE / "logs" / f"v28_{n}.run{k}.json"
            p.unlink(missing_ok=True)
            r = subprocess.run([sys.executable, str(HERE / "v28_probe.py"), "run", n, str(p)], capture_output=True, text=True, timeout=300)
            fps.append(json.loads(p.read_text())["fingerprint"] if p.exists() else "CRASH:" + r.stderr[-300:])
        out[n] = {"run1": fps[0][:12], "run2": fps[1][:12], "identical": fps[0] == fps[1] and not fps[0].startswith("CRASH")}
        print(n, out[n], flush=True)
    (HERE / "logs" / "v28_summary.json").write_text(json.dumps(out, indent=1))
    print("ALL IDENTICAL:", all(v["identical"] for v in out.values()))


if __name__ == "__main__":
    if sys.argv[1] == "all":
        run_all()
    else:
        asyncio.run(L.run_one(sys.argv[2], sys.argv[3]))
        # trace sidecar (not part of the fingerprint: timestamps differ between runs)
        slim = [{k: v for k, v in e.items() if k not in ("timestamp", "elapsed_s")} for e in _TRACE.get("entries", [])]
        Path(sys.argv[3] + ".atif.json").write_text(json.dumps(_TRACE.get("atif"), indent=1, ensure_ascii=False, default=str))
        Path(sys.argv[3] + ".trace.json").write_text(json.dumps({"entries": slim, "summary": _TRACE.get("summary")}, indent=1, ensure_ascii=False, default=str))
