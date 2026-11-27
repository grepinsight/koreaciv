import zlib,struct,sys,collections
def decode(path):
    b=open(path,'rb').read(); i=8; idat=b''; plte=None; trns=None
    while i<len(b):
        n,t=struct.unpack('>I4s',b[i:i+8])
        if t==b'IHDR': w,h,bd,ct=struct.unpack('>IIBB',b[i+8:i+18])
        if t==b'IDAT': idat+=b[i+8:i+8+n]
        if t==b'PLTE': plte=b[i+8:i+8+n]
        i+=12+n
    raw=zlib.decompress(idat); bpp={0:1,2:3,3:1,4:2,6:4}[ct]; stride=w*bpp; prev=bytearray(stride); rows=[]; p=0
    for y in range(h):
        f=raw[p]; line=bytearray(raw[p+1:p+1+stride]); p+=1+stride
        if f==1:
            for x in range(bpp,stride): line[x]=(line[x]+line[x-bpp])&255
        elif f==2:
            for x in range(stride): line[x]=(line[x]+prev[x])&255
        elif f==3:
            for x in range(stride): line[x]=(line[x]+((line[x-bpp] if x>=bpp else 0)+prev[x])//2)&255
        elif f==4:
            for x in range(stride):
                a=line[x-bpp] if x>=bpp else 0; bb=prev[x]; c=prev[x-bpp] if x>=bpp else 0
                pa=abs(bb-c);pb=abs(a-c);pc=abs(a+bb-2*c)
                line[x]=(line[x]+(a if pa<=pb and pa<=pc else (bb if pb<=pc else c)))&255
        rows.append(line); prev=line
    cnt=collections.Counter()
    for r in rows:
        for x in range(w):
            px=bytes(r[x*bpp:(x+1)*bpp])
            if ct==3: px=plte[px[0]*3:px[0]*3+3]
            cnt[px[:3].hex()]+=1
    return w,h,bd,ct,cnt
w,h,bd,ct,c=decode(sys.argv[1]); print(w,h,'bitdepth',bd,'colortype',ct,'distinct',len(c))
for k,v in c.most_common(25): print(' #'+k,v)
