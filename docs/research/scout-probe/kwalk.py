#!/usr/bin/env python3
"""kwalk.py VWCD [ROOTID LEV] > tsv : walk the KOSIS statistics list tree, key-free (POST /statisticsList/selectTreeData.do)."""
import sys,json,urllib.request,urllib.parse,time
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
vw=sys.argv[1]; root=sys.argv[2] if len(sys.argv)>2 else ''; lev0=int(sys.argv[3]) if len(sys.argv)>3 else 1
maxreq=int(sys.argv[4]) if len(sys.argv)>4 else 80; n=0
def get(rid,lev):
    global n; n+=1
    if n>maxreq: return []
    time.sleep(1.2)
    q=urllib.parse.urlencode({"vwcd":vw,"rootId":rid,"lev":lev,"depth":""}).encode()
    r=urllib.request.urlopen(urllib.request.Request("https://kosis.kr/statisticsList/selectTreeData.do",data=q,headers={"User-Agent":UA,"X-Requested-With":"XMLHttpRequest","Referer":"https://kosis.kr/statisticsList/statisticsListIndex.do"}),timeout=60).read()
    return json.loads(r).get('resultTreeList') or []
def walk(rid,lev,path):
    for x in get(rid,lev):
        if x.get('tblId'): print('\t'.join([path,str(x.get('orgId')),x['tblId'],x.get('name') or '',str(x.get('prdInfo') or '')]),flush=True)
        else: walk(x['id'],x['lvl']+1,path+' > '+(x.get('name') or ''))
walk(root,lev0,'')
print('requests',n,file=sys.stderr)
