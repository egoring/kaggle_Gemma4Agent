#!/usr/bin/env python3
"""Gemma 4 실험·제출 기록 + 분석 문서 -> Notion 단방향 동기화 (저장소 -> Notion 한 방향만. NTL tools/notion_sync.py 이식).

사용:
  python3 src/notion_sync.py                       # = --dry-run (기본). 네트워크 0회.
  NOTION_API_KEY=... python3 src/notion_sync.py --apply --canary   # 첫 apply: DB 생성 + 각 1행 + 다시 읽어 확인 -> 통과하면 전체
  NOTION_API_KEY=... python3 src/notion_sync.py --apply            # 이후 동기화(멱등)

- 키는 환경 변수 NOTION_API_KEY 에서만 읽는다. 없으면 --apply 는 종료 코드 2.
- 종료 코드: 0 정상 / 2 키 없음 / 3 안전 검사 걸림(핵심 행·페이지) / 4 카나리 확인 실패.
- stdlib(urllib)만 사용. Notion-Version 2025-09-03. 요청 간격 >= 0.35s, 429 는 Retry-After 만큼 기다린 뒤 재시도.
- 멱등: 같은 이름의 DB/페이지는 새로 만들지 않고 재사용하고, 행은 id(제출은 no)로 upsert 한다. 기존 자식 페이지(진행 정리 …)는 건드리지 않는다.
- 데이터 안전(대회 규칙: 대회 데이터 외부 전송 금지): 올릴 모든 문자열을 data/raw/tasks.jsonl 의
  problem_statement·hints_text·patch·test_patch 40자 슬라이딩 해시 집합과 대조한다.
  핵심 행/페이지가 걸리면 --apply 거부(종료 코드 3). 분석 문서가 걸리면 그 문서만 제외하고 목록으로 보고한다.
- 대시보드 생성(analysis/notion/make_dashboard.py)이 실패하면 대시보드 페이지만 건너뛰고 나머지는 동기화한다.
"""
import argparse, hashlib, json, mimetypes, os, re, sys, time, uuid
import urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ND = os.path.join(ROOT, 'analysis/notion')
DOCS = os.path.join(ROOT, 'docs')
NOTION_VERSION = '2025-09-03'
API = 'https://api.notion.com'
MIN_INTERVAL = 0.35
WIN = 40
MAX_IMG = 5 * 1024 * 1024
DEFAULT_PAGE = '41094628-ed2c-80b8-8224-fa164f336030'   # "Gemma 4 Developer Agent Competition"
TASKS = os.path.join(ROOT, 'data/raw/tasks.jsonl')
SENSITIVE = ('problem_statement', 'hints_text', 'patch', 'test_patch')
EXP_NAME, SUB_NAME, DASH_TITLE, DOC_TITLE = '실험', '제출', '대시보드', '분석 문서'
DASH_DIR = os.path.join(ND, 'dashboard')


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]


# ------------------------------------------------------------------ DB 스키마
# 실험 DB: id(title) · date(date) · category/verdict(select) · 나머지 rich_text. 속성 이름은 'title' 을 쓰지 않는다(section_title).
EXP_PROPS = ['id', 'date', 'card', 'section_title', 'bundle', 'category', 'variable', 'result', 'verdict', 'verdict_src', 'commit', 'doc_line']
EXP_SELECT = ('category', 'verdict')
SUB_PROPS = ['no', 'date_kst', 'submission_id', 'bundle', 'description', 'public', 'tasks', 'status', 'error_description', 'change_vs_base', 'zip_sha12', 'note']
SUB_SELECT = ('status',)


def rich(text):
    text = '' if text is None else str(text)
    return [{'type': 'text', 'text': {'content': text[i:i + 2000]}} for i in range(0, len(text), 2000)] or []


def exp_schema():
    p = {'id': {'title': {}}, 'date': {'date': {}}, 'category': {'select': {}}, 'verdict': {'select': {}}}
    for k in EXP_PROPS:
        if k not in p: p[k] = {'rich_text': {}}
    assert 'title' not in p, "속성 이름 'title' 금지(Notion 이 title 타입 별칭으로 해석해 HTTP 400)"
    return p


def sub_schema():
    p = {'no': {'title': {}}, 'tasks': {'number': {'format': 'number'}}, 'status': {'select': {}}}
    for k in SUB_PROPS:
        if k not in p: p[k] = {'rich_text': {}}
    assert 'title' not in p
    return p


