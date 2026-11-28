#!/usr/bin/env python3
"""Key-free KOSIS table fetch via the public statHtml page (session cookie only).
usage: kosis_fetch.py ORGID TBLID OUT.csv [--periods 2022,2023 | --last N] [--info]
Steps: GET statHtmlContent.do (cookie + embedded g_jsonStatInfo) -> build fieldList -> POST downGrid.do (csv) -> POST downNormal.do
"""
import sys,re,json,urllib.request,urllib.parse,http.cookiejar,subprocess,os,time
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
org,tbl,out=sys.argv[1:4]; args=sys.argv[4:]
cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
base="https://kosis.kr/statHtml/"
ref=base+f"statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
def req(url,data=None,xhr=False):
    h={"User-Agent":UA,"Referer":ref}
    if xhr: h["X-Requested-With"]="XMLHttpRequest"
    r=op.open(urllib.request.Request(url,data=data.encode() if data else None,headers=h),timeout=120)
    return r.read(),r.headers
page,_=req(ref); s=page.decode('utf-8','ignore')
open(out+'.page.html','w').write(s)
m=re.search(r"var g_jsonStatInfo\s*=\s*'(.*?)';\s*\n",s,re.S)
if not m: sys.exit("no g_jsonStatInfo (table missing or blocked); page bytes=%d"%len(page))
info=json.loads(m.group(1).replace("\\'","'"))
pi=info['periodInfo']; ptype=info['periodStr'].split(',')[0][:1] if info.get('periodStr') else 'Y'
if '--ptype' in args: ptype=args[args.index('--ptype')+1]
# filters: --lvl A=1,2 (keep class members at these levels)  --pick B=Z10,C00 (keep these member ids)  --items T1,T2
lvlf={}; pick={}
for i,a in enumerate(args):
    if a=='--lvl': k,v=args[i+1].split('='); lvlf[k]=set(int(x) for x in v.split(','))
    if a=='--pick': k,v=args[i+1].split('='); pick[k]=set(v.split(','))
itemf=set(args[args.index('--items')+1].split(',')) if '--items' in args else None
if itemf: info['itemInfo']['itmList']=[x for x in info['itemInfo']['itmList'] if x['itmId'] in itemf]
for c in info['classInfoList']:
    if '--info' in args: break
    if c['classId'] in lvlf: c['itmList']=[x for x in c['itmList'] if x['lvl'] in lvlf[c['classId']]]
    if c['classId'] in pick: c['itmList']=[x for x in c['itmList'] if x['itmId'] in pick[c['classId']]]
plist=[x if isinstance(x,str) else str(x) for x in pi.get('list'+ptype,[])]
print('TABLE',info['tblNm'],'| unit',info.get('unitNm'),'| path',info.get('pathNm'),'| periods',info.get('containPeriod'),'| renewal',info.get('renewalDate'),'| dimCo',info.get('dimCo'),file=sys.stderr)
print('CELLS',len(info['itemInfo']['itmList']),[len(c['itmList']) for c in info['classInfoList']],file=sys.stderr)
print('ITEMS',[(x['itmId'],x['scrKor']) for x in info['itemInfo']['itmList']][:30],file=sys.stderr)
for c in info['classInfoList']:
    print('CLASS',c['classId'],c['classNm'],'n=',c['itmCnt'],'levels',[(l['lvl'],l['lvlCnt']) for l in c.get('listClassLvl',[])],[(x['itmId'],x['scrKor']) for x in c['itmList'][:6]],file=sys.stderr)
print('PERIODS',ptype,plist[:3],'...',plist[-3:],file=sys.stderr)
if '--info' in args: sys.exit(0)
if '--periods' in args: per=args[args.index('--periods')+1].split(',')
else:
    n=int(args[args.index('--last')+1]) if '--last' in args else 1
    per=sorted(plist)[-n:]
