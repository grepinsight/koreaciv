#!/bin/bash
# usage: jumin.sh YYYY MM out
cd /tmp/koreaciv-probe/kr-probe/raw
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
curl -sS -A "$UA" --max-time 120 -o "$3" -D "$3.hdr" -w "jumin $1$2 http=%{http_code} size=%{size_download} type=%{content_type} t=%{time_total}\n" \
 -H "Referer: https://jumin.mois.go.kr/ageStatMonth.do" \
 -d "sltOrgType=1&sltOrgLvl1=A&sltOrgLvl2=&gender=gender&sum=sum&sltUndefType=&searchYearStart=$1&searchMonthStart=$2&searchYearEnd=$1&searchMonthEnd=$2&sltOrderType=1&sltOrderValue=ASC&sltArgTypes=10&sltArgTypeA=0&sltArgTypeB=100&category=month" \
 "https://jumin.mois.go.kr/downloadCsvAge.do?searchYearMonth=month&xlsStats=2"
grep -i disposition "$3.hdr"; file "$3"
