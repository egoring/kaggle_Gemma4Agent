"""actbatch CPU checks P1-P3 (t_0f1f0767; design t_15c48e1d). Fake model + fake docker, REAL harness/ADK/compile of the REAL
submissions/<bundle> (prompts are NOT modified). One scenario = one bundle + one scripted conversation. A response may carry several
tool calls (fake_llm step kind "tools"). Request JSON is kept verbatim (fake_llm raw=True).

usage (repo root, .venv_h0211/bin/python):
  analysis/l1_probe/actbatch_probe.py run <scenario> <out.json>   # one run
  analysis/l1_probe/actbatch_probe.py all                         # every scenario twice in fresh processes, compare fingerprints
"""
from __future__ import annotations

import asyncio
import hashlib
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
from swegemma.sandbox.base import ExecResult  # noqa: E402

CUR = {"bundle": "v32_batch"}   # set per scenario in run_one wrapper
DETECT = {"parent": "You are an expert autonomous software engineer"}


def _write_bundle(d: Path, **_):
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(ROOT / "submissions" / CUR["bundle"], d, ignore=shutil.ignore_patterns("__pycache__"))


class _Fake(fake_llm.FakeLLM):
    def __init__(self, script):
        super().__init__(script, detect=DETECT, raw=True)


class _Docker(L.FakeDocker):
    """FakeDocker + copy_from (read_file): files whose path contains 'nonexistent' are not created -> FileNotFoundError path."""

    def copy_from(self, sid, src, dest):
        self.cmds.append(f"COPY_FROM {sid}:{src}")
        if "nonexistent" in str(src):
            return
        Path(dest).write_text("line1 = 1\nline2 = 2\nline3 = 3\n")


L.write_bundle = _write_bundle
L.FakeLLM = _Fake
L.FakeDocker = _Docker

_orig_run = L.ar.run_agent_sandbox
_TRACE = {}


_CTX = []


class _Ctx(L.ar.SwegemmaContext):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        _CTX.append(self)


L.ar.SwegemmaContext = _Ctx


async def _run_capture(*a, **k):
    _CTX.clear()
    res = await _orig_run(*a, **k)
    _TRACE["ctx"] = {"tool_calls_used": [c.tool_calls_used for c in _CTX], "llm_calls_used": [getattr(c, "llm_calls_used", None) for c in _CTX]}
    _TRACE["entries"] = [e.to_dict() for e in res[2].entries]
    _TRACE["summary"] = res[2].summarize()
    _TRACE["atif"] = res[2].to_dict()
    return res


L.ar.run_agent_sandbox = _run_capture

T, X, S = L.T, L.X, L.S
TS = lambda *calls: ("tools", list(calls))                      # noqa: E731  (name, args) pairs in one response
RF = ("read_file", {"filepath": "pkg/foo.py"})
RC = ("run_command", {"command": "echo hello"})
RF_BAD = ("read_file", {"filepath": "pkg/nonexistent.py"})
SUB = T("submit_patch")


def scn(name, bundle, **kw):
    kw.setdefault("hints", "h")
    L.scn(name, bundle={}, **kw)
    S[name]["abundle"] = bundle


# P1: compile the real bundle, first request only (system instruction + harness first user message)
for b in ("v10_temp10", "v31_act", "v32_batch"):
    scn(f"p1_{b}", b, script={"parent": [SUB, X("done")]})
# P2: two calls (read_file + run_command) in one response; budget 28
scn("p2_parallel", "v32_batch", budget=dict(tool_calls=28), script={"parent": [TS(RF, RC), T("run_command", command="echo second"), SUB, X("done")]})
# P2b: budget accounting: limit 3. one parallel turn (2) + one single (3rd) + one more (4th -> BudgetExceeded)
scn("p2_budget3", "v32_batch", budget=dict(tool_calls=3),
    script={"parent": [TS(RF, RC), T("run_command", command="third"), T("run_command", command="fourth-over-budget"), SUB, X("done")]})
# P2c: a parallel pair that straddles the limit: limit 3, one single call first, then 2 in one response
scn("p2_budget_straddle", "v32_batch", budget=dict(tool_calls=3),
    script={"parent": [T("run_command", command="first"), T("run_command", command="second"), TS(RF, RC), SUB, X("done")]})
# P2d: three calls in one response
scn("p2_three_calls", "v32_batch", budget=dict(tool_calls=28), script={"parent": [TS(RF, RC, RC), SUB, X("done")]})
# P2e: two writes in one response (the prompt forbids it; the harness must still behave)
scn("p2_two_writes", "v32_batch", budget=dict(tool_calls=28), needs_write=True,
    script={"parent": [TS(("write_file", {"filepath": "pkg/a.py", "content": "a = 1\n"}), ("write_file", {"filepath": "pkg/b.py", "content": "b = 1\n"})),
                       SUB, X("done")]})
# P3: one of the two calls fails (read of a missing file)
scn("p3_one_error", "v32_batch", budget=dict(tool_calls=28), script={"parent": [TS(RF_BAD, RC), SUB, X("done")]})
scn("p3_one_error_budget3", "v32_batch", budget=dict(tool_calls=3), script={"parent": [TS(RF_BAD, RC), T("run_command", command="third"), SUB, X("done")]})


def run_all():
    out = {}
    for n in S:
        if not n.startswith(("p1_", "p2_", "p3_")):
            continue
        fps = []
        for k in (1, 2):
            p = HERE / "logs" / f"actbatch_{n}.run{k}.json"
            p.unlink(missing_ok=True)
            r = subprocess.run([sys.executable, str(HERE / "actbatch_probe.py"), "run", n, str(p)], capture_output=True, text=True, timeout=300)
            fp = json.loads(p.read_text())["fingerprint"] if p.exists() else "CRASH:" + r.stderr[-300:]
            fct = Path(str(p) + ".facts.json")   # fingerprint also covers budget counters and ATIF step shape (no timestamps)
            fps.append(fp + hashlib.sha256(fct.read_bytes()).hexdigest() if fct.exists() and not fp.startswith("CRASH") else fp)
        out[n] = {"run1": fps[0][:12], "run2": fps[1][:12], "identical": fps[0] == fps[1] and not fps[0].startswith("CRASH")}
        print(n, out[n], flush=True)
    (HERE / "logs" / "actbatch_summary.json").write_text(json.dumps(out, indent=1))
    print("ALL IDENTICAL:", all(v["identical"] for v in out.values()))


if __name__ == "__main__":
    if sys.argv[1] == "all":
        run_all()
    else:
        CUR["bundle"] = S[sys.argv[2]]["abundle"]
        asyncio.run(L.run_one(sys.argv[2], sys.argv[3]))
        slim = [{k: v for k, v in e.items() if k not in ("timestamp", "elapsed_s")} for e in _TRACE.get("entries", [])]
        Path(sys.argv[3] + ".atif.json").write_text(json.dumps(_TRACE.get("atif"), indent=1, ensure_ascii=False, default=str))
        steps = [{"step_id": s.get("step_id"), "source": s.get("source"), "calls": [t.get("function_name") for t in (s.get("tool_calls") or [])]}
                 for s in (_TRACE.get("atif") or {}).get("steps", [])]
        Path(sys.argv[3] + ".facts.json").write_text(json.dumps({"ctx": _TRACE.get("ctx"), "atif_steps": steps, "summary": _TRACE.get("summary")}, indent=1, sort_keys=True, default=str))
        Path(sys.argv[3] + ".trace.json").write_text(json.dumps({"entries": slim, "summary": _TRACE.get("summary")}, indent=1, ensure_ascii=False, default=str))
