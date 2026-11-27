#!/usr/bin/env python3
"""Seoul card data (OA-12914, one month) vs OSM stop names: totals per line, busiest stations, name match rate."""
import csv,collections,re,sys,io
S=sys.argv[1]; f=sys.argv[2]
rows=list(csv.reader(io.open(f,encoding='utf-8-sig')))[1:]
days=len(set(r[0] for r in rows))
line=collections.Counter(); st=collections.Counter(); ls=collections.Counter()
for r in rows:
    n=int(r[3])+int(r[4]); line[r[1]]+=n; st[r[2]]+=n; ls[(r[1],r[2])]+=n
print('rows',len(rows),'days',days,'lines',len(line),'line-stations',len(ls),'distinct station names',len(st))
print('daily boardings+alightings by line:'); [print('  ',k,round(v/days)) for k,v in line.most_common()]
print('top stations (all lines summed, on+off per day):'); [print('  ',k,round(v/days)) for k,v in st.most_common(15)]
osm=collections.defaultdict(set)
for r in csv.DictReader(open(S+'/osm/stops_by_line.csv')):
    if r['system'] in('수도권','인천'): osm[r['name']].add(r['line'])
def norm(x):
    x=re.sub(r'\(.*?\)','',x).strip()
    return x[:-1] if x.endswith('역') and len(x)>2 and x not in ('서울역',) else x
exact=[k for k in st if k in osm]; nm=[k for k in st if k not in osm and norm(k) in osm]
osmn={norm(k) for k in osm}
nm2=[k for k in st if k not in osm and norm(k) not in osm and norm(k) in osmn]
miss=[k for k in st if k not in osm and norm(k) not in osmn]
tot=sum(st.values())
print(f'match: exact {len(exact)}/{len(st)} ({len(exact)/len(st):.1%}), after stripping parentheses {len(exact)+len(nm)+len(nm2)}/{len(st)} ({(len(exact)+len(nm)+len(nm2))/len(st):.1%}); riders matched {(tot-sum(st[k] for k in miss))/tot:.2%}')
print('unmatched:',miss)
print('examples needing normalisation:',nm[:12])
print('OSM names (수도권+인천) absent from card data:',sorted(k for k in osm if k not in st and k not in {norm(x) for x in st})[:60])
