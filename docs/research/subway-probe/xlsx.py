#!/usr/bin/env python3
"""Minimal stdlib xlsx reader. usage: xlsx.py file [sheet_index] -> rows as lists"""
import zipfile,re,sys,xml.etree.ElementTree as ET
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def col(ref):
    n=0
    for ch in re.match(r'[A-Z]+',ref).group(0): n=n*26+ord(ch)-64
    return n-1
def sheets(path):
    z=zipfile.ZipFile(path); wb=ET.fromstring(z.read('xl/workbook.xml'))
    return [s.get('name') for s in wb.find('m:sheets',NS)]
def rows(path,idx=0):
    z=zipfile.ZipFile(path)
    ss=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',NS): ss.append(''.join(t.text or '' for t in si.iter('{%s}t'%NS['m'])))
    names=sorted([n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml',n)],key=lambda n:int(re.findall(r'\d+',n)[-1]))
    out=[]
    for r in ET.fromstring(z.read(names[idx])).iter('{%s}row'%NS['m']):
        row=[]
        for c in r.findall('m:c',NS):
            i=col(c.get('r')) if c.get('r') else len(row)
            while len(row)<=i: row.append('')
            v=c.find('m:v',NS); t=c.get('t')
            if t=='s' and v is not None: row[i]=ss[int(v.text)]
            elif t=='inlineStr': row[i]=''.join(x.text or '' for x in c.iter('{%s}t'%NS['m']))
            elif v is not None: row[i]=v.text
        out.append(row)
    return out
if __name__=='__main__':
    p=sys.argv[1]; print('sheets',sheets(p))
    for i in range(len(sheets(p))):
        try: rs=rows(p,i)
        except IndexError: break
        print('sheet',i,len(rs),'rows'); [print('  ',r[:22]) for r in rs[:int(sys.argv[2]) if len(sys.argv)>2 else 4]]
