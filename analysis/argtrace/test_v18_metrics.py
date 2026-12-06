"""v18 조건 재생 지표 (c)~(f) 단위 검증 (t_4f86bc00) — python3 analysis/argtrace/test_v18_metrics.py

지어낸 예시만 쓴다(대회 본문 없음). 도구 호출 원문은 gemma4 형식(<|tool_call>call:이름{키:<|"|>값<|"|>})으로 만들어 실제 파서 경로로 통과시킨다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_lib as RL  # noqa: E402
import replay_v18_lib as V  # noqa: E402

D = RL.D
ROOT = os.path.dirname(os.path.dirname(HERE))
REQ = RL.required_keys(json.load(open(os.path.join(ROOT, "data/replay/tools_v18_cmdedit.json"))))
PASSN = FAILN = 0


def check(name, cond, extra=""):
    global PASSN, FAILN
    if cond:
        PASSN += 1
    else:
        FAILN += 1
        print("FAIL", name, extra)


def call(name, **kw):
    body = ",".join(f"{k}:{D}{v}{D}" for k, v in kw.items())
    return f"<|channel>thought\nplan<channel|><|tool_call>call:{name}{{{body}}}<tool_call|>"


GOOD = "python3 - <<'PY'\np = \"a.py\"; s = open(p).read()\nold = '''x = 1'''\nnew = '''x = 2'''\nassert s.count(old) == 1, s.count(old)\nopen(p, \"w\").write(s.replace(old, new)); print(\"edited\", p)\nPY"
BADSYN = "python3 - <<'PY'\np = \"a.py\"; s = open(p).read()\nold = '''x = 1'''\nnew = '''x = (2'''\nopen(p, \"w\").write(s.replace(old, new)\nPY"
INDENTED = "  python3 - <<'PY'\n  p = \"a.py\"; s = open(p).read()\n  open(p, \"w\").write(s)\n  PY"       # 프롬프트의 들여쓴 예시를 그대로 베낌
NOASSERT = "python3 - <<'PY'\np = \"a.py\"; s = open(p).read()\nopen(p, \"w\").write(s.replace('x = 1', 'x = 2'))\nPY"
INDENT_CLOSER = "python3 - <<'PY'\np = \"a.py\"; s = open(p).read()\nopen(p, \"w\").write(s)\n  PY"   # 본문은 들여쓰지 않았지만 종료 줄만 들여씀 -> 종결 안 됨
NEWFILE = "python3 - <<'PY'\nopen(\"new.py\", \"w\").write('x = 1\\n')\nPY"
READONLY = "git grep -n foo -- '*.py' | head -20 2>&1 > /dev/null; pytest tests/t.py -q > /tmp/o.txt 2>&1"
CAT = "cat > a.py <<'EOF'\nx = 1\nEOF"

# --- edit_attempt 단위
a = V.edit_attempt(GOOD)
check("good.is_edit", a["is_edit"] and "py_write" in a["kinds"], a)
check("good.syntax", a["syntax_valid"] is True, a)
check("good.assert", a["uses_replace"] is True and a["has_count_assert"] is True, a)
a = V.edit_attempt(BADSYN)
check("badsyn.is_edit", a["is_edit"], a)
check("badsyn.syntax_invalid", a["syntax_valid"] is False, a)
check("badsyn.assert_missing", a["has_count_assert"] is False, a)
a = V.edit_attempt(INDENTED)
check("indented.syntax_invalid", a["is_edit"] and a["syntax_valid"] is False, a)       # unexpected indent
a = V.edit_attempt(INDENT_CLOSER)
check("indented_closer.syntax_invalid", a["is_edit"] and a["syntax_valid"] is False, a)   # 종료 줄 `  PY` 가 본문에 들어가 IndentationError
a = V.edit_attempt("python3 -c 'print(1 > 0)'")
check("quote.python_c_gt_not_edit", not a["is_edit"], a)
a = V.edit_attempt("grep -n \"a > b\" a.py")
check("quote.grep_gt_not_edit", not a["is_edit"], a)
a = V.edit_attempt("echo 'x' > a.py")
check("quote.echo_redirect_is_edit", a["is_edit"] and a["kinds"] == ["redirect"] and a["nonpython_edit"], a)
a = V.edit_attempt("echo \"sed -i x\" ; echo 'a | tee b'")
check("quote.sed_tee_in_quotes_not_edit", not a["is_edit"], a)
a = V.edit_attempt(NOASSERT)
check("noassert", a["is_edit"] and a["syntax_valid"] is True and a["uses_replace"] and a["has_count_assert"] is False, a)
a = V.edit_attempt(NEWFILE)
check("newfile", a["is_edit"] and a["syntax_valid"] is True and a["uses_replace"] is False and a["has_count_assert"] is None, a)
a = V.edit_attempt("sed -i '' 's/foo/bar/' src/a.py")
check("sed_i", a["is_edit"] and a["kinds"] == ["sed_i"] and a["syntax_valid"] is None and a["nonpython_edit"], a)
a = V.edit_attempt("sed -i.bak -e 's/foo/bar/' src/a.py")
check("sed_i2", a["is_edit"] and "sed_i" in a["kinds"], a)
a = V.edit_attempt("echo hi > src/a.py")
check("redirect", a["is_edit"] and a["kinds"] == ["redirect"] and a["nonpython_edit"], a)
a = V.edit_attempt("echo hi >> notes.txt")
check("append_redirect", a["is_edit"], a)
a = V.edit_attempt(CAT)
check("cat_heredoc", a["is_edit"] and "redirect" in a["kinds"] and a["syntax_valid"] is None, a)
a = V.edit_attempt(READONLY)
check("readonly_not_edit", not a["is_edit"], a)
a = V.edit_attempt("pytest tests/t.py -k a -x 2>&1 | tail -20")
check("pytest_not_edit", not a["is_edit"], a)
a = V.edit_attempt("python3 -c \"open('a.py','w').write('x=1')\"")
check("dash_c", a["is_edit"] and a["syntax_valid"] is True and a["n_py_bodies"] == 1, a)
a = V.edit_attempt("python3 - <<'PY'\nprint(open('a.py').read())\nPY")
check("py_read_only", not a["is_edit"], a)
a = V.edit_attempt("python3 - <<'PY'\nfrom pathlib import Path\nPath('a.py').write_text('x')\nPY")
check("write_text", a["is_edit"] and "py_write" in a["kinds"], a)
a = V.edit_attempt(None)
check("none_command", not a["is_edit"], a)

# --- sample_metrics (파서 경로 포함)
m = V.sample_metrics(call("run_command", command=GOOD), REQ)
check("m.good", m["has_call"] and m["tools"] == ["run_command"] and not m["broken"] and not m["missing_tool_call"] and m["edit_attempt"] and m["syntax_valid"] is True and m["count_assert"] is True, m)
m = V.sample_metrics(call("run_command", command=BADSYN), REQ)
check("m.badsyn", m["edit_attempt"] and m["syntax_valid"] is False, m)
m = V.sample_metrics(call("run_command", command="sed -i '' 's/a/b/' x.py"), REQ)
check("m.sed", m["edit_attempt"] and m["syntax_valid"] is None and m["nonpython_edit"], m)
m = V.sample_metrics(call("edit_file", filepath="a.py", old_string="x", new_string="y"), REQ)
check("m.edit_file", m["has_call"] and m["missing_tool_call"] and m["missing_tools"] == ["edit_file"] and not m["edit_attempt"] and not m["broken"], m)
m = V.sample_metrics(call("write_file", filepath="a.py", content="x"), REQ)
check("m.write_file", m["missing_tool_call"] and m["missing_tools"] == ["write_file"], m)
m = V.sample_metrics(call("run_command", command=NOASSERT), REQ)
check("m.noassert", m["edit_attempt"] and m["count_assert"] is False, m)
m = V.sample_metrics(call("read_file", filepath="a.py"), REQ)
check("m.read", m["has_call"] and not m["edit_attempt"] and not m["missing_tool_call"] and m["tools"] == ["read_file"], m)
m = V.sample_metrics("<|channel>thought\nno call", REQ)
check("m.nocall", not m["has_call"] and not m["missing_tool_call"] and not m["edit_attempt"], m)
bad = f"<|channel>thought\nplan<channel|><|tool_call>call:run_command{{command:{D}ls`,x:{D}}}<tool_call|>"
m = V.sample_metrics(bad, REQ)
check("m.broken_b", m["broken"], m)

# --- 판정 로직 (합성 레코드)
def rec(site, grp, cond, broken, **kw):
    r = dict(site_id=site, group=grp, cond=cond, has_call=True, broken=broken, closer="none", tools=["run_command"], shape=None, finish_reason="stop", status="broken" if broken else "clean",
             missing_tool_call=False, missing_tools=[], edit_attempt=False, edit_kinds=[], syntax_valid=None, nonpython_edit=False, count_assert=None, run_command_calls=1,
             raw_unbalanced=False, merged_closer_tokens=0)
    r.update(kw)
    return r


def synth(a2b, cb, a2n, cn, miss=0, edits=0, valid=0):
    rs = []
    for i in range(100):
        rs.append(rec("b01", "broken", "A2", i < a2b))
        rs.append(rec("b01", "broken", "C", i < cb, missing_tool_call=i < miss, missing_tools=["edit_file"] if i < miss else [],
                      edit_attempt=i < edits, syntax_valid=(i < valid) if i < edits else None, nonpython_edit=False))
        rs.append(rec("n01", "normal", "A2", i < a2n))
        rs.append(rec("n01", "normal", "C", i < cn))
    return rs


j = V.judge(synth(20, 8, 10, 15, miss=5, edits=20, valid=18))
check("j.pass", j["PASS"] and not j["FAIL"] and j["parts"]["C_broken_le_half_A2_broken"], j["parts"])
j = V.judge(synth(20, 11, 10, 15, miss=5, edits=20, valid=18))
check("j.fail_broken", j["FAIL"] and j["parts"]["C_broken_le_half_A2_broken"] is False, j["parts"])
j = V.judge(synth(20, 8, 10, 21, miss=5, edits=20, valid=18))
check("j.fail_normal", j["FAIL"] and j["parts"]["C_normal_le_A2_normal_plus_010"] is False, j["parts"])
j = V.judge(synth(20, 8, 10, 15, miss=25, edits=20, valid=18))
check("j.fail_missing", j["FAIL"] and j["parts"]["missing_tool_le_010"] is False, j["parts"])
j = V.judge(synth(20, 8, 10, 15, miss=5, edits=20, valid=15))
check("j.fail_syntax", j["FAIL"] and j["parts"]["syntax_valid_ge_080"] is False, j["parts"])
j = V.judge(synth(20, 8, 10, 15, miss=5, edits=9, valid=0))
check("j.small_sample_excluded", j["PASS"] and isinstance(j["parts"]["syntax_valid_ge_080"], str), j["parts"])
# 비 python 편집(sed -i 등) 24건, python 본문 편집 0건, 나머지 3항목 충족 -> 표본 부족으로 빼고 PASS (이전 구현은 FAIL 로 뒤집혔다)
def synth_np(nonpy):
    rs = synth(20, 8, 10, 15, miss=5)
    k = 0
    for r in rs:
        if r["cond"] == "C" and r["site_id"] == "b01" and k < nonpy:
            r.update(edit_attempt=True, syntax_valid=None, nonpython_edit=True, edit_kinds=["sed_i"])
            k += 1
    return rs


j = V.judge(synth_np(24))
check("j.nonpython_only_sample_short", j["PASS"] and isinstance(j["parts"]["syntax_valid_ge_080"], str)
      and "24건" in j["parts"]["syntax_valid_ge_080"] and "비 python 24건" in j["parts"]["syntax_valid_ge_080"] and "python 본문 편집 시도 0건" in j["parts"]["syntax_valid_ge_080"], j["parts"])
j = V.judge(synth(14, 0, 10, 10))
check("j.r0_fail", (not j["PASS"]) and (not j["FAIL"]) and "R0'" in j["verdict"], j["verdict"])
j = V.judge(synth(15, 7, 10, 15, miss=0, edits=0))      # 경계: 0.15 에서 R0' 통과, C 0.07 ≤ 0.075
check("j.boundary", j["R0p"] == 0.15 and j["PASS"], (j["R0p"], j["parts"]))
S = V.summarize_v18(synth(20, 8, 10, 15), {"b01": {"group": "broken", "valid": True}, "n01": {"group": "normal", "valid": True}})
check("summarize.keys", S["PASS"] and "between_replay_variation" in S and "sensitivity_valid_sites_only" in S, list(S))

print(f"test_v18_metrics: {PASSN} passed, {FAILN} failed")
print("RESULT", "PASS" if FAILN == 0 else "FAIL")
sys.exit(1 if FAILN else 0)
