"""inventory.csv 생성: 공개 노트북 43개 × 대표 번들 1개(+변형 수). 우리 v9/v10/v13과 파일 단위로 대조."""
import os, re, json, csv, hashlib, difflib
BASE = 'analysis/pub_ideas'
raw = json.load(open(f'{BASE}/_raw_bundles.json'))
page = json.load(open('analysis/pub_ideas/_nbpage.json')); page2 = json.load(open('analysis/pub_ideas/_nbpage2.json'))
LB_TABLE = {  # reviewer가 10/28에 모은 값(과제 본문 표) — 페이지 확인값과 대조
 'flexonafft/gemma-4-budget-aware-coding-agent-v2': ('0.22', '0.22 (V10)', 10), 'prvsiyan/gemma-and-the-shape-of-doubt': ('-', '0.20 (V32)', 47),
 'jvnhonglei/gemma-4-superagent-reproduction': ('0.20', '0.20', 1), 'evgendvorkin/can-gemma-4-become-a-software-engineer': ('-', '0.18 (V16)', 29),
 'verracodeguacas/gemma-4-agent-budget-fit-single-agent': ('0.18', '0.18', 5), 'lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue': ('0.15', '0.18 (V2)', 4),
 'leoprovorov/single-agent-anytime-patch': ('-', '0.17 (V4)', 8), 'nihilisticneuralnet/gemma-4-developer-agent-direct-code-verifier': ('-', '0.17 (V22)', 26),
 'dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence': ('0.15', '0.18', 8)}
def rd(p):
    try: return open(p, errors='replace').read()
    except Exception: return ''
def sha(s): return hashlib.sha256(s.encode()).hexdigest()[:8]
ours = {}
for n in ['v9_budgetfit', 'v10_temp10', 'v13_pub022']:
    ours[n] = {'prompt': rd(f'submissions/{n}/prompts/system.md'), 'agent': rd(f'submissions/{n}/agent.yaml')}
