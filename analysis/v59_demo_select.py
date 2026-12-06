"""v59_fewshot_demo 시범 선택·블록 생성 (설계: reviewer-bot outbox/gemma4_v59/design.md).

키트 lora_native_resolved.jsonl(103 궤적)에서 규칙대로 거르고, 남은 것 중 counted_actions 최소(동률이면 id 사전순)를 골라
system.md 끝에 붙일 블록을 결정적으로 만든다. 손으로 고르지 않는다.
사용: python3 analysis/v59_demo_select.py [--write]   (--write: 블록을 번들 system.md 에 붙이고 JSON 기록)
출력: 필터 단계별 후보 수, 선택, 블록 sha256, 검사 결과.
"""
import hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / 'data/lora_v3_kit/lora_native_resolved.jsonl'
V36 = ROOT / 'submissions/v36_nograph'
OUT_JSON = ROOT / 'analysis/v59_demo_select.json'
TITLE = '## Worked example (from an unrelated repository — copy the workflow, not the content)'
CONTEST_REPOS = {'fastapi', 'httpx', 'starlette', 'rich', 'requests'}  # 대회 4개 저장소 (+ starlette 의존)
V36_TOOLS = ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch']
SEARCH_RE = re.compile(r'\b(grep|rg|find)\b')
TEST_RE = re.compile(r'pytest|unittest|python3?\s+-m\b|\btox\b|nosetests|python3?\s+\S*test\S*\.py')


def load():
    return [json.loads(l) for l in open(KIT)]


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def reconstruct(row):
    """마지막 sft 예제의 요청 메시지 + 응답에서 (도구 호출, 관찰) 열을 복원한다."""
    ex = row['sft_examples'][-1]
    msgs = list(ex['request']['messages']) + [dict(ex['response_message'])]
    steps, pending = [], {}
    for m in msgs:
        if m['role'] == 'assistant' and m.get('tool_calls'):
            for tc in m['tool_calls']:
                args = json.loads(tc['function']['arguments'] or '{}')
                s = {'id': tc.get('id'), 'name': tc['function']['name'], 'args': args, 'obs': None}
                steps.append(s)
                pending[tc.get('id')] = s
        elif m['role'] == 'tool':
            s = pending.get(m.get('tool_call_id'))
            if s is None:  # id 가 없으면 순서대로 채운다
                s = next((x for x in steps if x['obs'] is None), None)
            if s is not None:
                try:
                    s['obs'] = json.loads(m['content'])
                except Exception:
                    s['obs'] = {'status': 'unparsed', 'raw': m['content']}
    return steps


def tool_ok(s):
    o = s['obs']
    return isinstance(o, dict) and o.get('status') == 'ok'


def facts(row):
    steps = reconstruct(row)
    f = {'steps': steps, 'tools': [s['name'] for s in steps]}
    f['all_obs'] = all(s['obs'] is not None for s in steps)
    # 조건 4': run_command 이외 도구의 실패 + schema_invalid. run_command 의 0 아닌 종료는 허용.
    f['failed'] = sum(1 for s in steps if s['name'] != 'run_command' and not tool_ok(s)) + (row['native_recovery_flags'].get('schema_invalid_tool_calls') or 0)
    tests = [s for s in steps if s['name'] == 'run_command' and TEST_RE.search(s['args'].get('command', ''))]
    f['last_test_ok'] = bool(tests) and tool_ok(tests[-1])
    edits = [s for s in steps if s['name'] in ('edit_file', 'write_file') and tool_ok(s)]
    edited = {s['args'].get('filepath') for s in edits}
    # 조건 5': 이후 rm 으로 지운 파일은 뺀다
    removed = set()
    for i, s in enumerate(steps):
        if s['name'] == 'run_command' and re.match(r'\s*rm\b', s['args'].get('command', '')):
            toks = [t for t in s['args']['command'].split()[1:] if not t.startswith('-')]
            for e in edited:
                if any(e == t or e.endswith('/' + t.lstrip('./')) for t in toks) and any(
                        x['name'] in ('edit_file', 'write_file') and x['args'].get('filepath') == e for x in steps[:i]):
                    removed.add(e)
    f['all_edited'] = sorted(edited)
    f['removed'] = sorted(removed)
    f['edited_files'] = sorted(edited - removed)
    f['test_edited'] = [e for e in edited if re.search(r'(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$', e or '')]
    # 순서: 검색 -> read_file -> 성공 편집 -> 테스트 -> submit
    stage, order = 0, ['search', 'read', 'edit', 'test', 'submit']
    for s in steps:
        a = s['args']
        cmd = a.get('command', '') if s['name'] == 'run_command' else ''
        hit = {0: s['name'] == 'run_command' and bool(SEARCH_RE.search(cmd)),
               1: s['name'] == 'read_file',
               2: s['name'] in ('edit_file', 'write_file') and tool_ok(s),
               3: s['name'] == 'run_command' and bool(TEST_RE.search(cmd)),
               4: s['name'] == 'submit_patch' and tool_ok(s) and (s['obs'].get('patch_size') or 0) > 0}.get(stage)
        if hit:
            stage += 1
            if stage == 5:
                break
    f['stage'] = stage
    sub = [s for s in steps if s['name'] == 'submit_patch' and tool_ok(s)]
    f['submit_files_changed'] = sub[-1]['obs'].get('files_changed') if sub else None
    f['ends_with_submit'] = bool(steps) and steps[-1]['name'] == 'submit_patch'
    return f


