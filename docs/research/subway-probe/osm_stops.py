#!/usr/bin/env python3
"""Per-line stop lists from relation stop_position nodes; writes osm/stops_by_line.csv (line,name,name_en,lat,lon)."""
import json,re,collections,sys,csv,math
S=sys.argv[1]
mem=json.load(open(S+'/osm/members.json'))['elements']
rels=[e for e in mem if e['type']=='relation']; nodes={e['id']:e for e in mem if e['type']=='node'}
def line_key(t):
    n=re.split(r'[:(]',t.get('name',''))[0].strip()
    return re.sub(r'\s*(급행|셔틀|경인·경원 계통|성수지선|신정지선|일반열차|직통열차|내선순환|외선순환|광역전철)$','',n).strip()
SYS=[('부산|동해선','부산'),('대구|대경','대구'),('광주','광주'),('대전','대전'),('인천 도시철도','인천'),('.','수도권')]
def system(l): return next(s for p,s in SYS if re.search(p,l))
stops=collections.defaultdict(dict)
for r in rels:
    k=line_key(r['tags'])
    for m in r['members']:
        if m['type']=='node' and m.get('role','').startswith('stop') and m['ref'] in nodes:
            n=nodes[m['ref']]; t=n.get('tags',{})
            if t.get('railway')=='construction' or 'name' not in t: continue
            stops[k].setdefault(t['name'],[]).append((n['lat'],n['lon'],t.get('name:en','')))
w=csv.writer(open(S+'/osm/stops_by_line.csv','w')); w.writerow(['system','line','name','name_en','lat','lon'])
tot=collections.Counter(); names=collections.defaultdict(set)
for k in sorted(stops):
    for nm,pts in stops[k].items():
        w.writerow([system(k),k,nm,pts[0][2],round(sum(p[0] for p in pts)/len(pts),6),round(sum(p[1] for p in pts)/len(pts),6)])
        names[system(k)].add(nm)
    tot[system(k)]+=len(stops[k]); print(system(k),k,len(stops[k]))
print('line-stops per system',dict(tot)); print('unique names per system',{s:len(v) for s,v in names.items()})
allpairs=collections.Counter(nm for k in stops for nm in stops[k]); print('names on >1 line',sum(1 for v in allpairs.values() if v>1),'of',len(allpairs),'; line-stops total',sum(allpairs.values()))
els=json.load(open(S+'/osm/stations.json'))['elements']
st=[e for e in els if e['tags'].get('railway')=='station' and (e['tags'].get('subway')=='yes' or e['tags'].get('light_rail')=='yes' or re.search('subway|light_rail|monorail',e['tags'].get('station','')) or e['tags'].get('network') in('수도권 전철','대구권 전철'))]
c=collections.Counter(e['tags'].get('name') for e in st)
print('station elements (subway/light_rail/metro network):',len(st),'distinct names',len(c),'names repeated',sum(1 for v in c.values() if v>1),'extra elements from repeats',sum(v-1 for v in c.values() if v>1))
print('top repeats',c.most_common(12))
print('by operator',collections.Counter(e['tags'].get('operator') for e in st).most_common(30))
