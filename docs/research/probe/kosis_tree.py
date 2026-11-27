import sys,re,json,urllib.request,urllib.parse,http.cookiejar,subprocess,os
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
org,tbl,out=sys.argv[1:4]
cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
base="https://kosis.kr/statHtml/"; ref=base+f"statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
def req(url,data=None):
    return op.open(urllib.request.Request(url,data=data.encode() if data else None,headers={"User-Agent":UA,"Referer":ref,"X-Requested-With":"XMLHttpRequest"}),timeout=120).read()
s=req(ref).decode('utf-8','ignore'); open(out+'.page.html','w').write(s)
sub=subprocess.run([sys.executable,'-I',os.path.join(os.path.dirname(__file__),'kosis_form.py'),out+'.page.html'],capture_output=True,text=True).stdout
m=re.search(r"var g_jsonStatInfo\s*=\s*'(.*?)';\s*\n",s,re.S); info=json.loads(m.group(1).replace("\\'","'"))
pairs=urllib.parse.parse_qsl(sub,keep_blank_values=True); form={}
pt=info['periodStr'].split(',')[0][:1]; last=sorted(str(x) for x in info['periodInfo']['list'+pt])[-1]
dca=[]
for c in info['classInfoList']:
    by={}
    for it in c['defaultItmList']:
        o,t=it.split('^'); l,i=t.split('#'); by.setdefault(int(l),[]).append(i)
    for l in sorted(by): dca.append({"objVarId":c['classId'],"data":by[l],"classType":l,"classLvlCnt":len(by[l])})
form.update(defaultItmArr=json.dumps([{"data":[x['itmId'] for x in info['itemInfo']['itmList']]}]),
  defaultClassArr=json.dumps(dca),
  defaulPeriodArr=json.dumps({pt:[int(last)]}))
pairs=[(k,form.get(k,v)) for k,v in pairs]
for k in form:
    if k not in dict(pairs): pairs.append((k,form[k]))
body=urllib.parse.urlencode(pairs)
try: r=req(base+"treeInfo.do",body)
except Exception as e: print('ERR',e); r=e.read(); print(re.sub(r'<[^>]+>|\s+',' ',r.decode('utf-8','ignore'))[:400]); open(out,'wb').write(r); print(len(r))
