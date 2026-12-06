"""analysis/indeprepro.py 단위 테스트 (t_adc8dcf6). 실행: /opt/anaconda3/bin/python -m pytest tests/indeprepro -q"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'analysis'))
import indeprepro as I  # noqa: E402


def step(name, args, content):
    """trace step 하나 (도구 호출 1개 + 관찰)"""
    return {'tool_calls': [{'function_name': name, 'arguments': args}], 'observation': {'content': json.dumps(content)}}


def ok(out='', rc=0):
    return {'status': 'ok', 'stdout': out, 'stderr': '', 'exit_code': rc}


def err(msg, rc=1):
    return {'status': 'error', 'error_type': 'CommandError', 'error_message': msg, 'details': {'stdout': '', 'stderr': msg, 'exit_code': rc}}


EXISTING = {'pkg/mod.py'}
IDENT = frozenset({'target_fn'})


def run(steps):
    return I.extract_run(steps, EXISTING, IDENT, frozenset({'test_mod.py'}))


# ---- 1. 산출물 복원 -------------------------------------------------------------------------
def test_restore_write_file_with_edit_and_last_content():
    steps = [
        step('write_file', {'filepath': 'repro.py', 'content': 'from pkg.mod import target_fn\nprint(target_fn(1))\n'}, {'status': 'ok'}),
        step('edit_file', {'filepath': 'repro.py', 'old_string': 'target_fn(1)', 'new_string': 'target_fn(2)'}, {'status': 'ok'}),
        step('run_command', {'command': 'python3 repro.py'}, ok('3')),
    ]
    r = run(steps)
    (a,) = r['artifacts']
    assert a['kind'] == 'file' and a['path'] == 'repro.py'
    assert 'target_fn(2)' in a['content'] and 'target_fn(1)' not in a['content']  # 마지막 내용
    assert a['relevant'] and a['relevant_ids'] == ['target_fn']
    assert [e['call'] for e in a['execs']] == [3]
    assert r['first_src_edit_call'] is None  # repro.py 편집은 소스 편집이 아니다


def test_restore_heredoc_and_python_c_and_pytest():
    steps = [
        step('run_command', {'command': "cat > chk.py <<'EOF'\nfrom pkg.mod import target_fn\nassert target_fn() == 5\nEOF\npython3 chk.py"}, err('Traceback\nAssertionError')),
        step('run_command', {'command': 'python3 -c "from pkg.mod import target_fn; print(target_fn())"'}, ok('5')),
        step('run_command', {'command': 'python -m pytest tests/test_mod.py -q'}, ok('1 passed')),
        step('run_command', {'command': "python3 - <<'PY'\nimport pkg.mod\nprint(pkg.mod.target_fn)\nPY"}, ok('x')),
    ]
    r = run(steps)
    kinds = [a['kind'] for a in r['artifacts']]
    assert kinds == ['file', 'inline', 'pytest_cmd', 'inline']
    f, i1, pt, i2 = r['artifacts']
    assert 'assert target_fn() == 5' in f['content'] and f['execs'][0]['failed']
    assert i1['content'].startswith('from pkg.mod import target_fn')
    assert pt['relevant'] and pt['relevant_gold_test_files'] == ['test_mod.py']
    assert 'pkg.mod.target_fn' in i2['content']


def test_echo_redirect_and_timeout_prefix():
    steps = [
        step('run_command', {'command': "echo 'from pkg.mod import target_fn; print(target_fn())' > r.py"}, ok()),
        step('run_command', {'command': 'timeout 10s python3 r.py'}, err('Traceback (most recent call last)')),
    ]
    (a,) = run(steps)['artifacts']
    assert a['path'] == 'r.py' and 'target_fn' in a['content'] and a['execs'][0]['failed']


# ---- 2. 편집 전후 판정 -----------------------------------------------------------------------
def test_pre_edit_fail_gives_T2_and_post_edit_gives_T1():
    pre = [
        step('write_file', {'filepath': 'repro.py', 'content': 'from pkg.mod import target_fn\nassert target_fn() == 2\n'}, {'status': 'ok'}),
        step('run_command', {'command': 'python3 repro.py'}, err('Traceback (most recent call last)\nAssertionError')),
        step('read_file', {'filepath': 'pkg/mod.py'}, {'status': 'ok', 'content': 'x'}),
        step('edit_file', {'filepath': 'pkg/mod.py', 'old_string': 'a', 'new_string': 'b'}, {'status': 'ok', 'diff': ''}),
        step('run_command', {'command': 'python3 repro.py'}, ok('')),
    ]
    r = run(pre)
    assert r['first_src_edit_call'] == 4
    (a,) = r['artifacts']
    assert a['written_before_first_edit'] is True
    assert I.artifact_pre_edit(a, 4) == (True, True)
    assert I.t_label(r['artifacts'], 4) == 'T2'
    # 같은 검증을 편집 뒤에만 쓰면 T1, 편집 전 실행이 통과여도 T1
    post = [pre[2], pre[3]] + [pre[0], pre[1]]
    r2 = run(post)
    assert r2['first_src_edit_call'] == 2
    assert I.t_label(r2['artifacts'], 2) == 'T1'
    assert r2['artifacts'][0]['written_before_first_edit'] is False
    passing = [pre[0], step('run_command', {'command': 'python3 repro.py'}, ok('')), pre[2], pre[3]]
    r3 = run(passing)
    assert I.t_label(r3['artifacts'], r3['first_src_edit_call']) == 'T1'


def test_failed_edit_is_not_source_edit_and_irrelevant_is_T0():
    steps = [
        step('edit_file', {'filepath': 'pkg/mod.py', 'new_string': 'b'}, {'error': 'mandatory old_string'}),
        step('write_file', {'filepath': 'other.py', 'content': 'print(1)\n'}, {'status': 'ok'}),
        step('run_command', {'command': 'python3 other.py'}, ok('1')),
    ]
    r = run(steps)
    assert r['first_src_edit_call'] is None
    assert I.t_label(r['artifacts'], r['first_src_edit_call']) == 'T0'  # 바뀐 API 를 안 부름
    assert I.t_label(r['artifacts'], r['first_src_edit_call'], relevant_only=False) == 'T1'
    assert I.t_label([], None) == 'T0'


def test_source_rewriting_script_counts_as_edit_not_verification():
    steps = [
        step('run_command', {'command': "cat <<'EOF' > fix.py\np='pkg/mod.py'\nopen(p,'w').write('x')\nEOF\npython3 fix.py"}, ok('')),
    ]
    r = run(steps)
    assert r['artifacts'] == [] and r['first_src_edit_call'] == 1 and r['mutator_scripts'] == 1


# ---- 3. 변별력 라벨 ---------------------------------------------------------------------------
def test_d_label_rules():
    def st(a, g, e=True):
        return {'empty': {'failed': e}, 'agent': a if isinstance(a, dict) else {'failed': a}, 'gold': g if isinstance(g, dict) else {'failed': g}}
    assert I.d_label(st(True, False))[0] == 'D-good'
    assert I.d_label(st(True, True))[0] == 'D-good' and I.d_label(st(True, True))[1]['gold_also_fails'] is True
    assert I.d_label(st(False, False))[0] == 'D-weak'
    assert I.d_label(st(False, True))[0] == 'D-wrong'
    lab, _, why = I.d_label(st({'failed': None, 'unrun': 'timeout'}, False))
    assert lab == 'D-unrun' and 'timeout' in why
    assert I.d_label({'agent': {'failed': False}})[0] == 'D-unrun'
    assert I.is_failure(0, 'all good') is False and I.is_failure(1, '') and I.is_failure(0, 'Traceback (most recent call last)')


# ---- 4. 리터럴·식별자 추출 ---------------------------------------------------------------------
def test_feature_extraction_and_overlap():
    code = 'def test_x():\n    r = foo.bar(width=42, name="hello world")\n    assert r == "ok" and baz(3.5, 1) == 0\n'
    ids, strs, nums = I.extract_features(code)
    assert {'bar', 'baz', 'width', 'name'} <= ids and 'test_x' not in ids
    assert strs == {'hello world', 'ok'} and nums == {'42', '3.5'}  # 0, 1 은 제외
    ov = I.overlap_stats(code, 'x = foo.bar(width=42, name="hello world")\nprint("other")')
    assert ov['str_common'] == 1 and ov['num_common'] == 1 and ov['lit_common'] == 2
    assert 0 < ov['id_jaccard'] < 1
    tp = '--- a/tests/t.py\n+++ b/tests/t.py\n@@ -1,3 +1,7 @@ def test_a():\n     pass\n+def test_new():\n+    assert f("lit") == 7\n+\n+def helper():\n+    return "nope"\n'
    body = I.test_functions_added_text(tp)
    assert 'lit' in body and 'nope' not in body


def test_enclosing_names_and_issue_features():
    base = 'class A:\n    def meth(self):\n        x = 1\n        return x\n\n\ndef top():\n    return 2\n'
    patch = '--- a/p.py\n+++ b/p.py\n@@ -3,2 +3,3 @@ class A:\n         x = 1\n+        y = 2\n         return x\n'
    ids = I.gold_identifiers(patch, lambda f: base)
    assert ids == {'meth'}
    f = I.issue_features('Steps:\n```python\nfoo()\n```\nI expected "a" instead of "b".')
    assert f['code_block'] == 1 and f['expect_phrase'] == 1
    g = I.issue_features('It is broken, please fix.')
    assert g['specific_any'] == 0
