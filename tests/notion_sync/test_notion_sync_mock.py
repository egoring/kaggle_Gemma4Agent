#!/usr/bin/env python3
"""notion_sync.py 를 메모리 안의 가짜 Notion 으로 검증한다(네트워크 0회). NTL test_notion_sync_mock.py 이식.

실행: /opt/anaconda3/bin/python3 tests/notion_sync/test_notion_sync_mock.py   (matplotlib 필요: 대시보드 시험)
확인 항목: dry-run 네트워크 0 / 멱등 upsert / 'title' 속성 이름 금지 / 안전 해시 거부(종료 코드 3)와 문서 제외 / 대시보드 실패 격리 /
          --canary(통과·실패) / 대시보드 미래 형태 입력(34번째 제출, compare_v68late 있음·없음) / 점수 <-> 과제 수 변환.
"""
import contextlib, io, itertools, json, os, re, shutil, sys, tempfile, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'src')); sys.path.insert(0, os.path.join(ROOT, 'analysis/notion'))
import notion_sync as ns
import submission_cols as sc
ns.MIN_INTERVAL = 0


class Fake:
    def __init__(self):
        self.n = itertools.count(1); self.kids = {}; self.blocks = {}; self.dbs = {}; self.ds = {}; self.rows = {}; self.uploads = 0; self.log = []; self.page_posts = []
        self.corrupt = False
    def nid(self): return 'id%05d' % next(self.n)
    def add_block(self, parent, b):
        i = self.nid(); b = dict(b, id=i); self.blocks[i] = b; self.kids.setdefault(parent, []).append(i); return i
    @staticmethod
    def as_read(props):                       # 요청 형식 -> 읽기 형식(type 필드)
        return {k: dict(v, type=next(iter(v))) for k, v in props.items()}
    def handle(self, method, path, body, raw):
        self.log.append((method, path.split('?')[0]))
        m = re.match(r'/v1/blocks/([\w-]+)/children', path)
        if m and method == 'GET': return {'results': [self.blocks[i] for i in self.kids.get(m.group(1), [])], 'has_more': False}
        if m and method == 'PATCH':
            for b in body['children']: self.add_block(m.group(1), b)
            return {}
        m = re.match(r'/v1/blocks/(\w+)$', path)
        if m and method == 'DELETE':
            for p, ks in self.kids.items():
                if m.group(1) in ks: ks.remove(m.group(1))
            return {}
        if path == '/v1/databases' and method == 'POST':
            i = self.add_block(body['parent']['page_id'], {'type': 'child_database', 'child_database': {'title': body['title'][0]['text']['content']}})
            d = self.nid(); self.dbs[i] = d; self.ds[d] = dict(props=dict(body['initial_data_source']['properties'])); self.rows[d] = {}
            return {'id': i}
        m = re.match(r'/v1/databases/(\w+)$', path)
        if m: return {'data_sources': [{'id': self.dbs[m.group(1)]}]}
        m = re.match(r'/v1/data_sources/(\w+)(/query)?$', path)
        if m and m.group(2): return {'results': list(self.rows[m.group(1)].values()), 'has_more': False}
        if m and method == 'GET': return {'properties': self.ds[m.group(1)]['props']}
        if m and method == 'PATCH':
            for k, v in body['properties'].items():
                if v is None: self.ds[m.group(1)]['props'].pop(k, None)
                else: self.ds[m.group(1)]['props'][k] = v
            return {}
        if path == '/v1/pages' and method == 'POST':
            i = self.nid(); par = body['parent']
            if par['type'] == 'data_source_id':
                # 실제 Notion 동작 재현: 키 'title' 은 title 타입 별칭 -> title 타입이 아닌 값이면 400
                tp = body['properties'].get('title')
                if tp is not None and 'title' not in tp: raise RuntimeError('HTTP 400: title is expected to be title.')
                for k in body['properties']:
                    if k not in self.ds[par['data_source_id']]['props']: raise RuntimeError('HTTP 400: %s is not a property that exists.' % k)
                props = self.as_read(body['properties'])
                if self.corrupt and 'verdict' in props: props['verdict'] = {'type': 'select', 'select': {'name': '(손상)'}}
                self.rows[par['data_source_id']][i] = {'id': i, 'properties': props}
            else:
                self.add_block(par['page_id'], {'type': 'child_page', 'child_page': {'title': body['properties']['title']['title'][0]['text']['content']}})
                old = self.kids[par['page_id']].pop()
                blk_ = self.blocks.pop(old); blk_['id'] = i; self.blocks[i] = blk_
                if (body.get('position') or {}).get('type') == 'page_start': self.kids[par['page_id']].insert(0, i)
                else: self.kids[par['page_id']].append(i)
                self.page_posts.append((blk_['child_page']['title'], body.get('position')))
            return {'id': i}
        m = re.match(r'/v1/pages/(\w+)$', path)
        if m and method == 'PATCH':
            for rows in self.rows.values():
                if m.group(1) in rows: rows[m.group(1)]['properties'] = self.as_read(body['properties'])
            return {}
        if path == '/v1/file_uploads': self.uploads += 1; return {'id': 'fu%d' % self.uploads}
        if path.endswith('/send'): return {}
        raise RuntimeError('unhandled ' + method + ' ' + path)


