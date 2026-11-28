"""covc.py FILE : coverage of the 229 units in a KOSIS CSV downloaded with --codes; matches (시도 name, unit name), 전남광주 rows matched to 광주광역시 or 전라남도 by the level-2 cell."""
import os
import csv,io,re,sys
r=list(csv.reader(io.open(sys.argv[1],encoding='cp949')))
CW=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'docs/research/boundaries_sgg_codes_20251231.csv')
units=set()
for q in csv.DictReader(open(CW,encoding='utf-8')):
    n=q['sgg_nm']; m=re.match(r'^(.+?시)(.+구)$',n)
    if m: n=m.group(1)
    units.add((q['sido_nm'],n))
ncls=max(1,sum(1 for c in r[0] if re.match(r'^(SGG|A|B|C) ',c)))
got={}
for x in r[2:]:
    cells=[c.split(None,1)[1].strip() if ' ' in c else c for c in x[:ncls] if c and c!='소계']
    vals=[v for v in x[ncls:] if v.strip() not in('','-','X','x')]
    if not cells or not vals: continue
    sido=cells[0]
    if sido=='전남광주통합특별시' and len(cells)>=2: sido=cells[1]
    if sido=='세종특별자치시': got[(sido,'세종시')]=vals[0]
    got[(sido,cells[-1])]=vals[0]
hit=units&set(got); miss=sorted(units-hit)
print(f'{sys.argv[1].split("/")[-1]}: periods {r[0][ncls:][:5]} | rows {len(r)-2} | units {len(hit)}/229 | missing {miss[:10]}')
for k in (('서울특별시','종로구'),('서울특별시','강남구'),('경상북도','의성군')):
    if k in got: print('   ',k,[v for v in next(x for x in r[2:] if k[1] in ''.join(x[:ncls]) and k[0] in x[0])[ncls:]][:5])
