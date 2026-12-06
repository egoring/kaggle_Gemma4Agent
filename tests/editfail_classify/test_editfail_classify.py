"""analysis/editfail_classify.py 단위 테스트. 실행: python3 -m unittest discover -s tests/editfail_classify -v"""
import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import editfail_classify as E  # noqa: E402


def cls(args, obs, reads=None):
    parsed, raw = E._parse(obs)
    return E.classify(args, raw, parsed, reads)


NOTFOUND = json.dumps({"status": "error", "error_type": "FileEditError",
                       "error_message": "Failed to replace: old_string not found. Ensure ..."})


class TestClassify(unittest.TestCase):
    def test_ok_is_none(self):
        self.assertIsNone(cls({"filepath": "a"}, json.dumps({"status": "ok"})))

    def test_A_true_missing(self):
        o = json.dumps({"error": "Invoking `edit_file()` failed as the following mandatory input parameters are not present:\nold_string"})
        self.assertEqual(cls({"filepath": "a", "new_string": "x"}, o)[:2], ("A", "A_true_missing"))

    def test_A_absorb_backtick(self):
        o = json.dumps({"error": "mandatory input parameters are not present: old_string"})
        args = {"filepath": "a.py", "new_string": "x = 1\n`,old_string:"}
        self.assertEqual(cls(args, o)[:2], ("A", "A_absorb_backtick"))

    def test_A_absorb_dquote(self):
        o = json.dumps({"error": "mandatory input parameters are not present: old_string"})
        args = {"filepath": "a.py", "new_string": 'x = 1\n",old_string:'}
        self.assertEqual(cls(args, o)[:2], ("A", "A_absorb_dquote"))

    def test_A_bad_key_only(self):
        o = json.dumps({"error": "mandatory input parameters are not present: old_string"})
        self.assertEqual(cls({"filepath": "a", "def f(x)": "y"}, o)[:2], ("A", "A_bad_key_only"))

    def test_A_non_json(self):
        self.assertEqual(cls({"filepath": "a"}, "garbage not json")[0], "A")

    def test_B_multi(self):
        o = json.dumps({"status": "error", "error_type": "FileEditError", "error_message": "Target string occurs 22 times in x.py."})
        self.assertEqual(cls({"filepath": "x.py", "old_string": "a"}, o)[:2], ("B", "B_multi"))

    def test_B_no_prior_read(self):
        self.assertEqual(cls({"filepath": "x", "old_string": "a"}, NOTFOUND, None)[:2], ("B", "B_no_prior_read"))

    def test_B_line_prefix(self):
        r = cls({"filepath": "x", "old_string": "12|def f():\n13|    return 1"}, NOTFOUND, ["def f():\n    return 1\n"])
        self.assertEqual(r[:2], ("B", "B_line_prefix"))

    def test_B_whitespace(self):
        r = cls({"filepath": "x", "old_string": "def f():\n  return 1"}, NOTFOUND, ["def f():\n    return 1\n"])
        self.assertEqual(r[:2], ("B", "B_whitespace"))

    def test_B_escape(self):
        r = cls({"filepath": "x", "old_string": "a = 'x'\\nb = 'y'"}, NOTFOUND, ["a = 'x'\nb = 'y'\n"])
        self.assertEqual(r[:2], ("B", "B_escape"))

    def test_B_escape_literal_newlines_mixed_content(self):
        # v23_sibling fastapi_14986 step11 형태: 줄 구분에 리터럴 \n, 읽은 범위 밖의 줄이 섞임 -> B_escape +content
        old = "app = FastAPI(x=False)\\n```\\n\"\"\",\\n),\\n] = True,"
        r = cls({"filepath": "x", "old_string": old}, NOTFOUND, ["    app = FastAPI(x=False)\n    ```python\n"])
        self.assertEqual(r[:2], ("B", "B_escape"))
        self.assertEqual(r[2], "+content")

    def test_B_escape_doubled_backslash(self):
        # v20_complete6 rich_3535 step14 형태: 읽은 줄은 \u0020, old는 \\u0020 (+ r 접두 차이)
        read = ['_is_single_cell_widths = re.compile("^[\\u0020-\\u006f\\u00a0\\u02ff\\u0370-\\u0482]*$").match\n']
        old = '_is_single_cell_widths = re.compile(r"^[\\\\u0020-\\\\u006f\\\\u00a0\\\\u02ff\\\\u0370-\\\\u0482]*$").match'
        self.assertEqual(cls({"filepath": "x", "old_string": old}, NOTFOUND, read)[:2], ("B", "B_escape"))

    def test_B_content_legit_backslash_n_negative(self):
        # abv2 v9 fastapi_14986 step18 형태: 소스 f-string의 정당한 \n, 실제 차이는 내용 -> B_content
        read = ['    <script src="{swagger_js_url}"></script>\n    """\n    html += f"    url: \'{openapi_url}\',\\n"\n']
        old = '    html += f"    const openapiUrl = \'{openapi_url}\',\\n"'
        self.assertEqual(cls({"filepath": "x", "old_string": old}, NOTFOUND, read)[:2], ("B", "B_content"))

    def test_B_content(self):
        r = cls({"filepath": "x", "old_string": "foo()\nbar()"}, NOTFOUND, ["baz()\nqux()\n"])
        self.assertEqual(r[:2], ("B", "B_content"))
        self.assertEqual(r[2], "lines_found=0/2")

    def test_C(self):
        o = json.dumps({"status": "error", "error_type": "FileNotFoundError", "error_message": "No such file or directory: 'a.py'"})
        self.assertEqual(cls({"filepath": "a.py", "old_string": "x"}, o)[0], "C")

    def test_D_budget(self):
        o = json.dumps({"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (28 calls)"})
        self.assertEqual(cls({"filepath": "a"}, o)[:2], ("D", "D_BudgetExceeded"))

    def test_D_policy(self):
        o = json.dumps({"status": "error", "error_type": "PolicyError", "error_message": "editing test files is not allowed"})
        self.assertEqual(cls({"filepath": "tests/a.py"}, o)[0], "D")

    def test_E(self):
        o = json.dumps({"status": "error", "error_type": "FileEditError", "error_message": "No changes to apply."})
        self.assertEqual(cls({"filepath": "a"}, o)[0], "E")


