# OSM 원본(south-korea pbf)에서 서울 둘레만 꺼내 work/osm.pkl 로. 도구 없이 numpy 만 쓴다
import struct,zlib,pickle,sys,time,mmap
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
SRC=sys.argv[1]     # Geofabrik 의 south-korea .osm.pbf
BB=(126.72,37.39,127.23,37.74)
t0=time.time(); log=lambda *a:print(f'{time.time()-t0:.0f}s',*a,flush=True)
def vi(b,i):
    r=s=0
    while 1:
        x=b[i]; i+=1; r|=(x&127)<<s; s+=7
        if x<128: return r,i
def fs(b):
    i=0;n=len(b)
    while i<n:
        k,i=vi(b,i); t=k&7
        if t==0: v,i=vi(b,i)
        elif t==2: m,i=vi(b,i); v=b[i:i+m]; i+=m
        elif t==5: v=b[i:i+4]; i+=4
        else: v=b[i:i+8]; i+=8
        yield k>>3,v
def vs(buf):
    a=np.frombuffer(buf,np.uint8)
    if not len(a): return np.zeros(0,np.int64)
    e=np.flatnonzero(a<128); s=np.r_[0,e[:-1]+1]; L=e-s+1; r=np.zeros(len(e),np.uint64)
    for k in range(int(L.max())):
        m=L>k; r[m]|=(a[s[m]+k]&127).astype(np.uint64)<<np.uint64(7*k)
    return r
def zz(u): return (u>>np.uint64(1)).astype(np.int64)^-(u&np.uint64(1)).astype(np.int64)
def blocks():
    f=open(SRC,'rb')
    while 1:
        h=f.read(4)
        if len(h)<4: return
        H=dict(fs(f.read(struct.unpack('>I',h)[0]))); B=f.read(H[3])
        if H[1]!=b'OSMData': continue
        d=dict(fs(B)); yield zlib.decompress(d[3]) if 3 in d else d[1]
def head(b):
    st=None;gs=[];g=100;la=lo=0
    for k,v in fs(b):
        if k==1: st=[x for _,x in fs(v)]
        elif k==2: gs.append(v)
        elif k==17: g=v
        elif k==19: la=v
        elif k==20: lo=v
    return st,gs,g,la,lo
def dense(v):
    D=dict(fs(v)); return D
def ways(gs):
    ids=[];ks=[];vv=[];rf=[]
    for g in gs:
        for k,v in fs(g):
            if k!=3: continue
            i=0;K=V=R=b'';w=0
            for q,x in fs(v):
                if q==1:w=x
                elif q==2:K=x
                elif q==3:V=x
                elif q==8:R=x
            ids.append(w);ks.append(K);vv.append(V);rf.append(R)
    if not ids: return None
    j=b''.join(rf); a=np.frombuffer(j,np.uint8); c=np.cumsum(np.r_[0,a<128]); off=np.cumsum([0]+[len(x) for x in rf]); st=c[off]
    r=zz(vs(j)); cs=np.r_[0,np.cumsum(r)]; n=np.diff(st); refs=cs[1:]-np.repeat(cs[st[:-1]],n)
    return ids,ks,vv,st,refs
def tags(st,K,V): return {st[a].decode():st[b].decode() for a,b in zip(vs(K),vs(V))} if K else {}
NID=[];NXY=[];NT={};W={};REL={};NS=None;kind=None
def isin(S,a):
    p=np.searchsorted(S,a); p[p==len(S)]=0; return S[p]==a