def install(fake):
    def fake_call(self, method, path, body=None, raw=None, ctype=None):
        self.calls += 1
        return json.loads(json.dumps(fake.handle(method, path, body, raw)))
    ns.Notion.call = fake_call


def run(*argv, expect=None):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err): rc = ns.main(list(argv))
    if expect is not None: assert rc == expect, (argv, rc, buf.getvalue()[-500:], err.getvalue()[-500:])
    return rc, buf.getvalue(), err.getvalue()


def counts(f):
    return {'rows': sorted(len(r) for r in f.rows.values()), 'dbs': len(f.dbs), 'uploads': f.uploads}


def pages(f, title):
    return [i for ks in f.kids.values() for i in ks if f.blocks[i]['type'] == 'child_page' and f.blocks[i]['child_page']['title'] == title]


ND = os.path.join(ROOT, 'analysis/notion')
N_EXP = sum(1 for l in open(os.path.join(ND, 'experiments.jsonl'), encoding='utf-8') if l.strip())
N_SUB = sum(1 for l in open(os.path.join(ND, 'submissions.jsonl'), encoding='utf-8') if l.strip())
os.environ['NOTION_API_KEY'] = 'dummy'

# ---- 1. dry-run: 네트워크 0 (urlopen 도 Notion 클래스도 호출되면 실패)
calls = []
real_open, real_cls = urllib.request.urlopen, ns.Notion
urllib.request.urlopen = lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(AssertionError('network'))
class Boom:
    def __init__(self, *a, **k): calls.append(1); raise AssertionError('Notion client created in dry-run')
ns.Notion = Boom
try:
    rc, out, err = run('--no-dashboard-regen', expect=0)
    rc2, out2, _ = run('--dry-run', '--no-dashboard-regen', expect=0)
finally:
    urllib.request.urlopen, ns.Notion = real_open, real_cls
assert not calls and '네트워크 호출 0회' in out and '요약' in out, (calls, out[-300:])
print('OK 1: dry-run 네트워크 0회 (urlopen·클라이언트 모두 차단), 실험 %d / 제출 %d 행 계획' % (N_EXP, N_SUB))
# 키 없이 --apply -> 종료 코드 2
k = os.environ.pop('NOTION_API_KEY'); run('--apply', '--no-dashboard-regen', expect=2); os.environ['NOTION_API_KEY'] = k
print('OK 1b: NOTION_API_KEY 없이 --apply -> 종료 코드 2')

# ---- 2. 스키마: 'title' 속성 이름 금지
for sch in (ns.exp_schema(), ns.sub_schema()): assert 'title' not in sch and sum(1 for v in sch.values() if 'title' in v) == 1
assert 'section_title' in ns.exp_schema() and ns.exp_schema()['id'] == {'title': {}} and ns.sub_schema()['no'] == {'title': {}}
r0 = json.loads(open(os.path.join(ND, 'experiments.jsonl'), encoding='utf-8').readline()); assert 'title' not in ns.exp_props(r0)
print('OK 2: 실험·제출 스키마에 속성 이름 "title" 없음 (제목 속성은 id / no, 제목 열은 section_title)')

