#!/usr/bin/env python3
"""Group OSM route relations into lines; report way tagging and overlap with koreaciv's cached rail_main.json."""
import os
import json,re,collections,math,sys
S=sys.argv[1]
mem=json.load(open(S+'/osm/members.json'))['elements']
sub={e['id']:e for e in json.load(open(S+'/osm/ways_subway_geom.json'))['elements']}
main={e['id']:e for e in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'data/raw/osm_rail/rail_main.json')))['elements'] if e['type']=='way'}
rels=[e for e in mem if e['type']=='relation']; ways={e['id']:e for e in mem if e['type']=='way'}; nodes={e['id']:e for e in mem if e['type']=='node'}
def hav(a,b):
    R=6371.0088;p1,p2=math.radians(a['lat']),math.radians(b['lat']);dl=math.radians(b['lon']-a['lon'])
    h=math.sin((p2-p1)/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2;return 2*R*math.asin(math.sqrt(h))
def wlen(i):
    g=(sub.get(i) or main.get(i) or {}).get('geometry')
    return sum(hav(a,b) for a,b in zip(g,g[1:])) if g else None
def line_key(t):
    n=t.get('name','')
    n=re.split(r'[:(]',n)[0].strip()
    n=re.sub(r'\s*(급행|셔틀|경인·경원 계통|성수지선|신정지선|일반열차|직통열차|내선순환|외선순환|광역전철)$','',n).strip()
    return n
lines=collections.defaultdict(list)
for r in rels: lines[line_key(r['tags'])].append(r)
rows=[]
for k,rs in sorted(lines.items()):
    wids=set(m['ref'] for r in rs for m in r['members'] if m['type']=='way')
    tagc=collections.Counter((ways[i]['tags'].get('railway'),ways[i]['tags'].get('usage')) for i in wids if i in ways)
    inmain=sum(1 for i in wids if i in main); insub=sum(1 for i in wids if i in sub)
    best=0;miss=0
    for r in rs:
        L=0
        for m in r['members']:
            if m['type']=='way' and m.get('role','') in ('','forward','backward'):
                x=wlen(m['ref'])
                if x is None: miss+=1
                else: L+=x
        best=max(best,L)
    stops=max(len([m for m in r['members'] if m['type']=='node' and m.get('role','').startswith('stop')]) for r in rs)
    t=rs[0]['tags']
    rows.append(dict(line=k,route=t.get('route'),network=t.get('network'),ref=t.get('ref'),colour=t.get('colour'),rels=len(rs),ways=len(wids),tags=dict((str(a),b) for a,b in tagc.items()),in_rail_main=inmain,in_subway_q=insub,km_longest=round(best,1),ways_no_geom=miss,stops_longest=stops,start_date=t.get('start_date'),wikidata=t.get('wikidata')))
json.dump(rows,open(S+'/osm/lines_summary.json','w'),ensure_ascii=False,indent=1)
for r in rows: print(f"{r['line']} | {r['route']} | {r['ref']} | {r['colour']} | rels {r['rels']} ways {r['ways']} | {r['tags']} | in rail_main {r['in_rail_main']} in subwayQ {r['in_subway_q']} | {r['km_longest']} km (nogeom {r['ways_no_geom']}) | stops {r['stops_longest']} | {r['start_date']}")
