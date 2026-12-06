"""tests/lora_v6b — unit tests of the LoRA v6-B probe's measuring code (metrics.analyze, judge criteria, scenario/bundle facts), card t_8f650b51.
Run: .venv_h0211/bin/python -m unittest tests/lora_v6b/test_lora_v6b.py -v   (no harness import needed except for the bundle-file tests, which only read files)
The tests use synthetic request logs, i.e. they check that the criteria code would FAIL a request that has the wrong shape and PASS the right one,
independent of what the real probe runs return."""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "lora_v6b"))
import judge as J  # noqa: E402
import metrics as M  # noqa: E402
import scenarios as SC  # noqa: E402

PROBLEM = "Issue: foo.bar() fails when value is None.\n\nTraceback..."
FINAL = "S1-FINAL-7f3a: file pkg/foo.py"


def native_msgs(n_calls):
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task " + PROBLEM}]
    for i in range(n_calls):
        msgs.append({"role": "assistant", "content": None, "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": '{"status": "ok"}'})
    msgs.append({"role": "assistant", "content": FINAL})
    return msgs


def for_context_msgs(n_calls):
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task " + PROBLEM}]
    for i in range(n_calls):
        msgs.append({"role": "user", "content": f"For context: [explore] called tool `read_file` with parameters: {{}}"})
        msgs.append({"role": "user", "content": f"For context: [explore] `read_file` tool returned result: ok"})
    msgs.append({"role": "user", "content": f"For context: [explore] said: {FINAL}"})
    return msgs


def req(n, agent, msgs, model="main_lora"):
    a = M.analyze(msgs, problem=PROBLEM, explore_final=FINAL)
    return {"n": n, "agent": agent, "model": model, "tools_offered": ["x"], **a}


def run(requests, ctx_used=0, patch_bytes=0, submitted=False, trace=(), cmds=(), err=None, form="B1", scn="S1"):
    by = {}
    for q in requests:
        by[q["agent"]] = by.get(q["agent"], 0) + 1
    return {"form": form, "scenario": scn, "requests": list(requests), "requests_by_agent": by, "n_requests": len(requests),
            "ctx": {"tool_calls_used": ctx_used, "patch_submitted": submitted}, "agent_patch_bytes": patch_bytes, "agent_error": err,
            "trace_entries": list(trace), "docker_cmds": list(cmds), "harness_logs": [], "session": {}, "task": "t"}


class TestMetrics(unittest.TestCase):
    def test_native(self):
        a = M.analyze(native_msgs(10), problem=PROBLEM, explore_final=FINAL)
        self.assertEqual((a["n_assistant_tool_calls"], a["n_tool_msgs"], a["n_for_context"]), (10, 10, 0))
        self.assertTrue(a["has_problem_full"] and a["has_explore_final"])

    def test_for_context(self):
        a = M.analyze(for_context_msgs(10), problem=PROBLEM, explore_final=FINAL)
        self.assertEqual((a["n_assistant_tool_calls"], a["n_tool_msgs"], a["n_for_context"]), (0, 0, 21))

    def test_system_not_counted_in_for_context(self):
        a = M.analyze([{"role": "system", "content": "For context: x"}, {"role": "user", "content": "hi"}])
        self.assertEqual((a["n_for_context"], a["n_for_context_system"]), (0, 1))

    def test_problem_absent(self):
        a = M.analyze([{"role": "system", "content": "s"}, {"role": "user", "content": f"For context: [explore] said: {FINAL}"}], problem=PROBLEM, explore_final=FINAL)
        self.assertFalse(a["has_problem_full"])
        self.assertTrue(a["has_explore_final"])

    def test_list_content(self):
        a = M.analyze([{"role": "user", "content": [{"type": "text", "text": "For context: a"}, {"type": "text", "text": "For context: b"}]}])
        self.assertEqual(a["n_for_context"], 2)


class TestJudgeC3(unittest.TestCase):
    def _runs(self, b1_msgs, b2_msgs):
        return {("B1", "S1"): run([req(0, "patch", b1_msgs)]), ("B2", "S1"): run([req(0, "patch", b2_msgs)])}

    def test_b1_native_pass_for_context_fail(self):
        self.assertTrue(J.c3(self._runs(native_msgs(10), native_msgs(0)))["B1"]["ok"])
        self.assertFalse(J.c3(self._runs(for_context_msgs(10), native_msgs(0)))["B1"]["ok"])
        self.assertFalse(J.c3(self._runs(native_msgs(9), native_msgs(0)))["B1"]["ok"])      # 9 calls is not 10

    def test_b1_mixed_fails(self):
        m = native_msgs(10) + [{"role": "user", "content": "For context: leftover"}]
        self.assertFalse(J.c3(self._runs(m, native_msgs(0)))["B1"]["ok"])

    def test_b2(self):
        ok = [{"role": "system", "content": "sys " + PROBLEM}, {"role": "user", "content": FINAL}]
        no_issue = [{"role": "system", "content": "sys"}, {"role": "user", "content": FINAL}]
        no_final = [{"role": "system", "content": "sys " + PROBLEM}, {"role": "user", "content": "x"}]
        self.assertTrue(J.c3(self._runs(native_msgs(10), ok))["B2"]["ok"])
        self.assertFalse(J.c3(self._runs(native_msgs(10), no_issue))["B2"]["ok"])
        self.assertFalse(J.c3(self._runs(native_msgs(10), no_final))["B2"]["ok"])
        self.assertFalse(J.c3(self._runs(native_msgs(10), native_msgs(3)))["B2"]["ok"])    # tool results present -> fail


