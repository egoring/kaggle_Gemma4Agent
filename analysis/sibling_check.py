"""sibling_check (t_9bf95330): "이슈의 한 경우만 고치고 형제 위치는 빠뜨림" 전제를 CPU로 확인.

정의는 docs/sibling_check.md. 입력: summary_runs.json(실행 목록), tasks.jsonl(정답·이슈), 실행별 패치 경로.
출력: results/sibling_check/summary.json, tables.md (개수·비율·과제 id·실행 id만. 정답/이슈 본문·정답 식별자 없음).

사용: python3 analysis/sibling_check.py [--runs ..] [--tasks ..] [--out ..]
패치 경로는 analysis/indeprepro.py의 list_runs()와 같다(source, iid로 매칭).
"""
from __future__ import annotations

import argparse
import builtins
import json
import keyword
import os
import re
import statistics
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SKIP = set(keyword.kwlist) | set(dir(builtins)) | {'self', 'cls'}
_ID = re.compile(r'[A-Za-z_][A-Za-z0-9_]{3,}')   # 4자 이상


# ------------------------------------------------------------------ 소스 파일 정의 (indeprepro.is_src와 동일)
def is_src(p):
    if re.search(r'(^|/)(tests?|docs|docs_src)/', p) or os.path.basename(p).startswith('test_') \
            or p.endswith(('.md', '.txt', '.rst')):
        return False
    return p.endswith('.py')


# ------------------------------------------------------------------ diff 파싱
def parse_diff(txt):
    """-> {경로: [hunk]}; hunk = dict(lo, hi, base_lines[삭제+문맥], changed_lines[+/-], n_add, n_del).
    lo..hi = 바뀐 base 줄 번호 범위(삭제 줄, 삽입은 다음 base 줄 위치)."""
    files, cur, hunk, old = {}, None, None, None
    for ln in txt.splitlines():
        if ln.startswith('+++ '):
            p = ln[4:].strip()
            cur = p[2:] if p.startswith('b/') else p
            if cur == '/dev/null':
                cur = None
            else:
                files.setdefault(cur, [])
            hunk = None
            continue
        if ln.startswith('--- ') or ln.startswith('diff '):
            hunk = None
            continue
        m = re.match(r'@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@', ln)
        if m and cur is not None:
            old = int(m.group(1))
            hunk = dict(lo=None, hi=None, base_lines=[], del_lines=[], changed_lines=[], n_add=0, n_del=0)
            files[cur].append(hunk)
            continue
        if hunk is None:
            continue
        if ln.startswith('\\'):
            continue
        if ln.startswith('-'):
            _mark(hunk, old); hunk['base_lines'].append(ln[1:]); hunk['del_lines'].append(ln[1:]); hunk['changed_lines'].append(ln[1:])
            hunk['n_del'] += 1; old += 1
        elif ln.startswith('+'):
            _mark(hunk, old); hunk['changed_lines'].append(ln[1:]); hunk['n_add'] += 1
            hunk.setdefault('added', []).append(ln[1:])
        else:
            hunk['base_lines'].append(ln[1:]); old += 1
    return files


def _mark(h, n):
    h['lo'] = n if h['lo'] is None else min(h['lo'], n)
    h['hi'] = n if h['hi'] is None else max(h['hi'], n)


def src_hunks(txt):
    return {f: hs for f, hs in parse_diff(txt).items() if is_src(f) and any(h['lo'] is not None for h in hs)}


def ids_of(lines):
    return {w for ln in lines for w in _ID.findall(ln)} - _SKIP


def _overlap(a, b):
    return a['lo'] <= b['hi'] and b['lo'] <= a['hi']