def exp_props(r):
    p = {'id': {'title': rich(r['id'])}}
    if r.get('date'): p['date'] = {'date': {'start': r['date']}}
    for k in EXP_SELECT: p[k] = {'select': {'name': r[k]}}
    for k in EXP_PROPS:
        if k in p: continue
        v = r.get(k)
        p[k] = {'rich_text': rich(v if v is not None else '')}
    return p


def sub_props(r):
    p = {'no': {'title': rich(str(r['no']))}}
    p['tasks'] = {'number': (int(r['tasks']) if str(r.get('tasks', '')) != '' else None)}
    p['status'] = {'select': {'name': r['status']}} if r.get('status') else {'select': None}
    for k in SUB_PROPS:
        if k in p: continue
        v = r.get(k)
        p[k] = {'rich_text': rich(v if v is not None else '')}
    return p


# ------------------------------------------------------------------ 마크다운 -> 블록
INLINE = re.compile(r'(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\(https?://[^)\s]+\))')


def inline(text):
    out = []
    def add(content, **ann):
        for i in range(0, len(content), 2000):
            o = {'type': 'text', 'text': {'content': content[i:i + 2000]}}
            if ann.get('link'): o['text']['link'] = {'url': ann['link']}
            a = {k: v for k, v in ann.items() if k in ('bold', 'code')}
            if a: o['annotations'] = a
            out.append(o)
    text = re.sub(r'\\([*_`\[\]()#|~\\])', r'\1', text)
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos: add(text[pos:m.start()])
        t = m.group(0)
        if t.startswith('**'): add(t[2:-2], bold=True)
        elif t.startswith('`'): add(t[1:-1], code=True)
        else:
            mm = re.match(r'\[([^\]]+)\]\((\S+)\)', t); add(mm.group(1), link=mm.group(2))
        pos = m.end()
    if pos < len(text): add(text[pos:])
    return out or [{'type': 'text', 'text': {'content': ''}}]


CODE_LANGS = {'python', 'json', 'bash', 'shell', 'sql', 'yaml', 'markdown', 'javascript', 'html', 'css'}


def blk(kind, text_or_rt, **extra):
    rt = inline(text_or_rt) if isinstance(text_or_rt, str) else text_or_rt
    d = {'rich_text': rt}; d.update(extra)
    return {'object': 'block', 'type': kind, kind: d}


