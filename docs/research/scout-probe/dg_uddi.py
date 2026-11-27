#!/usr/bin/env python3
"""dg_uddi.py PK UDDI SN OUT : download one named file version of a data.go.kr file dataset (past periodic data), no login."""
import sys,json,urllib.request,urllib.parse,http.cookiejar,time
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
pk,uddi,sn,out=sys.argv[1:5]
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
page=f"https://www.data.go.kr/data/{pk}/fileData.do"
op.open(urllib.request.Request(page,headers={"User-Agent":UA}),timeout=120).read(); time.sleep(1)
q=urllib.parse.urlencode({"publicDataDetailPk":uddi,"publicDataPk":pk,"atchFileId":"","fileDetailSn":sn,"publicDataTyCode":"PR0051"})
r=op.open(urllib.request.Request("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",data=q.encode(),headers={"User-Agent":UA,"Referer":page,"X-Requested-With":"XMLHttpRequest"}),timeout=120).read()
d=json.loads(r); v=d.get('fileDataRegistVO') or {}; print('META',d.get('atchFileId'),v.get('dataNm'),v.get('orginlFileNm'),v.get('atchFileExtsn'))
a=d.get('atchFileId') or v.get('atchFileId'); n=1; print('ids',a,v.get('fileDetailSn'),d.get('errorMessage'),str(d)[:300] if not a else '')
if not a: sys.exit('no file')
time.sleep(1)
rr=op.open(urllib.request.Request(f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={a}&fileDetailSn=1&insertDataPrcus=N",headers={"User-Agent":UA,"Referer":page}),timeout=600)
data=rr.read(); open(out,'wb').write(data); print('SAVED',out,len(data),rr.headers.get('Content-Disposition','')[:60])
