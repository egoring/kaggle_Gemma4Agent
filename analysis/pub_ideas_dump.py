import json,glob,os,sys
# 노트북 → 텍스트(마크다운 전문 + 코드 셀은 앞부분 + 텍스트 출력)
mode=sys.argv[1] if len(sys.argv)>1 else 'md'
for nb in glob.glob('analysis/pub_ideas/*/*.ipynb'):
    j=json.load(open(nb)); out=[]
    for i,c in enumerate(j.get('cells',[])):
        s=''.join(c['source'])
        if c['cell_type']=='markdown': out.append(f'\n#### MD {i}\n'+s)
        else:
            out.append(f'\n#### CODE {i}\n'+s[:1500])
            for o in c.get('outputs',[]) or []:
                t=o.get('text') or o.get('data',{}).get('text/plain') or []
                t=''.join(t)
                if t: out.append(f'--- out {i}\n'+t[:2500])
    open(nb[:-6]+'.txt','w').write('\n'.join(out))
print('ok')