def run_filters(rows, lo=6, hi=12, log=print):
    cands = rows
    log(f'  [0] 전체 궤적: {len(cands)}')
    cands = [r for r in cands if lo <= r['counted_actions'] <= hi]
    log(f'  [1] counted_actions {lo}~{hi}: {len(cands)}')
    F = {r['id']: facts(r) for r in cands}
    cands = [r for r in cands if F[r['id']]['all_obs'] and all(t in V36_TOOLS for t in F[r['id']]['tools'])]
    log(f'  [2] 도구가 모두 v36 agent.yaml 목록 안(그래프 도구 0회): {len(cands)}')
    cands = [r for r in cands if F[r['id']]['stage'] == 5 and F[r['id']]['ends_with_submit']]
    log(f'  [3] 검색->read_file->성공 편집->테스트->submit 순서 + submit 으로 끝남: {len(cands)}')
    cands = [r for r in cands if F[r['id']]['failed'] == 0 and F[r['id']]['last_test_ok']]
    log(f"  [4'] run_command 외 도구 실패 0·schema_invalid 0·마지막 테스트 ok: {len(cands)}")
    cands = [r for r in cands if not F[r['id']]['test_edited'] and len(F[r['id']]['edited_files']) == 1 and F[r['id']]['submit_files_changed'] == 1]
    log(f"  [5'] test 파일 편집 0 · (편집-rm) 정확히 1개 · submit files_changed=1: {len(cands)}")
    return cands, F


# ---------------------------------------------------------------- 블록 생성
def clean(t):
    """블록에 들어가는 모든 문자열: 중괄호 제거(ADK inject_session_state 때문), 공백 정리."""
    t = re.sub(r'\s+', ' ', str(t)).strip()
    return t.replace('{', '(').replace('}', ')')


def trunc(t, n):
    t = clean(t)
    return t if len(t) <= n else t[:n - 1].rstrip() + '…'


def issue_summary(row):
    """사용자 메시지의 Problem Statement 에서 이슈를 2~3문장으로 줄인다."""
    u = row['sft_examples'][0]['request']['messages'][1]['content']
    m = re.search(r'Problem Statement:\s*(.*?)(?:\n\s*\n?Hints?:|\Z)', u, re.S)
    txt = m.group(1) if m else u
    txt = re.sub(r'```.*?```', ' ', txt, flags=re.S)  # 코드 블록 제거
    sents = re.split(r'(?<=[.!?])\s+|\n+', txt)
    sents = [s.strip() for s in sents if len(s.strip()) > 15]
    return trunc(' '.join(sents[:3]), 330)


def first_line(o, key='stdout', n=110):
    o = o or {}
    t = o.get(key) or ''
    ls = [l for l in str(t).splitlines() if l.strip()]
    return trunc(ls[0], n) if ls else ''


def last_line(o, key='stdout', n=110):
    o = o or {}
    ls = [l for l in str(o.get(key) or '').splitlines() if l.strip()]
    return trunc(ls[-1], n) if ls else ''


def core_diff(step, maxn=6):
    """edit_file 관찰의 diff 에서 바뀐 줄(+/-) 최대 maxn 줄. 중괄호가 든 줄은 건너뛴다."""
    d = (step['obs'] or {}).get('diff') or ''
    out = []
    for l in d.splitlines():
        if l.startswith(('---', '+++', '@@')):
            continue
        if l[:1] in '+-' and l.strip() not in ('+', '-') and '{' not in l and '}' not in l:
            out.append(l.rstrip()[:90])
    return out[:maxn]


TESTPATH_RE = re.compile(r'(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$')


