# 벡터 조각(MVT) 읽기
import struct,gzip
def vi(b,i):
    r=s=0
    while 1:
        x=b[i]; i+=1; r|=(x&127)<<s; s+=7
        if x<128: return r,i
def fs(b):
    i=0
    while i<len(b):
        k,i=vi(b,i); t=k&7
        if t==0: v,i=vi(b,i)
        elif t==2: n,i=vi(b,i); v=b[i:i+n]; i+=n
        elif t==5: v=b[i:i+4]; i+=4
        else: v=b[i:i+8]; i+=8
        yield k>>3,v
def dec(f):
    b=open(f,'rb').read()
    if b[:2]==b'\x1f\x8b': b=gzip.decompress(b)
    for _,l in fs(b):
        K,V,F,n,ext=[],[],[],'',4096
        for g,v in fs(l):
            if g==1:n=v.decode()
            elif g==2:F.append(v)
            elif g==3:K.append(v.decode())
            elif g==4:
                for h,x in fs(v): V.append(x.decode() if h==1 else struct.unpack('<f',x)[0] if h==2 else struct.unpack('<d',x)[0] if h==3 else x)
            elif g==5: ext=v
        for f in F:
            P={};C=[];t=0
            for g,v in fs(f):
                if g in(2,4):
                    a=[];i=0
                    while i<len(v): x,i=vi(v,i); a.append(x)
                    if g==2: P={K[a[j]]:V[a[j+1]] for j in range(0,len(a),2)}
                    else: C=a
                elif g==3:t=v
            R=[];x=y=i=0
            while i<len(C):
                c=C[i]; i+=1
                if c&7==7: continue
                for _ in range(c>>3):
                    x+=(C[i]>>1)^-(C[i]&1); y+=(C[i+1]>>1)^-(C[i+1]&1); i+=2
                    if c&7==1: R.append([])
                    R[-1].append((x,y))
            yield n,ext,t,P,R
