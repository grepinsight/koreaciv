#!/bin/bash
# usage: ksearch.sh "query" [pageNo]
cd /tmp/koreaciv-probe/subway-probe/raw
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
curl -sS -A "$UA" --max-time 60 -o ksearch.json -w "search http=%{http_code} size=%{size_download}\n" -H "X-Requested-With: XMLHttpRequest" -H "Referer: https://kosis.kr/search/search.do" \
  --data-urlencode "query=$1" -d "startCount=${2:-0}" -d "resultCount=${3:-30}" -d "sort=RANK" -d "detailSearch=" -d "collection=STAT_DB" ${EXTRA} https://kosis.kr/search/searchStatDBAjax.do
python3 -I -c "
import json,re
d=json.load(open('ksearch.json'))
rl=d.get('resultList') or []
print('n',len(rl), [k for k in d.keys()])
for x in rl:
    print(x.get('ORG_ID'),x.get('TBL_ID'),'|',re.sub('<[^>]+>','',str(x.get('TBL_NM'))),'|',x.get('STAT_NM'),'|',x.get('ORG_NM'),'|',x.get('STRT_PRD_DE'),x.get('END_PRD_DE'))
if rl: print(list(rl[0].keys()))
" | cut -c1-230
