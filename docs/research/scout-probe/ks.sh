#!/bin/bash
# usage: ks.sh "query" [n]
D=/tmp/koreaciv-probe/data-scout
UA="Mozilla/5.0 (compatible; research-probe/1.0)"
curl -sS -A "$UA" --max-time 60 -o $D/raw/ksearch.json -H "X-Requested-With: XMLHttpRequest" -H "Referer: https://kosis.kr/search/search.do" \
  --data-urlencode "query=$1" -d "startCount=0" -d "resultCount=${2:-15}" -d "sort=RANK" -d "detailSearch=" -d "collection=STAT_DB" https://kosis.kr/search/searchStatDBAjax.do
echo "== $1"
python3 -I -c "
import json,re,sys
d=json.load(open(sys.argv[1]))
for x in d.get('resultList') or []:
    print(x.get('ORG_ID'),x.get('TBL_ID'),'|',re.sub('<[^>]+>','',str(x.get('TBL_NM'))),'|',x.get('STAT_NM'),'|',x.get('ORG_NM'),'|',x.get('STRT_PRD_DE'),x.get('END_PRD_DE'))
" $D/raw/ksearch.json | cut -c1-200
sleep 1.5