# ------------------------------------------------------------------ 실행 하나의 지표
def analyze(gold_txt, agent_txt, key='base_lines'):
    """gold/agent 패치 텍스트 -> dict(landed, cov, ratio, missed=[(file, hunk_idx)], sibling_missed=[...], agent_ids)."""
    g, a = src_hunks(gold_txt), src_hunks(agent_txt)
    g_lines = sum(h['n_add'] + h['n_del'] for hs in g.values() for h in hs)
    a_lines = sum(h['n_add'] + h['n_del'] for hs in a.values() for h in hs)
    agent_ids = ids_of([l for hs in a.values() for h in hs for l in h['changed_lines']])
    total = covered = 0
    missed = []
    for f, hs in g.items():
        for i, h in enumerate(hs):
            if h['lo'] is None:
                continue
            total += 1
            if any(_overlap(h, x) for x in a.get(f, []) if x['lo'] is not None):
                covered += 1
            else:
                missed.append((f, i, h))
    sib = [(f, i) for f, i, h in missed if ids_of(h[key]) & agent_ids]
    return dict(landed=bool(set(g) & set(a)), cov=(covered / total if total else None),
                ratio=(a_lines / g_lines if g_lines else None), n_hunks=total, n_missed=len(missed),
                missed=[(f, i) for f, i, _ in missed], sibling_missed=sib, agent_ids=agent_ids)


def control_rate(other_gold_txts, agent_ids, key='base_lines'):
    """같은 에이전트 식별자 집합에 대해 다른 과제 정답 hunk의 형제-겹침 (겹침 수, 전체 hunk 수)."""
    n = k = 0
    for txt in other_gold_txts:
        for hs in src_hunks(txt).values():
            for h in hs:
                if h['lo'] is None:
                    continue
                n += 1
                k += bool(ids_of(h[key]) & agent_ids)
    return k, n


# ------------------------------------------------------------------ 이슈 코드 복사
def _norm(s):
    return re.sub(r'\s+', ' ', s.strip())


def issue_code_lines(problem):
    out = set()
    for m in re.finditer(r'```[^\n]*\n(.*?)```', problem or '', re.S):
        out |= {_norm(l) for l in m.group(1).splitlines() if _norm(l)}
    return out


def has_code_block(problem):
    return bool(re.search(r'```[^\n]*\n.*?```', problem or '', re.S))


def copied_issue_code(agent_txt, problem, min_len=1):
    """에이전트가 소스 파일에 추가한 줄 중 이슈 코드 블록 줄과 공백정리 후 같은 줄이 있나."""
    code = {l for l in issue_code_lines(problem) if len(l) >= min_len}
    if not code:
        return False
    for hs in src_hunks(agent_txt).values():
        for h in hs:
            for l in h.get('added', []):
                n = _norm(l)
                if n and len(n) >= min_len and n in code:
                    return True
    return False