# ---- 3. 멱등 upsert: 3회 실행해도 행·DB·페이지 수 불변
f = Fake(); install(f)
rc1, o1, _ = run('--apply', expect=0); c1 = counts(f); n1 = len(f.log)
rc2, o2, _ = run('--apply', '--no-dashboard-regen', expect=0); c2 = counts(f)
rc3, o3, _ = run('--apply', expect=0); c3 = counts(f)
assert c1['rows'] == c2['rows'] == c3['rows'] == sorted([N_SUB, N_EXP]) and c1['dbs'] == c2['dbs'] == c3['dbs'] == 2, (c1, c2, c3)
assert 'skipped' not in o1 and len(pages(f, ns.DASH_TITLE)) == 1 and len(pages(f, ns.DOC_TITLE)) == 1
for t in ('결정 기록', '현재 상태'): assert len(pages(f, t)) == 1, t
n_doc = len(ns.list_docs()); excluded = re.search(r'분석 문서 겹침 (\d+)건', run('--no-dashboard-regen')[1])
assert [l.split()[-1] for l in o2.splitlines() if l.startswith('페이지 대시보드')] == ['unchanged'], '같은 산출물이면 unchanged'
assert [l.split()[-1] for l in o3.splitlines() if l.startswith('페이지 대시보드')] == ['written'], '재생성하면 다시 씀'
doc_pages = [i for ks in f.kids.values() for i in ks if f.blocks[i]['type'] == 'child_page' and f.blocks[i]['child_page']['title'] in {ns.doc_title(n) for n in ns.list_docs()}]
assert len(doc_pages) == len({f.blocks[i]['child_page']['title'] for i in doc_pages}) and 0 < len(doc_pages) <= n_doc
print('OK 3: 3회 apply 후 행(실험 %d / 제출 %d)·DB 2·대시보드 1·결정 1·상태 1·분석 문서 1·문서 %d개 불변, 대시보드 same->unchanged / regen->written, 이미지 업로드 %s' % (N_EXP, N_SUB, len(doc_pages), (c1['uploads'], c2['uploads'], c3['uploads'])))
dash_posts = [x for x in f.page_posts if x[0] == ns.DASH_TITLE]
assert dash_posts == [(ns.DASH_TITLE, {'type': 'page_start'})] and all(p is None for t, p in f.page_posts if t != ns.DASH_TITLE)
par = next(p for p, ks in f.kids.items() if any(f.blocks[k]['type'] == 'child_page' and f.blocks[k]['child_page']['title'] == ns.DASH_TITLE for k in ks))
assert f.blocks[f.kids[par][0]]['child_page']['title'] == ns.DASH_TITLE
print('OK 3b: 대시보드는 처음 만들 때만 position=page_start, 3회 뒤에도 부모의 첫 child')
# 기존 자식 페이지는 건드리지 않는다: 미리 넣어 둔 「진행 정리」 페이지가 그대로
f = Fake(); install(f)
pre = f.add_block(ns.DEFAULT_PAGE, {'type': 'child_page', 'child_page': {'title': '진행 정리 (11/06 기준)'}}); f.add_block(pre, {'type': 'paragraph', 'paragraph': {'rich_text': []}})
before = (list(f.kids[ns.DEFAULT_PAGE]), list(f.kids[pre]))
run('--apply', '--no-dashboard-regen', expect=0)
assert f.kids[ns.DEFAULT_PAGE][1:2] and pre in f.kids[ns.DEFAULT_PAGE] and f.kids[pre] == before[1], '기존 자식 페이지 변경됨'
assert not any(m == 'DELETE' and False for m, p in f.log)
print('OK 3c: 기존 자식 페이지「진행 정리」유지(지우지·옮기지 않음, 내용 블록 불변)')
# 3d. 분석 문서 아래의 관리하지 않는 페이지 2개(「진행 정리 11/06」, 「진행 정리 11/18 개정 1」)는 두 번 apply 해도 지우거나 덮어쓰지 않는다
f = Fake(); install(f)
ad0 = f.add_block(ns.DEFAULT_PAGE, {'type': 'child_page', 'child_page': {'title': ns.DOC_TITLE}})
UN = ['진행 정리 11/06', '진행 정리 11/18 개정 1']; un_ids = {}
for t in UN:
    pid = f.add_block(ad0, {'type': 'child_page', 'child_page': {'title': t}})
    kid = [f.add_block(pid, {'type': 'paragraph', 'paragraph': {'rich_text': [{'type': 'text', 'text': {'content': '손으로 쓴 본문 ' + t}}]}}),
           f.add_block(pid, {'type': 'bulleted_list_item', 'bulleted_list_item': {'rich_text': [{'type': 'text', 'text': {'content': '항목'}}]}})]
    un_ids[t] = (pid, kid)
snap = {t: (json.dumps([f.blocks[k] for k in kids], sort_keys=True), list(f.kids[pid])) for t, (pid, kids) in un_ids.items()}
for _ in range(2): run('--apply', '--no-dashboard-regen', expect=0)
protected = {x for pid, kids in un_ids.values() for x in [pid] + kids}
deleted = [p for m, p in f.log if m == 'DELETE' and p.rsplit('/', 1)[-1] in protected]
assert not deleted, deleted                                                      # 보호 대상에 DELETE 요청 0건
assert len(pages(f, ns.DOC_TITLE)) == 1 and f.blocks[ad0]['child_page']['title'] == ns.DOC_TITLE and ad0 in f.kids[ns.DEFAULT_PAGE]
for t, (pid, kids) in un_ids.items():
    assert pid in f.kids[ad0] and f.kids[pid] == snap[t][1] and json.dumps([f.blocks[k] for k in kids], sort_keys=True) == snap[t][0], t     # 그대로 있고 내용 불변
    assert len(pages(f, t)) == 1 and not any(m == 'PATCH' and p.endswith('/children') and pid in p for m, p in f.log), t                       # 블록 추가도 없음
