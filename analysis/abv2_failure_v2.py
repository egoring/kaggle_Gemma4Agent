"""abv2 실패 유형 재분석 (수치·오류 종류만 출력; 과제 문장/패치 본문은 기록하지 않음).
Usage: python3 analysis/abv2_failure_v2.py  -> analysis/abv2_failure_v2.csv + stdout 요약
입력: reviewer-bot 캐시의 abv2 records/traces/patches, results/v3_abv2/*.jsonl(V3 로컬 채점)."""
import json, glob, os, re, csv, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = Path.home() / '.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2'
BUNDLES = ['v9_budgetfit', 'v10_temp10']
recs = [json.loads(l) for l in (SRC / 'records.jsonl').read_text().splitlines() if l.strip()]
v2 = set((ROOT / 'data/valset/valset_v2.txt').read_text().split())
v3 = set((ROOT / 'data/valset/valset_v3.txt').read_text().split())
TESTPATH = re.compile(r'(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|conftest\.py$')
SHELLWRITE = re.compile(r"(cat\s*>|<<\s*['\"]?EOF|\btee\b|sed\s+-i|python3?\s+-\s*<<|python3?\s+-c\b|>\s*\S+\.py)")
rows = []
for b in BUNDLES:
    L = {json.loads(l)['instance_id']: json.loads(l) for l in (ROOT / f'results/v3_abv2/{b}.jsonl').read_text().splitlines() if l.strip()}
    for r in [x for x in recs if x['bundle'] == b]:
        iid = r['instance_id']
        t = json.loads((SRC / b / 'traces' / f'trace_{iid}.json').read_text())
        log = (SRC / b / 'logs' / f'{iid}.log').read_text(errors='replace')
        calls = []  # (idx, tool, args, obs_text)
        maxp = 0
        for s in t['steps']:
            maxp = max(maxp, (s.get('metrics') or {}).get('prompt_tokens', 0))
            for c in (s.get('tool_calls') or []):
                o = s.get('observation') or {}
                calls.append((c['function_name'], c.get('arguments') or {}, str(o.get('content', ''))))
        n = len(calls)
        ed = [c for c in calls if c[0] == 'edit_file']
        wr = [c for c in calls if c[0] == 'write_file']
        f_nomatch = f_multi = f_missing = f_ident = f_other = f_budget = 0
        for tool, a, o in ed:
            if '"status": "ok"' in o: continue
            if 'BudgetExceeded' in o: f_budget += 1  # 도구 상한 소진 뒤 호출: 편집 실패로 세지 않음
            elif 'mandatory input parameters' in o: f_missing += 1
            elif 'not found' in o: f_nomatch += 1
            elif 'occurs' in o and 'times' in o: f_multi += 1
            elif 'identical' in o: f_ident += 1
            else: f_other += 1
        wr_missing = sum(1 for tool, a, o in wr if 'mandatory input parameters' in o)
        WR = ('edit_file', 'write_file')
        def is_ok(o): return '"status": "ok"' in o
        def is_src(a):  # 소스 파일: 경로에 / 가 있고 테스트·tmp·repro 경로가 아님
            p = str(a.get('filepath', '')).strip()
            if p.startswith('./'): p = p[2:]
            if not p: return False
            return '/' in p.strip('/') and not TESTPATH.search(p) and not re.search(r'(repro|tmp|scratch|debug)', p)
        first_write = next((i + 1 for i, c in enumerate(calls) if c[0] in WR), None)  # 첫 파일 쓰기(임시 스크립트 포함)
        first_src = next((i + 1 for i, c in enumerate(calls) if c[0] in WR and is_src(c[1])), None)
        first_src_ok = next((i + 1 for i, c in enumerate(calls) if c[0] in WR and is_src(c[1]) and is_ok(c[2])), None)
        # 거부된(인수 누락) 호출의 인수 모양: 키 집합과 문자 종류만 센다(내용은 기록하지 않음)
        STD = {'filepath', 'old_string', 'new_string', 'content'}
        shape = collections.Counter(); chars = collections.Counter()
        for tool, a, o in calls:
            if tool in WR and 'mandatory input parameters' in o:
                extra = [k for k in a if k not in STD]
                miss = ','.join(k for k in ('filepath', 'old_string', 'new_string', 'content') if k not in a)
                shape[f"{tool}|missing={miss}|{'extra_keys' if extra else 'no_extra_keys'}"] += 1
                for k in extra:
                    chars['extra_key_total'] += 1
                    for nm, rx in [('triple_dq', '"""'), ('backslash', r'\\'), ('colon', ':'), ('paren', r'[()]'), ('brace', r'[{}]'), ('newline', r'\n'), ('quote', '[\'"]'), ('equals', '='), ('comma', ',')]:
                        if re.search(rx, k): chars[nm] += 1
        test_edit = sum(1 for tool, a, o in ed + wr if TESTPATH.search(str(a.get('filepath', ''))))
        # 임시 스크립트: 저장소 루트(디렉터리 없는)에 write_file, 또는 셸로 파일 작성/ python -c / heredoc
        def is_tmp(p): return bool(p) and ('/' not in p.strip('/') or re.search(r'(repro|tmp|scratch|debug)', p)) and not p.startswith(('rich/', 'fastapi/'))
        tmp_names = {str(a.get('filepath')) for tool, a, o in wr if is_tmp(str(a.get('filepath', '')))}
        tmp_write = sum(1 for tool, a, o in wr if is_tmp(str(a.get('filepath', ''))))
        # 임시 스크립트 관련 호출 = 그 파일 작성(write_file) + 그 파일을 실행·삭제하는 run_command
        tmp_run = sum(1 for tool, a, o in calls if tool == 'run_command' and any(nm in str(a.get('command', '')) for nm in tmp_names))
        tmp_calls = tmp_write + tmp_run
        tmp_shell = sum(1 for tool, a, o in calls if tool == 'run_command' and SHELLWRITE.search(str(a.get('command', ''))))
        lc = log.lower()
        ctx_over = int(maxp >= 32000 or 'context length' in lc or 'context window' in lc or 'maximum context' in lc)
        tool_cap = int(r['budget_hit'] == 'tool')  # 하네스 집계만(거부된 호출은 상한에 안 셈)
        time_cap = int(r['budget_hit'] == 'time' or (r.get('error') or '').startswith('Agent exceeded session timeout'))
        submitted = int(any(c[0] == 'submit_patch' for c in calls))
        pchars = L[iid]['patch_chars']
        # 패치에 들어간 파일 경로만 센다(본문은 읽지 않는 것이 아니라 헤더 줄만 사용)
        pf = SRC / b / 'patches' / f'{iid}.patch'
        hdr = re.findall(r'^diff --git a/(\S+) b/', pf.read_text(errors='replace'), re.M) if pf.exists() else []
        newf = re.findall(r'^diff --git a/(\S+) b/\S+\nnew file mode', pf.read_text(errors='replace'), re.M) if pf.exists() else []
        patch_files = len(hdr)
        patch_test_files = sum(1 for h in hdr if TESTPATH.search(h))
        patch_scratch_files = sum(1 for h in newf if '/' not in h or re.search(r'(repro|tmp|scratch|debug)', h))
        res = L[iid]['resolved']
        # 분류(상호배타, 우선순위): 해결 / 빈 패치 / 시간 / 도구상한 / 테스트 실패
        if res: cls = 'resolved'
        elif pchars == 0: cls = 'empty_patch'
        elif time_cap: cls = 'time_cap'
        elif tool_cap: cls = 'tool_cap'
        else: cls = 'test_fail'
        rows.append(dict(bundle=b, instance_id=iid, repo=r['repo'], in_v2=int(iid in v2), in_v3=int(iid in v3),
            kaggle_resolved=int(r['resolved']), v3_resolved=int(res), v3_class=cls, tool_calls=n, llm_calls=r['total_llm_calls'],
            agent_wall_s=r['agent_wall_s'], max_prompt_tokens=maxp, ctx_over_32k=ctx_over, tool_cap_28=tool_cap, time_cap_8min=time_cap,
            submitted=submitted, patch_chars=pchars, empty_patch=int(pchars == 0), patch_files=patch_files, patch_test_files=patch_test_files, patch_scratch_files=patch_scratch_files,
            edit_calls=len(ed), edit_fail_nomatch=f_nomatch, edit_fail_multi=f_multi, edit_fail_missing_param=f_missing,
            edit_fail_identical=f_ident, edit_fail_other=f_other, edit_after_budget_exhausted=f_budget, tmp_script_calls=tmp_calls, write_calls=len(wr), write_fail_missing_param=wr_missing,
            edit_fail_total=f_nomatch + f_multi + f_missing + f_ident + f_other,
            first_write_call=first_write, first_src_edit_call=first_src, first_src_edit_ok_call=first_src_ok,
            rej_shape=json.dumps(shape, sort_keys=True), rej_extra_key_chars=json.dumps(chars, sort_keys=True), test_file_edit=test_edit, tmp_write_file=tmp_write, tmp_shell_write=tmp_shell,
            read_calls=sum(1 for c in calls if c[0] == 'read_file'), run_calls=sum(1 for c in calls if c[0] == 'run_command'),
            budget_warning_seen=int('budget_warning' in json.dumps([c[2] for c in calls]))))
