"""wrongfix 유형 확정표 생성. features.json(analysis/wrongfix_features.py) + 수동 유형 판정 -> CSV.
커밋 대상 CSV에는 과제 ID·개수·비율·오류 종류 이름만 넣는다(AGENTS §2). 판정 근거 본문(정답/테스트/이슈/에이전트 패치)은 쓰지 않는다."""
import json, csv, os, statistics, collections
os.chdir('~/kaggle/gemma4-agent')
rows = [r for r in json.load(open('results/wrongfix/features.json')) if r['trace_edit_try_gold'] >= 1]
assert len(rows) == 29

A, B, C, D, E, F, G, H = ('A_편집미반영', 'B_파일파손(구문오류)', 'C_새이름·구조미구현', 'D_예외타입·메시지불일치',
                          'E_다른위치우회수정', 'F_부분구현', 'G_동작·값세부불일치', 'H_기존동작파괴')
# (bundle prefix, instance) -> (type, error_kind, not_landed_reason)
M = {
 ('v10', 'fastapi_14258'): (D, '예외타입불일치', ''), ('v9', 'fastapi_14258'): (D, '예외타입불일치', ''),
 ('v10', 'fastapi_14986'): (B, 'SyntaxError', ''), ('v9', 'fastapi_14986'): (F, 'AssertionError', ''),
 ('v10', 'fastapi_15661'): (C, 'ImportError', ''),
 ('v10', 'rich_3052'): (G, 'AssertionError', ''), ('v9', 'rich_3052'): (G, 'AssertionError', ''),
 ('v10', 'rich_3535'): (G, 'AssertionError', ''), ('v9', 'rich_3535'): (G, 'AssertionError', ''),
 ('v10', 'rich_3675'): (G, 'AssertionError', ''), ('v9', 'rich_3675'): (G, 'AssertionError', ''),
 ('v10', 'rich_3772'): (E, '프로세스종료(exit137)', ''), ('v9', 'rich_3772'): (E, '프로세스종료(exit137)', ''),
 ('v10', 'rich_3930'): (C, 'ImportError', ''), ('v9', 'rich_3930'): (C, 'ImportError', ''),
 ('v10', 'rich_3934'): (E, 'AssertionError', ''),
 ('v10', 'rich_3942'): (F, 'AssertionError', ''),
 ('v10', 'rich_4006'): (F, 'AssertionError', ''), ('v9', 'rich_4006'): (F, 'AssertionError', ''),
 ('v10', 'rich_4077'): (G, 'AssertionError', ''),
 ('v9', 'rich_3180'): (H, 'AssertionError', ''),
 ('v9', 'rich_3938'): (C, 'AttributeError', ''),
 # 편집이 패치에 반영되지 않은 7건 (숨은 테스트 실패 = 빈 패치와 같은 원인)
 ('v10', 'rich_3063'): (A, 'AssertionError', 'edit_file old_string 불일치'),
 ('v9', 'rich_3063'): (A, 'AssertionError', 'edit_file 필수인자(old_string) 누락 반복'),
 ('v9', 'rich_3934'): (A, 'AssertionError', 'edit_file 필수인자(old_string) 누락 반복'),
 ('v10', 'rich_3471'): (A, 'IndexError', '도구 호출 예산 소진(edit 거부)'),
 ('v9', 'fastapi_14851'): (A, 'TypeError', '도구 호출 예산 소진(edit 거부)'),
 ('v9', 'rich_3777'): (A, 'AssertionError', '도구 호출 예산 소진(edit 거부)'),
 ('v9', 'rich_3942'): (A, 'AssertionError', '도구 호출 예산 소진(edit 거부)'),
}
# 이슈 문장에 테스트가 쓰는 정확한 이름(환경변수·인수 이름 등)이 있었는지(사람 판정, 있음/없음)
ISSUE_NAME = {'rich_3052', 'rich_3675', 'fastapi_14851', 'rich_3777'}
out = []
for r in sorted(rows, key=lambda x: (x['instance_id'], x['bundle'])):
    p = 'v10' if r['bundle'].startswith('v10') else 'v9'
    t, ek, why = M[(p, r['instance_id'])]
    landed = r['hit_files'] >= 1
    out.append(dict(
        bundle=r['bundle'], instance_id=r['instance_id'], repo=r['repo'], type=t, landed_in_patch=int(landed),
        not_landed_reason=why, error_kind=ek, hidden_fail_tests=r['fail_tests'],
        gold_src_files=r['gold_src_files'], agent_hit_src_files=r['hit_files'], file_count_match=int(r['agent_src_files'] == r['gold_src_files']),
        gold_hunks=r['gold_hunks'], hunks_covered=r['hunks_covered'],
        hunk_cover_ratio=round(r['hunks_covered'] / r['gold_hunks'], 2) if r['gold_hunks'] else '',
        gold_src_changed_lines=r['gold_src_lines'], agent_src_changed_lines=r['agent_src_lines'], size_ratio=r['size_ratio'] if landed else '',
        issue_has_exact_name=int(r['instance_id'] in ISSUE_NAME),
        agent_post_edit_checks=r['post_edit_runs'], agent_post_edit_last_ok=('' if r['post_edit_last_pass'] is None else int(r['post_edit_last_pass'])),
        agent_ran_pytest=int(r['ran_pytest'] > 0), tool_cap=int(r['tool_cap']), time_cap=int(r['time_cap']), v3_class=r['v3_class']))
