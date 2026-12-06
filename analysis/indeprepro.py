"""indeprepro (t_adc8dcf6): 틀린 수정이 모델 자신의 검증을 통과한 이유 분류. CPU·로컬 Docker만.

하위 명령:
  build      trace -> 검증 산출물 복원, T0/T1/T2, 정답 겹침, 이슈 구체성 -> results/indeprepro/runs.json
  probe      산출물을 {empty, agent, gold} 세 상태에서 Docker로 실행 -> results/indeprepro/probes/*.json (재개 가능)
  aggregate  runs.json + probes -> results/indeprepro/summary.json, summary_runs.json (본문 없는 요약) + 표 출력

순수 함수(extract_run, t_label, d_label, extract_features, issue_features)는 docker/swegemma 없이 테스트된다.
정의는 docs/indeprepro_analysis.md §1.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'results/indeprepro')
ABV2_HOME = os.path.expanduser('~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/')


# --------------------------------------------------------------------------- 공통 파서
def is_src(p):
    """wrongfix_features.is_src 와 같은 규칙: tests/docs 제외 .py."""
    if re.search(r'(^|/)(tests?|docs|docs_src)/', p) or os.path.basename(p).startswith('test_') or p.endswith(('.md', '.txt', '.rst')):
        return False
    return p.endswith('.py')


def diff_files(txt, new_only=False):
    """patch 텍스트 -> {경로: 'new'|'mod'}"""
    res = {}
    cur_new = False
    old = None
    for ln in txt.splitlines():
        if ln.startswith('--- '):
            old = ln[4:].strip()
        elif ln.startswith('+++ b/'):
            p = ln[6:].strip()
            res[p] = 'new' if old == '/dev/null' else 'mod'
    return res


def changed_old_lines(file_patch_lines):
    """한 파일의 diff 줄들 -> 기준 파일에서 바뀐(삭제·삽입 위치) 줄 번호 집합."""
    lines = set()
    old = None
    for ln in file_patch_lines:
        m = re.match(r'@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@', ln)
        if m:
            old = int(m.group(1)); continue
        if old is None or ln.startswith(('---', '+++')):
            continue
        if ln.startswith('-'):
            lines.add(old); old += 1
        elif ln.startswith('+'):
            lines.add(old)  # 삽입 위치(다음 기준 줄)
        else:
            old += 1
    return lines


def enclosing_names(base_text, lines):
    """기준 파일 소스에서 주어진 줄을 감싸는 함수·클래스 이름(가장 안쪽 함수 + 바깥 클래스). ast 기반, 규칙."""
    import ast
    try:
        tree = ast.parse(base_text)
    except SyntaxError:
        return set()
    spans = [(n.lineno, getattr(n, 'end_lineno', n.lineno), n.name) for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    names = set()
    for ln in lines:
        cov = [s for s in spans if s[0] <= ln <= s[1]]
        cov.sort(key=lambda s: s[1] - s[0])
        if cov:
            names.add(cov[0][2])  # 가장 안쪽 함수·클래스만(바깥 클래스는 너무 넓어서 제외)
    return names


def gold_identifiers(gold_patch, base_reader=None):
    """정답 소스 패치에서 바뀐 API 이름.

    = (1) 바뀐 줄의 def/class 이름 (2) base_reader(path)->기준 소스 텍스트 가 주어지면 바뀐 줄을 감싸는 함수·클래스 이름
    (3) base_reader 없을 때만 hunk 헤더 이름. dunder·길이<3 제외.
    """
    ids = set()
    per_file = {}
    cur = None
    for ln in gold_patch.splitlines():
        if ln.startswith('+++ b/'):
            cur = ln[6:].strip()
            per_file[cur] = [] if is_src(cur) else None
            continue
        if ln.startswith('--- ') or cur is None or per_file.get(cur) is None:
            continue
        per_file[cur].append(ln)
    for f, lns in per_file.items():
        if lns is None:
            continue
        for ln in lns:
            if ln[:1] in '+-' and not ln.startswith(('+++', '---')):
                ids.update(re.findall(r'^\s*(?:async\s+)?(?:def|class)\s+(\w+)', ln[1:]))
            elif base_reader is None:
                m = re.match(r'@@ [^@]*@@ ?(.*)', ln)
                if m:
                    ids.update(re.findall(r'(?:def|class)\s+(\w+)', m.group(1)))
        if base_reader is not None:
            txt = base_reader(f)
            if txt:
                ids |= enclosing_names(txt, changed_old_lines(lns))
    return {n for n in ids if len(n) >= 3 and not (n.startswith('__') and n.endswith('__'))}


def snapshot_files(iid, rels):
    """data/raw/snapshots/<iid>.tgz 에서 기준 소스 파일들을 한 번 훑어 읽는다(스트리밍, 풀어 쌓지 않음) -> {rel: text}."""
    import tarfile
    path = os.path.join(ROOT, 'data/raw/snapshots', f'{iid}.tgz')
    want = set(rels)
    got = {}
    if not want or not os.path.exists(path):
        return got
    with tarfile.open(path, 'r:gz') as tf:
        for m in tf:
            if not (m.isfile() and m.name.endswith('.py')):
                continue
            n = m.name[2:] if m.name.startswith('./') else m.name
            for rel in want:
                if rel not in got and (n == rel or n.endswith('/' + rel)):
                    fh = tf.extractfile(m)
                    if fh is not None:
                        got[rel] = fh.read().decode('utf-8', 'replace')
            if len(got) == len(want):
                break
    return got


def parse_obs(step):
    """step.observation -> (status, rc, output)."""
    obs = (step.get('observation') or {})
    c = obs.get('content', '') if isinstance(obs, dict) else str(obs)
    if not isinstance(c, str):
        c = json.dumps(c)
    try:
        d = json.loads(c)
    except Exception:
        return 'unknown', None, c
    if not isinstance(d, dict):
        return 'unknown', None, c
    st = d.get('status', 'unknown')
    det = d.get('details') if isinstance(d.get('details'), dict) else {}
    out = '\n'.join(str(x) for x in (d.get('stdout'), d.get('stderr'), d.get('error_message'), d.get('content'), det.get('stdout'), det.get('stderr')) if x)
    rc = d.get('exit_code')
    if rc is None:
        rc = det.get('exit_code')
    if rc is None:
        rc = 0 if st == 'ok' else 1
    return st, rc, out


def is_failure(rc, out):
    """종료 코드 != 0, Traceback, AssertionError, pytest FAILED."""
    if rc not in (0, None):
        return True
    return bool(re.search(r'Traceback \(most recent call last\)|AssertionError|^FAILED |\b\d+ failed\b', out or '', re.M))


# --------------------------------------------------------------------------- 셸 명령 파싱
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


def parse_shell(cmd, existing=()):
    """셸 명령 하나 -> {'files':[(path, content)], 'inline':[content], 'segments':[str], 'src_edit': bool, 'mut_inline': [content]}.

    - heredoc: `cat > f <<EOF`, `cat <<EOF > f`, `tee f <<EOF` -> files, `python - <<EOF` -> inline
    - `python -c "..."` -> inline
    - 나머지는 && ; | 로 나눈 segment (pytest/unittest/python path 판정은 호출측)
    existing: 저장소에 이미 있는 경로(소스 편집 판정용).
    """
    res = {'files': [], 'inline': [], 'segments': [], 'src_edit': False, 'mut_inline': []}
    rest = cmd
    # 1. heredoc
    while True:
        m = _HEREDOC.search(rest)
        if not m:
            break
        tag = m.group(2)
        line_start = rest.rfind('\n', 0, m.start()) + 1
        line_end = rest.find('\n', m.end())
        if line_end < 0:
            line_end = len(rest)
        head = rest[line_start:m.start()]
        tail = rest[m.end():line_end]
        mb = re.search(r'\n[ \t]*' + re.escape(tag) + r'[ \t]*(?=\n|$)', rest[line_end:])
        if mb:
            body = rest[line_end + 1:line_end + mb.start()]
            cut_end = line_end + mb.end()
        else:
            body = rest[line_end + 1:]
            cut_end = len(rest)
        target = None
        mt = re.search(r'(?:cat|tee)\s+(?:-a\s+)?>{0,2}\s*(\S+)\s*$', head)
        if mt and not mt.group(1).startswith('<'):
            target = mt.group(1).strip('\'"')
        else:
            mt = re.search(r'>{1,2}\s*(\S+)', tail)
            if mt and re.search(r'\bcat\b|\btee\b', head + tail):
                target = mt.group(1).strip('\'"')
        if target is None and re.search(r'\btee\s+(?:-a\s+)?(\S+)', head + ' ' + tail):
            target = re.search(r'\btee\s+(?:-a\s+)?(\S+)', head + ' ' + tail).group(1).strip('\'"')
        if target is not None:
            if target in existing and is_src(target):
                res['src_edit'] = True
            else:
                res['files'].append((target, body))
        elif re.search(r'\bpython[\d.]*\b', head):
            if re.search(r'write_text|\.write\(|open\([^)]*[\'"][wa]', body) and any(e in body for e in existing):
                res['mut_inline'].append(body)
                res['src_edit'] = True
            else:
                res['inline'].append(body)
        rest = rest[:line_start] + head + ' ' + rest[cut_end:]
    # 2. python -c
    # 1b. echo/printf '...' > file
    for m in list(re.finditer(r"(?:echo|printf)\s+(?:-e\s+)?(?:\"((?:[^\"\\]|\\.)*)\"|'([^']*)')\s*>{1,2}\s*(\S+)", rest)):
        txt = m.group(1) if m.group(1) is not None else m.group(2)
        if m.group(1) is not None:
            txt = re.sub(r'\\(["\\$`])', r'\1', txt)
        txt = txt.replace('\\n', '\n')
        tgt = m.group(3).strip('\'"')
        if tgt in existing and is_src(tgt):
            res['src_edit'] = True
        else:
            res['files'].append((tgt, txt + '\n'))
        rest = rest.replace(m.group(0), ' ')
    pat = re.compile(r"python[\d.]*\s+(?:-[A-Za-z]\s+)*-c\s+(?:\"((?:[^\"\\]|\\.)*)\"|'([^']*)')", re.S)
    while True:
        m = pat.search(rest)
        if not m:
            break
        if m.group(1) is not None:
            code = re.sub(r'\\(["\\$`])', r'\1', m.group(1))
        else:
            code = m.group(2)
        if re.search(r'write_text|\.write\(|open\([^)]*[\'"][wa]', code) and any(e in code for e in existing):
            res['mut_inline'].append(code)
            res['src_edit'] = True
        else:
            res['inline'].append(code)
        rest = rest[:m.start()] + ' ' + rest[m.end():]
    # 3. segments
    for seg in re.split(r'\s*(?:&&|\|\||;|\||\n)\s*', rest):
        seg = seg.strip()
        if not seg:
            continue
        if re.match(r'(sed|perl)\s+(?:-\w+\s+)*-\w*i', seg) or re.match(r'(patch|git\s+apply)\b', seg):
            res['src_edit'] = True
        res['segments'].append(seg)
    return res


def classify_segment(seg):
    """segment -> ('pytest', targets, norm) | ('pyfile', path, norm) | None"""
    s = re.sub(r'^(?:\w+=\S+\s+)+', '', seg)  # env 접두
    s = re.sub(r'^(?:timeout|nice)\s+(?:-\w+\s+)*\d+\w*\s+', '', s)  # timeout 10s 접두
    s = re.sub(r'^(?:\w+=\S+\s+)+', '', s)
    if s.startswith('cd '):
        return None
    m = re.match(r'(?:python[\d.]*\s+-m\s+)?(pytest|py\.test|unittest)\b(.*)', s)
    if m:
        toks = re.findall(r'\S+', m.group(2))
        targets = [t for t in toks if (t.endswith('.py') or '::' in t or t.endswith('/')) and not t.startswith('-')]
        norm = re.sub(r'\s+', ' ', s)
        return ('pytest', targets, norm)
    m = re.match(r'python[\d.]*\s+((?:-[A-Za-z]+\s+)*)(\S+\.py)\b', s)
    if m:
        return ('pyfile', m.group(2), re.sub(r'\s+', ' ', s))
    return None


# --------------------------------------------------------------------------- trace -> 산출물
def extract_run(steps, existing=(), ident=frozenset(), gold_test_basenames=frozenset()):
    """trace steps -> dict(artifacts, first_src_edit_call, n_calls, first_edit_detected).

    호출 순번(call): 도구 호출 전체를 1부터 센다.
    소스 편집 = (a) edit_file/write_file 이 status ok 이고 경로가 산출물이 아님 (b) sed -i / patch / git apply (c) 기존 소스를 쓰는 heredoc·python -c.
    산출물 경로 = 이 run 에서 write_file/heredoc 으로 만들었고 existing(저장소에 원래 있던 파일)이 아닌 경로.
    """
    arts = {}  # key -> dict
    order = []
    read_ok = set(existing)
    call = 0
    first_edit = None

    def get_art(key, kind, **kw):
        if key not in arts:
            arts[key] = dict(key=key, kind=kind, path=kw.get('path'), versions=[], create_call=None, last_modified_call=None,
                             execs=[], run_cmd=None, edit_miss=0, **{k: v for k, v in kw.items() if k != 'path'})
            order.append(key)
        return arts[key]

    for si, s in enumerate(steps):
        for tc in s.get('tool_calls') or []:
            call += 1
            fn = tc.get('function_name')
            a = tc.get('arguments') or {}
            st, rc, out = parse_obs(s) if len(s.get('tool_calls') or []) == 1 else ('unknown', None, '')
            fp = a.get('filepath') or a.get('path') or a.get('file_path')
            if fn == 'read_file':
                if st == 'ok' and fp:
                    read_ok.add(fp)
            elif fn == 'write_file' and fp:
                if st != 'ok':
                    continue
                key = ('file', fp)
                if key in arts or (fp not in read_ok and fp not in existing):
                    art = get_art(key, 'file', path=fp)
                    art['versions'].append((call, a.get('content', '')))
                    if art['create_call'] is None:
                        art['create_call'] = call
                    art['last_modified_call'] = call
                else:  # 기존 소스 덮어쓰기
                    if first_edit is None:
                        first_edit = call
            elif fn == 'edit_file' and fp:
                if st != 'ok':
                    continue
                key = ('file', fp)
                if key in arts:
                    art = arts[key]
                    cur = art['versions'][-1][1] if art['versions'] else ''
                    old, new = a.get('old_string'), a.get('new_string', '')
                    if old is not None and old in cur:
                        cur = cur.replace(old, new) if a.get('replace_all') else cur.replace(old, new, 1)
                    else:
                        art['edit_miss'] += 1
                    art['versions'].append((call, cur))
                    art['last_modified_call'] = call
                else:
                    if first_edit is None:
                        first_edit = call
            elif fn == 'run_command':
                cmd = a.get('command', '') or ''
                pr = parse_shell(cmd, existing)
                failed = is_failure(rc, out)
                for path, content in pr['files']:
                    key = ('file', path)
                    art = get_art(key, 'file', path=path)
                    art['versions'].append((call, content))
                    if art['create_call'] is None:
                        art['create_call'] = call
                    art['last_modified_call'] = call
                for content in pr['inline']:
                    h = hashlib.sha1(content.encode()).hexdigest()[:10]
                    art = get_art(('inline', h), 'inline')
                    art['versions'] = [(call, content)]
                    if art['create_call'] is None:
                        art['create_call'] = call
                    art['last_modified_call'] = call
                    art['execs'].append(dict(call=call, rc=rc, failed=failed, status=st))
                for seg in pr['segments']:
                    c = classify_segment(seg)
                    if not c:
                        continue
                    if c[0] == 'pyfile':
                        key = ('file', c[1])
                        if key in arts:
                            arts[key]['execs'].append(dict(call=call, rc=rc, failed=failed, status=st))
                            arts[key]['run_cmd'] = c[2]
                    else:  # pytest/unittest
                        linked = False
                        for t in c[1]:
                            tp = t.split('::')[0]
                            for key, art in arts.items():
                                if key[0] == 'file' and art['path'] and (tp == art['path'] or tp.endswith('/' + art['path']) or art['path'].endswith('/' + tp)):
                                    art['execs'].append(dict(call=call, rc=rc, failed=failed, status=st))
                                    art['run_cmd'] = c[2]
                                    linked = True
                        if not linked:
                            art = get_art(('pytest', c[2]), 'pytest_cmd', targets=c[1])
                            if art['create_call'] is None:
                                art['create_call'] = call
                            art['execs'].append(dict(call=call, rc=rc, failed=failed, status=st))
                            art['run_cmd'] = c[2]
                if pr['src_edit'] and first_edit is None:
                    first_edit = call
    # 소스를 직접 고치는 스크립트(기존 소스 경로를 언급하고 파일 쓰기를 함)는 검증 산출물이 아니라 소스 편집으로 센다.
    mutators = 0
    for key in list(order):
        art = arts[key]
        if art['kind'] == 'pytest_cmd' or not art['versions']:
            continue
        code = art['versions'][-1][1] or ''
        if re.search(r'write_text|\.write\(|writelines|open\([^)]*[\'"][wa]', code) and any(e in code for e in existing if is_src(e)):
            mutators += 1
            if art['execs']:
                c0 = min(e['call'] for e in art['execs'])
                if first_edit is None or c0 < first_edit:
                    first_edit = c0
            order.remove(key)
    out_arts = []
    for key in order:
        art = arts[key]
        content = art['versions'][-1][1] if art['versions'] else None
        text = content if content is not None else art.get('run_cmd') or ''
        rel_ids = sorted(n for n in ident if re.search(r'\b' + re.escape(n) + r'\b', text))
        if art['kind'] == 'pytest_cmd':
            tb = {os.path.basename(t.split('::')[0]) for t in art.get('targets', [])}
            hit_test = sorted(tb & set(gold_test_basenames))
        else:
            hit_test = []
        out_arts.append(dict(
            kind=art['kind'], path=art['path'], content=content, run_cmd=art['run_cmd'], create_call=art['create_call'],
            last_modified_call=art['last_modified_call'], execs=art['execs'], edit_miss=art['edit_miss'],
            relevant=bool(rel_ids or hit_test), relevant_ids=rel_ids, relevant_gold_test_files=hit_test,
            last_call=max([e['call'] for e in art['execs']] + [art['create_call'] or 0]),
            written_before_first_edit=(None if art['create_call'] is None else (first_edit is None or art['create_call'] < first_edit)),
        ))
    return dict(artifacts=out_arts, first_src_edit_call=first_edit, n_calls=call, first_edit_detected=first_edit is not None, mutator_scripts=mutators)


def artifact_pre_edit(art, first_edit):
    """-> (pre_edit_executed, pre_edit_failed)"""
    fe = first_edit if first_edit is not None else float('inf')
    pre = [e for e in art['execs'] if e['call'] < fe]
    return bool(pre), any(e['failed'] for e in pre)


def t_label(artifacts, first_edit, relevant_only=True):
    """T2 > T1 > T0. relevant_only=False 이면 관련성 없이 모든 산출물을 센다(민감도)."""
    arts = [a for a in artifacts if (a['relevant'] or not relevant_only)]
    if not arts:
        return 'T0'
    for a in arts:
        if artifact_pre_edit(a, first_edit)[1]:
            return 'T2'
    return 'T1'


def last_artifact(artifacts):
    """마지막 산출물: 실행된 것 중 마지막 실행 호출이 가장 늦은 것, 실행된 게 없으면 마지막 생성."""
    if not artifacts:
        return None
    executed = [a for a in artifacts if a['execs']]
    pool = executed or artifacts
    return max(pool, key=lambda a: a['last_call'])


# --------------------------------------------------------------------------- 변별력 라벨
def d_label(state_results):
    """state_results: {'empty'|'agent'|'gold': {'failed': bool|None, 'unrun': reason|None}} -> (label, flags, reason)

    D-good: 에이전트 패치에서 실패 / D-weak: 에이전트·정답 모두 통과 / D-wrong: 에이전트 통과·정답 실패 / D-unrun: 필요한 상태를 못 돌림.
    """
    ag, go = state_results.get('agent') or {}, state_results.get('gold') or {}
    for name, r in (('agent', ag), ('gold', go)):
        if not r or r.get('unrun') or r.get('failed') is None:
            return 'D-unrun', {}, f"{name}: {(r or {}).get('unrun') or 'not_run'}"
    flags = {}
    em = state_results.get('empty') or {}
    flags['empty_fails'] = em.get('failed')
    if ag['failed']:
        flags['gold_also_fails'] = bool(go['failed'])
        return 'D-good', flags, None
    if go['failed']:
        return 'D-wrong', flags, None
    return 'D-weak', flags, None


# --------------------------------------------------------------------------- 정답 동작 겹침
_PY_KW = set('''False None True and as assert async await break class continue def del elif else except finally for from global if import
in is lambda nonlocal not or pass raise return try while with yield self cls print len str int float list dict set tuple range isinstance
type bool bytes open super enumerate sorted zip map filter any all min max sum abs repr iter next getattr setattr hasattr
pytest assert_called raises fail main test'''.split())


def test_functions_added_text(test_patch):
    """test_patch 에서 새·바뀐 test 함수 본문에 해당하는 추가 줄을 이어붙인다."""
    chunks = []
    cur = None
    cur_indent = None
    in_test_file = False
    for ln in test_patch.splitlines():
        if ln.startswith('+++ b/'):
            in_test_file = True
            cur = None
            continue
        if ln.startswith('diff --git') or ln.startswith('---'):
            cur = None
            continue
        m = re.match(r'@@ [^@]*@@ ?(.*)', ln)
        if m:
            mm = re.search(r'(?:async\s+)?def\s+(\w+)', m.group(1))
            cur = mm.group(1) if mm else None
            continue
        body = ln[1:] if ln[:1] in '+- ' else ln
        md = re.match(r'(\s*)(?:async\s+)?def\s+(\w+)', body)
        if md and ln[:1] in '+ ':
            cur = md.group(2)
            cur_indent = len(md.group(1))
        if ln.startswith('+') and cur and cur.startswith('test'):
            chunks.append(ln[1:])
    return '\n'.join(chunks)


def extract_features(code):
    """코드 조각 -> (식별자 집합, 문자열 리터럴 집합, 숫자 리터럴 집합). 정규식 기반(규칙, 사람 판정 없음)."""
    code = code or ''
    strs = set()
    for m in re.finditer(r'(?:[rbfRBF]{0,2})("""(.*?)"""|\'\'\'(.*?)\'\'\'|"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\')', code, re.S):
        v = next((g for g in m.groups()[1:] if g is not None), '')
        if len(v.strip()) >= 2:
            strs.add(v.strip())
    stripped = re.sub(r'"""(.*?)"""|\'\'\'(.*?)\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'', ' ', code, flags=re.S)
    stripped = re.sub(r'#[^\n]*', ' ', stripped)
    nums = {n for n in re.findall(r'(?<![\w.])\d+(?:\.\d+)?(?![\w.])', stripped) if n not in ('0', '1')}
    ids = set()
    for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\(', stripped):
        ids.add(m.group(1))
    ids.update(re.findall(r'\.\s*([A-Za-z_]\w*)', stripped))
    for m in re.finditer(r'[(,]\s*([A-Za-z_]\w*)\s*=(?!=)', stripped):
        ids.add(m.group(1))
    for m in re.finditer(r'^\s*(?:from\s+[\w.]+\s+)?import\s+(.+)$', stripped, re.M):
        ids.update(re.findall(r'[A-Za-z_]\w*', m.group(1)))
    ids = {i for i in ids if i not in _PY_KW and not i.startswith('test_') and len(i) >= 2}
    return ids, strs, nums


def overlap_stats(gold_code, model_code):
    gi, gs, gn = extract_features(gold_code)
    mi, ms, mn = extract_features(model_code)
    u = gi | mi
    return dict(
        id_jaccard=round(len(gi & mi) / len(u), 4) if u else None,
        id_common=len(gi & mi), id_gold=len(gi), id_model=len(mi),
        str_common=len(gs & ms), str_gold=len(gs), str_model=len(ms),
        num_common=len(gn & mn), num_gold=len(gn), num_model=len(mn),
        lit_common=len(gs & ms) + len(gn & mn), lit_gold=len(gs) + len(gn),
    )


# --------------------------------------------------------------------------- 이슈 구체성
def issue_features(text):
    text = text or ''
    code_block = bool(re.search(r'```|^>>> |^( {4}|\t)\S.*\n( {4}|\t)\S', text, re.M))
    expect = bool(re.search(r'\b(expected|expect|should|instead of|rather than|supposed to|ought to|would expect|want(?:ed)? to)\b', text, re.I))
    output_ex = bool(re.search(r'^>>> |^Output:|\boutput(?:s)?\b[^\n]{0,20}:|\bprints?\b|\breturns?\b[^\n]{0,30}[`\'"(\[{]|^Traceback|\bgot\b|=>|# ?(?:→|->|=>|output)', text, re.I | re.M))
    return dict(code_block=int(code_block), expect_phrase=int(expect), output_example=int(output_ex),
                specific_any=int(code_block or expect or output_ex), specific_cb_and_expect=int(code_block and expect))


# --------------------------------------------------------------------------- run 목록
def load_tasks():
    t = {}
    for l in open(os.path.join(ROOT, 'data/raw/tasks.jsonl')):
        r = json.loads(l)
        t[r['instance_id']] = r
    return t


def list_runs():
    """출처별 run 목록. group: abv2 | cmp_v10 | cmp_variant."""
    runs = []
    for b in ('v9_budgetfit', 'v10_temp10'):
        base = ABV2_HOME + b + '/'
        for l in open(os.path.join(ROOT, f'results/v3_abv2/{b}.jsonl')):
            r = json.loads(l)
            iid = r['instance_id']
            runs.append(dict(source=f'abv2/{b}', group='abv2', bundle=b, iid=iid, resolved=bool(r['resolved']),
                             grader='v3', trace=base + f'traces/trace_{iid}.json', patch=base + f'patches/{iid}.patch'))
    for g in sorted(glob.glob(os.path.join(ROOT, 'results/compare_*/v4_grade_*.jsonl'))):
        d = g.split('/')[-2]
        b = os.path.basename(g)[len('v4_grade_'):-6]
        gp = os.path.join(ROOT, f'data/{d}_gpu/compare/{b}')
        for l in open(g):
            r = json.loads(l)
            iid = r['instance_id']
            runs.append(dict(source=f'{d}/{b}', group='cmp_v10' if b == 'v10_temp10' else 'cmp_variant', bundle=b, iid=iid,
                             resolved=bool(r['resolved']), grader='v4', trace=gp + f'/traces/trace_{iid}.json', patch=gp + f'/patches/{iid}.patch'))
    return runs


def read(p):
    try:
        return open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


_ID_CACHE = {}


def task_identifiers(iid, gold_patch):
    """과제별 '바뀐 API 이름' 집합. 기준 소스(snapshot tgz)가 없으면 hunk 헤더 폴백. 결과는 results/indeprepro/gold_ids.json 에 캐시."""
    if iid in _ID_CACHE:
        return _ID_CACHE[iid]
    cp = os.path.join(OUT, 'gold_ids.json')
    disk = json.load(open(cp)) if os.path.exists(cp) else {}
    if iid not in disk:
        files = [f for f in diff_files(gold_patch) if is_src(f)]
        base = snapshot_files(iid, files)
        disk[iid] = sorted(gold_identifiers(gold_patch, (lambda f: base.get(f)) if base else None))
        os.makedirs(OUT, exist_ok=True)
        json.dump(disk, open(cp, 'w'), indent=0)
    _ID_CACHE[iid] = set(disk[iid])
    return _ID_CACHE[iid]


def build_run(run, tasks):
    t = tasks[run['iid']]
    gold_files = diff_files(t['patch'])
    gsrc = {f for f in gold_files if is_src(f)}
    ptxt = read(run['patch'])
    afiles = diff_files(ptxt)
    asrc = {f for f in afiles if is_src(f)}
    landed = bool(gsrc & asrc)
    existing = {f for f, k in afiles.items() if k == 'mod'} | set(gold_files)
    tfiles = diff_files(t['test_patch'])
    gtb = {os.path.basename(f) for f in tfiles}
    ident = task_identifiers(run['iid'], t['patch'])
    row = dict(run)
    row.update(repo=t['repo'], patch_chars=len(ptxt), landed=landed, gold_src_files=sorted(gsrc), n_ident=len(ident))
    if not os.path.exists(run['trace']):
        row.update(trace_missing=True, artifacts=[], first_src_edit_call=None, n_calls=0, first_edit_detected=False)
    else:
        steps = json.load(open(run['trace']))['steps']
        ex = extract_run(steps, existing, ident, gtb)
        row.update(ex)
        row['trace_missing'] = False
    row['cls'] = 'S' if run['resolved'] else ('R' if landed else 'U')  # U = 미해결·정답 소스 파일 안 건드림
    row['T'] = t_label(row['artifacts'], row['first_src_edit_call'])
    row['T_any'] = t_label(row['artifacts'], row['first_src_edit_call'], relevant_only=False)
    row['n_artifacts'] = len(row['artifacts'])
    la = last_artifact(row['artifacts'])
    row['last_artifact_index'] = row['artifacts'].index(la) if la else None
    # 정답 동작 겹침
    gold_test_code = test_functions_added_text(t['test_patch'])
    row['gold_test_chars'] = len(gold_test_code)
    code_arts = [a for a in row['artifacts'] if a.get('content')]
    row['overlap_last'] = overlap_stats(gold_test_code, la['content']) if la and la.get('content') else None
    row['overlap_union'] = overlap_stats(gold_test_code, '\n'.join(a['content'] for a in code_arts)) if code_arts else None
    row['issue'] = issue_features(t['problem_statement'])
    return row


# --------------------------------------------------------------------------- build
def cmd_build(args):
    tasks = load_tasks()
    rows = [build_run(r, tasks) for r in list_runs()]
    os.makedirs(OUT, exist_ok=True)
    json.dump(rows, open(os.path.join(OUT, 'runs.json'), 'w'), ensure_ascii=False, indent=1)
    c = Counter((r['group'], r['cls']) for r in rows)
    print(len(rows), 'runs'); [print(k, v) for k, v in sorted(c.items())]
    print('trace missing', sum(r['trace_missing'] for r in rows), ' no edit detected(R)', sum(1 for r in rows if r['cls'] == 'R' and not r['first_edit_detected']))


# --------------------------------------------------------------------------- probe (docker)
UNSAFE = re.compile(r'\brm\s|git\s+(checkout|stash|reset|clean|apply)|\bsed\s+-\w*i|\bmv\s|\bpip\b|\bcurl\b|\bwget\b')


def probe_command(art, idx):
    """산출물 -> (파일들[(경로, 내용)], 실행 명령) 또는 (None, 사유)."""
    kind = art['kind']
    if kind == 'file':
        if art.get('content') is None:
            return None, None, 'no_content'
        cmd = art.get('run_cmd') or f"python3 {art['path']}"
        return [(art['path'], art['content'])], cmd, None
    if kind == 'inline':
        p = f'/tmp/_indep_inline_{idx}.py'
        return [(p, art['content'])], f'PYTHONPATH=/workspace python3 {p}', None
    cmd = art.get('run_cmd')
    if not cmd:
        return None, None, 'no_cmd'
    if UNSAFE.search(cmd):
        return None, None, 'unsafe_cmd'
    return [], cmd, None


def norm_cmd(cmd):
    cmd = re.sub(r'^((?:\w+=\S+\s+)*)python(\s)', r'\1python3\2', cmd)
    cmd = re.sub(r'^((?:\w+=\S+\s+)*)(pytest|py\.test)\b', r'\1python3 -m pytest', cmd)
    return cmd


async def probe_one(docker, config, task, run, wheels_dir_unused=None, max_arts=8):
    import asyncio
    import shlex
    import tempfile
    from pathlib import Path
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness.container_setup import (
        apply_patch_in_container, extract_snapshot, install_editable_package, install_test_dependencies,
        setup_baseline_commit, setup_container_wheels, setup_git_exclude, setup_synthetic_hardware, setup_workspace_test_config)
    from swegemma.sandbox import sandbox_exec, sandbox_start, sandbox_stop

    arts = run['artifacts']
    sel = list(range(len(arts)))[-max_arts:]
    la = run['last_artifact_index']
    if la is not None and la not in sel:
        sel[0] = la
    snap, base_snap, patch_path = resolve_task_snapshot_paths(config.snapshots_dir, task.instance_id, task.repo)
    result = dict(key=f"{run['source']}|{run['iid']}", iid=run['iid'], source=run['source'], artifacts={})
    if not snap.exists():
        result['setup_error'] = 'snapshot_missing'
        return result
    agent_patch = read(run['patch'])
    eval_id = await sandbox_start(docker)
    try:
        await asyncio.to_thread(setup_container_wheels, docker, eval_id, config)
        await asyncio.to_thread(extract_snapshot, docker, eval_id, snap, patch_path=patch_path, base_snapshot_path=base_snap)
        await asyncio.to_thread(setup_synthetic_hardware, docker, eval_id)
        await asyncio.to_thread(setup_git_exclude, docker, eval_id)
        await asyncio.to_thread(install_editable_package, docker, eval_id)
        await asyncio.to_thread(install_test_dependencies, docker, eval_id, task.repo, fast_path=True, config=config)
        await asyncio.to_thread(setup_workspace_test_config, docker, eval_id, repo=task.repo)
        await asyncio.to_thread(setup_baseline_commit, docker, eval_id, 'eval_baseline')

        async def apply(text):
            if not text.strip():
                return 0, ''
            with tempfile.NamedTemporaryFile('w', suffix='.patch', delete=False) as f:
                f.write(text if text.endswith('\n') else text + '\n')
                hp = Path(f.name)
            try:
                await asyncio.to_thread(docker.copy_to, eval_id, hp, '/tmp/')
                ec, so, se = await asyncio.to_thread(apply_patch_in_container, docker, eval_id, f'/tmp/{hp.name}')
                return ec, (se or so)
            finally:
                hp.unlink(missing_ok=True)

        for state, ptxt in (('empty', ''), ('agent', agent_patch), ('gold', task.patch)):
            await sandbox_exec(docker, eval_id, 'cd /workspace && git reset -q --hard HEAD && git clean -fdq')
            if state == 'agent' and not ptxt.strip():
                for i in sel:
                    result['artifacts'].setdefault(str(i), {})[state] = dict(failed=None, unrun='empty_agent_patch')
                continue
            ec, err = await apply(ptxt)
            if ec != 0:
                for i in sel:
                    result['artifacts'].setdefault(str(i), {})[state] = dict(failed=None, unrun=f'patch_apply_failed')
                continue
            for i in sel:
                a = arts[i]
                files, cmd, why = probe_command(a, i)
                slot = result['artifacts'].setdefault(str(i), {})
                if why:
                    slot[state] = dict(failed=None, unrun=why)
                    continue
                for path, content in files:
                    dst = path if path.startswith('/') else '/workspace/' + path
                    d = os.path.dirname(dst)
                    b64 = __import__('base64').b64encode(content.encode()).decode()
                    await sandbox_exec(docker, eval_id, f'mkdir -p {shlex.quote(d)} && echo {b64} | base64 -d > {shlex.quote(dst)}')
                full = f'cd /workspace && timeout 150 bash -c {shlex.quote(norm_cmd(cmd))}'
                r = await sandbox_exec(docker, eval_id, full, timeout=200)
                out = (r.stdout or '') + '\n' + (r.stderr or '')
                rc = r.exit_code
                unrun = None
                if rc == 124:
                    unrun = 'timeout'
                elif rc == 5 and a['kind'] == 'pytest_cmd':
                    unrun = 'no_tests_collected'
                elif re.search(r'ModuleNotFoundError|ImportError', out) and rc != 0 and a['kind'] != 'pytest_cmd' and state == 'empty':
                    pass
                slot[state] = dict(rc=rc, failed=(None if unrun else is_failure(rc, out)), unrun=unrun, out_tail=out[-1200:])
                # 쓴 파일만 지운다(git clean 은 패치가 만든 새 파일까지 지우므로 쓰지 않는다)
                rm_paths = ' '.join(shlex.quote(p if p.startswith('/') else '/workspace/' + p) for p, _ in files)
                if rm_paths:
                    await sandbox_exec(docker, eval_id, f'rm -f {rm_paths}')
    except Exception as e:  # noqa: BLE001
        result['setup_error'] = f'{type(e).__name__}: {str(e)[:200]}'
    finally:
        await sandbox_stop(docker, eval_id)
    return result


def cmd_probe(args):
    import asyncio
    import tempfile
    import yaml  # noqa: F401
    sys.path.insert(0, os.path.join(ROOT, 'src'))
    import control_grade as cg
    from swegemma.config import EvalConfig
    from swegemma.evaluate import Evaluator
    from swegemma.models import load_tasks as lt, setup_gemma_model_registry
    from pathlib import Path

    rows = json.load(open(os.path.join(OUT, 'runs.json')))
    groups = set(args.groups.split(','))
    todo = [r for r in rows if r['group'] in groups and r['cls'] in ('R', 'S') and r['artifacts']]
    pdir = os.path.join(OUT, 'probes'); os.makedirs(pdir, exist_ok=True)

    def pkey(r):
        return os.path.join(pdir, hashlib.sha1(f"{r['source']}|{r['iid']}".encode()).hexdigest()[:16] + '.json')
    todo = [r for r in todo if not os.path.exists(pkey(r))]
    if args.limit:
        todo = todo[:args.limit]
    v4 = json.load(open(os.path.join(ROOT, 'configs/valset_v4_envs.json')))['tasks']
    tasks = {t.instance_id: t for t in lt(ROOT + '/data/raw/tasks.jsonl')}
    byenv = defaultdict(list)
    for r in todo:
        byenv[(v4[r['iid']]['wheels_dir'], v4[r['iid']]['wheels_key'])].append(r)
    print({k[0].split('/')[-1]: len(v) for k, v in byenv.items()}, 'todo', len(todo), flush=True)

    async def main():
        for (wd, wk), rs in byenv.items():
            key, n = cg.wheels_key(Path(ROOT) / wd)
            tmp_dir = Path(ROOT) / '.cache/swegemma_tmp' / key; tmp_dir.mkdir(parents=True, exist_ok=True)
            tempfile.tempdir = str(tmp_dir)
            config = EvalConfig(tasks_path=Path(ROOT) / 'data/raw/tasks.jsonl', snapshots_dir=Path(ROOT) / 'data/raw/snapshots',
                                results_dir=Path(OUT) / 'swegemma_results', submission_dir=Path(ROOT) / 'data/raw/sample_submission',
                                models=setup_gemma_model_registry(), image='swebench-sandbox:latest', sandbox='docker',
                                wheels_dir=Path(ROOT) / wd, concurrency=args.concurrency, display_mode='quiet')
            ev = Evaluator(config)
            sem = asyncio.Semaphore(args.concurrency)

            async def one(r):
                async with sem:
                    res = await probe_one(ev.docker, config, tasks[r['iid']], r)
                json.dump(res, open(pkey(r), 'w'), ensure_ascii=False, indent=1)
                print('done', r['source'], r['iid'], res.get('setup_error'), flush=True)
            await asyncio.gather(*(one(r) for r in rs))
    asyncio.run(main())


# --------------------------------------------------------------------------- aggregate
def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 4) if xs else None


def cmd_aggregate(args):
    rows = json.load(open(os.path.join(OUT, 'runs.json')))
    pdir = os.path.join(OUT, 'probes')
    probes = {}
    for p in glob.glob(pdir + '/*.json'):
        d = json.load(open(p)); probes[d['key']] = d
    for r in rows:
        r['D'], r['D_reason'], r['D_flags'], r['D_all'] = None, None, {}, []
        if r['cls'] not in ('R', 'S'):
            continue
        if not r['artifacts']:
            r['D'] = 'D-none'; continue
        pr = probes.get(f"{r['source']}|{r['iid']}")
        if not pr:
            r['D'], r['D_reason'] = 'D-unrun', 'not_probed'; continue
        if pr.get('setup_error'):
            r['D'], r['D_reason'] = 'D-unrun', 'setup:' + pr['setup_error'][:60]; continue
        la = r['last_artifact_index']
        for i, st in sorted(pr['artifacts'].items(), key=lambda kv: int(kv[0])):
            lab, fl, why = d_label(st)
            r['D_all'].append(dict(index=int(i), label=lab, reason=why, flags=fl, kind=r['artifacts'][int(i)]['kind']))
        main_ = next((x for x in r['D_all'] if x['index'] == la), None)
        if main_ is None:
            r['D'], r['D_reason'] = 'D-unrun', 'last_artifact_not_probed'
        else:
            r['D'], r['D_reason'], r['D_flags'] = main_['label'], main_['reason'], main_['flags']
    S = {}

    def table(sel):
        n = len(sel)
        c = Counter(r['T'] for r in sel); d = Counter(r['D'] for r in sel)
        ca = Counter(r['T_any'] for r in sel)
        denom = [r for r in sel if r['D'] != 'D-unrun']
        dd = Counter(r['D'] for r in denom)
        out = dict(n=n, T=dict(c), T_any=dict(ca), D=dict(d), D_unrun_reasons=dict(Counter(r['D_reason'] for r in sel if r['D'] == 'D-unrun')),
                   n_excl_unrun=len(denom), D_excl_unrun=dict(dd),
                   T01_rate=round((c['T0'] + c['T1']) / n, 4) if n else None,
                   Dwrong_rate_excl_unrun=round(dd['D-wrong'] / len(denom), 4) if denom else None,
                   Dunrun_rate=round(d['D-unrun'] / n, 4) if n else None)
        out['overlap_last_median'] = {k: med([(r['overlap_last'] or {}).get(k) for r in sel]) for k in ('id_jaccard', 'id_common', 'lit_common', 'str_common', 'num_common')}
        out['overlap_union_median'] = {k: med([(r['overlap_union'] or {}).get(k) for r in sel]) for k in ('id_jaccard', 'id_common', 'lit_common')}
        out['issue_rate'] = {k: round(sum(r['issue'][k] for r in sel) / n, 4) if n else None for k in ('code_block', 'expect_phrase', 'output_example', 'specific_any')}
        return out
    summary = {}
    for gname, gsel in (('abv2', ['abv2']), ('cmp_v10', ['cmp_v10']), ('headline(abv2+cmp_v10)', ['abv2', 'cmp_v10']), ('cmp_variant', ['cmp_variant'])):
        g = [r for r in rows if r['group'] in gsel]
        summary[gname] = dict(n_runs=len(g), classes=dict(Counter(r['cls'] for r in g)),
                              R=table([r for r in g if r['cls'] == 'R']), S=table([r for r in g if r['cls'] == 'S']),
                              by_T_resolve={t: dict(n=sum(1 for r in g if r['T'] == t), resolved=sum(1 for r in g if r['T'] == t and r['resolved']))
                                            for t in ('T0', 'T1', 'T2')},
                              by_T_resolve_landed={t: dict(n=sum(1 for r in g if r['T'] == t and r['cls'] in ('R', 'S')), resolved=sum(1 for r in g if r['T'] == t and r['cls'] == 'S'))
                                                   for t in ('T0', 'T1', 'T2')})
        # 라벨별 중앙값/비율(R+S 전체, T 라벨별)
        for lab in ('T0', 'T1', 'T2'):
            sel = [r for r in g if r['cls'] in ('R', 'S') and r['T'] == lab]
            summary[gname].setdefault('by_T_features', {})[lab] = dict(
                n=len(sel),
                overlap_last_median=med([(r['overlap_last'] or {}).get('id_jaccard') for r in sel]),
                lit_common_median=med([(r['overlap_last'] or {}).get('lit_common') for r in sel]),
                issue_specific_any=round(sum(r['issue']['specific_any'] for r in sel) / len(sel), 4) if sel else None,
                issue_code_block=round(sum(r['issue']['code_block'] for r in sel) / len(sel), 4) if sel else None,
                issue_expect_phrase=round(sum(r['issue']['expect_phrase'] for r in sel) / len(sel), 4) if sel else None,
                issue_output_example=round(sum(r['issue']['output_example'] for r in sel) / len(sel), 4) if sel else None)
    # D 전체 분포(산출물 단위)
    allD = Counter()
    for r in rows:
        if r['cls'] in ('R', 'S'):
            for x in r['D_all']:
                allD[(r['cls'], x['label'])] += 1
    summary['all_artifacts_D'] = {f'{k[0]}:{k[1]}': v for k, v in sorted(allD.items())}
    summary['D_good_gold_also_fails'] = sum(1 for r in rows if r['D'] == 'D-good' and r['D_flags'].get('gold_also_fails'))
    json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
    slim = []
    for r in rows:
        slim.append(dict(source=r['source'], group=r['group'], iid=r['iid'], cls=r['cls'], resolved=r['resolved'], T=r['T'], T_any=r['T_any'], D=r['D'],
                         D_reason=r['D_reason'], D_flags=r['D_flags'], first_src_edit_call=r['first_src_edit_call'], n_calls=r['n_calls'],
                         artifacts=[dict(kind=a['kind'], path=a['path'], create_call=a['create_call'], written_before_first_edit=a['written_before_first_edit'],
                                         n_execs=len(a['execs']), pre_edit_exec=artifact_pre_edit(a, r['first_src_edit_call'])[0],
                                         pre_edit_fail=artifact_pre_edit(a, r['first_src_edit_call'])[1], relevant=a['relevant'],
                                         relevant_ids=a['relevant_ids']) for a in r['artifacts']],
                         D_all=r['D_all'], overlap_last=r['overlap_last'], overlap_union=r['overlap_union'], issue=r['issue']))
    json.dump(slim, open(os.path.join(OUT, 'summary_runs.json'), 'w'), ensure_ascii=False, indent=1)
    md = render_tables(rows, summary)
    open(os.path.join(OUT, 'tables.md'), 'w').write(md)
    print(md)


def _fmt(x):
    return '-' if x is None else (f'{x:.3f}' if isinstance(x, float) else str(x))


def render_tables(rows, summary):
    L = []
    P = L.append
    P('### 출처별 run 수 (R=정답 소스 파일을 건드렸는데 미해결, S=해결, U=미해결·정답 소스 파일 안 건드림)\n')
    P('| 출처(디렉터리/번들) | group | n | R | S | U | R 중 산출물 없음 | S 중 산출물 없음 |')
    P('|---|---|---|---|---|---|---|---|')
    srcs = sorted({(r['group'], r['source']) for r in rows})
    for g, s in srcs:
        sel = [r for r in rows if r['source'] == s]
        c = Counter(r['cls'] for r in sel)
        P(f"| {s} | {g} | {len(sel)} | {c['R']} | {c['S']} | {c['U']} | {sum(1 for r in sel if r['cls']=='R' and not r['artifacts'])} | {sum(1 for r in sel if r['cls']=='S' and not r['artifacts'])} |")
    for gname, gs in summary.items():
        if not isinstance(gs, dict) or 'R' not in gs:
            continue
        P(f'\n### 집계: {gname} (n_runs={gs["n_runs"]}, classes={gs["classes"]})\n')
        P('| 지표 | R | S |')
        P('|---|---|---|')
        R, S = gs['R'], gs['S']
        P(f"| n | {R['n']} | {S['n']} |")
        for t in ('T0', 'T1', 'T2'):
            P(f"| {t} | {R['T'].get(t, 0)} ({_fmt(R['T'].get(t, 0)/R['n'] if R['n'] else None)}) | {S['T'].get(t, 0)} ({_fmt(S['T'].get(t, 0)/S['n'] if S['n'] else None)}) |")
        for t in ('T0', 'T1', 'T2'):
            P(f"| (민감도) {t}_any(관련성 무시, 산출물이 하나라도) | {R['T_any'].get(t, 0)} | {S['T_any'].get(t, 0)} |")
        for d in ('D-good', 'D-weak', 'D-wrong', 'D-none', 'D-unrun'):
            P(f"| {d} | {R['D'].get(d, 0)} | {S['D'].get(d, 0)} |")
        P(f"| (T0+T1)/n | {_fmt(R['T01_rate'])} | {_fmt(S['T01_rate'])} |")
        P(f"| D-wrong / (n−D-unrun) | {_fmt(R['Dwrong_rate_excl_unrun'])} (분모 {R['n_excl_unrun']}) | {_fmt(S['Dwrong_rate_excl_unrun'])} (분모 {S['n_excl_unrun']}) |")
        P(f"| D-unrun / n | {_fmt(R['Dunrun_rate'])} | {_fmt(S['Dunrun_rate'])} |")
        P(f"| D-unrun 이유 | {R['D_unrun_reasons']} | {S['D_unrun_reasons']} |")
        P(f"| 정답 겹침 식별자 Jaccard 중앙값(마지막 산출물) | {_fmt(R['overlap_last_median']['id_jaccard'])} | {_fmt(S['overlap_last_median']['id_jaccard'])} |")
        P(f"| 정답 겹침 리터럴 공통 수 중앙값(마지막) | {_fmt(R['overlap_last_median']['lit_common'])} | {_fmt(S['overlap_last_median']['lit_common'])} |")
        P(f"| 정답 겹침 식별자 Jaccard 중앙값(전체 합집합) | {_fmt(R['overlap_union_median']['id_jaccard'])} | {_fmt(S['overlap_union_median']['id_jaccard'])} |")
        P(f"| 정답 겹침 리터럴 공통 수 중앙값(전체 합집합) | {_fmt(R['overlap_union_median']['lit_common'])} | {_fmt(S['overlap_union_median']['lit_common'])} |")
        for k in ('code_block', 'expect_phrase', 'output_example', 'specific_any'):
            P(f"| 이슈 {k} 비율 | {_fmt(R['issue_rate'][k])} | {_fmt(S['issue_rate'][k])} |")
        P('\n라벨별 해결률 (그룹 내 전 run, R+S+U) / (R+S만):\n')
        P('| T | n(전체) | 해결 | 해결률 | n(R+S) | 해결(S) | 해결률(R+S) |')
        P('|---|---|---|---|---|---|---|')
        for t in ('T0', 'T1', 'T2'):
            a, b = gs['by_T_resolve'][t], gs['by_T_resolve_landed'][t]
            P(f"| {t} | {a['n']} | {a['resolved']} | {_fmt(a['resolved']/a['n'] if a['n'] else None)} | {b['n']} | {b['resolved']} | {_fmt(b['resolved']/b['n'] if b['n'] else None)} |")
        P('\nT 라벨별 겹침·이슈 구체성 (R+S 합산):\n')
        P('| T | n | id Jaccard 중앙값(마지막) | 리터럴 공통 중앙값 | 이슈 code_block | expect_phrase | output_example | specific_any |')
        P('|---|---|---|---|---|---|---|---|')
        for t, f in gs['by_T_features'].items():
            P(f"| {t} | {f['n']} | {_fmt(f['overlap_last_median'])} | {_fmt(f['lit_common_median'])} | {_fmt(f['issue_code_block'])} | {_fmt(f['issue_expect_phrase'])} | {_fmt(f['issue_output_example'])} | {_fmt(f['issue_specific_any'])} |")
    P('\n### 출처별 R·S의 T/D 분포\n')
    P('| 출처 | cls | n | T0 | T1 | T2 | D-good | D-weak | D-wrong | D-none | D-unrun |')
    P('|---|---|---|---|---|---|---|---|---|---|---|')
    for g, s in srcs:
        for cl in ('R', 'S'):
            sel = [r for r in rows if r['source'] == s and r['cls'] == cl]
            if not sel:
                continue
            c = Counter(r['T'] for r in sel); d = Counter(r['D'] for r in sel)
            P(f"| {s} | {cl} | {len(sel)} | {c['T0']} | {c['T1']} | {c['T2']} | {d['D-good']} | {d['D-weak']} | {d['D-wrong']} | {d['D-none']} | {d['D-unrun']} |")
    for cname, cgroups in (('headline(abv2+cmp_v10)', ('abv2', 'cmp_v10')), ('abv2', ('abv2',)), ('cmp_v10', ('cmp_v10',))):
        for cl in ('R', 'S'):
            sel = [r for r in rows if r['cls'] == cl and r['group'] in cgroups]
            P(f'\n### 교차표 {cname} {cl}: T × D(마지막 산출물), 마지막 산출물 종류 × D\n')
            P('| 행 | n | D-good | D-weak | D-wrong | D-none | D-unrun |')
            P('|---|---|---|---|---|---|---|')
            for t in ('T0', 'T1', 'T2'):
                x = [r for r in sel if r['T'] == t]
                d = Counter(r['D'] for r in x)
                P(f"| {t} | {len(x)} | {d['D-good']} | {d['D-weak']} | {d['D-wrong']} | {d['D-none']} | {d['D-unrun']} |")
            for k in ('file', 'inline', 'pytest_cmd'):
                x = [r for r in sel if r['artifacts'] and r['last_artifact_index'] is not None and r['artifacts'][r['last_artifact_index']]['kind'] == k]
                d = Counter(r['D'] for r in x)
                P(f"| 마지막 산출물={k} | {len(x)} | {d['D-good']} | {d['D-weak']} | {d['D-wrong']} | {d['D-none']} | {d['D-unrun']} |")
    P('\n### 산출물 전체 단위 D 분포 (산출물마다 라벨, 마지막 산출물 한정 아님)\n')
    P(str(summary['all_artifacts_D']))
    P(f"\nD-good 중 정답 패치에서도 실패한 것(gold_also_fails): {summary['D_good_gold_also_fails']}\n")
    P('\n### R 실행 목록 (headline 그룹: abv2 + cmp_v10)\n')
    P('| 출처 | 과제 | T | T_any | 산출물 | 첫 소스 편집 호출 | D(마지막) | D 이유 | D-good이면 gold도 실패 |')
    P('|---|---|---|---|---|---|---|---|---|')
    for r in rows:
        if r['cls'] == 'R' and r['group'] in ('abv2', 'cmp_v10'):
            kinds = ','.join(f"{a['kind']}{'*' if a['relevant'] else ''}" for a in r['artifacts']) or '-'
            P(f"| {r['source']} | {r['iid']} | {r['T']} | {r['T_any']} | {kinds} | {r['first_src_edit_call']} | {r['D']} | {r['D_reason'] or ''} | {r['D_flags'].get('gold_also_fails', '')} |")
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('build')
    p = sub.add_parser('probe'); p.add_argument('--groups', default='abv2,cmp_v10'); p.add_argument('--limit', type=int, default=0); p.add_argument('--concurrency', type=int, default=3)
    sub.add_parser('aggregate')
    a = ap.parse_args()
    {'build': cmd_build, 'probe': cmd_probe, 'aggregate': cmd_aggregate}[a.cmd](a)


if __name__ == '__main__':
    main()
