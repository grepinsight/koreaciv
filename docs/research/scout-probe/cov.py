#!/usr/bin/env python3
"""cov.py FILE.csv [encoding] [namecol]: how many of the 229 시군구 units appear, tracking the 시도 context row by row."""
import os
import sys,csv,re,io
CW=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'docs/research/boundaries_sgg_codes_20251231.csv')
exp=set()
for r in csv.DictReader(open(CW,encoding='utf-8')):
    n=r['sgg_nm']; m=re.match(r'^(.+?시)(.+구)$',n)
    if m: n=m.group(1)
    exp.add((r['sido_nm'],n))
sidos=sorted({s for s,_ in exp})
def norm_sido(x):
    x=x.strip()
    for s in sidos:
        if x==s or x==s[:2] or (len(x)>=2 and s.startswith(x)): return s
    ab={'충북':'충청북도','충남':'충청남도','전북':'전북특별자치도','전남':'전라남도','경북':'경상북도','경남':'경상남도','강원도':'강원특별자치도','전라북도':'전북특별자치도','서울시':'서울특별시','제주도':'제주특별자치도'}
    return ab.get(x)
if __name__=='__main__':
    f=sys.argv[1]; enc=sys.argv[2] if len(sys.argv)>2 else 'cp949'; col=int(sys.argv[3]) if len(sys.argv)>3 else 0
    rows=list(csv.reader(io.open(f,encoding=enc,errors='replace')))
    cur=None; got=set()
    for r in rows:
        cells=[c.strip() for c in r[col:col+3]]
        for x in cells:
            s=norm_sido(x)
            if s:
                cur=s
                if s=='세종특별자치시': got.add((s,'세종시'))
                break
        for x in cells:
            x2=x.split()[-1] if x.split() else x
            if cur and (cur,x) in exp: got.add((cur,x))
            elif cur and (cur,x2) in exp and norm_sido(x.split()[0])==cur: got.add((cur,x2))
    exp2={e for e in exp}
    hit=got&exp2
    print(f'rows={len(rows)} units_expected={len(exp2)} matched={len(hit)}')
    miss=sorted(exp2-hit); print('missing',len(miss),miss[:25])