fl=[{"targetId":"PRD","targetValue":"","prdValue":ptype+","+"".join(p+"," for p in per)+"@"}]
for x in info['itemInfo']['itmList']: fl.append({"targetId":"ITM_ID","targetValue":x['itmId'],"prdValue":""})
for i,c in enumerate(info['classInfoList'],1):
    extra=[a.split('=',1)[1].split(',') for k,a in zip(args,args[1:]) if k=='--add' and a.split('=',1)[0]==c['classId']]
    for x in c['itmList']: fl.append({"targetId":f"OV_L{i}_ID","targetValue":x['itmId'],"prdValue":""})
    # --sgg CLASSID=PREFIX : add every KOSTAT 5-digit sigungu code (from the vuski crosswalk) as a candidate member id; unknown ids are ignored by the server
    for k,a in zip(args,args[1:]):
        if k=='--sgg' and a.split('=',1)[0]==c['classId']:
            pre=a.split('=',1)[1]; import csv as _csv
            cw=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'docs/research/boundaries_sgg_codes_20251231.csv')
            rows_=list(_csv.DictReader(open(cw))); codes=sorted({r['kostat5'] for r in rows_}|{r['sgg_mois5'] for r in rows_})
            # cities with 일반구 also exist at city level (e.g. 31010 수원시): add xxxx0 parents
            codes=sorted(set(codes)|{c5[:4]+'0' for c5 in codes})
            extra.append([pre+c5 for c5 in codes])
    for e in extra:
        for v in e: fl.append({"targetId":f"OV_L{i}_ID","targetValue":v,"prdValue":""})
sub=subprocess.run([sys.executable,'-I',os.path.join(os.path.dirname(__file__),'kosis_form.py'),out+'.page.html'],capture_output=True,text=True).stdout
form=dict(urllib.parse.parse_qsl(sub,keep_blank_values=True))
form.update(fieldList=json.dumps(fl,ensure_ascii=False),colAxis="TIME,ITEM",rowAxis=",".join(c['classId'] for c in info['classInfoList']),
  isFirst="Y",view="csv",viewKind="2",viewSubKind="2_3",downGridFileType="csv",downGridCsvType="ANSI",downGridCellMerge="N",downGridMeta="N",
  orderStr=",".join([f"OV_L{i}_ID" for i in range(1,len(info['classInfoList'])+1)]+["TIME","CHAR_ITM_ID"]),
  classAllArr=json.dumps([{"objVarId":c['classId'],"ovlSn":str(i)} for i,c in enumerate(info['classInfoList'],1)]),
  reqCellCnt=str(len(fl)),endNum="20000",
  itemMultiply=str(len(info['itemInfo']['itmList'])*len(per)),dimCo=str(info.get('dimCo','')),periodStr=ptype,smblYn="",file="")
if '--codes' in args: form['dataOpt']='cdko'
if '--meta' in args:
    f2=dict(form); f2.update(view="txt",viewKind="2",viewSubKind="2_7_META" if '--large' in args else "2_META")
    time.sleep(1); r,h=req(base+"downMeta.do",urllib.parse.urlencode(f2)); open(out,'wb').write(r); os.remove(out+'.page.html'); print('META bytes',len(r),h.get('Content-Type'),file=sys.stderr); sys.exit(0)
if '--large' in args:
    f2=dict(form); f2.update(view="csv",viewKind="2",viewSubKind="2_7_2",downLargeFileType="csv",downLargeExprType="1",downLargeSort="asc")
    time.sleep(1); r,_=req(base+"makeLarge.do",urllib.parse.urlencode(f2),xhr=True); print('makeLarge ->',r[:300],file=sys.stderr)
    f=json.loads(r).get('file'); time.sleep(1)
    data,h=req(base+"downLarge.do?file="+urllib.parse.quote(f),urllib.parse.urlencode(f2)); open(out,'wb').write(data); os.remove(out+'.page.html')
    print('SAVED',out,len(data),'bytes',h.get('Content-Type'),file=sys.stderr); sys.exit(0)
body=urllib.parse.urlencode(form)
time.sleep(1)
if '--html' in args:
    f2=dict(form); f2.update(view="table",viewKind="1",viewSubKind="")
    r,_=req(base+"html.do",urllib.parse.urlencode(f2),xhr=True); open(out,'wb').write(r); os.remove(out+'.page.html'); print('html.do bytes',len(r),file=sys.stderr); sys.exit(0)
try:
    r,_=req(base+"downGrid.do",body,xhr=True)
except Exception as e:
    print('downGrid error',e, e.read()[:500] if hasattr(e,'read') else '',file=sys.stderr); sys.exit(1)
print('downGrid ->',r[:300],file=sys.stderr)
j=json.loads(r); f=j.get('file')
if not f: sys.exit('downGrid gave no file')
form['file']=f; time.sleep(1)
data,h=req(base+"downNormal.do",urllib.parse.urlencode(form))
open(out,'wb').write(data); os.remove(out+'.page.html')
print('SAVED',out,len(data),'bytes',h.get('Content-Type'),h.get('Content-Disposition'),file=sys.stderr)
