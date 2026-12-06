"""analysis/sibling_check.py 단위 테스트 (가짜 패치). 실행: /opt/anaconda3/bin/python -m pytest tests/sibling_check -q"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'analysis'))
import sibling_check as S  # noqa: E402

BASE = "\n".join(f"line{i} = alpha_{i}" for i in range(1, 60))


def mk(path, hunks):
    """hunks: [(old_start, [(op, text)])] -> unified diff 텍스트"""
    out = [f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}"]
    for start, body in hunks:
        n_old = sum(1 for o, _ in body if o in ' -')
        n_new = sum(1 for o, _ in body if o in ' +')
        out.append(f"@@ -{start},{n_old} +{start},{n_new} @@")
        out += [o + t for o, t in body]
    return "\n".join(out) + "\n"


GOLD = mk('pkg/mod.py', [
    (10, [(' ', 'ctx_a'), ('-', 'old_handler_one(value)'), ('+', 'new_handler_one(value)'), (' ', 'ctx_b')]),
    (40, [(' ', 'ctx_c'), ('-', 'old_handler_two(value)'), ('+', 'new_handler_two(value)'), (' ', 'ctx_d')]),
])


def test_full_overlap():
    agent = mk('pkg/mod.py', [(10, [('-', 'x'), ('+', 'y')]), (40, [('-', 'x'), ('+', 'y')])])
    r = S.analyze(GOLD, agent)
    assert r['landed'] and r['cov'] == 1.0 and r['n_missed'] == 0 and r['sibling_missed'] == []


def test_no_overlap_other_file():
    agent = mk('pkg/other.py', [(10, [('-', 'zzzz'), ('+', 'qqqq')])])
    r = S.analyze(GOLD, agent)
    assert not r['landed'] and r['cov'] == 0.0 and r['n_missed'] == 2 and r['sibling_missed'] == []


def test_same_file_no_overlap_no_shared_identifier():
    agent = mk('pkg/mod.py', [(25, [('-', 'unrelated_thing = 1'), ('+', 'unrelated_thing = 2')])])
    r = S.analyze(GOLD, agent)
    assert r['landed'] and r['cov'] == 0.0 and r['sibling_missed'] == []


def test_sibling_identifier_found():
    # 첫 hunk만 고치고 둘째 hunk(old_handler_two)와 같은 식별자를 쓴 줄을 바꿈
    agent = mk('pkg/mod.py', [(10, [('-', 'old_handler_one(value)'), ('+', 'new_handler_two(value)')])])
    r = S.analyze(GOLD, agent)
    assert r['cov'] == 0.5 and r['n_missed'] == 1
    assert r['sibling_missed'] == [('pkg/mod.py', 1)]


def test_short_and_keyword_identifiers_ignored():
    # 'value'는 5자라 공통이지만 base 쪽에 있어야 함; 키워드/3자 이하는 무시
    ids = S.ids_of(['def foo(self, abc): return None  # print'])
    assert ids == set()


def test_ratio():
    agent = mk('pkg/mod.py', [(10, [('-', 'a'), ('-', 'b'), ('+', 'c'), ('+', 'd')])])
    r = S.analyze(GOLD, agent)
    assert r['ratio'] == 4 / 4  # gold: 2 hunk x (1 del + 1 add) = 4


def test_tests_files_excluded():
    gold = mk('tests/test_x.py', [(1, [('-', 'a'), ('+', 'b')])])
    assert S.analyze(gold, GOLD)['n_hunks'] == 0


ISSUE = "bug\n```python\nresult = compute_thing(1,  2)\nprint(result)\n```\nend"


def test_issue_code_copy():
    agent = mk('pkg/mod.py', [(1, [('+', '    result = compute_thing(1, 2)')])])
    assert S.copied_issue_code(agent, ISSUE)
    assert not S.copied_issue_code(agent, ISSUE.replace('compute_thing', 'other_thing'))
    assert not S.copied_issue_code(mk('pkg/mod.py', [(1, [('+', 'x = 1')])]), ISSUE)
    assert not S.copied_issue_code(agent, "no code block here")


def test_issue_code_copy_ignores_tests_dir():
    agent = mk('tests/test_a.py', [(1, [('+', 'result = compute_thing(1, 2)')])])
    assert not S.copied_issue_code(agent, ISSUE)


def test_control_rate_counts():
    k, n = S.control_rate([GOLD], {'old_handler_one'})
    assert (k, n) == (1, 2)
