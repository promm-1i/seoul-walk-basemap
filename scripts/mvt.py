# 벡터 조각(MVT 2.1) 쓰기·읽기와 PMTiles v3 쓰기·읽기. 바깥 도구 없이
import struct,gzip,json
import numpy as np, shapely
def V(n):
    o=bytearray()
    while n>127: o.append(n&127|128); n>>=7
    o.append(n); return bytes(o)
VT=[V(i) for i in range(16384)]
def var(a): return b''.join([VT[n] if n<16384 else V(n) for n in a])
def ld(f,b): return V(f<<3|2)+V(len(b))+b
def ring(p,close,cur,min_n):
    # p: 정수 좌표. 이어진 같은 점은 뺀다
    k=np.r_[True,np.any(p[1:]!=p[:-1],axis=1)]; p=p[k]
    if close and len(p)>1 and (p[0]==p[-1]).all(): p=p[:-1]
    if len(p)<min_n: return None
    d=np.diff(np.vstack([cur,p]),axis=0); z=((d<<1)^(d>>31)).ravel().tolist()
    return [9,z[0],z[1],((len(p)-1)<<3)|2]+z[2:]+([15] if close else []),p[-1]
def area(p): x,y=p[:,0].astype(np.int64),p[:,1].astype(np.int64); return int((x*np.roll(y,-1)-np.roll(x,-1)*y).sum())
def geom(g):
    """shapely 모양(조각 좌표) -> (종류, 명령)"""
    t=g.geom_type; out=[];cur=np.zeros((1,2),np.int64)
    if t=='Point': return 1,[9]+[int(v)<<1^int(v)>>31 for v in np.round(shapely.get_coordinates(g)[0])]
    parts=[g] if t in('LineString','Polygon') else [q for h in getattr(g,'geoms',[]) for q in(getattr(h,'geoms',None) or [h])]
    L=[p for p in parts if p.geom_type=='LineString'];A=[p for p in parts if p.geom_type=='Polygon']
    if A:
        for p in A:
            for i,r in enumerate([p.exterior,*p.interiors]):
                c=np.round(shapely.get_coordinates(r)).astype(np.int64); a=area(c)
                if abs(a)<(4 if i==0 else 40):
                    if i==0: break
                    continue
                if (a>0)!=(i==0): c=c[::-1]
                q=ring(c,True,cur,3)
                if q is None:
                    if i==0: break
                    continue
                out+=q[0]; cur=q[1][None]
        return 3,out
    for p in L:
        q=ring(np.round(shapely.get_coordinates(p)).astype(np.int64),False,cur,2)
        if q: out+=q[0]; cur=q[1][None]
    return 2,out
def layer(name,feats,ext=4096):
    """feats: [(모양, 속성)]"""
    K={};W={};fb=[]
    for g,p in feats:
        t,c=geom(g)
        if not c: continue
        tg=[]
        for k,v in p.items():
            if v is None or v=='': continue
            tg+=[K.setdefault(k,len(K)),W.setdefault(v,len(W))]
        fb.append(ld(2,(ld(2,var(tg)) if tg else b'')+V(24)+V(t)+ld(4,var(c))))
    if not fb: return b''
    val=lambda v:ld(1,v.encode()) if isinstance(v,str) else V(5<<3)+V(v)
    return ld(3,ld(1,name.encode())+b''.join(fb)+b''.join(ld(3,k.encode()) for k in K)+b''.join(ld(4,val(v)) for v in W)+V(40)+V(ext)+V(120)+V(2))
# --- PMTiles ---
def tid(z,x,y):
    a=((1<<2*z)-1)//3; d=0; n=1<<z; s=n>>1
    while s:
        rx=int(x&s>0); ry=int(y&s>0); d+=s*s*(3*rx^ry)
        if not ry:
            if rx: x=n-1-x; y=n-1-y
            x,y=y,x
        s>>=1
    return a+d
def direc(E):
    o=[len(E)];p=0
    for t,*_ in E: o.append(t-p); p=t
    o+=[e[1] for e in E]; o+=[e[3] for e in E]
    for i,e in enumerate(E): o.append(0 if i and e[2]==E[i-1][2]+E[i-1][3] else e[2]+1)
    return gzip.compress(b''.join(V(v) for v in o),9,mtime=0)
def pmtiles(path,T,bbox,meta,zmin,zmax,center):
    """T: {(z,x,y): gzip 된 조각}"""
    E=[];data=bytearray();seen={}
    for t,b in sorted((tid(*k),b) for k,b in T.items()):
        if b in seen: off=seen[b]
        else: off=seen[b]=len(data); data+=b
        if E and E[-1][2]==off and E[-1][3]==len(b) and E[-1][0]+E[-1][1]==t: E[-1][1]+=1
        else: E.append([t,1,off,len(b)])
    r=direc(E); assert len(r)<=16257,('뿌리 목록이 큼',len(r))
    m=gzip.compress(json.dumps(meta,ensure_ascii=False).encode(),9,mtime=0); e7=lambda *a:struct.pack('<%di'%len(a),*[round(v*1e7) for v in a])
    o=127; h=b'PMTiles\x03'+struct.pack('<11Q',o,len(r),o+len(r),len(m),o+len(r)+len(m),0,o+len(r)+len(m),len(data),len(T),len(E),len(seen))+bytes([1,2,2,1,zmin,zmax])+e7(*bbox)+bytes([center[2]])+e7(*center[:2])
    assert len(h)==127; open(path,'wb').write(h+r+m+data)
class Read:
    def __init__(s,path):
        s.b=open(path,'rb').read(); assert s.b[:8]==b'PMTiles\x03'; q=struct.unpack('<11Q',s.b[8:96]); s.q=q
        d=gzip.decompress(s.b[q[0]:q[0]+q[1]]); i=0;L=[]
        while i<len(d):
            r=k=0
            while 1:
                c=d[i]; i+=1; r|=(c&127)<<k; k+=7
                if c<128: break
            L.append(r)
        n=L[0]; t=np.cumsum(L[1:n+1]).tolist(); R=L[n+1:2*n+1]; S=L[2*n+1:3*n+1]; O=L[3*n+1:]; s.E={};p=0
        for j in range(n):
            o=p if j and O[j]==0 else O[j]-1; p=o+S[j]
            for a in range(R[j]): s.E[t[j]+a]=(o,S[j])
        s.meta=json.loads(gzip.decompress(s.b[q[2]:q[2]+q[3]]))
    def get(s,z,x,y):
        e=s.E.get(tid(z,x,y)); return s.b[s.q[6]+e[0]:s.q[6]+e[0]+e[1]] if e else None
if __name__=='__main__':
    assert [tid(*a) for a in[(0,0,0),(1,0,0),(1,0,1),(1,1,1),(1,1,0),(2,0,0),(12,3423,1763)]]==[0,1,2,3,4,5,19078479]; print('조각 번호 맞음')