class TestAnalyzeTrace(unittest.TestCase):
    def _trace(self, steps):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"steps": steps}, f)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_read_then_failed_edit_and_elapsed_delta(self):
        def step(name, args, obs, el):
            return {"tool_calls": [{"function_name": name, "arguments": args, "extra": {"elapsed_s": el}}],
                    "observation": {"content": json.dumps(obs)}}
        steps = [step("read_file", {"filepath": "x"}, {"status": "ok", "content": "def f():\n    return 1\n"}, 10.0),
                 step("edit_file", {"filepath": "x", "old_string": "def f():\n  return 1", "new_string": "z"},
                      {"status": "error", "error_type": "FileEditError", "error_message": "Failed to replace: old_string not found."}, 25.0),
                 step("edit_file", {"filepath": "x", "old_string": "return 1", "new_string": "return 2"}, {"status": "ok"}, 30.0)]
        ev = E.analyze_trace(self._trace(steps))
        self.assertEqual(len(ev), 2)
        self.assertEqual(ev[0]["sub"], "B_whitespace")
        self.assertAlmostEqual(ev[0]["elapsed_s"], 15.0)  # 누적값의 차이
        self.assertFalse(ev[1]["failed"])


class TestRealData(unittest.TestCase):
    """실제 자료 대조: v23 비교 v10 63/26, v23 72/(우리 정의) 22. 자료가 없으면 건너뜀."""

    def test_v23_counts(self):
        if not os.path.isdir(os.path.join(ROOT, "data/compare_v23_gpu/compare")):
            self.skipTest("data missing")
        tot = E.summarize([r for r in E.run_all() if r["src"] == "v23"])
        self.assertEqual((tot[("v23", "v10_temp10")]["attempts"], tot[("v23", "v10_temp10")]["fail"]), (63, 26))
        self.assertEqual((tot[("v23", "v23_sibling")]["attempts"], tot[("v23", "v23_sibling")]["fail"]), (72, 22))


if __name__ == "__main__":
    unittest.main()
