import json,glob,re
B='~/kaggle/gemma4-agent/'
rows=[json.loads(l) for l in open(B+'data/lora_v3_smoke/conv_A.jsonl')]
ids=set(); 
for f in glob.glob(B+'data/valset/*.txt'):
    ids|={x.strip() for x in open(f) if x.strip()}
print('valset ids',len(ids))
comp={'fastapi','rich','requests','httpx'}
bad=[]
for r in rows:
    iid=r['instance_id']; repo=r['repo']
    name=repo.split('/')[-1].lower()
    if iid in ids or any(iid.lower().startswith(c+'_') or ('__'+c+'-') in iid.lower() for c in comp) or name in comp or any(i.split('_')[0]==name for i in ids):
        bad.append(iid)
print('instances',[ (r['instance_id']) for r in rows])
print('contaminated',bad)
# text-level: windows mention of competition repos in train data
txt=open(B+'data/lora_v3_smoke/ds/think8k_train.jsonl').read()+open(B+'data/lora_v3_smoke/ds/think8k_valid.jsonl').read()
for c in ['tiangolo','fastapi/fastapi','Textualize','textualize/rich','psf/requests','encode/httpx','from fastapi','import httpx','import rich']:
    print(c, len(re.findall(re.escape(c),txt)))
