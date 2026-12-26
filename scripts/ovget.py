# Overture 건물 조각(서울 +2km, 확대 14)만 overture_dl/ 로 받는다. 어느 조각인지는 옆에 둔 seoul.pmtiles 를 보고 안다. python ovget.py [go]
import sys,struct,gzip,urllib.request,bisect,os,json
from concurrent.futures import ThreadPoolExecutor
H=os.path.dirname(os.path.abspath(__file__))+'/'; sys.path.insert(0,H); sys.stdout.reconfigure(encoding='utf-8')
from mvt import Read,tid
U='https://overturemaps-extras-us-west-2.s3.us-west-2.amazonaws.com/tiles/2026-12-16.0/buildings.pmtiles'; OUT=H+'overture_dl/'; CAP=70e6; used=0
def rng(a,n):
    global used
    for k in range(4):
        try:
            b=urllib.request.urlopen(urllib.request.Request(U,headers={'Range':f'bytes={a}-{a+n-1}'}),timeout=60).read(); assert len(b)==n; used+=n; return b
        except Exception as e: err=e
    raise err
def ent(b):
    d=gzip.decompress(b); i=0;L=[]
    while i<len(d):
        r=k=0
        while 1:
            c=d[i]; i+=1; r|=(c&127)<<k; k+=7
            if c<128: break
        L.append(r)
    n=L[0];T=[];p=0
    for v in L[1:n+1]: p+=v; T.append(p)
    R=L[n+1:2*n+1];S=L[2*n+1:3*n+1];O=[]
    for j,v in enumerate(L[3*n+1:]): O.append(O[-1]+S[j-1] if v==0 and j else v-1)
    return T,R,S,O
h=rng(0,127); ro,rl,mo,ml,lo,ll,do,dl=struct.unpack('<8Q',h[8:72]); root=ent(rng(ro,rl)); cache={}
def find(t,dr=root,dep=0):
    T,R,S,O=dr; j=bisect.bisect_right(T,t)-1
    if j<0: return None
    if R[j]==0:
        k=O[j]
        if k not in cache: cache[k]=ent(rng(lo+k,S[j]))
        return find(t,cache[k],dep+1)
    return (O[j],S[j]) if t<T[j]+R[j] else None
os.makedirs(OUT,exist_ok=True); os.makedirs(H+'work',exist_ok=True); E=Read(H+'seoul.pmtiles').E; b=(126.742,37.411,127.206,37.719); want=[(x,y) for x in range(13950,14000) for y in range(6300,6370) if tid(14,x,y) in E]
got={k:find(tid(14,*k)) for k in want}; none=[k for k,v in got.items() if not v]; tot=sum(v[1] for v in got.values() if v)
print('조각',len(want),'없는 조각',len(none),none[:20],'받을 크기',round(tot/1e6,2),'MB, 목차',round(used/1e6,2),'MB')
if tot+used>CAP: sys.exit('70MB 를 넘어 멈춤')
if sys.argv[1:]==['go']:
    json.dump(dict(url=U,tiles=[[*k,*v] for k,v in got.items() if v]),open(H+'work/ovlist.json','w'))
    def one(k):
        f=OUT+f'b_14_{k[0]}_{k[1]}.mvt.gz'
        if not(os.path.exists(f) and os.path.getsize(f)==got[k][1]): open(f,'wb').write(rng(do+got[k][0],got[k][1]))
    with ThreadPoolExecutor(6) as ex: list(ex.map(one,[k for k in want if got[k]]))
    print('받음',len(os.listdir(OUT)),round(sum(os.path.getsize(OUT+f) for f in os.listdir(OUT))/1e6,2),'MB, 모두 내려받은 양',round(used/1e6,2),'MB')
