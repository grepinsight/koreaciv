#!/usr/bin/env python3
"""data.go.kr dataset page facts. usage: dgpage.py PK [PK...]"""
import sys,re,urllib.request,time
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
def clean(x): return re.sub(r'<[^>]+>|\s+',' ',x).strip()
for pk in sys.argv[1:]:
    s=urllib.request.urlopen(urllib.request.Request(f"https://www.data.go.kr/data/{pk}/fileData.do",headers={"User-Agent":UA}),timeout=60).read().decode('utf-8','ignore')
    open(f"/tmp/koreaciv-probe/subway-probe/raw/page_{pk}.html","w").write(s)
    out={}
    for k in ['제공기관','업데이트 주기','수정일','등록일','이용허락범위','확장자','제공형태','전체 행','매체유형','URL']:
        m=re.search(r'<th[^>]*>\s*'+k+r'[\s\S]{0,80}?</th>\s*<td[^>]*>([\s\S]*?)</td>',s)
        if m: out[k]=clean(m.group(1))[:110]
    print(pk,clean(re.search(r'<title>([^<]*)',s).group(1))[:60]); print('   ',out)
    print('    uddi:',len(set(re.findall(r"uddi:[0-9a-f-]+",s))),'| fn:',sorted(set(re.findall(r"(fn_\w*[Dd]own\w*|fn_goLink\w*|fn_\w*Link\w*)\(",s)))[:8])
    for m in list(re.finditer(r"fn_fileDataDown\('(\d+)',\s*'(uddi:[^']+)'",s))[:1]: print('    first',m.groups())
    time.sleep(1.5)
