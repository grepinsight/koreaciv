"""tiffread.py FILE : decode a single-band float32 BigTIFF or TIFF in strips (LZW or deflate, predictor 1 or 2) with the standard library only. Prints the grid total. ~50 lines; enough for WorldPop 1 km country files."""
import struct,sys,zlib
b=open(sys.argv[1],'rb').read(); big=struct.unpack('<H',b[2:4])[0]==43
if big: off=struct.unpack('<Q',b[8:16])[0]; n=struct.unpack('<Q',b[off:off+8])[0]; base=off+8; step=20
else: off=struct.unpack('<I',b[4:8])[0]; n=struct.unpack('<H',b[off:off+2])[0]; base=off+2; step=12
T={1:'B',2:'c',3:'H',4:'I',5:'II',7:'B',11:'f',12:'d',16:'Q'}; tags={}
for i in range(n):
    p0=base+step*i
    if big: tag,typ,cnt=struct.unpack('<HHQ',b[p0:p0+12]); vp=p0+12; lim=8; of='<Q'
    else: tag,typ,cnt=struct.unpack('<HHI',b[p0:p0+8]); vp=p0+8; lim=4; of='<I'
    f=T[typ]; sz=struct.calcsize('<'+f)*cnt; p=vp if sz<=lim else struct.unpack(of,b[vp:vp+lim])[0]
    tags[tag]=b[p:p+sz] if typ==2 else struct.unpack('<'+f*cnt,b[p:p+sz])
def lzw(data):
    out=bytearray(); table=[bytes([i]) for i in range(256)]+[b'',b'']; bits=9; pos=0; prev=None; nb=len(data)*8
    while pos+bits<=nb:
        byte=pos>>3; chunk=int.from_bytes(data[byte:byte+4].ljust(4,b'\0'),'big'); code=(chunk>>(32-bits-(pos&7)))&((1<<bits)-1); pos+=bits
        if code==256: table=table[:258]; bits=9; prev=None; continue
        if code==257: break
        if prev is None: ent=table[code]
        elif code<len(table): ent=table[code]; table.append(prev+ent[:1])
        else: ent=prev+prev[:1]; table.append(ent)
        out+=ent; prev=ent
        if len(table)>=(1<<bits)-1 and bits<12: bits+=1
    return bytes(out)
w,h=tags[256][0],tags[257][0]; comp=tags[259][0]; pred=tags.get(317,(1,))[0]; nod=float(tags[42113].rstrip(b'\0')) if 42113 in tags else None
tot=0.0; cells=0; mx=0.0
for o,c in zip(tags[273],tags[279]):
    d=lzw(b[o:o+c]) if comp==5 else zlib.decompress(b[o:o+c])
    for r in range(len(d)//(4*w)):
        words=list(struct.unpack('<%dI'%w,d[r*4*w:(r+1)*4*w]))
        if pred==2:
            for i in range(1,w): words[i]=(words[i]+words[i-1])&0xffffffff
        for v in struct.unpack('<%df'%w,struct.pack('<%dI'%w,*words)):
            if v==v and v>0 and v!=nod: tot+=v; cells+=1; mx=max(mx,v)
print(f'{w}x{h} bigtiff={big} compression={comp} predictor={pred} pixel={tags[33550][0]:.6f} deg origin={tags[33922][3]:.4f},{tags[33922][4]:.4f} | populated cells {cells} sum {round(tot):,} max cell {round(mx):,}')