assert len(f.kids[ad0]) == len(UN) + len({ns.doc_title(n) for n in ns.list_docs()} & {f.blocks[i]['child_page']['title'] for i in f.kids[ad0]})
print('OK 3d: 분석 문서 아래 관리하지 않는 페이지 2개(%s): apply 2회 후에도 존재·본문 불변·DELETE 0건·블록 추가 0건, 문서 페이지는 그 옆에 추가' % ', '.join(UN))

# ---- 4. 안전: 40자 겹침 -> 종료 코드 3, 39자 통과, 문서만 겹치면 그 문서만 제외
def tasks_file(text):
    p = os.path.join(tempfile.mkdtemp(prefix='nsync_'), 'tasks.jsonl')
    open(p, 'w', encoding='utf-8').write(json.dumps(dict(instance_id='x', problem_statement=text, hints_text='', patch='', test_patch='')) + '\n'); return p
exps = [json.loads(l) for l in open(os.path.join(ND, 'experiments.jsonl'), encoding='utf-8')]
g = next(r for r in exps if len(r['result']) > 120)
f = Fake(); install(f)
n0 = len(f.log)
rc, o, e = run('--apply', '--no-dashboard-regen', '--tasks', tasks_file('가짜 이슈 문장: ' + g['result'][10:70] + ' 끝'))
assert rc == 3 and len(f.log) == n0 and '겹침이 있어' in e and ('실험', g['id']) in eval(re.search(r'핵심 행/페이지 겹침 \d+건 (\[.*?\]);', o).group(1)), (rc, o[-400:])
rc, o, e = run('--apply', '--no-dashboard-regen', '--tasks', tasks_file('가짜 이슈 문장: ' + g['result'][10:49] + ' 끝'), expect=0)   # 39자
rc, o, e = run('--no-dashboard-regen', '--tasks', tasks_file('가짜 이슈 문장: ' + g['result'][10:70] + ' 끝'))
assert rc == 0 and 'urlopen' not in e and re.search(r'핵심 행/페이지 겹침 1건', o)    # dry-run 은 보고만(종료 코드 0), apply 만 거부
print('OK 4a: 가짜 이슈 문장(60자)이 실험 행에 겹치면 --apply 종료 코드 3(API 호출 0), 39자는 통과, dry-run 은 보고만')
doc = ns.list_docs()[0]; dmd = open(os.path.join(ns.DOCS, doc), encoding='utf-8').read()
body = ns.norm(dmd)[200:300]
f = Fake(); install(f)
rc, o, e = run('--apply', '--no-dashboard-regen', '--tasks', tasks_file(body), expect=0)
assert doc in o.split('분석 문서 겹침')[1].split('\n')[0] and ns.doc_title(doc) not in {f.blocks[i]['child_page']['title'] for ks in f.kids.values() for i in ks if f.blocks[i]['type'] == 'child_page'}
print('OK 4b: 분석 문서 %s 만 겹치면 그 문서만 제외(페이지 안 만듦), 나머지는 동기화(rc 0)' % doc)
# 실제 대회 데이터와 대조: 행·핵심 페이지 겹침 0
rc, o, e = run('--no-dashboard-regen', expect=0); assert '핵심 행/페이지 겹침 0건' in o
print('OK 4c: 실제 tasks.jsonl 대조 -> 핵심 행/페이지 겹침 0건,', re.search(r'분석 문서 겹침 \d+건 \[.*?\]', o).group(0))

# ---- 5. 대시보드 실패 격리
f = Fake(); install(f)
real_run = ns._run_dash
class R: returncode = 1; stdout = ''; stderr = 'boom'
ns._run_dash = lambda py, lb: R()
try: rc, o, e = run('--apply', expect=0)
finally: ns._run_dash = real_run
assert '대시보드 페이지만 건너뜀' in e and 'skipped' in o and not pages(f, ns.DASH_TITLE) and counts(f)['rows'] == sorted([N_SUB, N_EXP]) and pages(f, '결정 기록') and pages(f, ns.DOC_TITLE)
# dashboard.md 가 없어도(생성은 성공했지만 파일 손상) 마찬가지
f = Fake(); install(f)
real_dir = ns.DASH_DIR; ns.DASH_DIR = tempfile.mkdtemp(prefix='nodash_')
try: rc, o, e = run('--apply', '--no-dashboard-regen', expect=0)
finally: ns.DASH_DIR = real_dir
assert 'dashboard.md 읽기 실패' in e and not pages(f, ns.DASH_TITLE) and counts(f)['rows'] == sorted([N_SUB, N_EXP])
print('OK 5: 대시보드 생성 실패(종료 코드 1) / dashboard.md 없음 -> 대시보드 페이지만 건너뛰고 DB·결정·상태·문서는 동기화')

