# Analyze lora_index.csv (Kaggle dataset dmitriigluzdov/gemma-4-serving-and-lora-verification-kit): per-tier counts, competition-repo and valset overlap
import csv, json, os, re, statistics, collections
D = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(D + '/../..')
VAL = set()
for f in ('valset_v4', 'valset_v2', 'valset_v3b'):
    for l in open(f'{ROOT}/data/valset/{f}.txt'):
        if l.strip(): VAL.add(l.strip().lower())
COMP = {'fastapi/fastapi': 'fastapi', 'textualize/rich': 'rich', 'psf/requests': 'requests', 'encode/httpx': 'httpx', 'tiangolo/fastapi': 'fastapi', 'willmcgugan/rich': 'rich', 'kennethreitz/requests': 'requests'}
rows = list(csv.DictReader(open(D + '/kaggle_meta/dm/lora_index.csv', newline='')))
out = {'n_rows': len(rows), 'columns': list(rows[0].keys()), 'tiers': {}}
def pct(a, q):
    a = sorted(a); return a[min(len(a) - 1, int(q * len(a)))] if a else None
for tier in sorted(set(r['tier'] for r in rows)):
    rs = [r for r in rows if r['tier'] == tier]
    comp = [r for r in rs if r['repository'].lower() in COMP]
    # also tail-match: repository name (after '/') equals fastapi/rich/requests/httpx for any owner (forks)
    tail = [r for r in rs if r['repository'].lower().rsplit('/', 1)[-1] in ('fastapi', 'rich', 'requests', 'httpx')]
    valhits = []
    for r in rs:
        m = re.match(r'(.+?)__(.+)-(\d+)$', r['issue'])
        if m:
            nm = m.group(2).lower()
            if f'{nm}_{m.group(3)}' in VAL and nm in ('fastapi', 'rich', 'requests', 'httpx'): valhits.append(r['issue'])
    ctx = [int(r['max_context_tokens']) for r in rs if r['max_context_tokens']]
    tc = [int(r['tool_calls']) for r in rs if r['tool_calls']]
    st = [int(r['steps']) for r in rs if r['steps']]
    pos = sum(1 for r in rs if r['positive'] == '1')
    out['tiers'][tier] = dict(rows=len(rs), positive=pos, distinct_issues=len(set(r['issue'] for r in rs)), distinct_repos=len(set(r['repository'] for r in rs)),
        comp_repo_rows=len(comp), comp_tail_name_rows=len(tail), comp_tail_repos=sorted(set(r['repository'] for r in tail)),
        comp_issues=sorted(set(r['issue'] for r in comp))[:40], valset_hits=valhits,
        generating_model=dict(collections.Counter(r['generating_model'] for r in rs)), repo_license=dict(collections.Counter(r['repository_license'] for r in rs).most_common(8)),
        tool_calls=dict(median=statistics.median(tc) if tc else None, p90=pct(tc, .9), max=max(tc) if tc else None),
        max_ctx_tokens=dict(median=statistics.median(ctx) if ctx else None, p90=pct(ctx, .9), max=max(ctx) if ctx else None,
                            frac_le_32768=sum(c <= 32768 for c in ctx) / len(ctx) if ctx else None, frac_le_16384=sum(c <= 16384 for c in ctx) / len(ctx) if ctx else None))
    # distinct non-competition resolved issues
    out['tiers'][tier]['distinct_issues_excl_comp'] = len(set(r['issue'] for r in rs) - set(r['issue'] for r in comp))
    out['tiers'][tier]['rows_excl_comp'] = len(rs) - len(comp)
json.dump(out, open(D + '/lora_kit_index_stats.json', 'w'), indent=1)
for t, v in out['tiers'].items():
    print(t, {k: v[k] for k in ('rows', 'positive', 'distinct_issues', 'distinct_repos', 'comp_repo_rows', 'comp_tail_name_rows', 'comp_tail_repos', 'valset_hits', 'rows_excl_comp', 'distinct_issues_excl_comp', 'generating_model', 'tool_calls', 'max_ctx_tokens')})
