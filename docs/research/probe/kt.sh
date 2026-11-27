#!/bin/bash
cd /tmp/koreaciv-probe/kr-probe/raw
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
n="$1"; shift
curl -sS -A "$UA" -b kosis.jar -c kosis.jar --max-time 60 -o kosis_t.json -w "$n http=%{http_code} size=%{size_download}\n" -H "X-Requested-With: XMLHttpRequest" -H "Referer: https://kosis.kr/statHtml/statHtmlContent.do?orgId=101&tblId=DT_1C86&conn_path=I2" --data @${POSTF:-kosis_post.txt} "$@" https://kosis.kr/statHtml/html.do; head -c 300 kosis_t.json; echo; sleep 1