def md_to_blocks(md, base_dir=None, images=None):
    """images: 수집 리스트(상대경로). 반환: 최상위 블록 리스트."""
    lines = md.split('\n'); i = 0; blocks = []
    list_stack = []
    def flush_list(): list_stack.clear()
    while i < len(lines):
        l = lines[i]
        if not l.strip(): flush_list(); i += 1; continue
        m = re.match(r'^```(\w*)', l)
        if m:
            flush_list(); lang = m.group(1).lower(); j = i + 1; buf = []
            while j < len(lines) and not lines[j].startswith('```'): buf.append(lines[j]); j += 1
            code = '\n'.join(buf)
            blocks.append({'object': 'block', 'type': 'code', 'code': {
                'rich_text': [{'type': 'text', 'text': {'content': code[k:k + 2000]}} for k in range(0, len(code), 2000)][:100] or [{'type': 'text', 'text': {'content': ''}}],
                'language': lang if lang in CODE_LANGS else 'plain text'}})
            i = j + 1; continue
        m = re.match(r'^(#{1,6})\s+(.*)', l)
        if m:
            flush_list(); lv = min(len(m.group(1)), 3)
            blocks.append(blk(f'heading_{lv}', m.group(2).strip())); i += 1; continue
        if re.match(r'^\s*(-{3,}|\*{3,}|_{3,})\s*$', l):
            flush_list(); blocks.append({'object': 'block', 'type': 'divider', 'divider': {}}); i += 1; continue
        if l.lstrip().startswith('|') and i + 1 < len(lines) and re.match(r'^\s*\|[\s:|-]+\|?\s*$', lines[i + 1]) and '-' in lines[i + 1]:
            flush_list(); rows = [l]; j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith('|'): rows.append(lines[j]); j += 1
            blocks.extend(table_blocks(rows)); i = j; continue
        m = re.match(r'^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$', l)
        if m:
            flush_list(); rel = m.group(2)
            if images is not None: images.append(rel)
            blocks.append({'object': 'block', 'type': 'image', 'image': {'type': 'file_upload', 'file_upload': {'id': '__IMG__' + rel},
                           'caption': inline(m.group(1)) if m.group(1) else []}})
            i += 1; continue
        m = re.match(r'^(\s*)([-*+]|\d+[.)])\s+(.*)', l)
        if m:
            indent = len(m.group(1).replace('\t', '    ')); kind = 'numbered_list_item' if m.group(2)[0].isdigit() else 'bulleted_list_item'
            b = blk(kind, m.group(3))
            while list_stack and list_stack[-1][0] >= indent: list_stack.pop()
            if list_stack and len(list_stack) <= 1:
                parent = list_stack[-1][1]
                parent[parent['type']].setdefault('children', []).append(b)
                list_stack.append((indent, b))
            elif list_stack:
                parent = list_stack[0][1]; parent[parent['type']].setdefault('children', []).append(b)
            else:
                blocks.append(b); list_stack.append((indent, b))
            i += 1; continue
        if list_stack and l.startswith(' '):
            last = list_stack[-1][1]; rt = last[last['type']]['rich_text']
            rt.extend(inline('\n' + l.strip())); i += 1; continue
        if l.startswith('>'):
            flush_list(); buf = []
            while i < len(lines) and lines[i].startswith('>'): buf.append(lines[i].lstrip('> ').rstrip()); i += 1
            txt = '\n'.join(buf)
            if buf and buf[0].strip() == '[!NOTE]':       # GitHub 식 콜아웃 표기 -> Notion callout 블록 (맨 위 요약용)
                blocks.append({'object': 'block', 'type': 'callout', 'callout': {'rich_text': inline('\n'.join(buf[1:])), 'icon': {'type': 'emoji', 'emoji': '📌'}, 'color': 'gray_background'}})
                continue
            blocks.append(blk('quote', txt))
            continue
        flush_list(); buf = [l.rstrip()]; i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#{1,6}\s|```|\s*([-*+]|\d+[.)])\s|>|\||\s*!\[)', lines[i]):
            buf.append(lines[i].rstrip()); i += 1
        blocks.append(blk('paragraph', '\n'.join(buf)))
    return blocks


def split_row(line):
    s = line.strip()
    if s.startswith('|'): s = s[1:]
    if s.endswith('|') and not s.endswith('\\|'): s = s[:-1]
    cells = re.split(r'(?<!\\)\|', s)
    return [c.strip().replace('\\|', '|') for c in cells]


def table_blocks(rows):
    head = split_row(rows[0]); body = [split_row(r) for r in rows[1:]]
    w = len(head); out = []
    def mk(chunk):
        children = []
        for r in [head] + chunk:
            r = (r + [''] * w)[:w]
            children.append({'object': 'block', 'type': 'table_row', 'table_row': {'cells': [inline(c) for c in r]}})
        return {'object': 'block', 'type': 'table', 'table': {'table_width': w, 'has_column_header': True, 'has_row_header': False, 'children': children}}
    for k in range(0, max(len(body), 1), 98): out.append(mk(body[k:k + 98]))
    return out


def count_blocks(bs):
    n = 0
    for b in bs:
        n += 1
        v = b[b['type']]
        n += count_blocks(v.get('children', [])) if isinstance(v, dict) else 0
    return n


# ------------------------------------------------------------------ 분석 문서 (analysis/notion/doc_list.txt 에 적은 것만)
def list_docs():
    p = os.path.join(ND, 'doc_list.txt')
    names = []
    for l in open(p, encoding='utf-8'):
        l = l.split('#')[0].strip()
        if l: names.append(l)
    return names


def doc_title(name):
    return name[:-3] if name.endswith('.md') else name


# ------------------------------------------------------------------ 40자 겹침 검사
def norm(s): return re.sub(r'\s+', ' ', s)
def norm2(s): return norm(re.sub(r'[*`\\|]', '', s))


def build_task_hashes(path):
    hs = set(); n_texts = 0
    for r in load_jsonl(path):
        for k in SENSITIVE:
            t = norm(r.get(k) or '')
            if not t: continue
            n_texts += 1
            for i in range(0, len(t) - WIN + 1): hs.add(hash(t[i:i + WIN]))
    return hs, n_texts


def overlaps(s, hs):
    hits = []
    for variant in (norm(s), norm2(s)):
        for i in range(0, len(variant) - WIN + 1):
            if hash(variant[i:i + WIN]) in hs: hits.append(i); break
        if hits: break
    return hits


