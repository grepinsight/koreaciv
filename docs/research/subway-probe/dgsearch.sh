#!/bin/bash
# same request as koreaciv docs/research/probe/dgsearch.sh, output dir changed
cd /tmp/koreaciv-probe/subway-probe/raw
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
curl -sS -G -A "$UA" --max-time 60 -o dgs.html "https://www.data.go.kr/tcs/dss/selectDataSetList.do" -d dType=FILE --data-urlencode "keyword=$1" -d currentPage=1 -d perPage=${2:-8}
python3 -I -c "
import re
s=open('dgs.html',encoding='utf-8',errors='ignore').read()
seen=set()
for m in re.finditer(r'/data/(\d+)/fileData\.do[^>]*>([\s\S]{0,600}?)</a>',s):
    t=re.sub(r'<[^>]+>|\s+',' ',m.group(2)).strip()
    if m.group(1) in seen or not t: continue
    seen.add(m.group(1)); print(' ',m.group(1),t[:90])
"
