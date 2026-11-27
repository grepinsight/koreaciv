#!/bin/bash
# usage: op.sh queryfile outfile
S=/tmp/koreaciv-probe/subway-probe
curl -sS -A "koreaciv-pipeline/0.1 (subway data probe)" --max-time 200 -o "$S/$2" -w "http=%{http_code} size=%{size_download} t=%{time_total}\n" --data-urlencode "data@$S/$1" https://overpass-api.de/api/interpreter
