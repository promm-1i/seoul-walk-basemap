# work/feat.pkl -> seoul.pmtiles, 층마다 크기 표
import pickle,gzip,sys,time,collections,json,math,os
import numpy as np, shapely
from mvt import layer,pmtiles,Read
import ov
sys.stdout.reconfigure(encoding='utf-8'); t0=time.time(); log=lambda *a:print(f'{time.time()-t0:.0f}s',*a,flush=True)
F,BUF,S=pickle.load(open('work/feat.pkl','rb')); Z0,Z1=8,14
if len(sys.argv)>1: F={k:v for k,v in F.items() if k in sys.argv[1].split(',')}
def merc(c): 
    n=2**14*4096; return np.c_[(c[:,0]+180)/360*n,(1-np.arcsinh(np.tan(np.radians(c[:,1])))/np.pi)/2*n]
OUT={'side':'road','path':'road','service':'road','poi2':'poi'}     # 재는 이름 -> 담기는 층
BUFR=64; T=collections.defaultdict(lambda:collections.defaultdict(list)); B14=shapely.transform(BUF,merc); tiles={}
for z in range(Z0,Z1+1):
    s=2**(14-z)*4096; x0,y0,x1,y1=(int(v//s) for v in B14.bounds); tr=shapely.prepared.prep(B14) if False else B14
    tiles[z]=[(x,y) for x in range(x0,x1+1) for y in range(y0,y1+1) if B14.intersects(shapely.box(x*s,y*s,x*s+s,y*s+s))]
log('조각 수',{z:len(v) for z,v in tiles.items()})
size=collections.Counter(); sz=collections.Counter(); cnt=collections.Counter()
for name in list(F):
    L=F[name]
    G0=shapely.transform(np.array([f[0] for f in L],dtype=object),merc); P=[f[1] for f in L]; mz=np.array([f[2] for f in L]); dim=shapely.get_dimensions(G0)
    if (dim==2).any(): G0=np.where((dim==2)&~shapely.is_valid(G0),shapely.make_valid(G0),G0)
    for z in range(max(Z0,int(mz.min())),Z1+1):
        k=2**(14-z); ix=np.flatnonzero(mz<=z); G=G0[ix]/1 if False else shapely.transform(G0[ix],lambda c:c/k)
        ar=dim[ix]==2; tol=1.2 if z==14 else 5
        if (dim[ix]>0).any(): G=shapely.simplify(G,tol)
        keep=~shapely.is_empty(G)
        if ar.any(): keep&=~ar|(shapely.area(G)>(40 if z==14 else 600))
        G=G[keep]; ix=ix[keep]
        if not len(G): continue
        tree=shapely.STRtree(G)
        for x,y in tiles[z]:
            b=(x*4096-BUFR,y*4096-BUFR,x*4096+4096+BUFR,y*4096+4096+BUFR); pt=dim[ix[0]]==0
            if pt: b=(x*4096,y*4096,x*4096+4096,y*4096+4096)
            h=np.sort(tree.query(shapely.box(*b)))
            if not len(h): continue
            g=G[h] if pt else shapely.clip_by_rect(G[h],*b); ok=~shapely.is_empty(g); g=shapely.transform(g[ok],lambda c:c-[x*4096,y*4096]); ff=[]
            for q,i in zip(g,ix[h[ok]]):
                p=dict(P[i]); a=p.pop('_a',None)
                if a is not None: p['r']=max(0,min(9,int(-math.log10(max(a,1e-9)))))   # 작을수록 큰 공원
                if name=='building': p={k2:v for k2,v in p.items() if v}
                ff.append((q,p))
            if name=='building': ff=ov.merge(x,y,ff); one=layer(name,ff); T[(z,x,y)][name]=one     # 모양 대신 바이트로 두어 메모리를 아낀다
            else: T[(z,x,y)][name]+=ff; one=layer(OUT.get(name,name),ff)
            if one: n=len(gzip.compress(one,9,mtime=0)); size[name]+=n; sz[(name,z)]+=n; cnt[(name,z)]+=len(ff)
    log(name,len(L),f'{size[name]/1e6:.2f}MB')
    F[name]=len(L); del G0,G,P
    if name=='building': log('건물 합치기',dict(ov.N)); json.dump(dict(ov.N),open('work/ovn.json','w'))
def build(drop=()):
    o={};raw=0
    for k,ls in T.items():
        g=collections.defaultdict(list)
        for n,f in ls.items():
            if n not in drop and n!='building': g[OUT.get(n,n)]+=f
        d=b''.join(layer(n,f) for n,f in g.items())+(ls['building'] if 'building' in ls and 'building' not in drop else b'')
        if d: raw+=len(d); o[k]=gzip.compress(d,9,mtime=0)
    return o,raw
b=BUF.bounds; LY=sorted({OUT.get(n,n) for n in F}); O,raw=build()
META=dict(name='Seoul basemap',description='OpenStreetMap 2026-11-20 (Geofabrik south-korea) + Overture Maps 2026-12-16 buildings (East Asian buildings, doi:10.5281/zenodo.8174931, CC BY 4.0), modified',attribution='© OpenStreetMap contributors',type='baselayer',version='1.0.0',license='Open Database License (ODbL) 1.0',vector_layers=[dict(id=n,fields={},minzoom=Z0,maxzoom=Z1) for n in LY])
out='seoul.pmtiles' if len(sys.argv)<2 else 'work/part.pmtiles'
pmtiles(out,O,b,META,Z0,Z1,(126.978,37.5665,12)); R=Read(out); assert all(R.get(*k)==v for k,v in O.items()); log('다시 읽어 같음',len(O),out,f'{os.path.getsize(out)/1e6:.2f}MB','풀면',f'{raw/1e6:.1f}MB')
big=sorted(((len(v),k) for k,v in O.items()),reverse=True)[:3]
rep=dict(total=os.path.getsize(out),raw=raw,layers={n:dict(all=size[n],z14=sz[(n,14)],n14=cnt[(n,14)]) for n in F},zoom={z:sum(len(v) for k,v in O.items() if k[0]==z) for z in range(Z0,Z1+1)},tiles={z:len(v) for z,v in tiles.items()},big=big)
json.dump(rep,open('work/size.json' if len(sys.argv)<2 else 'work/size_part.json','w'),indent=1)
for n,v in sorted(size.items(),key=lambda a:-a[1]): print(f"{n:10} {v/1e6:7.2f}MB  z14 {sz[(n,14)]/1e6:6.2f}MB  {cnt[(n,14)]:>7}개")
print('확대 단계마다',{k:round(v/1e6,2) for k,v in rep['zoom'].items()},'가장 큰 조각',big)