def row_strings(r):
    return [v for v in r.values() if isinstance(v, str)]


# ------------------------------------------------------------------ 계획 만들기
def build_plan(a):
    exps = load_jsonl(os.path.join(ND, 'experiments.jsonl'))
    subs = load_jsonl(os.path.join(ND, 'submissions.jsonl'))
    decisions = open(os.path.join(ND, 'decisions.md'), encoding='utf-8').read()
    status = open(os.path.join(ND, 'status.md'), encoding='utf-8').read()
    docs, missing = [], []
    for n in list_docs():
        p = os.path.join(DOCS, n)
        if not os.path.isfile(p): missing.append(n); continue
        md = open(p, encoding='utf-8').read(); imgs = []
        docs.append(dict(name=n, title=doc_title(n), md=md, blocks=md_to_blocks(md, DOCS, imgs), images=imgs))
    pages = {'결정 기록': md_to_blocks(decisions), '현재 상태': md_to_blocks(status)}
    return dict(exps=exps, subs=subs, decisions=decisions, status=status, pages=pages, docs=docs, docdir=DOCS, doc_missing=missing, dash=build_dashboard(a))


def _run_dash(py, lb):
    import subprocess
    cmd = [py, os.path.join(ND, 'make_dashboard.py')] + (['--lb', lb] if lb else [])
    return subprocess.run(cmd, capture_output=True, text=True)


def build_dashboard(a):
    """make_dashboard.py 실행(네트워크 없음) -> dashboard.md 를 블록으로. 실패하면 None(대시보드 페이지만 건너뜀)."""
    if not getattr(a, 'no_dashboard_regen', False):
        r = _run_dash(sys.executable, getattr(a, 'lb', None))
        if r.returncode != 0 and os.path.exists('/opt/anaconda3/bin/python3') and sys.executable != '/opt/anaconda3/bin/python3':
            r = _run_dash('/opt/anaconda3/bin/python3', getattr(a, 'lb', None))      # matplotlib 이 있는 인터프리터로 재시도
        sys.stdout.write(r.stdout[-1500:]); sys.stderr.write(r.stderr[-1500:])
        if r.returncode != 0:
            sys.stderr.write('[경고] make_dashboard.py 실패 (종료 코드 %d) -> 대시보드 페이지만 건너뜀\n' % r.returncode); return None
    try:
        md = open(os.path.join(DASH_DIR, 'dashboard.md'), encoding='utf-8').read(); imgs = []
        blocks = md_to_blocks(md, DASH_DIR, imgs)
    except Exception as e:
        sys.stderr.write('[경고] dashboard.md 읽기 실패 (%s) -> 대시보드 페이지만 건너뜀\n' % e); return None
    return dict(md=md, blocks=blocks, images=imgs)


def dash_salt(dash):
    return ''.join(hashlib.md5(open(os.path.join(DASH_DIR, r), 'rb').read()).hexdigest() for r in dash['images'] if os.path.isfile(os.path.join(DASH_DIR, r)))


def safety(plan, hs):
    core, docs_bad = [], []
    for r in plan['exps']:
        for s in row_strings(r):
            if overlaps(s, hs): core.append(('실험', r['id'])); break
    for r in plan['subs']:
        for s in row_strings(r):
            if overlaps(s, hs): core.append(('제출', r['no'])); break
    for name, md in (('결정 기록', plan['decisions']), ('현재 상태', plan['status'])):
        if overlaps(md, hs): core.append(('페이지', name))
    for d in plan['docs']:
        if overlaps(d['md'], hs) or overlaps(d['title'], hs): docs_bad.append(d['name'])
    if plan['dash'] and overlaps(plan['dash']['md'], hs): core.append(('페이지', DASH_TITLE))
    return core, docs_bad


def image_status(plan):
    ok, skip = [], []
    for d in plan['docs']:
        for rel in d['images']:
            p = os.path.join(plan['docdir'], rel)
            if not os.path.isfile(p): skip.append((d['name'], rel, '파일 없음'))
            elif os.path.getsize(p) > MAX_IMG: skip.append((d['name'], rel, '5MB 초과'))
            else: ok.append((d['name'], rel, os.path.getsize(p)))
    if plan['dash']:
        for rel in plan['dash']['images']:
            p = os.path.join(DASH_DIR, rel)
            if not os.path.isfile(p): skip.append((DASH_TITLE, rel, '파일 없음'))
            elif os.path.getsize(p) > MAX_IMG: skip.append((DASH_TITLE, rel, '5MB 초과'))
            else: ok.append((DASH_TITLE, rel, os.path.getsize(p)))
    return ok, skip


