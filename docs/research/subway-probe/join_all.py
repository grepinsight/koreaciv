#!/usr/bin/env python3
"""Name match rate of each operator's ridership station list against OSM stop names of the same system."""
import csv,re,io,sys,collections
sys.path.insert(0,sys.argv[1]+'/bin'); import xlsx
S=sys.argv[1]
osm=collections.defaultdict(set); osml=collections.defaultdict(set)
for r in csv.DictReader(open(S+'/osm/stops_by_line.csv')): osm[r['system']].add(r['name']); osml[r['line']].add(r['name'])
def norm(x):
    x=re.sub(r'\s*[\(（].*?[\)）]','',x).strip().replace('.','·')
    if x.endswith('역') and x not in('서울역','대전역','부산역','동대구역','대구역','부산진역','지제역') and len(x)>2: x=x[:-1]
    return x
def rd(pk,enc): return list(csv.reader(io.open(f'{S}/dg/{pk}/file',encoding=enc)))
def report(label,names,systems,riders=None):
    pool=set().union(*[osm[s] for s in systems]); pooln={norm(x) for x in pool}
    names=sorted(set(n.strip() for n in names if n.strip()))
    ex=[n for n in names if n in pool]; nm=[n for n in names if norm(n) in pooln]; miss=[n for n in names if norm(n) not in pooln]
    print(f"{label}: {len(names)} names; exact {len(ex)} ({len(ex)/len(names):.1%}); normalised {len(nm)} ({len(nm)/len(names):.1%}); unmatched {miss[:25]}")
report('부산교통공사 3033569 (2025)',[r[1] for r in rd('3033569','cp949')[1:]],['부산'])
report('대구교통공사 15002503 (2026-01..10)',[r[3] for r in rd('15002503','cp949')[1:]],['대구'])
report('대전교통공사 15060761 (2026-01..09)',[r[1] for r in rd('15060761','cp949')[1:]],['대전'])
report('광주교통공사 15119949',[r[0] for r in rd('15119949','cp949')[1:]],['광주'])
report('인천교통공사 15004329 (2025-07..2026-06)',[r[2] for r in rd('15004329','cp949')[1:]],['인천','수도권'])
report('용인경전철 15114113',[r[0] for r in rd('15114113','cp949')[1:]],['수도권'])
rs=xlsx.rows(S+'/korail/korail_2025_26643.xlsx',0); i=next(i for i,r in enumerate(rs) if r and '역별' in r[0])
kor=[(r[0],r[1]) for r in rs[i+2:] if len(r)>3 and r[1] and r[2]=='승차']
report('한국철도공사 2025 xlsx',[b for a,b in kor],['수도권','부산','대구','인천'])
print('korail line-stations',len(kor),'lines',sorted(set(a for a,b in kor)))
z=list(csv.reader(io.open(S+'/dg/15138598/z/서울교통공사 역별 월별 승하차인원 정보_2023.csv',encoding='cp949')))
tot=collections.Counter()
for r in z[1:]: tot[r[1]]+=int(r[3])
report('서울교통공사 15138598 (2023)',[r[1] for r in z[1:]],['수도권'])
print('SMT 2023 busiest (on+off per day, per line-station):',[(k,round(v/365)) for k,v in tot.most_common(8)])