FLAGS = {  # 프롬프트 규칙 범주 탐지(정규식, 존재 여부만; 수동 전수 검증은 안 함 — 이름 붙은 노트북만 diff로 확인)
 'edit_deadline': r'by (your |the )?\d+(st|nd|rd|th)? (tool )?call|by call \d+|must have edited|make your first (concrete )?source edit|first source edit within',
 'edit_fail_recovery': r'(no match|multiple match|old_string).{0,260}(retry|re-?read|smaller unique|shorter unique)|never repeat an identical',
 'heredoc_edit': r"heredoc|python3? - <<",
 'search_batching': r'combine independent|bounded independent|one run_command|single run_command|in one run_command',
 'contract_first': r'character for character|character-for-character|# ?contract|contract[ -]first|step 0',
 'forbid_graph_tools': r"(never|do not|don't|avoid) use .{0,40}(search_similar_code|get_code_neighbors|get_code_subgraph)|graph tools are not available",
 'context_saving': r'\| head|head -\d+|sed -n|at most \d+ lines|about \d+ lines|limit each search|older tool outputs are dropped|context (is|as) a limited',
 'one_check_only': r'(at most one|one focused|one targeted|single targeted|never run (a )?full test|never run bare|never run a full)',
 'submit_when_edit_exists': r'(submit once|submit as soon|not the grader|an edit that exists counts|edit made in time counts|even if you never call)',
 'mentions_tmp': r'(/tmp)',
 'no_test_edit': r'(never|do not).{0,40}(create|modify|edit|delete).{0,40}test',
 'no_repro_files': r'never create a file|do not create .{0,20}(repro|script)|no (repro|temporary) (file|script)',
 'think_brief': r'think in one or two sentences|think briefly',
 'time_budget_aware': r'get_status|time_seconds_remaining|time (left|remaining)|elapsed',
 'parallel_impl_hint': r'parallel implementations|sync and async',
}
rows = []
for d, v in sorted(raw.items()):
    pg = page.get(v['ref'], {}); p2 = page2.get(v['ref'], {})
    seg = p2.get('seg') or ''
    mp = re.search(r'Public Score[ |]+([0-9.]+)', seg); mb = re.search(r'Best Score[ |]+([0-9.]+(?: V\d+)?)', seg)
    cur = mp.group(1) if mp else None; best = mb.group(1) if mb else None
    mv = re.search(r'Version\s+(\d+)\s+of\s+(\d+)', p2.get('version') or '')
    ver = mv.group(2) if mv else ''
    lt = LB_TABLE.get(v['ref'])
    bs = v['bundles']
    main = None
    for b in bs:
        if b['dir'].endswith('_x/submission'): main = b; break
    if main is None and bs: main = bs[0]
    row = dict(slug=d, ref=v['ref'], title=(v.get('title') or '')[:70], page_current=cur or '', page_best=best or '', page_version=ver or '',
               reviewer_table='/'.join(map(str, lt)) if lt else '', license_page=pg.get('license') or '', bundle_dir=main['dir'] if main else '', n_bundle_variants=len(bs))
    if main:
        base = os.path.join(BASE, d)
        sysp = rd(os.path.join(base, main['dir'], 'prompts/system.md')) or ''.join(rd(os.path.join(base, main['dir'], p)) for p in main['prompts'])
        ag = rd(os.path.join(base, main['dir'], 'agent.yaml'))
        row.update(model=main['model'] or '', temperature=main['sampling']['temperature'], top_p=main['sampling']['top_p'], top_k=main['sampling']['top_k'],
                   max_output_tokens=main['sampling']['max_output_tokens'], thinking_budget=main['sampling']['thinking_budget'], include_thoughts=main['sampling']['include_thoughts'],
                   eval_timeout_s=main['eval_config']['timeout_seconds'], eval_max_tool_calls=main['eval_config']['max_tool_calls'], eval_max_time_min=main['eval_config']['max_time_minutes'], eval_max_turns=main['eval_config']['max_turns'],
                   tools=';'.join(main['tools_in_agent_yaml']), n_files=main['n_files'], sub_agents=';'.join(x.split('/')[-1] for x in main['sub_agents']) or 'none',
                   skills=';'.join(main['skills']) or 'none', adapters=';'.join(main['adapters']) or 'none', prompt_files=len(main['prompts']), prompt_chars=main['prompt_chars'],
                   system_prompt_sha=sha(sysp), identical_prompt_to_v9=int(sysp == ours['v9_budgetfit']['prompt']), identical_prompt_to_v13=int(sysp == ours['v13_pub022']['prompt']),
                   prompt_sim_v9=round(difflib.SequenceMatcher(None, sysp[:6000], ours['v9_budgetfit']['prompt'][:6000]).ratio(), 2) if sysp else '',
                   prompt_sim_v13=round(difflib.SequenceMatcher(None, sysp[:6000], ours['v13_pub022']['prompt'][:6000]).ratio(), 2) if sysp else '',
                   agent_yaml_identical_v9=int(ag == ours['v9_budgetfit']['agent']))
        allp = sysp + ''.join(rd(os.path.join(base, main['dir'], p)) for p in main['prompts'] if p != 'prompts/system.md')
        for k, pat in FLAGS.items(): row['kw_' + k] = int(bool(re.search(pat, allp, re.I)))
    rows.append(row)
cols = []
for r in rows:
    for k in r:
        if k not in cols: cols.append(k)
with open('analysis/pub_ideas/inventory.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print('rows', len(rows), 'with bundle', sum(1 for r in rows if r.get('system_prompt_sha')))
# 요약 출력
import collections
g = collections.defaultdict(list)
for r in rows:
    if r.get('system_prompt_sha'): g[r['system_prompt_sha']].append(r['slug'].split('__')[0])
for k, v in sorted(g.items(), key=lambda x: -len(x[1])): print(k, len(v), v)