# ------------------------------------------------------------------ Notion 클라이언트
class Notion:
    def __init__(self, key):
        self.key = key; self.last = 0.0; self.calls = 0

    def _send(self, req):   # 테스트에서 교체 가능
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, dict(r.headers), r.read()

    def call(self, method, path, body=None, raw=None, ctype=None):
        url = API + path
        data = raw if raw is not None else (json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None)
        for attempt in range(8):
            wait = MIN_INTERVAL - (time.time() - self.last)
            if wait > 0: time.sleep(wait)
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header('Authorization', 'Bearer ' + self.key)
            req.add_header('Notion-Version', NOTION_VERSION)
            req.add_header('Content-Type', ctype or 'application/json')
            self.last = time.time(); self.calls += 1
            try:
                st, hd, bd = self._send(req)
                return json.loads(bd.decode('utf-8')) if bd else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    ra = float(e.headers.get('Retry-After', '1') or 1); time.sleep(ra); continue
                if e.code >= 500 and attempt < 3: time.sleep(2 ** attempt); continue
                raise RuntimeError(f'{method} {path} -> HTTP {e.code}: {e.read().decode("utf-8", "replace")[:500]}')
        raise RuntimeError(f'{method} {path}: 429 재시도 초과')

    def children(self, block_id):
        out, cur = [], None
        while True:
            q = f'/v1/blocks/{block_id}/children?page_size=100' + (f'&start_cursor={cur}' if cur else '')
            r = self.call('GET', q); out += r['results']
            if not r.get('has_more'): return out
            cur = r['next_cursor']

    def append(self, block_id, blocks):
        for i in range(0, len(blocks), 100):
            self.call('PATCH', f'/v1/blocks/{block_id}/children', {'children': blocks[i:i + 100]})

    def upload_file(self, path):
        fn = os.path.basename(path); ct = mimetypes.guess_type(fn)[0] or 'application/octet-stream'
        fu = self.call('POST', '/v1/file_uploads', {'filename': fn, 'content_type': ct, 'mode': 'single_part'})
        b = uuid.uuid4().hex
        data = open(path, 'rb').read()
        raw = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{fn}"\r\nContent-Type: {ct}\r\n\r\n').encode() + data + f'\r\n--{b}--\r\n'.encode()
        self.call('POST', f'/v1/file_uploads/{fu["id"]}/send', raw=raw, ctype=f'multipart/form-data; boundary={b}')
        return fu['id']


def plain(rt): return ''.join(x.get('plain_text') or x.get('text', {}).get('content', '') for x in rt or [])


def find_child(nt, parent, kind, title):
    for b in nt.children(parent):
        if b['type'] == kind and plain([{'plain_text': b[kind].get('title', '')}]) == title:
            return b['id']
    return None


def ensure_db(nt, parent, title, schema):
    dbid = find_child(nt, parent, 'child_database', title)
    if dbid is None:
        r = nt.call('POST', '/v1/databases', {'parent': {'type': 'page_id', 'page_id': parent}, 'title': rich(title),
                    'initial_data_source': {'properties': schema}})
        dbid = r['id']
    db = nt.call('GET', f'/v1/databases/{dbid}')
    ds = db['data_sources'][0]['id']
    cur = nt.call('GET', f'/v1/data_sources/{ds}')['properties']
    missing = {k: v for k, v in schema.items() if k not in cur}
    if missing: nt.call('PATCH', f'/v1/data_sources/{ds}', {'properties': missing})
    return ds


def query_all(nt, ds):
    out, cur = [], None
    while True:
        r = nt.call('POST', f'/v1/data_sources/{ds}/query', {'page_size': 100, **({'start_cursor': cur} if cur else {})})
        out += r['results']
        if not r.get('has_more'): return out
        cur = r['next_cursor']


def upsert_rows(nt, ds, rows, key, mk, title_prop):
    exist = {}
    for p in query_all(nt, ds):
        k = plain(p['properties'][title_prop]['title'])
        exist.setdefault(k, p['id'])
    made = upd = 0
    for r in rows:
        k = str(r[key]); props = mk(r)
        if k in exist: nt.call('PATCH', f'/v1/pages/{exist[k]}', {'properties': props}); upd += 1
        else:
            pg = nt.call('POST', '/v1/pages', {'parent': {'type': 'data_source_id', 'data_source_id': ds}, 'properties': props})
            exist[k] = pg['id']; made += 1
    return made, upd


