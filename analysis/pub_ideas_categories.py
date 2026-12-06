import csv,re,sys
sys.path.insert(0,'analysis')
rows=[r for r in csv.DictReader(open('analysis/pub_ideas/inventory.csv')) if r.get('system_prompt_sha')]
ks=[k for k in rows[0] if k.startswith('kw_')]
# 우리 번들도 같은 정규식으로
src=open('analysis/pub_ideas_inventory.py').read()
ns={}
exec(src[src.index('FLAGS = {'):src.index('rows = []')],{},ns)
FL=ns['FLAGS']
ours={n:open(f'submissions/{n}/prompts/system.md').read() for n in ['v9_budgetfit','v13_pub022']}
print('| 범주(정규식 탐지) | 공개 번들 노트북 수 /%d | v9 | v13 | 노트북 |'%len(rows))
print('|---|---|---|---|---|')
for k in ks:
    name=k[3:]
    own=[r['slug'].split('__')[0] for r in rows if r[k]=='1']
    v9=int(bool(re.search(FL[name],ours['v9_budgetfit'],re.I))); v13=int(bool(re.search(FL[name],ours['v13_pub022'],re.I)))
    print(f"| {name} | {len(own)} | {v9} | {v13} | {', '.join(sorted(set(own)))[:230]} |")