# ------------------------------------------------------------------ 통계
def quart(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return dict(n=0, q1=None, med=None, q3=None)
    if len(xs) == 1:
        return dict(n=1, q1=xs[0], med=xs[0], q3=xs[0])
    q = statistics.quantiles(xs, n=4, method='inclusive')
    return dict(n=len(xs), q1=round(q[0], 3), med=round(q[1], 3), q3=round(q[2], 3))


def run_all(runs_path, tasks_path, out_dir, patch_lookup):
    runs = json.load(open(runs_path))
    tasks = {}
    for l in open(tasks_path):
        r = json.loads(l); tasks[r['instance_id']] = r
    solved_iids = {r['iid'] for r in runs if r['resolved']}
    gold_by_repo = defaultdict(dict)
    for iid, t in tasks.items():
        gold_by_repo[t['repo']][iid] = t['patch']

    rows = []
    for r in runs:
        t = tasks[r['iid']]
        ptxt = patch_lookup(r['source'], r['iid'])
        an = analyze(t['patch'], ptxt)
        if r['resolved']:
            grp = 'S'
        elif an['landed']:
            grp = 'W'
        else:
            grp = None
        row = dict(source=r['source'], iid=r['iid'], repo=t['repo'], resolved=bool(r['resolved']), group=grp,
                   task_kind=('sometimes' if r['iid'] in solved_iids else 'never'),
                   landed=an['landed'], cov=an['cov'], ratio=an['ratio'], n_hunks=an['n_hunks'],
                   n_missed=an['n_missed'], n_sibling_missed=len(an['sibling_missed']),
                   empty_patch=not src_hunks(ptxt) and not ptxt.strip())
        if grp == 'W':
            others = [p for i, p in gold_by_repo[t['repo']].items() if i != r['iid']]
            row['ctrl_k'], row['ctrl_n'] = control_rate(others, an['agent_ids'])
            an2 = analyze(t['patch'], ptxt, 'del_lines')   # 탐색용: 삭제 줄만(문맥 줄 제외)
            row['d_sib'] = len(an2['sibling_missed'])
            row['d_ck'], row['d_cn'] = control_rate(others, an['agent_ids'], 'del_lines')
        row['copy'] = None
        if has_code_block(t['problem_statement']) and ptxt.strip():
            row['copy'] = copied_issue_code(ptxt, t['problem_statement'])
            row['copy_min12'] = copied_issue_code(ptxt, t['problem_statement'], 12)
        rows.append(row)

    S = [r for r in rows if r['group'] == 'S']
    W = [r for r in rows if r['group'] == 'W']
    Wn = [r for r in W if r['task_kind'] == 'never']
    Ws = [r for r in W if r['task_kind'] == 'sometimes']

    def block(rs):
        return dict(runs=len(rs), tasks=len({r['iid'] for r in rs}),
                    cov=quart([r['cov'] for r in rs]), ratio=quart([r['ratio'] for r in rs]))
    groups = dict(S=block(S), W=block(W), W_never=block(Wn), W_sometimes=block(Ws))

    # (a)
    medS, medW = groups['S']['cov']['med'], groups['W']['cov']['med']
    a_pass = medS is not None and medW is not None and medW <= medS - 0.30

    # (b)
    sib_runs = [r for r in W if r['n_sibling_missed'] > 0]
    sib_tasks = sorted({r['iid'] for r in sib_runs})
    missed_h = sum(r['n_missed'] for r in W)
    sib_h = sum(r['n_sibling_missed'] for r in W)
    main_rate = sib_h / missed_h if missed_h else None
    ck = sum(r.get('ctrl_k', 0) for r in W); cn = sum(r.get('ctrl_n', 0) for r in W)
    ctrl_rate = ck / cn if cn else None
    distinguishable = (main_rate is not None and ctrl_rate is not None and ctrl_rate < 0.5 * main_rate)
    b_count_ok = len(sib_runs) >= 3 and len(sib_tasks) >= 2
    b_pass = b_count_ok and distinguishable
    b = dict(sibling_runs=len(sib_runs), sibling_tasks=len(sib_tasks), sibling_task_ids=sib_tasks,
             sibling_run_ids=[f"{r['source']}|{r['iid']}" for r in sib_runs],
             missed_hunks_W=missed_h, sibling_hunks=sib_h, main_overlap_rate=main_rate,
             control_overlap_rate=ctrl_rate, control_hunks=cn, control_over_main=(ctrl_rate / main_rate if main_rate else None),
             count_ok=b_count_ok, distinguishable=distinguishable, pass_=b_pass)
    b['by_repo'] = {}
    for repo in sorted({r['repo'] for r in W}):
        wr = [r for r in W if r['repo'] == repo]
        mh = sum(r['n_missed'] for r in wr); sh = sum(r['n_sibling_missed'] for r in wr)
        kk = sum(r.get('ctrl_k', 0) for r in wr); nn = sum(r.get('ctrl_n', 0) for r in wr)
        b['by_repo'][repo] = dict(W_runs=len(wr), missed=mh, sibling=sh,
                                  main=(sh / mh if mh else None), control=(kk / nn if nn else None))

    # 탐색용(판정 미사용): 삭제 줄 식별자만 사용
    ds = sum(r.get('d_sib', 0) for r in W)
    dk = sum(r.get('d_ck', 0) for r in W); dn = sum(r.get('d_cn', 0) for r in W)
    b['exploratory_del_only'] = dict(sibling_runs=sum(1 for r in W if r.get('d_sib')),
                                     sibling_tasks=len({r['iid'] for r in W if r.get('d_sib')}),
                                     main=(ds / missed_h if missed_h else None), control=(dk / dn if dn else None))
    per_task = defaultdict(int)
    for r in sib_runs:
        per_task[r['iid']] += 1
    b['sibling_runs_per_task'] = dict(sorted(per_task.items()))

    # (c) 참고: 코드블록 있는 과제, 같은 과제 안에서 복사/비복사 해결률 (비어있지 않은 패치만)
    def c_table(key):
        by = defaultdict(lambda: {True: [], False: []})
        for r in rows:
            if r['copy'] is None:
                continue
            by[r['iid']][bool(r[key])].append(r['resolved'])
        both = {i: v for i, v in by.items() if v[True] and v[False]}
        tot = dict(tasks_with_codeblock=len(by), runs_copy=sum(len(v[True]) for v in by.values()),
                   runs_nocopy=sum(len(v[False]) for v in by.values()), tasks_both=len(both),
                   copy_resolved=sum(sum(v[True]) for v in both.values()), copy_n=sum(len(v[True]) for v in both.values()),
                   nocopy_resolved=sum(sum(v[False]) for v in both.values()), nocopy_n=sum(len(v[False]) for v in both.values()))
        tot['copy_rate'] = tot['copy_resolved'] / tot['copy_n'] if tot['copy_n'] else None
        tot['nocopy_rate'] = tot['nocopy_resolved'] / tot['nocopy_n'] if tot['nocopy_n'] else None
        # 과제별 (복사 해결률 − 비복사 해결률) 평균
        d = [statistics.mean(map(int, v[True])) - statistics.mean(map(int, v[False])) for v in both.values()]
        tot['mean_within_task_diff'] = statistics.mean(d) if d else None
        tot['per_task'] = {i: dict(copy=f"{sum(v[True])}/{len(v[True])}", nocopy=f"{sum(v[False])}/{len(v[False])}")
                           for i, v in sorted(both.items())}
        return tot
    c = dict(any_line=c_table('copy'), min_len12=c_table('copy_min12'))

    verdict = 'GO' if (a_pass and b_pass) else 'NO-GO'
    summary = dict(n_runs=len(rows), n_tasks=len({r['iid'] for r in rows}), groups=groups,
                   a=dict(med_cov_S=medS, med_cov_W=medW, threshold=(None if medS is None else round(medS - 0.30, 3)), pass_=a_pass),
                   b=b, c=c, verdict=verdict)
    os.makedirs(out_dir, exist_ok=True)
    json.dump(summary, open(os.path.join(out_dir, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
    json.dump([{k: v for k, v in r.items()} for r in rows], open(os.path.join(out_dir, 'runs.json'), 'w'), ensure_ascii=False, indent=1)
    open(os.path.join(out_dir, 'tables.md'), 'w').write(render(summary))
    return summary


def _f(x, d=3):
    return '-' if x is None else (f'{x:.{d}f}' if isinstance(x, float) else str(x))


def render(s):
    L = ['# sibling_check 표 (개수·비율·id만; 정답/이슈 본문 없음)\n']
    L.append(f"실행 {s['n_runs']}, 과제 {s['n_tasks']}\n")
    L.append('## 집단별 cov / ratio (사분위 q1 / 중앙 / q3)\n')
    L.append('| 집단 | 실행 | 과제 | cov q1 | cov 중앙 | cov q3 | ratio q1 | ratio 중앙 | ratio q3 |')
    L.append('|---|---|---|---|---|---|---|---|---|')
    for k, g in s['groups'].items():
        c, r = g['cov'], g['ratio']
        L.append(f"| {k} | {g['runs']} | {g['tasks']} | {_f(c['q1'])} | {_f(c['med'])} | {_f(c['q3'])} | {_f(r['q1'])} | {_f(r['med'])} | {_f(r['q3'])} |")
    a = s['a']
    L.append(f"\n## (a) median cov(W)={_f(a['med_cov_W'])} vs median cov(S)−0.30={_f(a['threshold'])} → {'PASS' if a['pass_'] else 'FAIL'}\n")
    b = s['b']
    L.append('## (b) 형제 위치')
    L.append(f"- 형제 위치를 놓친 W 실행 {b['sibling_runs']}개, 과제 {b['sibling_tasks']}개 (기준 ≥3 & ≥2: {'충족' if b['count_ok'] else '미달'})")
    L.append(f"- 놓친 hunk(W 전체) {b['missed_hunks_W']}, 그중 형제 겹침 {b['sibling_hunks']} → 본 겹침률 {_f(b['main_overlap_rate'])}")
    L.append(f"- 대조군(같은 저장소 다른 과제 hunk {b['control_hunks']}개) 겹침률 {_f(b['control_overlap_rate'])}; 대조/본 = {_f(b['control_over_main'])} (구분 가능하려면 < 0.5: {'예' if b['distinguishable'] else '아니오'})")
    L.append(f"- (b) → {'PASS' if b['pass_'] else 'FAIL'}")
    e = b['exploratory_del_only']
    L.append(f"- 탐색(판정 미사용): 삭제 줄 식별자만 쓰면 형제 실행 {e['sibling_runs']}개/과제 {e['sibling_tasks']}개, 본 {_f(e['main'])} vs 대조 {_f(e['control'])}")
    L.append('- 형제 실행 수/과제: ' + ', '.join(f'{k}:{v}' for k, v in b['sibling_runs_per_task'].items()) + '\n')
    L.append('| 저장소 | W 실행 | 놓친 hunk | 형제 hunk | 본 겹침률 | 대조군 겹침률 |')
    L.append('|---|---|---|---|---|---|')
    for repo, v in b['by_repo'].items():
        L.append(f"| {repo} | {v['W_runs']} | {v['missed']} | {v['sibling']} | {_f(v['main'])} | {_f(v['control'])} |")
    L.append('\n형제 위치 놓친 과제 id: ' + ', '.join(b['sibling_task_ids']) + '\n')
    L.append('## (c) 참고: 이슈 코드 복사 vs 비복사 해결률 (같은 과제 안에서 양쪽 다 있는 과제만)\n')
    L.append('| 정의 | 코드블록 과제 | 복사 실행 | 비복사 실행 | 양쪽 있는 과제 | 복사 해결 | 비복사 해결 | 과제내 평균차 |')
    L.append('|---|---|---|---|---|---|---|---|')
    for name, key in (('같은 줄 1개 이상(사전 정의)', 'any_line'), ('같은 줄, 길이 ≥12(민감도)', 'min_len12')):
        c = s['c'][key]
        L.append(f"| {name} | {c['tasks_with_codeblock']} | {c['runs_copy']} | {c['runs_nocopy']} | {c['tasks_both']} | "
                 f"{c['copy_resolved']}/{c['copy_n']} ({_f(c['copy_rate'])}) | {c['nocopy_resolved']}/{c['nocopy_n']} ({_f(c['nocopy_rate'])}) | {_f(c['mean_within_task_diff'])} |")
    L.append(f"\n## 판정: **{s['verdict']}**\n")
    return '\n'.join(L) + '\n'


def default_patch_lookup():
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'analysis'))
    import indeprepro as I
    m = {(r['source'], r['iid']): r['patch'] for r in I.list_runs()}

    def look(source, iid):
        try:
            return open(m[(source, iid)], encoding='utf-8', errors='replace').read()
        except (KeyError, OSError):
            return ''
    return look


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', default=os.path.join(ROOT, 'results/indeprepro/summary_runs.json'))
    ap.add_argument('--tasks', default=os.path.join(ROOT, 'data/raw/tasks.jsonl'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'results/sibling_check'))
    a = ap.parse_args()
    s = run_all(a.runs, a.tasks, a.out, default_patch_lookup())
    print(render(s))


if __name__ == '__main__':
    main()