def ensure_page(nt, parent, title, first=False):
    """없으면 만든다. first=True 면 처음 만들 때만 position=page_start 를 보내 부모 맨 앞에 둔다(이미 있으면 위치는 건드리지 않음)."""
    pid = find_child(nt, parent, 'child_page', title)
    if pid is None:
        body = {'parent': {'type': 'page_id', 'page_id': parent}, 'properties': {'title': {'title': rich(title)}}}
        if first: body['position'] = {'type': 'page_start'}
        pid = nt.call('POST', '/v1/pages', body)['id']
    return pid


def write_page(nt, pid, blocks, images_dir=None, salt=''):
    """내용 해시가 같으면 건너뛰고, 다르면 기존 블록을 지우고 다시 쓴다."""
    h = hashlib.sha1((json.dumps(blocks, ensure_ascii=False, sort_keys=True) + salt).encode()).hexdigest()[:12]
    tag = f'sync:{h}'
    cur = nt.children(pid)
    if cur and cur[0]['type'] == 'paragraph' and plain(cur[0]['paragraph']['rich_text']) == tag:
        return 'unchanged'
    for b in cur: nt.call('DELETE', f'/v1/blocks/{b["id"]}')
    def fix(bs):
        for b in bs:
            if b['type'] == 'image' and b['image']['file_upload']['id'].startswith('__IMG__'):
                p = os.path.join(images_dir, b['image']['file_upload']['id'][7:])
                if not os.path.isfile(p) or os.path.getsize(p) > MAX_IMG:
                    b.clear(); b.update(blk('paragraph', f'(그림 생략: {os.path.basename(p)})'))
                else:
                    b['image']['file_upload']['id'] = nt.upload_file(p)
            v = b.get(b['type'])
            if isinstance(v, dict) and 'children' in v: fix(v['children'])
    if images_dir: fix(blocks)
    head = [{'object': 'block', 'type': 'paragraph', 'paragraph': {'rich_text': rich(tag), 'color': 'gray'}}]
    nt.append(pid, head + blocks)
    return 'written'


# ------------------------------------------------------------------ 카나리 (첫 apply)
def prop_plain(p):
    t = p.get('type')
    if t == 'title': return plain(p['title'])
    if t == 'rich_text': return plain(p['rich_text'])
    if t == 'select': return (p['select'] or {}).get('name', '')
    if t == 'date': return ((p['date'] or {}).get('start', '') or '')
    if t == 'number': return '' if p['number'] is None else str(p['number'])
    return ''


def expect_plain(prop):
    """요청 속성 한 개 -> 읽어 온 값과 비교할 문자열."""
    if 'title' in prop: return plain(prop['title'])
    if 'rich_text' in prop: return plain(prop['rich_text'])
    if 'select' in prop: return (prop['select'] or {}).get('name', '')
    if 'date' in prop: return prop['date']['start']
    if 'number' in prop: return '' if prop['number'] is None else str(prop['number'])
    return ''


def canary(nt, parent, plan):
    """DB 2개를 만들고(있으면 재사용) 각 1행(첫 행)을 넣은 뒤 다시 읽어 속성 값이 보낸 값과 같은지 확인. 실패 항목 목록을 반환."""
    bad = []
    for name, schema, rows, key, mk, tp in ((EXP_NAME, exp_schema(), plan['exps'], 'id', exp_props, 'id'), (SUB_NAME, sub_schema(), plan['subs'], 'no', sub_props, 'no')):
        ds = ensure_db(nt, parent, name, schema)
        r0 = rows[0]
        print('카나리', name, 'upsert 1행 (신규, 갱신):', upsert_rows(nt, ds, [r0], key, mk, tp))
        got = [p for p in query_all(nt, ds) if plain(p['properties'][tp]['title']) == str(r0[key])]
        if len(got) != 1: bad.append((name, '행 %d개(기대 1)' % len(got))); continue
        want = mk(r0)
        for k, v in want.items():
            if k not in got[0]['properties']: bad.append((name, k, '속성 없음')); continue
            gv, wv = prop_plain(got[0]['properties'][k]), expect_plain(v)
            if gv != wv: bad.append((name, k, wv[:40], gv[:40]))
        print('카나리', name, '다시 읽기:', '통과' if not [b for b in bad if b[0] == name] else '불일치 %s' % [b for b in bad if b[0] == name])
    return bad