# ---- 6. 카나리
f = Fake(); install(f)
rc, o, e = run('--apply', '--canary', '--canary-only', '--no-dashboard-regen', expect=0)
assert counts(f)['rows'] == [1, 1] and counts(f)['dbs'] == 2 and not pages(f, '결정 기록') and '카나리 실험 다시 읽기: 통과' in o and '카나리 제출 다시 읽기: 통과' in o, (counts(f), o[-400:])
rc, o, e = run('--apply', '--canary', '--no-dashboard-regen', expect=0)          # 카나리 재실행 + 전체
assert counts(f)['rows'] == sorted([N_SUB, N_EXP]) and counts(f)['dbs'] == 2 and '카나리 통과 -> 전체 동기화' in o and pages(f, '결정 기록')
f = Fake(); f.corrupt = True; install(f)
rc, o, e = run('--apply', '--canary', '--no-dashboard-regen', expect=4)
assert counts(f)['rows'] == [1, 1] and not pages(f, '결정 기록') and '카나리 실패' in e
print('OK 6: --canary: DB 2개 + 각 1행 -> 다시 읽어 확인 -> 전체(행 %d/%d, DB 2 불변), 읽은 값이 다르면 종료 코드 4 이고 전체 동기화 안 함(행 1/1 유지)' % (N_EXP, N_SUB))

# ---- 7. 점수 <-> 과제 수
assert sc.tasks_of('0.18') == 11 and sc.tasks_of('0.20') == 12 and sc.tasks_of('0.17') == 10 and sc.tasks_of('0.03') == 2 and sc.tasks_of('0.19') is None and sc.tasks_of('') is None
assert all(sc.tasks_of('%.2f' % sc.shown_score(k)) == k for k in range(0, 59))
print('OK 7: 0.18->11, 0.20->12, 0.19->None, 0..58과제 왕복 일치')

# ---- 8. 대시보드: 현재 입력 + 미래 형태 입력(34번째 제출, compare_v68late 있음/없음)
import importlib.util
spec = importlib.util.spec_from_file_location('make_dashboard', os.path.join(ND, 'make_dashboard.py')); md_ = importlib.util.module_from_spec(spec); spec.loader.exec_module(md_)
RES = os.path.join(ROOT, 'results')
tmp = tempfile.mkdtemp(prefix='dash_')
FAKE_CARDS = [dict(id='t_a', status='running', title='compare_v68late — GPU', assignee='x'), dict(id='t_b', status='scheduled', title='Compare_v70 GPU', assignee='x'),
              dict(id='t_c', status='done', title='compare_old', assignee='x'), dict(id='t_d', status='running', title='Notion 동기화', assignee='x')]
def b(out, results=None, subs=None, lb=None, cards=None):
    md_.WARN.clear(); r = md_.build(out=out, results=results, subs_path=subs, lb_path=lb, cards=FAKE_CARDS if cards is None else cards)
    assert all(os.path.getsize(p) > 0 for p in r['pngs']) and len(r['pngs']) == 4 and os.path.getsize(os.path.join(out, 'dashboard.md')) > 0
    return r
r = b(os.path.join(tmp, 'now'))
n_now = N_SUB; assert r['i1']['n'] == n_now and len(r['i4']['tests']) >= 1
print('OK 8a: 현재 입력 PNG 4장 (제출 %d, 예산 테스트 %s, 경고 %d)' % (r['i1']['n'], [t['name'] for t in r['i4']['tests']], len(md_.WARN)))
# 가짜 34번째 제출 1행
subs = [json.loads(l) for l in open(os.path.join(ND, 'submissions.jsonl'), encoding='utf-8')]
fake = dict(subs[-1], no=len(subs) + 1, submission_id='99999999', bundle='v99_fake', description='v99_fake test', public='0.20', tasks='12', status='COMPLETE', note='')
sp = os.path.join(tmp, 'subs34.jsonl'); open(sp, 'w', encoding='utf-8').write('\n'.join(json.dumps(x, ensure_ascii=False) for x in subs + [fake]) + '\n')
r = b(os.path.join(tmp, 'sub34'), subs=sp)
assert r['i1']['n'] == len(subs) + 1 and r['i1']['best'] == 0.20 and r['i1']['best_tasks'] == 12, r['i1']
print('OK 8b: 가짜 %d번째 제출(0.20, 12과제) 추가 -> PNG 4장, fig1 점 %d, 최고 0.20(12과제)' % (len(subs) + 1, r['i1']['n']))
# compare_v68late 있음/없음: 임시 results 폴더(실제 결과는 심볼릭 링크로 재사용)
def mk_results(with_v68, with_v71=True, with_indep=True):
    d = tempfile.mkdtemp(prefix='res_', dir=tmp)
    if with_indep: os.symlink(os.path.join(RES, 'indeprepro'), os.path.join(d, 'indeprepro'))
    if with_v71: os.symlink(os.path.join(RES, 'compare_v71late'), os.path.join(d, 'compare_v71late'))
    if with_v68:
        raw = os.path.join(d, 'compare_v68late/raw'); os.makedirs(os.path.join(raw, 'compare'))
        meta = json.load(open(os.path.join(RES, 'compare_v71late/raw/run_meta.json')))
        meta['bundles'] = {'v68_nog_tools34': 'x'}
        for t in meta['tasks']: t['bundle'] = 'v68_nog_tools34'
        json.dump(meta, open(os.path.join(raw, 'run_meta.json'), 'w'))
        os.symlink(os.path.join(RES, 'compare_v71late/raw/compare/v71_nog_time12'), os.path.join(raw, 'compare/v68_nog_tools34'))
    return d
