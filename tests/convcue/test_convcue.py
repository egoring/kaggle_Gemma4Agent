"""convcue 단위 테스트: 스냅샷·trace 없이 순수 함수만."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'analysis'))
import convcue as cc  # noqa: E402

TP = '''diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
@@ -10,3 +10,22 @@ def test_old():
     assert 1 == 1
+
+def test_raises_case():
+    with pytest.raises(ValueError, match="bad"):
+        f(1)
+    with pytest.raises((KeyError, errors.MyError)):
+        g()
+
+def test_eq_case():
+    assert obj.status == "done"
+    assert obj.count == 4242
+    assert result.render(width=3) == [
+        "abcdef",
+        "ghi",
+    ]
+    assert flag is True
+
+class T(unittest.TestCase):
+    def test_unittest_case(self):
+        self.assertEqual(x.value_str, "hello")
+        self.assertRaises(TypeError, h)
+
+def helper_not_a_test():
+    assert thing.hidden == "zzzz"
'''


def toks(tp=TP):
    r = cc.extract_gold_tokens(tp)
    return ({(e['token'], e['kind']) for e in r['behavior']}, {(e['token'], e['kind'], e['why']) for e in r['generic']})


def test_raises_exception_names():
    beh, _ = toks()
    assert ('ValueError', 'exc') in beh
    assert ('KeyError', 'exc') in beh and ('MyError', 'exc') in beh  # 튜플·점 표기
    assert ('TypeError', 'exc') in beh  # unittest assertRaises


def test_eq_literals_and_attrs():
    beh, _ = toks()
    assert ('done', 'lit') in beh and ("4242", "lit") in beh
    assert ('abcdef', 'lit') in beh and ('ghi', 'lit') in beh  # 여러 줄 리스트 리터럴
    assert ('hello', 'lit') in beh  # assertEqual
    for a in ('status', 'count', 'render', 'value_str'):
        assert (a, 'attr') in beh, a


def test_helper_non_test_function_excluded():
    beh, gen = toks()
    assert ('zzzz', 'lit') not in beh and ('hidden', 'attr') not in beh


def test_generic_tokens_separated():
    # True, 길이 2 이하 ('3' 은 숫자 한 자리), 1/0, 빈 문자열, 기계 이름(value)은 별도 칸
    tp = '''+++ b/tests/test_y.py
@@ -1,1 +1,9 @@ def test_a():
+def test_gen():
+    assert x.flag == True
+    assert len(y) == 3
+    assert z == ""
+    assert z == 0
+    assert z == 1
+    assert w.name == "ab"
+    assert e.value == "keepme"
'''
    beh, gen = toks(tp)
    gen_toks = {(t, k) for t, k, _ in gen}
    assert ('True', 'lit') in gen_toks and ('3', 'lit') in gen_toks and ('', 'lit') in gen_toks
    assert ('0', 'lit') in gen_toks and ('1', 'lit') in gen_toks and ('ab', 'lit') in gen_toks
    assert ('value', 'attr') in gen_toks  # 기계 이름
    assert beh == {('flag', 'attr'), ('name', 'attr'), ('keepme', 'lit')}
    assert cc.is_generic('None', 'lit') and cc.is_generic('xy', 'attr') and not cc.is_generic('ValueError', 'exc')


def test_paired_test_file_rule():
    repo = ['rich/text.py', 'tests/test_text.py', 'tests/sub/test_text.py', 'tests/test_texts_other.py',
            'rich/_ratio.py', 'tests/test_ratio.py', 'tests/test_application.py', 'fastapi/applications.py', 'docs/test_text.py_x']
    assert cc.paired_test_files('rich/text.py', repo) == ['tests/sub/test_text.py', 'tests/test_text.py']
    assert cc.paired_test_files('rich/_ratio.py', repo) == ['tests/test_ratio.py']  # 앞 '_' 제거
    assert cc.paired_test_files('fastapi/applications.py', repo) == ['tests/test_application.py']  # 끝 s 제거 변형
    assert cc.paired_test_files('rich/__init__.py', repo) == []
    assert cc.paired_test_files('rich/segment.py', repo) == []


def test_scope_membership_and_siblings():
    repo = ['rich/a.py', 'rich/b.py', 'rich/sub/c.py', 'tests/test_a.py', 'rich/test_like.py']
    assert cc.same_package_siblings('rich/a.py', repo) == ['rich/b.py']  # 같은 디렉터리, 자신·테스트·하위 패키지 제외
    assert cc.scope_of('rich/a.py', {'rich/a.py'}, {'tests/test_a.py'}, {'rich/b.py'}) == ['a']
    assert cc.scope_of('tests/test_a.py', {'rich/a.py'}, {'tests/test_a.py'}, {'rich/b.py'}) == ['b']
    assert cc.scope_of('rich/b.py', {'rich/a.py'}, {'tests/test_a.py'}, {'rich/b.py'}) == ['c']
    assert cc.scope_of('x.py', {'a'}, {'b'}, {'c'}) == []


def test_gold_new_file_vs_modified():
    gp = '''diff --git a/rich/old.py b/rich/old.py
--- a/rich/old.py
+++ b/rich/old.py
@@ -1,2 +1,3 @@
 x
diff --git a/rich/new1.py b/rich/new1.py
new file mode 100644
--- /dev/null
+++ b/rich/new1.py
@@ -0,0 +1,2 @@
+a
diff --git a/rich/new2.py b/rich/new2.py
--- a/rich/new2.py
+++ b/rich/new2.py
@@ -0,0 +1,2 @@
+a
'''
    assert cc.gold_src_files(gp) == ['rich/old.py']
    assert cc.gold_new_src_files(gp) == ['rich/new1.py', 'rich/new2.py']


def test_search_hits_only_base_lines():
    files = {'rich/m.py': 'def f():\n    raise ValueError("x")\n    y = obj.status\n', 'tests/test_m.py': 'assert a == 42\n'}
    toks_ = [dict(token='ValueError', kind='exc'), dict(token='status', kind='attr'), dict(token='42', kind='lit'), dict(token='Missing', kind='exc')]
    h = cc.search_hits(toks_, files)
    assert {(x['token'], x['file'], x['line']) for x in h} == {('ValueError', 'rich/m.py', 2), ('status', 'rich/m.py', 3), ('42', 'tests/test_m.py', 1)}
    # 숫자는 단어 경계: 142 에는 42 가 적중하지 않는다
    assert cc.search_hits([dict(token='42', kind='lit')], {'t.py': 'x = 142\n'}) == []
    # strict: 예외는 raise/raises 문맥만
    f2 = {'m.py': 'except ValueError:\nraise ValueError\n'}
    assert [x['line'] for x in cc.search_hits([dict(token='ValueError', kind='exc')], f2, strict=True)] == [2]
    assert [x['line'] for x in cc.search_hits([dict(token='ValueError', kind='exc')], f2)] == [1, 2]


def _tc(fn, **a):
    return dict(function_name=fn, arguments=a)


def _step(tcs, content):
    import json
    return dict(tool_calls=tcs, observation=dict(content=json.dumps(content)))


def test_views_and_labels():
    steps = [
        _step([_tc('read_file', filepath='rich/m.py', start_line=10, end_line=14)], dict(status='ok', content='\n'.join(['l'] * 5))),
        _step([_tc('run_command', command='grep -n "ValueError" rich/other.py')], dict(status='ok', stdout='7:    raise ValueError\n')),
        _step([_tc('run_command', command='git grep "status" -- "*.py"')], dict(status='ok', stdout='rich/third.py:    y = obj.status\n')),
        _step([_tc('run_command', command="sed -n '3,5p' tests/test_m.py")], dict(status='ok', stdout='a\nb\nc\n')),
    ]
    v = cc.views_from_steps(steps)
    assert (1, 'rich/m.py', 10, 14) in v['ranges']
    assert (2, 'rich/other.py', 7) in v['pathlines']
    assert (3, 'rich/third.py', '    y = obj.status') in v['pathcontent']
    assert (4, 'tests/test_m.py', 3, 5) in v['ranges']
    hit = lambda f, l: dict(file=f, line=l)
    assert cc.hit_seen(hit('rich/m.py', 12), v) and not cc.hit_seen(hit('rich/m.py', 15), v)
    assert cc.hit_seen(hit('rich/other.py', 7), v) and not cc.hit_seen(hit('rich/other.py', 8), v)
    lt = {('rich/third.py', 20): '    y = obj.status'}
    assert cc.hit_seen(hit('rich/third.py', 20), v, lt['rich/third.py', 20])  # 번호 없는 grep 은 줄 내용으로
    # 편집 전 관찰만
    assert not cc.hit_seen(hit('tests/test_m.py', 4), v, None, max_call=4) and cc.hit_seen(hit('tests/test_m.py', 4), v, None, max_call=5)
    # 라벨
    hs = {'a': [], 'b': [dict(file='tests/test_m.py', line=4)], 'c': [dict(file='rich/zzz.py', line=1)]}
    lab, nh, ns, sc, _st = cc.label_run(hs, v, {})
    assert (lab, nh, ns, sc) == ('C-seen', 2, 1, ['b'])
    assert cc.label_run({'a': [], 'b': [], 'c': [dict(file='rich/zzz.py', line=1)]}, v, {})[0] == 'C-unseen'
    assert cc.label_run({'a': [], 'b': [], 'c': []}, v, {})[0] == 'C-absent'
    assert cc.label_run(hs, v, {}, scopes=('c',))[0] == 'C-unseen'  # 범위 한정
    assert cc.label_run(hs, v, {}, max_call=4)[0] == 'C-unseen'


def test_go_metrics_and_task_weighting():
    m = cc.go_metrics(dict(n=10, **{'C-seen': 3, 'C-unseen': 3, 'C-absent': 4}))
    assert m['cue_rate'] == 0.6 and m['unseen_among_cue'] == 0.5 and m['absent_rate'] == 0.4
    runs = {'t1': [dict(L='C-seen'), dict(L='C-unseen')], 't2': [dict(L='C-absent')]}
    tw, n = cc.task_weighted(runs, 'L')
    assert n == 2 and tw == {'C-seen': 0.25, 'C-unseen': 0.25, 'C-absent': 0.5}


NEST_TP = '''diff --git a/tests/test_n.py b/tests/test_n.py
--- a/tests/test_n.py
+++ b/tests/test_n.py
@@ -1,3 +1,20 @@ def test_old():
     pass
+
+def test_nested():
+    app = make()
+
+    @app.get("/")
+    def read_root():
+        return 1
+
+    class FakeFile:
+        def isatty(self):
+            return True
+
+    assert resp.is_terminal == "yes_term"
+    with pytest.raises(NestedError):
+        run(FakeFile())
+
+def helper_after():
+    assert thing.hidden == "zzzz"
+
+def test_after():
+    assert x.after_attr == "after_lit"
'''


def test_nested_def_does_not_drop_later_assertions():
    t = cc.extract_gold_tokens(NEST_TP)['behavior']
    names = {e['token'] for e in t}
    assert {'NestedError', 'is_terminal', 'yes_term'} <= names  # 중첩 함수·클래스 메서드 뒤 단언


def test_same_indent_def_switches_function():
    t = cc.extract_gold_tokens(NEST_TP)['behavior']
    names = {e['token'] for e in t}
    assert 'zzzz' not in names and 'hidden' not in names  # 비-test 함수 단언 제외
    assert {'after_attr', 'after_lit'} <= names  # 다음 test 함수는 다시 잡힘


def test_label_run_kinds_and_seen_tokens():
    v = dict(ranges=[(1, 'a.py', 1, 5)], pathlines=[], pathcontent=[], texts=[])
    hs = {'a': [dict(file='a.py', line=3, kind='attr', token='file'), dict(file='b.py', line=9, kind='exc', token='MyErr')], 'b': [], 'c': []}
    lab, nh, ns, sc, st = cc.label_run(hs, v, {})
    assert lab == 'C-seen' and st == ['attr:file']
    lab2, _, _, _, st2 = cc.label_run(hs, v, {}, kinds=('exc', 'lit'))
    assert lab2 == 'C-unseen' and st2 == []