def tr(calls_and_resps):
    out = []
    for author, tool, result in calls_and_resps:
        out.append({"type": "tool_call", "author": author, "tool": tool})
        out.append({"type": "tool_response", "author": author, "tool": tool, "result": result})
    return out


class TestJudgeC4(unittest.TestCase):
    BUD = '{"status": "error", "error_type": "BudgetExceeded", "error_message": "x"}'
    OK = '{"status": "ok"}'

    def _run(self, used, n_ok_ex, n_ok_pa, n_blocked):
        t = tr([("explore", "run_command", self.OK)] * n_ok_ex + [("patch", "run_command", self.OK)] * n_ok_pa + [("patch", "run_command", self.BUD)] * n_blocked)
        return run([], ctx_used=used, trace=t)

    def test_shared_cap(self):
        r = self._run(28, 5, 23, 17)
        self.assertEqual(J.c4({("B1", "S4"): r, ("B2", "S4"): r})["B1"]["verdict"], "PASS")

    def test_separate_caps_fail(self):
        r = self._run(33, 5, 28, 12)
        self.assertEqual(J.c4({("B1", "S4"): r, ("B2", "S4"): r})["B1"]["verdict"], "FAIL")

    def test_untested_when_cap_not_reached(self):
        r = self._run(20, 5, 15, 0)
        self.assertEqual(J.c4({("B1", "S4"): r, ("B2", "S4"): r})["B1"]["verdict"], "UNTESTED")


class TestJudgeC2(unittest.TestCase):
    def test_model_ok(self):
        self.assertTrue(J.model_ok("explore", "gemma-4-31b-it-qat-w4a16-ct"))
        self.assertFalse(J.model_ok("explore", "main_lora"))
        self.assertTrue(J.model_ok("patch", "main_lora"))
        self.assertTrue(J.model_ok("patch", "gemma-4-31b-it-qat-w4a16-ct:main_lora"))
        self.assertFalse(J.model_ok("patch", "gemma-4-31b-it-qat-w4a16-ct"))
        self.assertFalse(J.model_ok("_other", "main_lora"))

    def test_all_requests_must_match(self):
        good = [req(0, "explore", native_msgs(0), model=J.BASE), req(1, "patch", native_msgs(0), model="main_lora")]
        bad = good + [req(2, "patch", native_msgs(0), model=J.BASE)]
        runs = {(f, s): run(good) for f in J.FORMS for s in ("S1", "S4")}
        self.assertTrue(J.c2(runs)[0])
        runs[("B2", "S4")] = run(bad)
        self.assertFalse(J.c2(runs)[0])


class TestJudgeC5(unittest.TestCase):
    OK = '{"status": "ok", "patch_size": 101, "files_changed": 1}'
    ERR = '{"status": "error", "error_type": "ValueError", "error": "Tool not found"}'

    def _s1(self, ok=True):
        t = tr([("patch", "edit_file", '{"status": "ok"}'), ("patch", "submit_patch", self.OK if ok else self.ERR)])
        return run([], patch_bytes=101 if ok else 0, submitted=ok, trace=t)

    def _s3(self, bad_exec=False, diff_first=False):
        t = tr([("patch", "edit_file", '{"status": "ok"}'), ("patch", "submit_patch", self.OK)])
        if bad_exec:
            t = tr([("explore", "submit_patch", self.OK)]) + t
        cmds = ["echo x", "COPY_FROM fake0:/workspace/pkg/foo.py", "COPY_TO fake0:/workspace/pkg/", "git add -N .", "git diff --binary"]
        if diff_first:
            cmds = ["echo x", "git diff --binary"] + cmds[1:]
        explore_last = req(4, "explore", native_msgs(0))
        explore_last["n_error_tool_msgs"] = 2
        return run([explore_last], patch_bytes=101, submitted=True, trace=t, cmds=cmds, scn="S3")

    def test_pass(self):
        runs = {(f, "S1"): self._s1() for f in J.FORMS}
        runs.update({(f, "S3"): self._s3() for f in J.FORMS})
        self.assertTrue(J.c5(runs)["B1"]["ok"])

    def test_s1_no_submit_fails(self):
        runs = {(f, "S1"): self._s1(ok=False) for f in J.FORMS}
        runs.update({(f, "S3"): self._s3() for f in J.FORMS})
        self.assertFalse(J.c5(runs)["B1"]["ok"])

    def test_s3_explore_executed_fails(self):
        runs = {(f, "S1"): self._s1() for f in J.FORMS}
        runs.update({(f, "S3"): self._s3(bad_exec=True) for f in J.FORMS})
        self.assertFalse(J.c5(runs)["B1"]["s3"]["ok"])

    def test_s3_diff_before_edit_fails(self):
        runs = {(f, "S1"): self._s1() for f in J.FORMS}
        runs.update({(f, "S3"): self._s3(diff_first=True) for f in J.FORMS})
        self.assertFalse(J.c5(runs)["B1"]["s3"]["ok"])