r = b(os.path.join(tmp, 'v68yes'), results=mk_results(True))
assert [t['name'] for t in r['i4']['tests']] == ['compare_v71late', 'compare_v68late'] and r['i4']['tests'][1]['bundle'] == 'v68_nog_tools34', r['i4']
r = b(os.path.join(tmp, 'v68no'), results=mk_results(False))
assert [t['name'] for t in r['i4']['tests']] == ['compare_v71late']
r = b(os.path.join(tmp, 'none'), results=mk_results(False, with_v71=False, with_indep=False))          # 결과 폴더가 하나도 없어도 오류 없이 자리표시 PNG
assert r['i4']['tests'] == [] and r['i3'] == {} and any('summary_runs' in w for w in md_.WARN), md_.WARN
# 반쯤 쓰인 결과(run_meta 만 있고 runs 없음) -> 그 테스트만 건너뜀
half = mk_results(False); os.makedirs(os.path.join(half, 'compare_v68late/raw')); open(os.path.join(half, 'compare_v68late/raw/run_meta.json'), 'w').write('{"bundles": {"v68_nog_tools34": "x"}, "tasks": []}')
r = b(os.path.join(tmp, 'half'), results=half); assert [t['name'] for t in r['i4']['tests']] == ['compare_v71late']
# LB csv 없음 -> 경고만 하고 그림은 그려진다
nolb = tempfile.mkdtemp(prefix='nolb_'); md_.ROOT_BACKUP = md_.ROOT
r = b(os.path.join(tmp, 'nolb'), lb=os.path.join(nolb, 'nope.csv')); assert any('공개 LB csv 없음' in w for w in md_.WARN)
print('OK 8c: compare_v68late 있음(2개 그림)/없음(1개)/전부 없음(자리표시)/반쯤 쓰임(건너뜀)/LB csv 없음(경고만) 모두 오류 없이 PNG 4장')