out = ROOT / 'analysis/abv2_failure_v2.csv'
with open(out, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print('rows', len(rows), '->', out)
def S(rs, k): return sum(r[k] for r in rs)
for sel, name in [(lambda r: True, 'ALL 68')] + [(lambda r, b=b: r['bundle'] == b, b) for b in BUNDLES]:
    rs = [r for r in rows if sel(r)]
    fr = [r for r in rs if not r['v3_resolved']]
    print(f"\n== {name}: n={len(rs)} v3_resolved={S(rs,'v3_resolved')} kaggle_resolved={S(rs,'kaggle_resolved')}")
    print(' class', dict(collections.Counter(r['v3_class'] for r in rs)))
    for k in ['ctx_over_32k','tool_cap_28','time_cap_8min','empty_patch','submitted','test_file_edit','tmp_write_file','tmp_shell_write','budget_warning_seen']:
        print(f'  {k}: tasks={sum(1 for r in rs if r[k])}  (unresolved tasks={sum(1 for r in fr if r[k])})')
    for k in ['edit_calls','edit_fail_total','edit_fail_nomatch','edit_fail_multi','edit_fail_missing_param','edit_fail_identical','edit_fail_other','edit_after_budget_exhausted','tmp_script_calls','write_calls','write_fail_missing_param','patch_test_files','patch_scratch_files']:
        print(f'  {k}: sum={S(rs,k)} tasks_with>=1={sum(1 for r in rs if r[k])}')
    for key in ['first_write_call', 'first_src_edit_call', 'first_src_edit_ok_call']:
        fe = sorted(r[key] for r in rs if r[key])
        print(f'  {key} median', fe[len(fe)//2] if fe else None, 'none', sum(1 for r in rs if not r[key]))
    print('  max_prompt_tokens', max(r['max_prompt_tokens'] for r in rs))
    for repo in sorted(set(r['repo'] for r in rs)):
        q = [r for r in rs if r['repo'] == repo]
        print(f'  {repo}: n={len(q)} resolved={S(q,"v3_resolved")}')

# ---- 교차표 (68건 풀링) ----
print('\n== cross-tabs (pooled 68) ==')
un = [r for r in rows if not r['v3_resolved']]; rs_ = [r for r in rows if r['v3_resolved']]
print('unresolved', len(un), 'resolved', len(rs_))
print('unresolved: tool_cap&time', sum(1 for r in un if r['tool_cap_28'] and r['time_cap_8min']), 'tool_cap only', sum(1 for r in un if r['tool_cap_28'] and not r['time_cap_8min']), 'time only', sum(1 for r in un if r['time_cap_8min'] and not r['tool_cap_28']), 'neither', sum(1 for r in un if not r['time_cap_8min'] and not r['tool_cap_28']))
print('unresolved with patch_chars>0 and submitted=0', sum(1 for r in un if r['patch_chars'] > 0 and not r['submitted']))
print('empty patch: of which tool_cap', sum(1 for r in un if r['empty_patch'] and r['tool_cap_28']), 'time_cap', sum(1 for r in un if r['empty_patch'] and r['time_cap_8min']), 'neither', sum(1 for r in un if r['empty_patch'] and not r['tool_cap_28'] and not r['time_cap_8min']))
for key in ['first_write_call', 'first_src_edit_call', 'first_src_edit_ok_call']:
  for lab, f in [('<=12', lambda r: r[key] and r[key] <= 12), ('13-20', lambda r: r[key] and 13 <= r[key] <= 20), ('>20', lambda r: r[key] and r[key] > 20), ('none', lambda r: not r[key])]:
    a = [r for r in rows if f(r)]
    print(f'{key} {lab}: n={len(a)} resolved={sum(r["v3_resolved"] for r in a)}')
# 거부된 호출의 인수 모양(키 집합·문자 종류만; 내용 없음)
sh = collections.Counter(); ch = collections.Counter(); sh_tasks = collections.defaultdict(set)
for r in rows:
    for k, v in json.loads(r['rej_shape']).items(): sh[k] += v; sh_tasks[k].add((r['bundle'], r['instance_id']))
    for k, v in json.loads(r['rej_extra_key_chars']).items(): ch[k] += v
print('rejected-call arg shapes (calls / tasks):')
for k, v in sorted(sh.items()): print('  ', k, v, len(sh_tasks[k]))
print('chars in extra (non-standard) key names, count of keys containing:', dict(sorted(ch.items())))
mp = [r for r in rows if r['edit_fail_missing_param']]
print('tasks with >=1 edit missing-param error:', len(mp), 'resolved', sum(r['v3_resolved'] for r in mp), '; with >=5:', sum(1 for r in rows if r['edit_fail_missing_param'] >= 5), 'resolved', sum(r['v3_resolved'] for r in rows if r['edit_fail_missing_param'] >= 5))
nf = [r for r in rows if r['edit_fail_nomatch'] or r['edit_fail_multi']]
print('tasks with no-match/multi-match edit failure:', len(nf), 'resolved', sum(r['v3_resolved'] for r in nf))
print('tasks with any edit failure (excl. budget):', sum(1 for r in rows if r['edit_fail_total']), 'resolved', sum(r['v3_resolved'] for r in rows if r['edit_fail_total']))
for lab, f in [('tmp_script_calls>=1', lambda r: r['tmp_script_calls'] >= 1), ('tmp_script_calls>=6', lambda r: r['tmp_script_calls'] >= 6), ('tmp_script_calls==0', lambda r: r['tmp_script_calls'] == 0)]:
    a = [r for r in rows if f(r)]
    print(f'{lab}: n={len(a)} resolved={sum(r["v3_resolved"] for r in a)} mean_tool_calls={sum(r["tool_calls"] for r in a)/max(1,len(a)):.1f}')
print('patch contains test file:', sum(1 for r in rows if r['patch_test_files']), 'resolved', sum(r['v3_resolved'] for r in rows if r['patch_test_files']), '; contains root/scratch new file:', sum(1 for r in rows if r['patch_scratch_files']), 'resolved', sum(r['v3_resolved'] for r in rows if r['patch_scratch_files']))
print('paired v9/v10 per task: both solved', sum(1 for i in set(r['instance_id'] for r in rows) if all(r['v3_resolved'] for r in rows if r['instance_id'] == i)), 'only v9', sum(1 for i in set(r['instance_id'] for r in rows) if [r['v3_resolved'] for r in rows if r['instance_id'] == i and r['bundle'] == 'v9_budgetfit'] == [1] and [r['v3_resolved'] for r in rows if r['instance_id'] == i and r['bundle'] == 'v10_temp10'] == [0]), 'only v10', sum(1 for i in set(r['instance_id'] for r in rows) if [r['v3_resolved'] for r in rows if r['instance_id'] == i and r['bundle'] == 'v9_budgetfit'] == [0] and [r['v3_resolved'] for r in rows if r['instance_id'] == i and r['bundle'] == 'v10_temp10'] == [1]), 'neither', sum(1 for i in set(r['instance_id'] for r in rows) if not any(r['v3_resolved'] for r in rows if r['instance_id'] == i)))
