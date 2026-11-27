#!/usr/bin/env python3
"""data.go.kr 파일데이터 download with no login. usage: datagokr.py PUBLICDATAPK OUTFILE
1) GET /data/<pk>/fileData.do -> find uddi  2) GET /tcs/dss/selectFileDataDownload.do?publicDataDetailPk=<uddi>&recommendDataYn=Y -> JSON(atchFileId,fileDetailSn)
3) GET /cmm/cmm/fileDownload.do?atchFileId=..&fileDetailSn=..&insertDataPrcus=N"""
import sys,re,json,urllib.request,urllib.parse,urllib.error,http.cookiejar,time
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
pk,out=sys.argv[1:3]
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(u,ref=None):
    h={"User-Agent":UA}
    if ref: h["Referer"]=ref
    r=op.open(urllib.request.Request(u,headers=h),timeout=600); return r.read(),r.headers
page=f"https://www.data.go.kr/data/{pk}/fileData.do"
s=get(page)[0].decode('utf-8','ignore')
t=re.search(r'<title>([^<|]*)',s); print('TITLE',t.group(1).strip() if t else None)
t2=re.sub(r'<script[\s\S]*?</script>|<[^>]+>','|',s); t2=re.sub(r'[\s|]+','|',t2); i=t2.rfind('이용허락범위'); print('LICENCE',t2[i:i+45].split('|활용명세')[0].split('|추천')[0]); i=t2.find('확장자'); print('INFO',t2[i:i+25],'|',(re.search(r'수정일\|[0-9-]+',t2) or [None])[0],'|',(re.search(r'업데이트\|주기\|[^|]+',t2) or [None])[0])
upd=re.search(r'수정일[\s\S]{0,200}?<td[^>]*>([\s\S]*?)</td>',s); print('UPDATED',re.sub(r'<[^>]+>|\s+',' ',upd.group(1)).strip()[:40] if upd else None)
m=re.search(r"fn_fileDataDown\('(\d+)',\s*'(uddi:[^']+)'",s)
if not m: sys.exit('no uddi found')
time.sleep(1)
q=urllib.parse.urlencode({"publicDataDetailPk":m.group(2),"publicDataPk":pk,"atchFileId":"","fileDetailSn":"1","publicDataTyCode":"PR0051"})
try:
    r=op.open(urllib.request.Request("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",data=q.encode(),headers={"User-Agent":UA,"Referer":page,"X-Requested-With":"XMLHttpRequest"}),timeout=600); j=r.read()
except urllib.error.HTTPError as e:
    print('POST failed',e.code); r=op.open(urllib.request.Request("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do?"+q,headers={"User-Agent":UA,"Referer":page,"X-Requested-With":"XMLHttpRequest"}),timeout=600); j=r.read()
d=json.loads(j); f=d
print('META',{k:f.get(k) for k in ('atchFileId','fileDetailSn','orginlFileNm','dataNm','fileExtsn','atchFileExtsn') if isinstance(f,dict)}, d.get('status'), d.get('errorMessage'))
a=f.get('atchFileId'); n=f.get('fileDetailSn')
if not a: sys.exit('no atchFileId: '+j[:300].decode('utf-8','ignore'))
time.sleep(1)
data,h=get(f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={a}&fileDetailSn={n}&insertDataPrcus=N",page)
open(out,'wb').write(data); print('SAVED',out,len(data),h.get('Content-Type'),h.get('Content-Disposition'))