class TestScenarios(unittest.TestCase):
    def tools(self, steps):
        return [s for s in steps if s[0] == "tool"]

    def test_counts(self):
        S = SC.SCRIPTS
        self.assertEqual(len(self.tools(S["S1"]["explore"])), 10)
        self.assertEqual(S["S1"]["explore"][-1][0], "text")
        self.assertTrue({s[1] for s in self.tools(S["S1"]["explore"])} == {"read_file", "run_command"})
        self.assertEqual([s[1] for s in S["S1"]["patch"][:2]], ["edit_file", "submit_patch"])
        self.assertEqual(len(self.tools(S["S2"]["explore"])), 40)
        self.assertNotIn("text", [s[0] for s in S["S2"]["explore"]])
        self.assertGreater(len(self.tools(S["S2x"]["explore"])), 80)
        self.assertIn("edit_file", [s[1] for s in self.tools(S["S3"]["explore"])])
        self.assertIn("submit_patch", [s[1] for s in self.tools(S["S3"]["explore"])])
        self.assertEqual(len(self.tools(S["S4"]["explore"])), 5)
        self.assertEqual(len(self.tools(S["S4"]["patch"])), 40)
        self.assertTrue({s[1] for s in self.tools(S["S4"]["patch"])}.isdisjoint({"edit_file", "submit_patch", "write_file"}))

    def test_tasks_not_in_v4(self):
        v4 = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
        self.assertTrue(set(SC.TASKS.values()).isdisjoint(v4))
        self.assertTrue(SC.TASKS["fastapi"].startswith("fastapi_") and SC.TASKS["rich"].startswith("rich_"))


class TestBundles(unittest.TestCase):
    B = ROOT / "analysis" / "lora_v6b" / "probe_bundles"

    def sha(self, p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def test_v10_copies_and_adapter(self):
        v10 = ROOT / "submissions" / "v10_temp10"
        for f in ("B1", "B2"):
            for rel in ("eval_config.yaml", "configs/sampling.yaml", "prompts/system.md"):
                self.assertEqual(self.sha(self.B / f / rel), self.sha(v10 / rel), (f, rel))
            self.assertEqual(self.sha(self.B / f / "adapters/main_lora/adapter_model.safetensors"), "8156ed9fab786d05a0b6d5c282aec74858203ea665508a8325cf2adb3b479a9c")
            self.assertEqual(self.sha(self.B / f / "adapters/main_lora/adapter_config.json"), "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837")

    def test_design_text(self):
        sysmd = (ROOT / "submissions/v10_temp10/prompts/system.md").read_text()
        for f in ("B1", "B2"):
            ex = (self.B / f / "prompts/explore.md").read_text()
            self.assertTrue(ex.startswith(sysmd))
            self.assertTrue(ex.rstrip().endswith("Do not call any tool in that final reply."))
            self.assertIn("In this stage you only investigate. Do not edit files.", ex)
        b2 = (self.B / "B2/prompts/patch.md").read_text()
        self.assertEqual(b2, sysmd + "\n\nInvestigation result from the previous stage:\n{repair_plan}")
        self.assertFalse((self.B / "B1/prompts/patch.md").exists())

    def test_yaml_differences_only_where_designed(self):
        a = (self.B / "B1/sub_agents/explore.yaml").read_text().replace("output_key: repair_plan\n", "")
        self.assertEqual(a, (self.B / "B1/sub_agents/explore.yaml").read_text())          # B1 has no output_key
        self.assertIn("output_key: repair_plan\n", (self.B / "B2/sub_agents/explore.yaml").read_text())
        self.assertIn("include_contents: default\n", (self.B / "B1/sub_agents/patch.yaml").read_text())
        self.assertIn("include_contents: none\n", (self.B / "B2/sub_agents/patch.yaml").read_text())
        for f in ("B1", "B2"):
            self.assertIn("adapter: main_lora\n", (self.B / f / "sub_agents/patch.yaml").read_text())
            self.assertNotIn("adapter:", (self.B / f / "sub_agents/explore.yaml").read_text())
            for t in ("edit_file", "write_file", "submit_patch"):
                self.assertNotIn(f"- {t}\n", (self.B / f / "sub_agents/explore.yaml").read_text())

    def test_nothing_under_submissions(self):
        self.assertFalse(any(p.name.startswith("v6b") or "probe" in p.name for p in (ROOT / "submissions").iterdir()))


if __name__ == "__main__":
    unittest.main()
