"""convcue (t_4544cc43): 요구사항 오해(D-wrong)의 정답 동작 단서가 저장소(base 스냅샷)에 있었나, 모델이 그 단서를 봤나. CPU만.

하위 명령:
  run   results/indeprepro/{summary_runs,runs}.json + data/raw/tasks.jsonl + data/raw/snapshots/*.tgz + trace
        -> results/convcue/{tokens,hits,runs,summary}.json, results/convcue/tables.md
순수 함수(extract_gold_tokens, is_generic, paired_test_files, search_hits, views_from_steps, label_run, ...)는
스냅샷·trace 없이 테스트된다. 정의는 docs/convcue_analysis.md §1.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import tarfile
import textwrap
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'results/convcue')
IND = os.path.join(ROOT, 'results/indeprepro')

# --------------------------------------------------------------------------- 일반 토큰
GENERIC_LITERALS = {'True', 'False', 'None', '0', '1', ''}
# pytest/unittest/mock 기계 이름: 정답 "동작"이 아니라 단언 도구라서 일반 토큰 칸에 둔다.
MACHINERY = {'raises', 'value', 'match', 'args', 'getvalue', 'call_args', 'return_value', 'called', 'call_count',
             'excinfo', 'exc_info', 'assert_called_with', 'assert_called_once_with', 'assert_called'}
RAISES_FUNCS = {'raises', 'assertRaises', 'assertRaisesRegex', 'warns', 'assertWarns'}
EQ_FUNCS = {'assertEqual', 'assertEquals', 'assertIs', 'assertIn', 'assertNotEqual', 'assertListEqual', 'assertDictEqual',
            'assertTupleEqual', 'assertSequenceEqual', 'assertCountEqual', 'assertAlmostEqual', 'assertIsNot', 'assertNotIn'}


def is_generic(tok, kind):
    """-> 일반 토큰이면 사유 문자열, 아니면 None."""
    if kind == 'lit' and tok in GENERIC_LITERALS:
        return 'generic_literal'
    if tok in GENERIC_LITERALS:
        return 'generic_literal'
    if len(tok) <= 2:
        return 'len<=2'
    if kind == 'attr' and tok in MACHINERY:
        return 'machinery'
    return None


# --------------------------------------------------------------------------- 정답 동작 토큰 추출
def is_test_path(p):
    return bool(re.search(r'(^|/)tests?/', p) or os.path.basename(p).startswith('test_') or p.endswith('_test.py'))


def new_side_statements(test_patch):
    """test_patch -> [(path, func_name|None, stmt_text, has_added)]: 단언/raises 문장(괄호 균형까지 이어 붙임). 바뀐 test 함수만.

    - 파일별로 hunk 의 새 쪽(문맥+추가) 줄을 읽는다. 함수 이름은 hunk 헤더, 그다음 def 줄로 갱신.
    - 문장 시작: assert / with pytest.raises / pytest.raises / self.assert*( / with self.assertRaises
    - 문장 안에 추가된 줄이 하나라도 있으면 '바뀐 단언'. 함수 이름이 test 로 시작하지 않으면 제외(이름 모르면 test 파일일 때만 허용).
    """
    res = []
    path = None
    func = None
    pending = None  # [path, func, lines, added, depth]
    func_indent = None  # 현재 함수 def 의 들여쓰기(더 깊은 중첩 def 는 함수를 바꾸지 않는다)

    def depth_of(s):
        s = re.sub(r'(\"\"\".*?\"\"\"|\'\'\'.*?\'\'\'|\"(?:[^\"\\\\\n]|\\\\.)*\"|\'(?:[^\'\\\\\n]|\\\\.)*\')', '', s)
        return sum(s.count(c) for c in '([{') - sum(s.count(c) for c in ')]}')

    def flush():
        nonlocal pending
        if pending:
            res.append((pending[0], pending[1], '\n'.join(pending[2]), pending[3]))
        pending = None

    start_re = re.compile(r'^\s*(?:assert\b|with\s+(?:pytest\.raises|self\.assertRaises\w*|pytest\.warns)|pytest\.raises|self\.assert\w+\s*\()')
    for ln in test_patch.splitlines():
        if ln.startswith('+++ b/'):
            flush(); path = ln[6:].strip(); func = None; func_indent = None; continue
        if ln.startswith(('diff --git', '--- ', 'index ', 'new file', 'deleted file', '+++ ')):
            flush(); continue
        m = re.match(r'@@ [^@]*@@ ?(.*)', ln)
        if m:
            flush()
            mm = re.search(r'(?:async\s+)?def\s+(\w+)', m.group(1))
            func = mm.group(1) if mm else None
            func_indent = (len(m.group(1)) - len(m.group(1).lstrip())) if mm else None
            continue
        if path is None or ln[:1] not in '+ -':
            continue
        if ln[:1] == '-':
            continue
        added = ln[0] == '+'
        body = ln[1:]
        md = re.match(r'\s*(?:async\s+)?def\s+(\w+)', body)
        if md:
            ind = len(body) - len(body.lstrip())
            if func is None or func_indent is None or ind <= func_indent:
                flush(); func = md.group(1); func_indent = ind
        if pending:
            pending[2].append(body)
            pending[3] = pending[3] or added
            pending[4] += depth_of(body)
            if pending[4] <= 0 and not body.rstrip().endswith('\\'):
                flush()
            continue
        if start_re.match(body):
            d = depth_of(body)
            pending = [path, func, [body], added, d]
            if d <= 0 and not body.rstrip().endswith('\\'):
                flush()
    flush()
    out = []
    for p, f, s, a in res:
        if not a or not is_test_path(p):
            continue
        if f is not None and not f.startswith('test'):
            continue
        out.append((p, f, s, a))
    return out


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _consts(node):
    """비교 대상 자체가 리터럴인 값들(str/bytes/숫자/bool/None; list/tuple/set/dict 안쪽 포함).
    함수 호출 인자·첨자·산술 안의 상수는 '비교하는 리터럴'이 아니므로 세지 않는다."""
    if isinstance(node, ast.Constant):
        v = node.value
        if v is Ellipsis:
            return []
        if isinstance(v, bytes):
            v = v.decode('latin-1')
        return [str(v)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        return ['-' + str(node.operand.value)]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [x for e in node.elts for x in _consts(e)]
    if isinstance(node, ast.Dict):
        return [x for e in list(node.keys) + list(node.values) if e is not None for x in _consts(e)]
    return []


def tokens_from_statement(stmt):
    """단언 문장 -> [(token, kind)] kind in exc|lit|attr. ast 우선, 실패하면 정규식."""
    src = textwrap.dedent(stmt)
    toks = []
    code = src
    if code.rstrip().endswith(':'):
        code = code + '\n    pass'
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return _tokens_regex(stmt)
    for node in ast.walk(tree):
        # raises
        if isinstance(node, ast.Call):
            fname = _name(node.func)
            if fname in RAISES_FUNCS and node.args:
                a0 = node.args[0]
                for e in (a0.elts if isinstance(a0, ast.Tuple) else [a0]):
                    nm = _name(e)
                    if nm:
                        toks.append((nm, 'exc'))
            if fname in EQ_FUNCS:
                for a in node.args:
                    for v in _consts(a):
                        toks.append((v, 'lit'))
                    for n in ast.walk(a):
                        if isinstance(n, ast.Attribute):
                            toks.append((n.attr, 'attr'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            for n in ast.walk(node.test):
                if isinstance(n, ast.Compare):
                    for side in [n.left] + list(n.comparators):
                        for v in _consts(side):
                            toks.append((v, 'lit'))
                if isinstance(n, ast.Attribute):
                    toks.append((n.attr, 'attr'))
    # 중복 제거(순서 유지)
    seen = set(); out = []
    for t in toks:
        if t not in seen:
            seen.add(t); out.append(t)
    return out


def _tokens_regex(stmt):
    toks = []
    for m in re.finditer(r'(?:raises|assertRaises\w*)\(\s*\(?\s*([\w.]+)', stmt):
        toks.append((m.group(1).split('.')[-1], 'exc'))
    for m in re.finditer(r'==\s*(\"(?:[^\"\\]|\\.)*\"|\'(?:[^\'\\]|\\.)*\'|-?\d+(?:\.\d+)?)', stmt):
        v = m.group(1)
        toks.append((v[1:-1] if v[0] in '\'"' else v, 'lit'))
    for m in re.finditer(r'\.\s*([A-Za-z_]\w*)', stmt):
        toks.append((m.group(1), 'attr'))
    seen = set(); out = []
    for t in toks:
        if t not in seen:
            seen.add(t); out.append(t)
    return out


def extract_gold_tokens(test_patch):
    """test_patch -> dict(behavior=[{token,kind}], generic=[{token,kind,why}]). 규칙 기반."""
    beh, gen = {}, {}
    for p, f, s, a in new_side_statements(test_patch):
        for tok, kind in tokens_from_statement(s):
            why = is_generic(tok, kind)
            (gen if why else beh)[(tok, kind)] = why
    return dict(behavior=[dict(token=t, kind=k) for (t, k) in sorted(beh, key=lambda x: (x[1], x[0]))],
                generic=[dict(token=t, kind=k, why=w) for (t, k), w in sorted(gen.items(), key=lambda x: (x[0][1], x[0][0]))])


# --------------------------------------------------------------------------- 범위: 소스 / 짝 테스트 / 같은 패키지
def is_src(p):
    if is_test_path(p) or re.search(r'(^|/)(docs|docs_src)/', p) or p.endswith(('.md', '.txt', '.rst')):
        return False
    return p.endswith('.py')


def _patch_src_files(gold_patch):
    """-> [(path, is_new)] 소스 .py. 새 파일 = `new file mode` 줄 / `--- /dev/null` / 첫 hunk 가 `@@ -0,0 ` (빈 파일에서 시작)."""
    res = []
    new = False
    old = None
    cur = None
    for ln in gold_patch.splitlines():
        if ln.startswith('diff --git'):
            new = False; old = None; cur = None
        elif ln.startswith('new file mode'):
            new = True
        elif ln.startswith('--- '):
            old = ln[4:].strip()
        elif ln.startswith('+++ b/'):
            p = ln[6:].strip()
            cur = None
            if is_src(p):
                res.append([p, new or old == '/dev/null'])
                cur = res[-1]
        elif ln.startswith('@@') and cur is not None:
            if re.match(r'@@ -0,0 ', ln):
                cur[1] = True
            cur = None  # 첫 hunk 만 본다
    return [(p, n) for p, n in res]


def gold_src_files(gold_patch):
    """정답 패치가 '고치는'(base 에 이미 있는) 소스 .py. 새로 만드는 파일은 base 에 없으므로 제외."""
    return [p for p, n in _patch_src_files(gold_patch) if not n]


def gold_new_src_files(gold_patch):
    return [p for p, n in _patch_src_files(gold_patch) if n]


def test_patch_files(test_patch):
    return [ln[6:].strip() for ln in test_patch.splitlines() if ln.startswith('+++ b/')]


def paired_test_names(src_path):
    """소스 파일 -> 짝 테스트 파일 이름 집합. 규칙: 모듈 stem s 에서 앞 '_' 를 떼고(_ratio -> ratio),
    s 와 끝의 s 를 뗀 s' (applications -> application) 에 대해 test_<s>.py, <s>_test.py. `__init__` 은 짝 없음."""
    stem = os.path.splitext(os.path.basename(src_path))[0]
    if stem.startswith('__'):
        return set()
    s = stem.lstrip('_')
    variants = {s}
    if s.endswith('s') and len(s) > 3:
        variants.add(s[:-1])
    names = set()
    for v in variants:
        names.add(f'test_{v}.py'); names.add(f'{v}_test.py')
    return names


def paired_test_files(src_path, repo_paths):
    """repo_paths 중에서 src_path 의 짝 테스트 파일(tests 경로 안, 이름 규칙 일치)."""
    names = paired_test_names(src_path)
    return sorted(p for p in repo_paths if os.path.basename(p) in names and is_test_path(p))


def same_package_siblings(src_path, repo_paths):
    """같은 디렉터리(= 같은 패키지)의 다른 소스 .py (테스트 아님, src_path 자신 제외)."""
    d = os.path.dirname(src_path)
    return sorted(p for p in repo_paths if os.path.dirname(p) == d and p != src_path and is_src(p))


def scope_of(path, a_files, b_files, c_files):
    """경로 -> 포함되는 범위 목록 ('a','b','c')."""
    sc = []
    if path in a_files:
        sc.append('a')
    if path in b_files:
        sc.append('b')
    if path in c_files:
        sc.append('c')
    return sc


# --------------------------------------------------------------------------- 스냅샷 (스트림)
def norm_member(name):
    n = name[2:] if name.startswith('./') else name
    return n


def snapshot_scope_files(iid, gold_src, test_names_extra, max_bytes=2_000_000, dir_srcs=()):
    """tgz 를 한 번 스트림으로 훑어 필요한 .py 만 읽는다(풀어 쌓지 않음).
    필요: gold 소스 파일, 그 디렉터리(dir_srcs 포함: 정답이 새로 만드는 파일의 디렉터리)의 .py, 짝 테스트 이름과 같은 test 파일,
    test_patch 가 건드린 기존 테스트 파일.
    -> (files{rel: text}, all_py_paths[list])"""
    path = os.path.join(ROOT, 'data/raw/snapshots', f'{iid}.tgz')
    dirs = {os.path.dirname(p) for p in list(gold_src) + list(dir_srcs)}
    pair_names = set()
    for p in gold_src:
        pair_names |= paired_test_names(p)
    extra = set(test_names_extra)
    files, allpy = {}, []
    with tarfile.open(path, 'r:gz') as tf:
        for m in tf:
            if not (m.isfile() and m.name.endswith('.py')):
                continue
            n = norm_member(m.name)
            allpy.append(n)
            want = (os.path.dirname(n) in dirs) or (os.path.basename(n) in pair_names and is_test_path(n)) or n in extra
            if want and m.size <= max_bytes:
                fh = tf.extractfile(m)
                if fh is not None:
                    files[n] = fh.read().decode('utf-8', 'replace')
    return files, allpy


# --------------------------------------------------------------------------- 적중 탐색
def token_regex(tok, kind, strict=False):
    """토큰 -> 줄 단위 정규식 목록(하나라도 맞으면 적중)."""
    if kind == 'exc':
        if strict:
            e = re.escape(tok)
            return [re.compile(rf'\braise\s+(?:\w+\.)*{e}\b'), re.compile(rf'\b(?:raises|assertRaises\w*)\(\s*\(?[^)]*\b{e}\b')]
        return [re.compile(rf'(?<![\w]){re.escape(tok)}(?![\w])')]
    if kind == 'attr':
        if strict:
            e = re.escape(tok)
            return [re.compile(rf'\.{e}(?![\w])'), re.compile(rf'\bdef\s+{e}\b')]
        return [re.compile(rf'(?<![\w]){re.escape(tok)}(?![\w])')]
    # lit
    if re.fullmatch(r'-?\d+(?:\.\d+)?', tok):
        return [re.compile(rf'(?<![\w.]){re.escape(tok)}(?![\w.])')]
    pats = [re.compile(re.escape(tok))]
    esc = tok.encode('unicode_escape').decode('ascii')
    if esc != tok:
        pats.append(re.compile(re.escape(esc)))
    return pats


def search_hits(tokens, files, strict=False):
    """tokens: [{token,kind}], files: {path: text} -> [{token,kind,file,line}] (base 줄만; 정답 패치가 만드는 줄은 base 에 없으므로 자동 제외)."""
    hits = []
    for t in tokens:
        pats = token_regex(t['token'], t['kind'], strict)
        for p, txt in files.items():
            for i, ln in enumerate(txt.splitlines(), 1):
                if any(r.search(ln) for r in pats):
                    hits.append(dict(token=t['token'], kind=t['kind'], file=p, line=i))
    return hits


# --------------------------------------------------------------------------- trace: 모델이 본 것
def norm_path(p):
    p = (p or '').strip().strip('\'"')
    p = re.sub(r'^/workspace/', '', p)
    p = re.sub(r'^\./', '', p)
    return p


def parse_obs_text(step):
    obs = step.get('observation') or {}
    c = obs.get('content', '') if isinstance(obs, dict) else str(obs)
    if not isinstance(c, str):
        c = json.dumps(c)
    try:
        d = json.loads(c)
    except Exception:
        return 'unknown', c
    if not isinstance(d, dict):
        return 'unknown', c
    det = d.get('details') if isinstance(d.get('details'), dict) else {}
    out = '\n'.join(str(x) for x in (d.get('stdout'), d.get('content'), det.get('stdout')) if x)
    return d.get('status', 'unknown'), out


def _clean_args(a):
    return {str(k).strip('"\' '): v for k, v in (a or {}).items()}


def views_from_steps(steps):
    """trace steps -> views: dict(ranges=[(call,path,start,end)], pathlines=[(call,path,line)], pathcontent=[(call,path,text)], texts=[(call,text)]).

    호출 번호(call)는 tool_calls 를 1부터 센다(indeprepro.extract_run 과 같음).
    - read_file: 반환된 content 의 줄 수로 (start .. start+n-1)
    - run_command 출력: `path:line:` / (단일 .py 인자 grep -n 의 `line:`) / `path:내용`(번호 없는 grep)
    - sed -n 'a,bp' path, cat path(리다이렉트 없음), head -n N path
    - texts: 모든 읽기류 출력(내용 일치 민감도용)
    """
    v = dict(ranges=[], pathlines=[], pathcontent=[], texts=[])
    call = 0
    for s in steps:
        tcs = s.get('tool_calls') or []
        for tc in tcs:
            call += 1
            fn = tc.get('function_name')
            a = _clean_args(tc.get('arguments'))
            st, out = parse_obs_text(s) if len(tcs) == 1 else ('unknown', '')
            if fn == 'read_file':
                fp = norm_path(a.get('filepath') or a.get('path') or a.get('file_path'))
                if st != 'ok' or not fp:
                    continue
                start = int(a.get('start_line') or 1)
                n = out.count('\n') + (1 if out and not out.endswith('\n') else 0)
                v['ranges'].append((call, fp, start, start + max(n, 1) - 1))
                v['texts'].append((call, out))
            elif fn == 'run_command':
                cmd = a.get('command', '') or ''
                if '<<' in cmd and re.search(r'>\s*\S+', cmd):
                    continue  # 파일 쓰기 heredoc
                v['texts'].append((call, out))
                pyfiles = [norm_path(t) for t in re.findall(r'[\w./-]+\.py\b', cmd)]
                for ln in out.splitlines():
                    m = re.match(r'^(?:\./)?([\w./-]+\.py):(\d+)[:-]', ln)
                    if m:
                        v['pathlines'].append((call, norm_path(m.group(1)), int(m.group(2))))
                        continue
                    m = re.match(r'^(\d+)[:-]', ln)
                    if m and len(set(pyfiles)) == 1 and re.match(r'\s*(?:git\s+)?(?:grep|rg)\b', cmd):
                        v['pathlines'].append((call, pyfiles[0], int(m.group(1))))
                        continue
                    m = re.match(r'^(?:\./)?([\w./-]+\.py):(.*)$', ln)
                    if m:
                        v['pathcontent'].append((call, norm_path(m.group(1)), m.group(2)))
                if len(set(pyfiles)) == 1:
                    f = pyfiles[0]
                    ms = re.search(r"sed\s+-n\s+['\"]?(\d+)(?:,(\d+))?p", cmd)
                    if ms:
                        v['ranges'].append((call, f, int(ms.group(1)), int(ms.group(2) or ms.group(1))))
                    elif re.match(r'\s*cat\s+(?:-\w+\s+)*[\w./-]+\.py\s*(?:\||$)', cmd):
                        v['ranges'].append((call, f, 1, 10 ** 9))
                    else:
                        mh = re.match(r'\s*head\s+-n?\s*(\d+)\s+[\w./-]+\.py', cmd)
                        if mh:
                            v['ranges'].append((call, f, 1, int(mh.group(1))))
    return v


def hit_seen(hit, views, text_of_line=None, max_call=None, content_fallback=False):
    """hit(file,line) 를 trace 가 보여 줬는가."""
    f, ln = hit['file'], hit['line']
    for c, p, a, b in views['ranges']:
        if (max_call is None or c < max_call) and p == f and a <= ln <= b:
            return True
    for c, p, l in views['pathlines']:
        if (max_call is None or c < max_call) and p == f and l == ln:
            return True
    if text_of_line is not None:
        t = text_of_line.strip()
        if len(t) >= 6:
            for c, p, txt in views['pathcontent']:
                if (max_call is None or c < max_call) and p == f and t in txt:
                    return True
            if content_fallback:
                for c, txt in views['texts']:
                    if (max_call is None or c < max_call) and t in txt:
                        return True
    return False


def label_run(hits_by_scope, views, line_text, scopes=('a', 'b', 'c'), max_call=None, content_fallback=False, kinds=None):
    """-> (label, n_hit_locations, n_seen_locations, seen_scopes, seen_tokens). C-absent: 범위 안 적중 없음 / C-seen: 하나 이상 봄 / C-unseen."""
    locs = {}
    ltoks = {}
    for sc in scopes:
        for h in hits_by_scope.get(sc, []):
            if kinds is not None and h.get('kind') not in kinds:
                continue
            k = (h['file'], h['line'])
            locs[k] = locs.get(k, set()) | {sc}
            if 'token' in h:
                ltoks.setdefault(k, []).append(f"{h.get('kind', '?')}:{h['token']}"[:20])
    if not locs:
        return 'C-absent', 0, 0, [], []
    seen = 0
    seen_sc = set()
    seen_toks = []
    for (f, ln), scs in locs.items():
        if hit_seen(dict(file=f, line=ln), views, line_text.get((f, ln)), max_call, content_fallback):
            seen += 1; seen_sc |= scs
            for t in ltoks.get((f, ln), []):
                if t not in seen_toks:
                    seen_toks.append(t)
    return ('C-seen' if seen else 'C-unseen'), len(locs), seen, sorted(seen_sc), sorted(seen_toks)


# --------------------------------------------------------------------------- 집계
def dist(labels):
    c = Counter(labels)
    n = len(labels)
    return dict(n=n, **{k: c.get(k, 0) for k in ('C-seen', 'C-unseen', 'C-absent')})


def task_weighted(runs_by_task, key):
    """과제별 라벨 비율을 구한 뒤 과제 평균(과제 가중)."""
    acc = Counter(); n = 0
    for iid, rs in runs_by_task.items():
        c = Counter(r[key] for r in rs)
        for k in ('C-seen', 'C-unseen', 'C-absent'):
            acc[k] += c.get(k, 0) / len(rs)
        n += 1
    return {k: round(acc[k] / n, 4) for k in ('C-seen', 'C-unseen', 'C-absent')}, n


def go_metrics(d):
    """사전 규칙의 두 양을 계산해 낸다(판정 문장 없음). d: dist dict 또는 비율 dict."""
    n = d.get('n')
    seen, unseen, absent = d['C-seen'], d['C-unseen'], d['C-absent']
    cue = seen + unseen
    tot = seen + unseen + absent
    return dict(cue_rate=round(cue / tot, 4) if tot else None,
                unseen_among_cue=round(unseen / cue, 4) if cue else None,
                seen_among_cue=round(seen / cue, 4) if cue else None,
                absent_rate=round(absent / tot, 4) if tot else None)


# --------------------------------------------------------------------------- 실행
def load_tasks():
    t = {}
    for l in open(os.path.join(ROOT, 'data/raw/tasks.jsonl')):
        r = json.loads(l); t[r['instance_id']] = r
    return t


def cmd_run(args):
    tasks = load_tasks()
    summ = json.load(open(os.path.join(IND, 'summary_runs.json')))
    full = {(r['source'], r['iid']): r for r in json.load(open(os.path.join(IND, 'runs.json')))}
    sel = [r for r in summ if r['cls'] == 'R' and r['group'] in ('abv2', 'cmp_v10') and r['D'] in ('D-wrong', 'D-weak')]
    iids = sorted({r['iid'] for r in sel})
    os.makedirs(OUT, exist_ok=True)
    # ---- 과제별: 토큰, 범위 파일, 적중
    T = {}
    for iid in iids:
        t = tasks[iid]
        gs = gold_src_files(t['patch'])
        gn = gold_new_src_files(t['patch'])
        tt = extract_gold_tokens(t['test_patch'])
        touched = [p for p in test_patch_files(t['test_patch']) if p.endswith('.py')]
        files, allpy = snapshot_scope_files(iid, gs, touched, dir_srcs=gn)
        allset = set(allpy)
        a_files = {p for p in gs if p in files}
        b_files = set()
        for p in gs:
            b_files |= set(paired_test_files(p, allset))
        b_files = {p for p in b_files if p in files}
        c_files = set()
        for p in gs + gn:
            c_files |= set(same_package_siblings(p, allset))
        c_files -= a_files
        c_files = {p for p in c_files if p in files}
        b2_files = {p for p in touched if p in files}  # 부가: 정답 test_patch 가 고치는 기존 테스트 파일의 base 판
        T[iid] = dict(repo=t['repo'], gold_src=gs, gold_new_src=gn, tokens=tt, a=sorted(a_files), b=sorted(b_files), c=sorted(c_files), b2=sorted(b2_files),
                      files=files, missing_src=[p for p in gs if p not in files])
    # ---- 적중 (primary / strict) + 교차 과제 대조
    H = {}
    for iid, x in T.items():
        for variant, strict in (('primary', False), ('strict', True)):
            hs = {}
            for sc in ('a', 'b', 'c', 'b2'):
                hs[sc] = search_hits(x['tokens']['behavior'], {p: x['files'][p] for p in x[sc]}, strict)
            H[(iid, variant)] = hs
    by_repo = defaultdict(list)
    for iid in iids:
        by_repo[T[iid]['repo']].append(iid)
    donor = {}
    for repo, l in by_repo.items():
        l = sorted(l)
        for i, iid in enumerate(l):
            donor[iid] = l[(i + 1) % len(l)] if len(l) > 1 else None
    for iid, x in T.items():
        d = donor[iid]
        if d:
            H[(iid, 'control')] = {sc: search_hits(T[d]['tokens']['behavior'], {p: x['files'][p] for p in x[sc]}) for sc in ('a', 'b', 'c', 'b2')}
        else:
            H[(iid, 'control')] = None

    def rate(iid, variant, sc):
        toks = T[iid]['tokens']['behavior'] if variant != 'control' else (T[donor[iid]]['tokens']['behavior'] if donor[iid] else [])
        hs = H[(iid, 'primary' if variant == 'no_attr' else variant)]
        if variant == 'no_attr':  # exc·lit 토큰만
            toks = [e for e in toks if e['kind'] != 'attr']
        if hs is None or not toks:
            return None
        ht = {(h['token'], h['kind']) for h in hs[sc] if variant != 'no_attr' or h['kind'] != 'attr'}
        return len(ht) / len(toks)

    # ---- 산출: tokens.json, hits.json (위치만, 본문 없음)
    tokens_out, hits_out = {}, {}
    for iid, x in T.items():
        trunc = lambda L: [dict(token=(e['token'][:40] + ('…' if len(e['token']) > 40 else '')), kind=e['kind'], **({'why': e['why']} if 'why' in e else {})) for e in L]
        tokens_out[iid] = dict(repo=x['repo'], gold_src=x['gold_src'], behavior=trunc(x['tokens']['behavior']), generic=trunc(x['tokens']['generic']),
                               n_behavior=len(x['tokens']['behavior']), n_generic=len(x['tokens']['generic']))
        hits_out[iid] = dict(scopes={sc: x[sc] for sc in ('a', 'b', 'c', 'b2')}, missing_src=x['missing_src'], donor=donor[iid])
        for variant in ('primary', 'strict', 'control'):
            hs = H[(iid, variant)]
            hits_out[iid][variant] = None if hs is None else {
                sc: dict(tokens_hit=len({(h['token'], h['kind']) for h in hs[sc]}), n_locations=len({(h['file'], h['line']) for h in hs[sc]}),
                         rate=None if rate(iid, variant, sc) is None else round(rate(iid, variant, sc), 4),
                         by_kind={k: len({h['token'] for h in hs[sc] if h['kind'] == k}) for k in ('exc', 'lit', 'attr')},
                         locations=sorted({(h['file'], h['line']) for h in hs[sc]})[:60]) for sc in ('a', 'b', 'c', 'b2')}
    json.dump(tokens_out, open(os.path.join(OUT, 'tokens.json'), 'w'), ensure_ascii=False, indent=1)
    json.dump(hits_out, open(os.path.join(OUT, 'hits.json'), 'w'), ensure_ascii=False, indent=1)

    # ---- 실행별 라벨
    runs_out = []
    for r in sel:
        f = full[(r['source'], r['iid'])]
        steps = json.load(open(f['trace']))['steps']
        views = views_from_steps(steps)
        fe = f.get('first_src_edit_call')
        iid = r['iid']; x = T[iid]
        line_text = {}
        for p, txt in x['files'].items():
            for i, ln in enumerate(txt.splitlines(), 1):
                line_text[(p, i)] = ln
        row = dict(source=r['source'], group=r['group'], iid=iid, D=r['D'], first_src_edit_call=fe, n_calls=r['n_calls'],
                   n_behavior=len(x['tokens']['behavior']))
        for name, variant, kw in (('primary', 'primary', {}), ('pre_edit', 'primary', dict(max_call=fe)), ('content_fb', 'primary', dict(content_fallback=True)),
                                  ('strict', 'strict', {}), ('bc_only', 'primary', dict(scopes=('b', 'c'))), ('no_attr', 'primary', dict(kinds=('exc', 'lit'))), ('control', 'control', {})):
            hs = H[(iid, variant)]
            if hs is None:
                row['C_' + name] = None; continue
            lab, nh, ns, ss, st = label_run(hs, views, line_text, **kw)
            row['C_' + name] = lab
            if name == 'primary':
                row.update(n_hit_locations=nh, n_seen_locations=ns, seen_scopes=ss, seen_tokens=st)
            if name == 'no_attr':
                row.update(seen_tokens_no_attr=st)
        # 범위별 본 위치 수
        row['seen_by_scope'] = {}
        for sc in ('a', 'b', 'c', 'b2'):
            locs = {(h['file'], h['line']) for h in H[(iid, 'primary')][sc]}
            row['seen_by_scope'][sc] = dict(hit=len(locs), seen=sum(1 for (ff, ll) in locs if hit_seen(dict(file=ff, line=ll), views, line_text.get((ff, ll)))))
        # 모델이 읽은 파일 목록(범위 파일 대비)
        read_files = {p for _, p, _, _ in views['ranges']} | {p for _, p, _ in views['pathlines']} | {p for _, p, _ in views['pathcontent']}
        row['scope_files_touched'] = {sc: sorted(read_files & set(x[sc])) for sc in ('a', 'b', 'c', 'b2')}
        runs_out.append(row)
    json.dump(runs_out, open(os.path.join(OUT, 'runs.json'), 'w'), ensure_ascii=False, indent=1)

    # ---- 집계
    S = dict(n_runs=len(runs_out), n_tasks=len(iids))
    S['tasks'] = {}
    for iid in iids:
        S['tasks'][iid] = dict(repo=T[iid]['repo'], n_behavior=len(T[iid]['tokens']['behavior']), n_generic=len(T[iid]['tokens']['generic']),
                               n_files={sc: len(T[iid][sc]) for sc in ('a', 'b', 'c', 'b2')},
                               rate_primary={sc: rate(iid, 'primary', sc) for sc in ('a', 'b', 'c', 'b2')},
                               rate_strict={sc: rate(iid, 'strict', sc) for sc in ('a', 'b', 'c', 'b2')},
                               rate_no_attr={sc: rate(iid, 'no_attr', sc) for sc in ('a', 'b', 'c', 'b2')},
                               rate_control={sc: rate(iid, 'control', sc) for sc in ('a', 'b', 'c', 'b2')})

    def anyrate(iid, variant, scopes=('a', 'b', 'c')):
        toks = T[iid]['tokens']['behavior']
        if variant == 'no_attr':
            toks = [e for e in toks if e['kind'] != 'attr']
        if not toks:
            return None
        hs = H[(iid, 'primary' if variant == 'no_attr' else variant)]
        ht = set()
        for sc in scopes:
            ht |= {(h['token'], h['kind']) for h in hs[sc] if variant != 'no_attr' or h['kind'] != 'attr'}
        return len(ht) / len(toks)
    for iid in iids:
        S['tasks'][iid]['rate_primary']['abc'] = anyrate(iid, 'primary')
        S['tasks'][iid]['rate_strict']['abc'] = anyrate(iid, 'strict')
        S['tasks'][iid]['rate_no_attr']['abc'] = anyrate(iid, 'no_attr')

    def meanr(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 4) if vals else None
    for grp in ('D-wrong', 'D-weak'):
        rs = [r for r in runs_out if r['D'] == grp]
        by_task = defaultdict(list)
        for r in rs:
            by_task[r['iid']].append(r)
        g = dict(n_runs=len(rs), n_tasks=len(by_task), tasks=sorted(by_task))
        g['scope_rate'] = {}
        for variant in ('primary', 'strict', 'no_attr', 'control'):
            g['scope_rate'][variant] = {}
            for sc in ('a', 'b', 'c', 'b2', 'abc'):
                tv = [S['tasks'][i][f'rate_{variant}'].get(sc) if sc != 'abc' or variant != 'control' else None for i in by_task]
                if sc == 'abc' and variant == 'control':
                    tv = [None for _ in by_task]
                rv = [S['tasks'][r['iid']][f'rate_{variant}'].get(sc) if not (sc == 'abc' and variant == 'control') else None for r in rs]
                g['scope_rate'][variant][sc] = dict(task_mean=meanr(tv), run_mean=meanr(rv),
                                                    tasks_with_any_hit=sum(1 for i in by_task if (S['tasks'][i][f'rate_{variant}'].get(sc) or 0) > 0) if not (sc == 'abc' and variant == 'control') else None)
        g['C'] = {}
        for var in ('primary', 'pre_edit', 'content_fb', 'strict', 'bc_only', 'no_attr', 'control'):
            key = 'C_' + var
            rr = [r for r in rs if r[key] is not None]
            if not rr:
                continue
            d = dist([r[key] for r in rr])
            bt = defaultdict(list)
            for r in rr:
                bt[r['iid']].append(r)
            tw, nt = task_weighted(bt, key)
            maj = Counter()
            for iid, l in bt.items():
                c = Counter(r[key] for r in l)
                top = max(c.values())
                winners = sorted(k for k, v in c.items() if v == top)
                maj['/'.join(winners)] += 1
            g['C'][var] = dict(run=d, run_metrics=go_metrics(d), task_weighted=tw, task_metrics=go_metrics(dict(tw, n=nt)), task_majority=dict(maj))
        g['per_task'] = {}
        # 동작 토큰이 0개인 과제는 C-absent 가 자동으로 되므로, 그런 과제를 뺀 분포를 따로 낸다(primary 라벨).
        rt = [r for r in rs if r['n_behavior'] > 0]
        if rt:
            d = dist([r['C_primary'] for r in rt])
            bt = defaultdict(list)
            for r in rt:
                bt[r['iid']].append(r)
            tw, nt = task_weighted(bt, 'C_primary')
            g['C_excl_notoken_tasks'] = dict(n_runs=len(rt), n_tasks=nt, run=d, run_metrics=go_metrics(d), task_weighted=tw, task_metrics=go_metrics(dict(tw, n=nt)))
        for iid, l in sorted(by_task.items()):
            g['per_task'][iid] = dict(n_runs=len(l), labels=dict(Counter(r['C_primary'] for r in l)),
                                      hit_locations=l[0]['n_hit_locations'], seen_mean=round(sum(r['n_seen_locations'] for r in l) / len(l), 2),
                                      scope_files_read={sc: round(sum(1 for r in l if r['scope_files_touched'][sc]) / len(l), 2) for sc in ('a', 'b', 'c', 'b2')})
        S[grp] = g
    json.dump(S, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({g: S[g]['C'] for g in ('D-wrong', 'D-weak')}, ensure_ascii=False, indent=1))


def _f(x):
    return '-' if x is None else (f'{x:.3f}' if isinstance(x, float) else str(x))


def _esc(s):
    """제어 문자를 \\x.. 로 보이게 하고 표 구분자를 이스케이프한다(비 ASCII 문자는 그대로)."""
    out = []
    for ch in s:
        out.append(ch.encode('unicode_escape').decode('ascii') if ord(ch) < 32 or ord(ch) == 127 else ch)
    return ''.join(out).replace('|', '\\|')


def render_tables(tokens, hits, runs, S):
    L = []
    P = L.append
    P('### 1. 과제별 정답 동작 토큰 (일반 토큰은 별도 칸; 긴 리터럴은 40자까지만 표시)\n')
    P('| 과제 | 저장소 | 그룹(D-wrong 실행/D-weak 실행) | 동작 토큰 수 (exc/lit/attr) | 동작 토큰 | 일반 토큰 수 | 일반 토큰(사유) |')
    P('|---|---|---|---|---|---|---|')
    cnt = defaultdict(lambda: Counter())
    for r in runs:
        cnt[r['iid']][r['D']] += 1
    for iid, x in tokens.items():
        k = Counter(e['kind'] for e in x['behavior'])
        beh = '; '.join(f"{e['kind']}:`{_esc(e['token'])}`" for e in x['behavior']) or '(없음)'
        gen = '; '.join(f"`{_esc(e['token'])}`({e['why']})" for e in x['generic']) or '(없음)'
        P(f"| {iid} | {x['repo'].split('/')[-1]} | {cnt[iid]['D-wrong']}/{cnt[iid]['D-weak']} | {x['n_behavior']} ({k['exc']}/{k['lit']}/{k['attr']}) | {beh} | {x['n_generic']} | {gen} |")
    P('\n### 2. 과제별 범위 파일 수와 동작 토큰 적중률 (적중한 토큰 수 / 동작 토큰 수; 위치 수는 괄호)\n')
    P('primary = 단어 경계/부분 문자열 일치, strict = 예외는 raise·raises 문맥만 / 속성은 `.이름`·def 만, control = 같은 저장소의 다른 과제 토큰을 이 과제 범위에서 찾은 값(우연 수준 대조).\n')
    P('| 과제 | 파일 수 a/b/c/b2 | primary a | b | c | abc | strict abc | control a | b | c |')
    P('|---|---|---|---|---|---|---|---|---|---|')
    for iid, st in S['tasks'].items():
        h = hits[iid]
        nf = st['n_files']
        loc = lambda sc: f"{_f(st['rate_primary'][sc])} ({h['primary'][sc]['n_locations']})"
        P(f"| {iid} | {nf['a']}/{nf['b']}/{nf['c']}/{nf['b2']} | {loc('a')} | {loc('b')} | {loc('c')} | {_f(st['rate_primary']['abc'])} | {_f(st['rate_strict']['abc'])} | "
          f"{_f(st['rate_control']['a'])} | {_f(st['rate_control']['b'])} | {_f(st['rate_control']['c'])} |")
    P('\n### 3. 그룹별 범위 적중률 (동작 토큰이 0개인 과제는 제외하고 평균)\n')
    P('| 그룹 | 변형 | 범위 | 과제 평균 | 실행 평균(실행 가중) | 적중이 있는 과제 수 |')
    P('|---|---|---|---|---|---|')
    for g in ('D-wrong', 'D-weak'):
        for variant in ('primary', 'strict', 'no_attr', 'control'):
            for sc in ('a', 'b', 'c', 'b2', 'abc'):
                v = S[g]['scope_rate'][variant][sc]
                P(f"| {g} (실행 {S[g]['n_runs']}, 과제 {S[g]['n_tasks']}) | {variant} | {sc} | {_f(v['task_mean'])} | {_f(v['run_mean'])} | {_f(v['tasks_with_any_hit'])} |")
    P('\n### 4. C 라벨 분포 (실행 단위 / 과제 단위)\n')
    P('과제 단위 = 과제별 라벨 비율을 구한 뒤 과제 평균. 사전 규칙의 두 양: cue_rate=(C-seen+C-unseen)/전체, unseen_among_cue=C-unseen/(C-seen+C-unseen), seen_among_cue, absent_rate.\n')
    P('| 그룹 | 변형 | 단위 | n | C-seen | C-unseen | C-absent | cue_rate | unseen_among_cue | seen_among_cue | absent_rate | 과제 다수결 |')
    P('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for g in ('D-wrong', 'D-weak'):
        for var, c in S[g]['C'].items():
            d, m = c['run'], c['run_metrics']
            P(f"| {g} | {var} | 실행 | {d['n']} | {d['C-seen']} | {d['C-unseen']} | {d['C-absent']} | {_f(m['cue_rate'])} | {_f(m['unseen_among_cue'])} | {_f(m['seen_among_cue'])} | {_f(m['absent_rate'])} | |")
            tw, tm = c['task_weighted'], c['task_metrics']
            P(f"| {g} | {var} | 과제 | {S[g]['n_tasks']} | {_f(tw['C-seen'])} | {_f(tw['C-unseen'])} | {_f(tw['C-absent'])} | {_f(tm['cue_rate'])} | {_f(tm['unseen_among_cue'])} | {_f(tm['seen_among_cue'])} | {_f(tm['absent_rate'])} | {c['task_majority']} |")
    P('\n변형: primary=전체 trace·위치 기반 / pre_edit=첫 소스 편집 호출 전의 관찰만 / content_fb=위치 외에 적중 줄 내용이 어떤 읽기 출력에든 나오면 봄 / '
      'strict=strict 일치 규칙 / bc_only=범위 (b)(c)만 / no_attr=exc·lit 토큰만(속성 이름 제외) / control=다른 과제 토큰(우연 수준 대조).\n')
    P('동작 토큰이 0개인 과제(C-absent 가 자동으로 됨)를 뺀 분포 (primary):\n')
    P('| 그룹 | 단위 | n(실행/과제) | C-seen | C-unseen | C-absent | cue_rate | unseen_among_cue | seen_among_cue | absent_rate |')
    P('|---|---|---|---|---|---|---|---|---|---|')
    for g in ('D-wrong', 'D-weak'):
        e = S[g].get('C_excl_notoken_tasks')
        if not e:
            continue
        d, m, tw, tm = e['run'], e['run_metrics'], e['task_weighted'], e['task_metrics']
        P(f"| {g} | 실행 | {e['n_runs']} | {d['C-seen']} | {d['C-unseen']} | {d['C-absent']} | {_f(m['cue_rate'])} | {_f(m['unseen_among_cue'])} | {_f(m['seen_among_cue'])} | {_f(m['absent_rate'])} |")
        P(f"| {g} | 과제 | {e['n_tasks']} | {_f(tw['C-seen'])} | {_f(tw['C-unseen'])} | {_f(tw['C-absent'])} | {_f(tm['cue_rate'])} | {_f(tm['unseen_among_cue'])} | {_f(tm['seen_among_cue'])} | {_f(tm['absent_rate'])} |")
    P('\n### 5. 과제별 실행 라벨 (primary)\n')
    P('| 그룹 | 과제 | 실행 수 | C 라벨 | 적중 위치 수 | 실행당 본 위치 평균 | 범위 파일을 읽은 실행 비율 a/b/c/b2 |')
    P('|---|---|---|---|---|---|---|')
    for g in ('D-wrong', 'D-weak'):
        for iid, v in S[g]['per_task'].items():
            sf = v['scope_files_read']
            P(f"| {g} | {iid} | {v['n_runs']} | {v['labels']} | {v['hit_locations']} | {v['seen_mean']} | {sf['a']}/{sf['b']}/{sf['c']}/{sf['b2']} |")
    P('\n### 6. 실행별 라벨 (전 변형)\n')
    P('| 그룹 | 출처 | 과제 | primary | pre_edit | content_fb | strict | bc_only | no_attr | control | 적중 위치 | 본 위치 | 본 범위 | 본 적중 토큰 |')
    P('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for r in sorted(runs, key=lambda r: (r['D'], r['iid'], r['source'])):
        P(f"| {r['D']} | {r['source']} | {r['iid']} | {r['C_primary']} | {r['C_pre_edit']} | {r['C_content_fb']} | {r['C_strict']} | {r['C_bc_only']} | {r['C_no_attr']} | {r['C_control']} | {r['n_hit_locations']} | {r['n_seen_locations']} | {','.join(r['seen_scopes']) or '-'} | {_esc('; '.join(r.get('seen_tokens', []))) or '-'} |")
    return '\n'.join(L)


def cmd_render(args):
    tokens = json.load(open(os.path.join(OUT, 'tokens.json')))
    hits = json.load(open(os.path.join(OUT, 'hits.json')))
    runs = json.load(open(os.path.join(OUT, 'runs.json')))
    S = json.load(open(os.path.join(OUT, 'summary.json')))
    md = render_tables(tokens, hits, runs, S)
    open(os.path.join(OUT, 'tables.md'), 'w').write(md)
    print(md)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('run')
    sub.add_parser('render')
    a = ap.parse_args()
    {'run': cmd_run, 'render': cmd_render}[a.cmd](a)


if __name__ == '__main__':
    main()
