#!/bin/bash
# usage: get.sh outname url [extra curl args...]
D=/tmp/koreaciv-probe/kr-probe/raw
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
out="$1"; url="$2"; shift 2
curl -sS -L -A "$UA" --max-time 90 -o "$D/$out" -w "$out http=%{http_code} size=%{size_download} type=%{content_type} t=%{time_total}\n" "$@" "$url"
