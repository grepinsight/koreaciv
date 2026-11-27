#!/bin/bash
D=/tmp/koreaciv-probe/data-scout
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
curl -sS -G -A "$UA" --max-time 60 -o $D/raw/dgs.html "https://www.data.go.kr/tcs/dss/selectDataSetList.do" -d dType=FILE --data-urlencode "keyword=$1" -d currentPage=1 -d perPage=${2:-8}
echo "== $1"
python3 -I -c "
import re,sys
s=open(sys.argv[1],encoding='utf-8',errors='ignore').read()
seen=set()
for m in re.finditer(r'/data/(\d+)/fileData\.do[^>]*>([\s\S]{0,600}?)</a>',s):
    t=re.sub(r'<[^>]+>|\s+',' ',m.group(2)).strip()
    if m.group(1) in seen or not t: continue
    seen.add(m.group(1)); print(' ',m.group(1),t[:100])
" $D/raw/dgs.html
sleep 1.5
