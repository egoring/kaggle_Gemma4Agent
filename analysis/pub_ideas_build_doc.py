"""docs/pub_ideas.md 생성: analysis/pub_ideas_doc.tmpl.md 의 <!--GEN:이름--> 표식을 inventory.csv 등에서 만든 표로 치환."""
import csv, re, io, json, collections, subprocess, sys
rows = list(csv.DictReader(open('analysis/pub_ideas/inventory.csv')))
FAM = {  # 프롬프트 계열(수동 분류: system_prompt_sha 와 diff 확인 결과)
 'F1 Budget-Fit(v9 동일)': ['verracodeguacas', 'dmitriigluzdov__gemma-4-public', 'dmitriigluzdov__gemma-4-task', 'leoprovorov__gemma-4-agent-working', 'lucifer19__agentic', 'matterhorn3838__gemma-gemini', 'leoprovorov__gemma-4-the-complete-guide-expanded'],
 'F2 SuperAgent(이슈=명세)': ['jvnhonglei', 'matterhorn3838__gemma-4-superagent'],
 'F3 budget-aware(v13 계열)': ['flexonafft', 'prvsiyan', 'shorooghahmadi', 'evgendvorkin', 'honghanhhh', 'lynnsakurai'],
 'F4 contract-first 6도구': ['davis0178', 'hitarthjain0', 'robinamirbahar', 'juna1013', 'samvalladares', 'leoprovorov__gemma-4-the-complete-guide-expanded-full', 'leoprovorov__single-agent-anytime-patch'],
 'F5 기타 단일/소형': ['nihilisticneuralnet', 'zhukovoleksiy', 'denpugovkin', 'boristown'],
 'F6 공식/초기 분석기 구조': ['romanrozen', 'ryanholbrook__getting', 'lucifer19__black', 'haideptry', 'mizeroluckygall', 'nursrijan', 'proamari', 'avikdas567__dual', 'hsiaosuan'],
}
def fam(slug):
    best = None
    for f, keys in FAM.items():
        for k in keys:
            if slug.startswith(k) and (best is None or len(k) > best[1]): best = (f, len(k))
    return best[0] if best else '분석/비번들'
def tools_short(t):
    if not t: return '-'
    ts = t.split(';'); n = len(ts)
    g = sum(1 for x in ts if x in ('get_code_neighbors', 'search_similar_code', 'get_code_subgraph'))
    return f"{n}" + (f" (그래프 {g})" if g else '') + ('+agent_tool' if 'agent_tool' in ts else '')
def cell(x): return (x or '-').replace('|', '/')
def inv_table():
    out = ['| # | 노트북 | 현재/최고(버전수) | 계열 | T / thinking / 출력 | eval(timeout/도구/분/턴) | 도구 | 서브에이전트·스킬·어댑터 | 프롬프트 글자수 · 우리와 동일 |', '|---|---|---|---|---|---|---|---|---|']
    for i, r in enumerate(rows, 1):
        sc = f"{r['page_current'] or '-'} / {r['page_best'] or '-'} ({r['page_version'] or '?'})"
        if not r.get('system_prompt_sha'):
            samp = '번들 없음'; ev = '-'; tl = '-'; sas = '-'; pc = '-'
        else:
            samp = f"T{r['temperature'] or '-'} k{r['top_k'] or '-'} / {r['thinking_budget'] or '-'}{'+' if r['include_thoughts']=='true' else ''} / {r['max_output_tokens'] or '-'}"
            ev = '/'.join(r[k] or '-' for k in ['eval_timeout_s', 'eval_max_tool_calls', 'eval_max_time_min', 'eval_max_turns'])
            if ev == '-/-/-/-': ev = '없음(기본값)'
            tl = tools_short(r['tools'])
            sas = f"{'서브:'+r['sub_agents'].replace('.yaml','') if r['sub_agents']!='none' else '-'} · {'스킬:'+r['skills'] if r['skills']!='none' else '-'} · {'어댑터:'+r['adapters'] if r['adapters']!='none' else '-'}"
            same = 'v9' if r['identical_prompt_to_v9'] == '1' else ('v13' if r['identical_prompt_to_v13'] == '1' else f"유사도 v9 {r['prompt_sim_v9']}/v13 {r['prompt_sim_v13']}")
            pc = f"{r['prompt_chars']} · {same}"
        out.append(f"| {i} | {r['ref']} | {sc} | {fam(r['slug'])} | {samp} | {ev} | {tl} | {sas} | {pc} |")
    return '\n'.join(out)
def counts():
    hb = [r for r in rows if r.get('system_prompt_sha')]
    C = collections.Counter
    out = []
    out.append(f"- 번들 추출 성공 {len(hb)}/{len(rows)}; 계열: " + ', '.join(f"{k} {v}" for k, v in sorted(C(fam(r['slug']) for r in rows).items())))
    out.append(f"- temperature: " + ', '.join(f"{k or '없음'}={v}" for k, v in C(r['temperature'] for r in hb).most_common()) + f"; top_p: " + ', '.join(f"{k or '없음'}={v}" for k, v in C(r['top_p'] for r in hb).most_common()) + f"; top_k 지정 {sum(1 for r in hb if r['top_k'])}")
    out.append(f"- thinking_budget/include_thoughts: " + ', '.join(f"{k[0] or '없음'}/{k[1] or '-'}={v}" for k, v in C((r['thinking_budget'], r['include_thoughts']) for r in hb).most_common()) + "; max_output_tokens: " + ', '.join(f"{k or '없음'}={v}" for k, v in C(r['max_output_tokens'] for r in hb).most_common()))
    out.append(f"- eval_config(timeout/도구/분/턴) 상위: " + '; '.join(f"{'/'.join(x or '-' for x in k)}={v}" for k, v in C((r['eval_timeout_s'], r['eval_max_tool_calls'], r['eval_max_time_min'], r['eval_max_turns']) for r in hb).most_common(6)))
    out.append(f"- 선언 도구 수: " + ', '.join(f"{k}개={v}" for k, v in sorted(C(len(r['tools'].split(';')) if r['tools'] else 0 for r in hb).items())) + f"; 그래프 도구 3개 선언 {sum(1 for r in hb if 'get_code_subgraph' in r['tools'])}, 미선언 {sum(1 for r in hb if r['tools'] and 'get_code_subgraph' not in r['tools'])}")
    out.append(f"- 서브에이전트 {sum(1 for r in hb if r['sub_agents']!='none')}, 스킬 {sum(1 for r in hb if r['skills']!='none')}, 어댑터 {sum(1 for r in hb if r['adapters']!='none')}")
    out.append(f"- 프롬프트가 v9와 바이트 동일 {sum(1 for r in hb if r['identical_prompt_to_v9']=='1')}, v13과 동일 {sum(1 for r in hb if r['identical_prompt_to_v13']=='1')}; agent.yaml이 v9와 동일 {sum(1 for r in hb if r['agent_yaml_identical_v9']=='1')}")
    return '\n'.join(out)
def cat_table():
    return subprocess.run([sys.executable, 'analysis/pub_ideas_categories.py'], capture_output=True, text=True).stdout
def abv2_table():
    return open('analysis/abv2_failure_v2.summary.txt').read()
tmpl = open('analysis/pub_ideas_doc.tmpl.md').read()
gens = {'inventory': inv_table, 'counts': counts, 'categories': cat_table, 'abv2_summary': abv2_table}
for k, f in gens.items(): tmpl = tmpl.replace(f'<!--GEN:{k}-->', f().rstrip())
open('docs/pub_ideas.md', 'w').write(tmpl)
print('docs/pub_ideas.md', len(tmpl), 'chars')
