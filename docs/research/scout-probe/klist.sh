#!/bin/bash
# klist.sh VWCD ROOTID LEV : one level of the KOSIS statistics list tree (key-free). MT_ZTITLE = by topic, MT_GTITLE01 = e-지방지표(주제별)
D=/tmp/koreaciv-probe/data-scout
curl -sS -A "Mozilla/5.0 (compatible; research-probe/1.0)" -H "X-Requested-With: XMLHttpRequest" -H "Referer: https://kosis.kr/statisticsList/statisticsListIndex.do" -o $D/raw/klist.json -d "vwcd=$1&rootId=$2&lev=${3:-1}&depth=" https://kosis.kr/statisticsList/selectTreeData.do
python3 -I -c "
import json,sys
d=json.load(open(sys.argv[1]))
rows=d if isinstance(d,list) else d.get('resultList') or d.get('list') or d
if isinstance(rows,dict): print(list(rows.keys())); rows=[]
for x in rows: print(x.get('listId') or x.get('LIST_ID'),'|',x.get('orgId'),x.get('tblId'),'|',x.get('listNm') or x.get('tblNm'),'|',x.get('prdDe') or '')
if rows: print('keys',list(rows[0].keys()))
" $D/raw/klist.json | cut -c1-170
sleep 1.5