cols = list(out[0])
for path in ('results/wrongfix/wrongfix.csv', 'analysis/wrongfix_types.csv'):
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(out)

# ---- aggregates ----
print('n runs', len(out), 'tasks', len({o['instance_id'] for o in out}))
print('landed', sum(o['landed_in_patch'] for o in out))
ct = collections.Counter(o['type'] for o in out)
print(sorted(ct.items()), sum(ct.values()))
L = [o for o in out if o['landed_in_patch']]
print('landed tasks unique', len({o['instance_id'] for o in L}), ' by bundle', collections.Counter(o['bundle'][:3] for o in L))
print('29 by bundle', collections.Counter(o['bundle'][:3] for o in out), ' tasks by repo', collections.Counter((o['repo']) for o in out))
print('self check: landed with >=1 post-edit run', sum(1 for o in L if o['agent_post_edit_checks'] > 0), ' last ok', sum(1 for o in L if o['agent_post_edit_last_ok'] == 1), ' last not ok', sum(1 for o in L if o['agent_post_edit_last_ok'] == 0), ' none', sum(1 for o in L if o['agent_post_edit_checks'] == 0))
print('  self-check ok by type', collections.Counter(o['type'] for o in L if o['agent_post_edit_last_ok'] == 1))
print('caps: any', sum(1 for o in out if o['tool_cap'] or o['time_cap']), 'tool', sum(o['tool_cap'] for o in out), 'time', sum(o['time_cap'] for o in out), ' landed with cap', sum(1 for o in L if o['tool_cap'] or o['time_cap']))
print('  not landed with cap', sum(1 for o in out if not o['landed_in_patch'] and (o['tool_cap'] or o['time_cap'])))
print('file count match (landed)', sum(o['file_count_match'] for o in L), '/', len(L))
hr = [o['hunk_cover_ratio'] for o in L]; sr = [o['size_ratio'] for o in L]
print('hunk cover ratio median', statistics.median(hr), 'mean', round(statistics.mean(hr), 2), ' full cover(=1.0):', sum(1 for x in hr if x == 1.0), ' zero:', sum(1 for x in hr if x == 0))
print('size ratio median', statistics.median(sr), ' <0.5:', sum(1 for x in sr if x < 0.5), ' 0.5-1.5:', sum(1 for x in sr if 0.5 <= x <= 1.5), ' >1.5:', sum(1 for x in sr if x > 1.5))
print('error kinds (landed)', collections.Counter(o['error_kind'] for o in L))
print('issue name present (29 runs)', sum(o['issue_has_exact_name'] for o in out), ' landed', sum(o['issue_has_exact_name'] for o in L))
print('hidden fail tests landed: total', sum(o['hidden_fail_tests'] for o in L), 'median', statistics.median(o['hidden_fail_tests'] for o in L))
# pairs
bytask = collections.defaultdict(dict)
for o in out: bytask[o['instance_id']][o['bundle'][:3]] = o
both = {k: v for k, v in bytask.items() if len(v) == 2}
print('pair tasks (both bundles in 29):', len(both), sorted(both))
same = [k for k, v in both.items() if v['v9_']['type'] == v['v10']['type']] if 'v9_' in next(iter(both.values())) else []
print('same type', len(same), sorted(same), ' diff', sorted(set(both) - set(same)))
bl = {k: v for k, v in both.items() if v['v9_']['landed_in_patch'] and v['v10']['landed_in_patch']}
sl = [k for k, v in bl.items() if v['v9_']['type'] == v['v10']['type']]
print('both landed pairs', len(bl), 'same type', len(sl), sorted(set(bl) - set(sl)))
print('v9 only tasks', sorted(k for k, v in bytask.items() if list(v) == ['v9_']), ' v10 only', sorted(k for k, v in bytask.items() if list(v) == ['v10']))