nb=0
for b in blocks():
    st,gs,g,la,lo=head(b); nb+=1
    for grp in gs:
        for k,v in fs(grp):
            if k==2:
                D=dense(v); i=np.cumsum(zz(vs(D[1]))); y=(la+g*np.cumsum(zz(vs(D[8]))))*1e-9; x=(lo+g*np.cumsum(zz(vs(D[9]))))*1e-9
                m=(x>BB[0])&(x<BB[2])&(y>BB[1])&(y<BB[3])
                if m.any():
                    NID.append(i[m]);NXY.append(np.c_[x[m],y[m]])
                    if D.get(10):
                        kv=vs(D[10]).astype(np.int64); z=np.flatnonzero(kv==0)
                        # 키 자리의 0 이 노드 끝. 값 0 은 없다
                        s=np.r_[0,z[:-1]+1]
                        for n in np.flatnonzero(m&(z-s>0)): 
                            q=kv[s[n]:z[n]]; NT[int(i[n])]=({st[a].decode():st[c].decode() for a,c in zip(q[::2],q[1::2])},float(x[n]),float(y[n]))
    w=ways(gs)
    if w:
        if NS is None: NS=np.concatenate(NID);XY=np.concatenate(NXY);o=np.argsort(NS);NS=NS[o];XY=XY[o];del NID,NXY;log('노드',len(NS),'이름표',len(NT),'덩이',nb)
        ids,ks,vv,s,refs=w; hit=np.logical_or.reduceat(isin(NS,refs),np.minimum(s[:-1],len(refs)-1)) if len(refs) else []
        for n in np.flatnonzero(hit):
            if s[n+1]>s[n]: W[ids[n]]=(tags(st,ks[n],vv[n]),refs[s[n]:s[n+1]].copy())
    for grp in gs:
        for k,v in fs(grp):
            if k==4:
                D=dict(fs(v)); t=tags(st,D.get(2,b''),D.get(3,b''))
                if t.get('type') in('multipolygon','boundary','route','site'):
                    m=np.cumsum(zz(vs(D.get(9,b'')))); ro=[st[x].decode() for x in vs(D.get(8,b''))]; ty=vs(D.get(10,b'')); REL[D[1]]=(t,[(int(a),r,int(c)) for a,r,c in zip(m,ro,ty)])
log('길',len(W),'관계',len(REL),'덩이',nb)
# 물·숲·공원 관계가 서울 밖까지 이어지면 나머지 길도 모은다
AREA=lambda t:t.get('type')=='multipolygon' or t.get('boundary')=='administrative' and t.get('admin_level') in('4','6','8')
REL={r:(t,m) for r,(t,m) in REL.items() if any(c==1 and a in W or c==0 and a in NT for a,_,c in m)}
need={a for t,m in REL.values() if AREA(t) for a,_,c in m if c==1 and a not in W}
log('관계 남음',len(REL),'더 필요한 길',len(need))
if need:
    ex=set()
    for b in blocks():
        st,gs,*_=head(b); w=ways(gs)
        if not w: continue
        ids,ks,vv,s,refs=w
        for n,i in enumerate(ids):
            if i in need: W[i]=(tags(st,ks[n],vv[n]),refs[s[n]:s[n+1]].copy())
    al=np.unique(np.concatenate([W[i][1] for i in W])); mi=al[~isin(NS,al)]; log('더 필요한 노드',len(mi))
    A=[];B=[]
    for b in blocks():
        st,gs,g,la,lo=head(b); dn=False
        for grp in gs:
            for k,v in fs(grp):
                if k==2:
                    dn=True; D=dense(v); i=np.cumsum(zz(vs(D[1]))); m=isin(mi,i)
                    if m.any(): y=(la+g*np.cumsum(zz(vs(D[8]))))*1e-9; x=(lo+g*np.cumsum(zz(vs(D[9]))))*1e-9; A.append(i[m]);B.append(np.c_[x[m],y[m]])
        if not dn: break
    NS=np.concatenate([NS]+A);XY=np.concatenate([XY]+B);o=np.argsort(NS);NS=NS[o];XY=XY[o]
u=np.unique(np.concatenate([w[1] for w in W.values()])); k=isin(u,NS); NS=NS[k];XY=XY[k]
pickle.dump(dict(ids=NS,xy=XY,nt=NT,w=W,rel=REL),open('work/osm.pkl','wb'),4); log('저장: 노드',len(NS),'길',len(W),'관계',len(REL))
