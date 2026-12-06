"""wrongfix: per-task features for abv2 V3-unresolved tasks. Output: results/wrongfix/features.json (gitignored)."""
import json, os, re, csv, glob
ROOT = '~/kaggle/gemma4-agent'
os.chdir(ROOT)
H = os.path.expanduser('~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/')
OUTDIR = {'v9_budgetfit': H + 'v9_budgetfit/', 'v10_temp10': H + 'v10_temp10/'}
tasks = {}
for l in open('data/raw/tasks.jsonl'):
    t = json.loads(l); tasks[t['instance_id']] = t
v3 = {}
for b in OUTDIR:
    for l in open(f'results/v3_abv2/{b}.jsonl'):
        r = json.loads(l); v3[(b, r['instance_id'])] = r
fail = {(r['bundle'], r['instance_id']): r for r in csv.DictReader(open('analysis/abv2_failure_v2.csv'))}


def is_src(p):
    if re.search(r'(^|/)(tests?|docs|docs_src)/', p) or os.path.basename(p).startswith('test_') or p.endswith(('.md', '.txt', '.rst')):
        return False
    return p.endswith('.py')


def parse_diff(txt):
    """-> {file: [(old_start, old_len, funcname, added_lines, removed_lines)]}"""
    files = {}; cur = None; h = None
    for ln in txt.splitlines():
        m = re.match(r'diff --git a/(.*?) b/(.*)', ln) or re.match(r'\+\+\+ b/(.*)', ln)
        if m: cur = m.group(m.lastindex); files.setdefault(cur, []); h = None; continue
        m = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)', ln)
        if m and cur is not None:
            h = [int(m.group(1)), int(m.group(2) or 1), m.group(5).strip(), [], []]
            files[cur].append(h); continue
        if h is not None:
            if ln.startswith('+') and not ln.startswith('+++'): h[3].append(ln[1:])
            elif ln.startswith('-') and not ln.startswith('---'): h[4].append(ln[1:])
    return files


def funcname(hdr):
    m = re.search(r'(?:def|class)\s+(\w+)', hdr)
    return m.group(1) if m else (hdr or None)


def nlines(files, only=None):
    n = 0
    for f, hs in files.items():
        if only and not only(f): continue
        for h in hs: n += len(h[3]) + len(h[4])
    return n


def overlap(a, b):
    return a[0] <= b[0] + max(b[1], 1) - 1 and b[0] <= a[0] + max(a[1], 1) - 1


def parse_log(txt):
    """failed tests + error lines."""
    fails = []
    for m in re.finditer(r'^(FAILED|ERROR) (\S+)(?: - (.*))?$', txt, re.M):
        fails.append((m.group(1), m.group(2), (m.group(3) or '')))
    errs = re.findall(r'^E\s+(\w*(?:Error|Exception|Warning))\b', txt, re.M)
    summ = re.findall(r'=+ (.*?(?:passed|failed|error).*?) in [\d.]+s', txt)
    return fails, errs, (summ[-1] if summ else '')


def trace_info(path, gsrc=()):
    d = json.load(open(path))
    steps = d['steps']
    ran_pytest = 0; pytest_res = []; scripts = 0; script_res = []; ed_ok = set(); ed_try = set(); rd = set()
    first_ok = None; post = []; post_pt = []
    for si, s in enumerate(steps):
        for tc in s.get('tool_calls', []) or []:
            fn = tc['function_name']; fp = tc['arguments'].get('filepath')
            obs0 = (s.get('observation') or {}).get('content', '') or ''
            if fp in gsrc:
                if fn == 'read_file': rd.add(fp)
                if fn in ('edit_file', 'write_file'):
                    ed_try.add(fp)
                    if '"status": "ok"' in obs0[:40]:
                        ed_ok.add(fp)
                        if first_ok is None: first_ok = si
            if fn != 'run_command': continue
            cmd = tc['arguments'].get('command', '')
            obs = (s.get('observation') or {}).get('content', '') or ''
            ok = '"status": "ok"' in obs[:40]
            low = obs.lower()
            bad = (not ok) or 'traceback' in low or ' failed' in low or 'assertionerror' in low or 'error' in low[:200]
            if first_ok is not None and re.search(r'pytest|python3?\b', cmd) and not re.search(r'\bsed\b|\bgrep\b|\bcat\b', cmd[:12]):
                post.append(not bad)
                if 'pytest' in cmd: post_pt.append(not bad)
            if re.search(r'pytest', cmd):
                ran_pytest += 1; pytest_res.append(not bad)
            elif re.search(r'\bpython3?\b', cmd):
                scripts += 1; script_res.append(not bad)
    return dict(post_edit_runs=len(post), post_edit_last_pass=(post[-1] if post else None), post_edit_pytest=len(post_pt),
                trace_read_gold=len(rd), trace_edit_try_gold=len(ed_try), trace_edit_ok_gold=len(ed_ok), ran_pytest=ran_pytest, last_pytest_pass=(pytest_res[-1] if pytest_res else None),
                ran_script=scripts, last_script_pass=(script_res[-1] if script_res else None),
                n_steps=len(steps))


def quoted_tokens(issue):
    toks = set(re.findall(r'`([^`\n]{3,80})`', issue)) | set(re.findall(r'"([^"\n]{4,80})"', issue))
    return {t.strip() for t in toks}


