#!/usr/bin/env python3
"""ktree.py ORG TBL OUT.tsv : every member id of every classification of a KOSIS table, key-free, through treeInfo.do.
Writes TSV: classId, level, memberId, order, name."""
import sys,re,json,urllib.request,urllib.parse,http.cookiejar,subprocess,os,time
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
org,tbl,out=sys.argv[1:4]; args=sys.argv[4:]
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
base="https://kosis.kr/statHtml/"; ref=base+f"statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
def req(url,data=None):
    return op.open(urllib.request.Request(url,data=data.encode() if data else None,headers={"User-Agent":UA,"Referer":ref,"X-Requested-With":"XMLHttpRequest"}),timeout=120).read()
s=req(ref).decode('utf-8','ignore'); tmp=out+'.page.html'; open(tmp,'w').write(s)
sub=subprocess.run([sys.executable,'-I',os.path.join(os.path.dirname(os.path.abspath(__file__)),'kosis_form.py'),tmp],capture_output=True,text=True).stdout; os.remove(tmp)
m=re.search(r"var g_jsonStatInfo\s*=\s*'(.*?)';\s*\n",s,re.S); info=json.loads(m.group(1).replace("\\'","'"))
form=dict(urllib.parse.parse_qsl(sub,keep_blank_values=True))
pt=info['periodStr'].split(',')[0][:1]; last=sorted(str(x) for x in info['periodInfo']['list'+pt])[-1]
dca=[]; fl=[{"targetId":"PRD","targetValue":"","prdValue":f"{pt},{last},@"}]
for x in info['itemInfo']['itmList']: fl.append({"targetId":"ITM_ID","targetValue":x['itmId'],"prdValue":""})
for n,c in enumerate(info['classInfoList'],1):
    by={}
    for it in c['defaultItmList']:
        o,t=it.split('^'); l,i=t.split('#'); by.setdefault(int(l),[]).append(i)
    for l in sorted(by):
        dca.append({"objVarId":c['classId'],"data":by[l],"classType":l,"classLvlCnt":len(by[l])})
        for i in by[l]: fl.append({"targetId":f"OV_L{n}_ID","targetValue":i,"prdValue":""})
cls=[c['classId'] for c in info['classInfoList']]
form.update(defaultItmArr=json.dumps([{"data":[x['itmId'] for x in info['itemInfo']['itmList']]}]),defaultClassArr=json.dumps(dca),
  defaulPeriodArr=json.dumps({pt:[int(last)]}),fieldList=json.dumps(fl,ensure_ascii=False),colAxis="TIME",rowAxis=",".join(cls),
  isFirst="N",viewKind="1",view="table",periodStr=pt,funcPrdSe=pt,selectAllFlag="N",
  classAllArr=json.dumps([{"objVarId":c,"ovlSn":str(i)} for i,c in enumerate(cls,1)]),
  classSet=json.dumps([{"objVarId":c,"ovlSn":str(i),"visible":"true"} for i,c in enumerate(cls,1)]),
  orderStr=",".join([f"OV_L{i}_ID" for i in range(1,len(cls)+1)]+["TIME"]),startNum="1",endNum="5000")
for a in args:
    if '=' in a: k,v=a.split('=',1); form[k]=v
time.sleep(1.5)
try: r=req(base+"treeInfo.do",urllib.parse.urlencode(form)).decode('utf-8','ignore')
except Exception as e: sys.exit('treeInfo failed: %s'%e)
open(out+'.html','w').write(r)
print('treeInfo bytes',len(r),file=sys.stderr)
rows=[]
def walk(nodes,parent=''):
    for n in nodes:
        rows.append((n.get('objVarId') or 'ITEM',n.get('lvl'),n.get('itmId'),parent,n.get('title')))
        walk(n.get('children') or [],n.get('itmId'))
for m in re.finditer(r"var source = (\[.*?\]);\s*\n",r):
    try: walk(json.loads(m.group(1)))
    except Exception as e: print('parse error',e,file=sys.stderr)
with open(out,'w',encoding='utf-8') as f:
    for x in rows: f.write('\t'.join(str(v) for v in x)+'\n')
os.remove(out+'.html')
from collections import Counter
print('members',Counter((x[0],x[1]) for x in rows),file=sys.stderr)