# ---- 9. 맨 위 콜아웃: 값은 데이터에서 계산 / 미래 형태 입력 / 경고 / 블록 변환
def callout_lines(out): return [l for l in open(os.path.join(out, 'dashboard.md'), encoding='utf-8').read().split('\n\n')[0].split('\n')]
r = b(os.path.join(tmp, 'c_now')); L = callout_lines(os.path.join(tmp, 'c_now')); T = '\n'.join(L)
assert L[0] == '> [!NOTE]' and not md_.WARN, (L[:2], md_.WARN)
fin = json.load(open(os.path.join(ND, 'finals.json'), encoding='utf-8'))['finals']
for x in fin: assert 'ref %s' % x['submission_id'] in T and x['bundle'] in T
pubs = [float(s['public']) for s in subs if s['public']]; top = max(pubs)
assert '공개 최고**: %.2f = %s과제, %d번' % (top, sc.tasks_of(top), sum(1 for p in pubs if p == top)) in T
fam = [d['value'] for d in json.load(open(os.path.join(ND, 'family.json'), encoding='utf-8'))['draws']]
import statistics as _st
assert len(fam) == 16 and '계열 16회**: 평균 %.2f과제, SD %.2f' % (_st.mean(fam), _st.stdev(fam)) in T and (round(_st.mean(fam), 2), round(_st.stdev(fam), 2)) == (9.56, 0.73)
lbd = md_.latest_lb(); assert '상위 10%% 선**: %.2f (%s팀 중 %s위' % (lbd['cut'], format(lbd['n'], ','), format(lbd['cut_rank'], ',')) in T
assert '채점 중 제출**: ' + md_._fmt_sub(next(s for s in subs if s['status'] == 'PENDING')) in T
assert 'GPU 테스트**: gemma4-compare-v68late 실행 중(2026-11-18T11:01Z push, 카드 t_dfb92c2a); gemma4-compare-v72never push 대기' in T and 'push 전, 카드 t_ce94029d' in T and '11/21 이후' not in T and 'GPU — ' not in T and 'Compare_v70' not in T and not md_.WARN, T
# (b) 카드가 done 이면 경고 1, (c) gpu_runs 가 없으면 '없음'
SUBS_REAL = os.path.join(ND, 'submissions.jsonl')
nd2 = tempfile.mkdtemp(prefix='nd_gpu_', dir=tmp)
for nm in ('family.json', 'finals.json', 'queue.json', 'axes.json'): shutil.copy(os.path.join(ND, nm), nd2)
real_nd = md_.ND; md_.ND = nd2
try:
    cards_done = [dict(id='t_dfb92c2a', status='done', title='compare_v68late 11/21 이후 push', assignee='x'), dict(id='t_ce94029d', status='scheduled', title='x', assignee='x')]
    b(os.path.join(tmp, 'c_gpub'), cards=cards_done, subs=SUBS_REAL); Tb = '\n'.join(callout_lines(os.path.join(tmp, 'c_gpub')))
    assert len(md_.WARN) == 1 and 'gpu_runs 낡음: t_dfb92c2a 는 done' in md_.WARN[0] and '11/21 이후' not in Tb, (md_.WARN, Tb)
    qq = json.load(open(os.path.join(nd2, 'queue.json'), encoding='utf-8')); qq.pop('gpu_runs')
    json.dump(qq, open(os.path.join(nd2, 'queue.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    b(os.path.join(tmp, 'c_gpuc'), subs=SUBS_REAL); Tc = '\n'.join(callout_lines(os.path.join(tmp, 'c_gpuc')))
    assert 'GPU 테스트**: 없음' in Tc and not md_.WARN, (Tc, md_.WARN)
finally: md_.ND = real_nd
md_.WARN.clear()
q = json.load(open(os.path.join(ND, 'queue.json'), encoding='utf-8')); assert '다음 결정**: ' + q['next_decision'] in T
blk0 = ns.md_to_blocks(open(os.path.join(tmp, 'c_now', 'dashboard.md'), encoding='utf-8').read())[0]
assert blk0['type'] == 'callout' and 'finals' not in blk0 and ns.plain(blk0['callout']['rich_text']).startswith('현재 판단 요약')
# 카드를 못 읽으면 경고 없이 '확인 불가'(cards=None 이 아니라 load 실패 경로: build(cards=None) -> 확인 불가 문구)
md_.WARN.clear(); md_.build(out=os.path.join(tmp, 'c_nocard'), cards=None); assert '확인 불가' in '\n'.join(callout_lines(os.path.join(tmp, 'c_nocard')))
# 미래 형태: 34번째 제출 COMPLETE(PENDING 없음) + compare_v68late 결과 폴더 + 점수 갱신
fake34 = dict(subs[-1], no=len(subs) + 1, submission_id='99999998', bundle='v99_fake', public='0.20', tasks='12', status='COMPLETE')
done33 = dict(subs[-1], status='COMPLETE', public='0.15', tasks='9')                     # 33번째도 채점 끝
sp2 = os.path.join(tmp, 'subs34c.jsonl'); open(sp2, 'w', encoding='utf-8').write('\n'.join(json.dumps(x, ensure_ascii=False) for x in subs[:-1] + [done33, fake34]) + '\n')
r = b(os.path.join(tmp, 'c_future'), results=mk_results(True), subs=sp2); T2 = '\n'.join(callout_lines(os.path.join(tmp, 'c_future')))
assert '채점 중 제출**: 없음' in T2 and '공개 최고**: 0.20 = 12과제, 1번 (v99_fake #34)' in T2 and r['i1']['n'] == 34 and len(r['i4']['tests']) == 2 and not md_.WARN, (T2, md_.WARN)
assert os.path.getsize(os.path.join(tmp, 'c_future', 'fig1_lb_history.png')) > 0 and os.path.getsize(os.path.join(tmp, 'c_future', 'fig4_budget_gpu.png')) > 0
# family.json 이 정의와 다르면(여기서는 임시 복사본의 값 하나를 바꿈) 경고만 하고 파일은 고치지 않는다
fnd = tempfile.mkdtemp(prefix='nd_', dir=tmp)
for nm in ('family.json', 'finals.json', 'queue.json', 'axes.json'): shutil.copy(os.path.join(ND, nm), fnd)
fj = json.load(open(os.path.join(fnd, 'family.json'), encoding='utf-8')); fj['draws'][0]['value'] = 8
json.dump(fj, open(os.path.join(fnd, 'family.json'), 'w', encoding='utf-8'), ensure_ascii=False); sha0 = open(os.path.join(fnd, 'family.json'), 'rb').read()
real_nd = md_.ND; md_.ND = fnd
try: b(os.path.join(tmp, 'c_famwarn'), subs=os.path.join(real_nd, 'submissions.jsonl'))
finally: md_.ND = real_nd
assert any('family 계산값' in w for w in md_.WARN) and open(os.path.join(fnd, 'family.json'), 'rb').read() == sha0
print('OK 9: 콜아웃 맨 위(callout 블록): 최종 2개·공개 최고·계열 n=16 평균 %.2f SD %.2f·상위 10%% 선 %.2f·채점 중·GPU 카드(compare, running/scheduled)·다음 결정을 데이터에서 계산 / 34번째 제출 COMPLETE + compare_v68late 있음에서도 경고 0·PNG 4장 / family 값이 정의와 다르면 경고만(목록 불변)' % (_st.mean(fam), _st.stdev(fam), lbd['cut']))

# ---- 10. --refresh: make_pages.py 를 다시 돌려 status.md·decisions.md 를 새로 만든다 (dry-run 에서도 네트워크 0)
sp_, dp_ = os.path.join(ND, 'status.md'), os.path.join(ND, 'decisions.md')
import hashlib
def _sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
bak = {p_: open(p_, 'rb').read() for p_ in (sp_, dp_)}; sha_bak = {p_: _sha(p_) for p_ in (sp_, dp_)}      # 실제 파일을 쓰는 시험이므로 백업하고 finally 에서 복원한다
try:
    open(sp_, 'w', encoding='utf-8').write('낡은 status'); open(dp_, 'w', encoding='utf-8').write('낡은 decisions')
    calls = []; urllib.request.urlopen = lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(AssertionError('network'))
    try: rc, out, err = run('--dry-run', '--refresh', '--no-dashboard-regen', expect=0)
    finally: urllib.request.urlopen = real_open
    st_ = open(sp_, encoding='utf-8').read()
    assert not calls and '[refresh] make_pages.py' in out and st_.startswith('# 현재 상태') and open(dp_, encoding='utf-8').read().startswith('# 결정 기록')
    assert '순서: ' + q['order_note'] in st_ and '다음 결정: ' + q['next_decision'] in st_ and all(('| %s |' % e['order']) in st_ for e in q['items']), st_[:900]
    # --refresh 없이는 다시 만들지 않는다
    open(sp_, 'w', encoding='utf-8').write('낡은 status'); run('--no-dashboard-regen', expect=0); assert open(sp_, encoding='utf-8').read() == '낡은 status'
    # apply + refresh: Notion 의 현재 상태 페이지에 새 내용이 올라간다
    f = Fake(); install(f); run('--apply', '--refresh', '--no-dashboard-regen', expect=0)
    pid = pages(f, '현재 상태')[0]; assert q['next_decision'] in json.dumps([f.blocks[k] for k in f.kids[pid]], ensure_ascii=False)
    # make_pages 실패 -> 종료 코드 5, 아무것도 올리지 않는다
    real_nd = ns.ND; ns.ND = tempfile.mkdtemp(prefix='nomp_'); f = Fake(); install(f)
    try: rc, out, err = run('--apply', '--refresh', '--no-dashboard-regen', expect=5)
    finally: ns.ND = real_nd
    assert not f.log and 'make_pages.py 실패' in err
finally:
    for p_, data in bak.items(): open(p_, 'wb').write(data)
assert all(_sha(p_) == sha_bak[p_] for p_ in (sp_, dp_)), 'status.md/decisions.md 복원 실패'
# 일부러 실패시킨 뒤에도 복원된다(중간 assert 실패 모사)
try:
    try:
        open(sp_, 'w', encoding='utf-8').write('낡은 status'); open(dp_, 'w', encoding='utf-8').write('낡은 decisions'); assert False, '일부러 실패'
    finally:
        for p_, data in bak.items(): open(p_, 'wb').write(data)
except AssertionError: pass
assert all(_sha(p_) == sha_bak[p_] for p_ in (sp_, dp_)), '실패 뒤 복원 안 됨'
print('OK 10: --refresh(시험 뒤 status.md·decisions.md 원상 복원, 일부러 실패시켜도 sha 불변): dry-run 에서 status.md·decisions.md 재생성(네트워크 0), 없으면 재생성 안 함, apply 시 새 상태가 올라감, make_pages 실패 -> 종료 코드 5(API 호출 0)')
shutil.rmtree(tmp, ignore_errors=True)
print('\n전체 통과')