rows = []
for (b, iid), r in sorted(v3.items()):
    if r['resolved']: continue
    t = tasks[iid]
    pf = OUTDIR[b] + f'patches/{iid}.patch'
    ptxt = open(pf).read() if os.path.exists(pf) else ''
    gold = parse_diff(t['patch']); agent = parse_diff(ptxt)
    gsrc = {f for f in gold if is_src(f)}
    asrc = {f for f in agent if is_src(f)}
    hit = gsrc & asrc
    row = dict(bundle=b, instance_id=iid, repo=t['repo'], v3_class=fail[(b, iid)]['v3_class'],
               agent_src_files=len(asrc), gold_src_files=len(gsrc), hit_files=len(hit),
               tool_cap=fail[(b, iid)]['tool_cap_28'], time_cap=fail[(b, iid)]['time_cap_8min'],
               submitted=fail[(b, iid)]['submitted'], empty=fail[(b, iid)]['empty_patch'])
    # function / hunk coverage
    gfun = set(); gh = []; ah = []
    for f in gsrc:
        for h in gold[f]: gfun.add((f, funcname(h[2]))); gh.append((f, h))
    afun = set()
    for f in asrc:
        for h in agent[f]: afun.add((f, funcname(h[2]))); ah.append((f, h))
    row['gold_funcs'] = len(gfun); row['func_touched'] = len(gfun & afun)
    row['gold_hunks'] = len(gh)
    cov = 0
    for f, h in gh:
        if any(f == f2 and overlap(h, h2) for f2, h2 in ah): cov += 1
    row['hunks_covered'] = cov
    row['gold_src_lines'] = nlines(gold, is_src); row['agent_src_lines'] = nlines(agent, is_src)
    row['size_ratio'] = round(row['agent_src_lines'] / row['gold_src_lines'], 2) if row['gold_src_lines'] else None
    # log
    lg = f'results/v3_abv2/{b}.logs/{iid}.log'
    ltxt = open(lg).read() if os.path.exists(lg) else ''
    fails, errs, summ = parse_log(ltxt)
    row['fail_tests'] = len(fails); row['err_types'] = sorted(set(errs)); row['summary'] = summ
    row['fail_names'] = [f[1] for f in fails]; row['fail_msgs'] = [f[2][:120] for f in fails]
    # F2P-ish: failing test functions added/changed in test_patch
    tp_funcs = set(re.findall(r'^\+\s*(?:async )?def (test\w+)', t['test_patch'], re.M))
    f2p = [n for n in row['fail_names'] if n.split('::')[-1].split('[')[0] in tp_funcs]
    row['fail_in_new_tests'] = len(f2p); row['fail_other_tests'] = len(fails) - len(f2p)
    # issue exact tokens
    toks = quoted_tokens(t['problem_statement'])
    goldadd = '\n'.join(l for hs in gold.values() for h in hs for l in h[3]) + '\n' + '\n'.join(re.findall(r'^\+(.*)$', t['test_patch'], re.M))
    agentadd = '\n'.join(l for hs in agent.values() for h in hs for l in h[3])
    exact = [x for x in toks if x in goldadd]
    row['issue_exact_tokens'] = len(exact); row['issue_exact_missing_in_agent'] = len([x for x in exact if x not in agentadd])
    row['_exact'] = exact
    # trace
    tp = OUTDIR[b] + f'traces/trace_{iid}.json'
    if os.path.exists(tp): row.update(trace_info(tp, gsrc))
    rows.append(row)

os.makedirs('results/wrongfix', exist_ok=True)
json.dump(rows, open('results/wrongfix/features.json', 'w'), indent=1, default=list)
print(len(rows), 'unresolved')
print('unresolved with >=1 hit file:', sum(1 for r in rows if r['hit_files'] >= 1))
for k in ('trace_read_gold', 'trace_edit_try_gold', 'trace_edit_ok_gold'):
    print(k, '>=1:', sum(1 for r in rows if r.get(k, 0) >= 1))
print('final-patch hit OR trace edit ok:', sum(1 for r in rows if r['hit_files'] >= 1 or r.get('trace_edit_ok_gold', 0) >= 1))
print('final-patch hit OR trace edit try:', sum(1 for r in rows if r['hit_files'] >= 1 or r.get('trace_edit_try_gold', 0) >= 1))
print('read or hit:', sum(1 for r in rows if r['hit_files'] >= 1 or r.get('trace_read_gold', 0) >= 1))
import sys; sys.exit(0)
for r in rows:
    print(r['bundle'][:3], r['instance_id'], r['v3_class'], 'hit', r['hit_files'], '/', r['gold_src_files'], 'a', r['agent_src_files'],
          'hunks', r['hunks_covered'], '/', r['gold_hunks'], 'fn', r['func_touched'], '/', r['gold_funcs'], 'sz', r['size_ratio'],
          'F', r['fail_tests'], r['fail_in_new_tests'], r['err_types'][:3], 'tok', r['issue_exact_tokens'], r['issue_exact_missing_in_agent'],
          'pt', r.get('ran_pytest'), r.get('last_pytest_pass'), 'sc', r.get('ran_script'), r.get('last_script_pass'))