def apply(a, plan, bad_docs):
    key = os.environ.get('NOTION_API_KEY')
    nt = Notion(key)
    parent = a.page
    if a.canary:
        bad = canary(nt, parent, plan)
        if bad:
            print('카나리 실패 -> 전체 동기화를 하지 않습니다:', bad, file=sys.stderr); return 4
        if a.canary_only:
            print('카나리 통과(--canary-only: 여기서 멈춤). API 호출 수', nt.calls); return 0
        print('카나리 통과 -> 전체 동기화')
    ds_e = ensure_db(nt, parent, EXP_NAME, exp_schema())
    ds_s = ensure_db(nt, parent, SUB_NAME, sub_schema())
    print('실험 upsert (신규, 갱신):', upsert_rows(nt, ds_e, plan['exps'], 'id', exp_props, 'id'))
    print('제출 upsert (신규, 갱신):', upsert_rows(nt, ds_s, plan['subs'], 'no', sub_props, 'no'))
    for t, bl in plan['pages'].items():
        print('페이지', t, write_page(nt, ensure_page(nt, parent, t), bl))
    d = plan['dash']
    if d: print('페이지', DASH_TITLE, write_page(nt, ensure_page(nt, parent, DASH_TITLE, first=True), d['blocks'], DASH_DIR, salt=dash_salt(d)))
    else: print('페이지', DASH_TITLE, 'skipped (생성 실패)')
    ad = ensure_page(nt, parent, DOC_TITLE)
    for dd in plan['docs']:
        if dd['name'] in bad_docs: continue
        pid = ensure_page(nt, ad, dd['title'])
        print('분석 문서', dd['title'], write_page(nt, pid, dd['blocks'], plan['docdir']))
    print('API 호출 수', nt.calls)
    return 0


# ------------------------------------------------------------------ main
def refresh_pages():
    """make_pages.py 실행 -> decisions.md·status.md 재생성. 실패하면 종료 코드 5(낡은 상태 페이지를 올리지 않는다)."""
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ND, 'make_pages.py')], capture_output=True, text=True)
    sys.stdout.write('[refresh] make_pages.py: ' + r.stdout.strip().replace('\n', ' / ') + '\n')
    if r.returncode != 0:
        sys.stderr.write('[경고] make_pages.py 실패 (종료 코드 %d): %s\n' % (r.returncode, r.stderr[-800:])); return 5
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--page', default=DEFAULT_PAGE)
    ap.add_argument('--dry-run', dest='dry', action='store_true', default=True)
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--canary', action='store_true', help='첫 apply: DB 를 만들고 각 1행을 넣은 뒤 다시 읽어 확인, 통과하면 전체 동기화(실패하면 종료 코드 4)')
    ap.add_argument('--canary-only', action='store_true', help='--canary 통과 후 전체 동기화를 하지 않고 멈춘다')
    ap.add_argument('--no-dashboard-regen', action='store_true', help='make_dashboard.py 를 다시 실행하지 않고 기존 dashboard/ 산출물을 쓴다')
    ap.add_argument('--lb', default=None, help='공개 LB csv (기본: data/lb/ 에서 가장 최근 것)')
    ap.add_argument('--refresh', action='store_true', help='동기화 전에 analysis/notion/make_pages.py 를 실행해 status.md·decisions.md 를 다시 만든다(dry-run 에서도 쓸 수 있음, 네트워크 없음)')
    ap.add_argument('--tasks', default=TASKS)
    a = ap.parse_args(argv)
    if a.apply:
        a.dry = False
        if not os.environ.get('NOTION_API_KEY'):
            print('NOTION_API_KEY 환경 변수가 없습니다.', file=sys.stderr); return 2
    if a.refresh:
        rc = refresh_pages()
        if rc: return rc
    plan = build_plan(a)
    hs, nt_texts = build_task_hashes(a.tasks)
    core, bad_docs = safety(plan, hs)
    ok_img, skip_img = image_status(plan)
    print(f'[안전검사] tasks.jsonl 텍스트 {nt_texts}개의 {WIN}자 창 {len(hs)}개 대조')
    print(f'[안전검사] 핵심 행/페이지 겹침 {len(core)}건 {core}; 분석 문서 겹침 {len(bad_docs)}건 {bad_docs}')
    if core:
        print('겹침이 있어 --apply 를 거부합니다.', file=sys.stderr)
        if a.apply: return 3
    if a.dry:
        import urllib.request as ur
        calls = []
        real = ur.urlopen
        ur.urlopen = lambda *x, **k: calls.append(1) or (_ for _ in ()).throw(AssertionError('dry-run 중 네트워크 호출'))
        try:
            report_dry(a, plan, core, bad_docs, ok_img, skip_img)
            assert not calls, 'network call detected'
        finally:
            ur.urlopen = real
        print(f'[assert] 네트워크 호출 {len(calls)}회 (urlopen 차단 상태에서 계획 생성·출력)')
        return 0
    return apply(a, plan, bad_docs)