def render_block(row, F):
    """키트 궤적을 그대로 줄인다. 실패한 run_command(0 아닌 종료)는 뺀다(스펙 r1). 없던 행동은 만들지 않는다."""
    steps = [s for s in F['steps'] if not (s['name'] == 'run_command' and not tool_ok(s))]
    removed = set(F.get('removed') or [])
    rm_at = {}  # 임시 파일 -> 지우는 단계 번호
    for i, s in enumerate(steps, 1):
        if s['name'] == 'run_command' and re.match(r'\s*rm\b', s['args'].get('command', '')):
            for e in removed:
                if e in s['args']['command']:
                    rm_at[e] = i
    lines = [TITLE, '', f'Issue (shortened): {issue_summary(row)}', '']
    snippet = None
    for n, s in enumerate(steps, 1):
        a, o = s['args'], s['obs'] or {}
        nm = s['name']
        fp = trunc(a.get('filepath', ''), 70)
        if nm == 'run_command':
            cmd = trunc(a.get('command', ''), 100)
            if TEST_RE.search(a.get('command', '')):
                lines.append(f'{n}. run_command `{cmd}` -> the targeted tests pass; last output line: "{last_line(o)}".')
            elif re.match(r'\s*rm\b', a.get('command', '')):
                lines.append(f'{n}. run_command `{cmd}` -> the temporary script is deleted so it cannot end up in the patch.')
            elif SEARCH_RE.search(a.get('command', '')):
                lines.append(f'{n}. run_command `{cmd}` -> first hit: {first_line(o)}.')
            else:
                lines.append(f'{n}. run_command `{cmd}` -> last output line: "{last_line(o)}".')
        elif nm == 'read_file':
            body = str(o.get('content') or '')
            what = 'existing tests, read only, to see how the code is exercised' if TESTPATH_RE.search(a.get('filepath', '')) else 'the source file that holds the faulty logic'
            lines.append(f"{n}. read_file `{fp}` -> {len(body.splitlines())} lines ({what}).")
        elif nm == 'write_file':
            lines.append(f"{n}. write_file `{fp}` -> {o.get('size')} bytes, a small temporary script that reproduces the issue (deleted in step {rm_at.get(a.get('filepath'), '?')}).")
        elif nm == 'edit_file':
            lines.append(f"{n}. edit_file `{fp}` -> exact match applied, {o.get('occurrences')} occurrence (the only source file in the final patch).")
            snippet = core_diff(s)
        elif nm == 'submit_patch':
            lines.append(f"{n}. submit_patch -> patch_size {o.get('patch_size')}, files_changed {o.get('files_changed')}; then a short summary ends the session.")
        else:
            lines.append(f'{n}. {nm}.')
    if snippet:
        lines += ['', 'Core of the edit (changed lines only):', '```diff'] + snippet + ['```']
    lines += ['', 'Principle to copy: find the code with one targeted search, read only that region, make the edit early, run one targeted test, then submit_patch.']
    return '\n'.join(lines) + '\n'


def block_stats(block):
    body = block.split('\n', 2)[2] if block.startswith('##') else block
    return {'words': len(block.split()), 'open_brace': block.count('{'), 'close_brace': block.count('}')}


def main():
    write = '--write' in sys.argv
    rows = load()
    print('v59_demo_select: 키트', KIT.relative_to(ROOT), 'sha256', sha(KIT.read_bytes()))
    print('필터 단계별 후보 수:')
    cands, F = run_filters(rows)
    widened = False
    if not cands:
        print('  후보 0 -> 조건 1 을 6~16 으로 넓혀 재시도 (기록)')
        widened = True
        cands, F = run_filters(rows, 6, 16)
    if not cands:
        print('후보 0: kanban_block 대상 (임의로 고르지 않는다)')
        sys.exit(2)
    cands.sort(key=lambda r: (r['counted_actions'], r['id']))
    print('  남은 후보(정렬: counted_actions, id):', [(r['id'], r['counted_actions'], r['task_id'], r['repository']) for r in cands][:10])
    pick = cands[0]
    block = render_block(pick, F[pick['id']])
    st = block_stats(block)
    bsha = sha(block)
    print(f"선택: id={pick['id']} task_id={pick['task_id']} repo={pick['repository']} seed={pick['seed']} counted_actions={pick['counted_actions']}")
    print('블록 sha256', bsha, st)
    res = {'kit_sha256': sha(KIT.read_bytes()), 'widened_to_16': widened,
           'candidates': [{'id': r['id'], 'task_id': r['task_id'], 'repository': r['repository'], 'seed': r['seed'],
                           'counted_actions': r['counted_actions']} for r in cands],
           'picked': {'id': pick['id'], 'task_id': pick['task_id'], 'repository': pick['repository'], 'seed': pick['seed'],
                      'counted_actions': pick['counted_actions'], 'tools': F[pick['id']]['tools']},
           'block_sha256': bsha, 'block_stats': st}
    if write:
        base = (V36 / 'prompts/system.md').read_text(encoding='utf-8')
        out = ROOT / 'submissions/v59_fewshot_demo/prompts/system.md'
        out.parent.mkdir(parents=True, exist_ok=True)
        sep = '' if base.endswith('\n\n') else ('\n' if base.endswith('\n') else '\n\n')
        out.write_text(base + sep + block, encoding='utf-8')
        res['block_text'] = block
        OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('wrote', out.relative_to(ROOT), OUT_JSON.relative_to(ROOT))
    else:
        print('--- block ---\n' + block)


if __name__ == '__main__':
    main()
