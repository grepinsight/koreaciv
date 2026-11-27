import sys,csv,io
f=sys.argv[1]; b=open(f,'rb').read()
if b[:2]==b'PK': print('ZIP/XLSX',len(b)); sys.exit()
for enc in ('utf-8-sig','cp949'):
    try: t=b.decode(enc); break
    except Exception: t=None
if t is None: print('undecodable',len(b)); sys.exit()
r=list(csv.reader(io.StringIO(t))); print(f.split('/')[-1],enc,len(b),'bytes',len(r)-1,'rows'); print(str(r[0])[:420])
for x in r[1:4]: print(str(x)[:260])