def report_dry(a, plan, core, bad_docs, ok_img, skip_img):
    n_up = len(plan['docs']) - len(bad_docs)
    d = plan['dash']
    print('\n== 만들 객체 (부모 페이지 %s) ==' % a.page)
    print('  DB 2개: "%s" 속성 %d개 %s / "%s" 속성 %d개 %s' % (EXP_NAME, len(exp_schema()), list(exp_schema()), SUB_NAME, len(sub_schema()), list(sub_schema())))
    for t, bl in plan['pages'].items(): print(f'  하위 페이지 "{t}"  블록 {count_blocks(bl)}개')
    if d: print(f'  하위 페이지 "{DASH_TITLE}" (부모 맨 앞, position=page_start)  블록 {count_blocks(d["blocks"])}개, 그림 {len(d["images"])}장 {[(r, os.path.getsize(os.path.join(DASH_DIR, r))) for r in d["images"]]}')
    else: print(f'  하위 페이지 "{DASH_TITLE}" 건너뜀 (make_dashboard 실패)')
    print(f'  하위 페이지 "{DOC_TITLE}" + 문서 하위 페이지 {n_up}개')
    n_pages = len(plan['pages']) + (1 if d else 0) + 1 + n_up
    print('  페이지 합계 %d개 (결정 기록·현재 상태 %d + 대시보드 %d + 분석 문서 1 + 문서별 %d)' % (n_pages, len(plan['pages']), 1 if d else 0, n_up))
    n_img = len(ok_img)
    print('\n== 행 수 ==\n  실험 %d / 제출 %d / 분석 문서 %d (겹침 제외 업로드 %d)' % (len(plan['exps']), len(plan['subs']), len(plan['docs']), n_up))
    print('\n== 분석 문서 목록 ==')
    for dd in plan['docs']:
        print('  %-34s 블록 %5d  그림 %d  %s' % (dd['title'], count_blocks(dd['blocks']), len(dd['images']), '겹침→제외' if dd['name'] in bad_docs else ''))
    print('  doc_list.txt 에 있으나 파일이 없는 문서: %s' % plan['doc_missing'])
    print('  안전 검사로 뺀 문서: %s' % bad_docs)
    print('\n== 그림 == 업로드 대상 %d개 (%s B), 건너뜀 %d개 %s' % (n_img, sum(x[2] for x in ok_img), len(skip_img), skip_img))
    print('\n== 첫 2행 요청 JSON (POST /v1/pages, 실험) ==')
    for r in plan['exps'][:2]:
        print(json.dumps({'parent': {'type': 'data_source_id', 'data_source_id': '<실험 data source id>'}, 'properties': exp_props(r)}, ensure_ascii=False)[:1200])
    print('\n== 첫 1행 요청 JSON (POST /v1/pages, 제출) ==')
    print(json.dumps({'parent': {'type': 'data_source_id', 'data_source_id': '<제출 data source id>'}, 'properties': sub_props(plan['subs'][0])}, ensure_ascii=False)[:1200])
    print('\n== DB 생성 요청 JSON (실험) ==')
    print(json.dumps({'parent': {'type': 'page_id', 'page_id': a.page}, 'title': rich(EXP_NAME), 'initial_data_source': {'properties': exp_schema()}}, ensure_ascii=False)[:900])
    print('\n== 요약 ==\n  만들 DB %d개 / 페이지 %d개 / 실험 행 %d / 제출 행 %d / 이미지 %d / 안전 검사 걸림 %d(핵심) %d(문서) / 빠진 문서 %s' % (
        2, n_pages, len(plan['exps']), len(plan['subs']), n_img, len(core), len(bad_docs), bad_docs))


if __name__ == '__main__':
    sys.exit(main())
