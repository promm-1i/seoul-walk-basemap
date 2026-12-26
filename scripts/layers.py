# work/osm.pkl -> work/feat.pkl : 층마다 (모양, 속성, 가장 넓게 보이는 확대 단계).
import pickle,json,sys,time,collections,re
import numpy as np, shapely
from shapely.ops import linemerge
sys.stdout.reconfigure(encoding='utf-8'); t0=time.time(); log=lambda *a:print(f'{time.time()-t0:.0f}s',*a,flush=True)
D=pickle.load(open('work/osm.pkl','rb')); IDS,XY,NT,W,REL=D['ids'],D['xy'],D['nt'],D['w'],D['rel']
AP=json.load(open('names.json',encoding='utf-8'))
def pts(refs):
    p=np.searchsorted(IDS,refs); p[p==len(IDS)]=0; return XY[p[IDS[p]==refs]]
HAN=re.compile('[가-힣ㄱ-ㅎ]')
# n = 한국어 화면(한글 이름이 있으면 한글). en·ja·zs·zt = 외국어 화면, 한글이 섞인 것은 넣지 않는다. 가게가 아니면 en 은 꼭 있다
def names(t):
    L=[t[k] for k in('name:ko','name','brand:ko') if t.get(k)]; ko=next((v for v in L if HAN.search(v)),t.get('name') or t.get('name:ko') or '')
    o=dict(n=ko)
    for k,c in(('en',('name:en','int_name','brand:en')),('ja',('name:ja','name:ja-Hani')),('zs',('name:zh-Hans','name:zh','name:zh-CN')),('zt',('name:zh-Hant','name:zh-TW','name:zh-HK'))):
        v=next((t[x] for x in c if t.get(x) and not HAN.search(t[x])),None)
        if v: o[k]=v
    if ko and not HAN.search(ko): o.setdefault('en',ko)
    if o.get('zs') and o.get('zt')==o['zs']: del o['zt']
    return o
# --- 여러 조각으로 된 넓이 ---
def rel_area(m):
    P=[]
    for want in('outer','inner'):
        L=[pts(W[a][1]) for a,r,c in m if c==1 and a in W and (r==want or want=='outer' and r=='')]
        L=[shapely.linestrings(x) for x in L if len(x)>1]
        P.append(shapely.union_all(list(shapely.polygonize(L).geoms)) if L else None)
    if P[0] is None or P[0].is_empty: return None
    return P[0] if P[1] is None else P[0].difference(P[1])
F=collections.defaultdict(list); used=set()
# 서울 경계 + 2km
seoul=next((m for t,m in REL.values() if t.get('boundary')=='administrative' and t.get('admin_level')=='4' and t.get('name')=='서울특별시'))
S=rel_area(seoul); kx=np.cos(np.radians(37.55)); sc=lambda g,a,b:shapely.transform(g,lambda c:c*[a,b])
BUF=sc(sc(S,111320*kx,110990).buffer(2000).simplify(100),1/(111320*kx),1/110990); log('서울',S.geom_type,[round(v,3) for v in S.bounds],'넓힌 네모',[round(v,3) for v in BUF.bounds])
def land(t):
    l,u,n,a=t.get('leisure'),t.get('landuse'),t.get('natural'),t.get('amenity')
    if n=='water' or u in('reservoir','basin') or t.get('waterway')=='riverbank': return 'water'
    if l in('park','nature_reserve') or t.get('boundary')=='national_park' or u=='recreation_ground': return 'park'
    if l in('garden','pitch','playground','golf_course'): return l
    if u in('grass','meadow','village_green','cemetery','flowerbed') or n in('grassland','heath','scrub'): return 'grass'
    if u=='forest' or n=='wood': return 'wood'
    if u in('farmland','orchard','farmyard','greenhouse_horticulture'): return 'farm'
    if a in('school','university','college','kindergarten') : return 'school'
    if a=='hospital': return 'hosp'
    if u in('commercial','retail'): return 'comm'
    if u in('industrial','railway'): return 'ind'
def height(t):
    for k,m in(('height',1),('building:levels',3.2)):
        q=re.match(r'\s*(\d+(?:\.\d+)?)',t.get(k,''))
        if q and float(q[1])>0: return min(600,max(3,round(float(q[1])*m)))
    return None
under=lambda t:t.get('location')=='underground' or t.get('tunnel') in('yes','building_passage') or t.get('layer','0').startswith('-')
def poly(g,t,src):
    if t.get('building') not in(None,'no'):
        if not under(t): F['building'].append((g,dict(h=height(t)),14))
        return
    k=land(t)
    if not k: return
    if k=='water': F['water'].append((g,{},8)); return
    F['land'].append((g,dict(k=k),8 if k in('park','wood') else 11 if k in('grass','farm','golf_course') else 13))
    if k in('park','golf_course') and t.get('name'): F['parkname'].append((g.representative_point(),names(t)|dict(_a=g.area),13))
bad=0
for r,(t,m) in REL.items():
    if t.get('type')=='multipolygon':
        # 이름표가 바깥 길에만 있는 옛 방식
        if land(t) or t.get('building'):
            try: g=rel_area(m)
            except Exception as e: g=None
            if g is None or g.is_empty: bad+=1; continue
            poly(g,t,'r')
            for a,ro,c in m:
                if c==1 and a in W and land(W[a][0])==land(t) and land(t) and ro=='outer': used.add(a)
log('관계 넓이, 못 만든 것',bad)
RK={'motorway':3,'trunk':3,'primary':3,'motorway_link':3,'trunk_link':3,'primary_link':3,'secondary':2,'tertiary':2,'secondary_link':2,'tertiary_link':2,'residential':1,'unclassified':1,'living_street':1,'service':1,'pedestrian':1,'road':1,'busway':1,'footway':0,'path':0,'steps':0,'cycleway':0,'track':0,'bridleway':0,'corridor':None}
R=collections.defaultdict(list);NM=collections.defaultdict(list);NMT=collections.defaultdict(collections.Counter);RAIL=collections.defaultdict(list)
for i,(t,refs) in W.items():
    if not t: continue
    p=pts(refs)
    if len(p)<2: continue
    h=t.get('highway'); cl=len(refs)>3 and refs[0]==refs[-1] and len(p)>3
    if h and not(cl and t.get('area')=='yes'):
        k=RK.get(h)
        if k is None: continue
        tu=t.get('tunnel') in('yes','building_passage') or t.get('indoor')=='yes'
        if tu and k==0: continue
        sv=h=='service' or k==0 and h in('path','track')
        R[(k,int(tu),int(h=='service'),int(t.get('footway') in('sidewalk','crossing')))].append(p)
        if t.get('name') and k>0 and not tu:
            NM[(t.get('name:ko') or t['name'],k)].append(p)
            q=names(t)
            for z in('en','ja','zs','zt'):
                if z in q: NMT[(q['n'],z)][q[z]]+=1
        continue
    rw=t.get('railway')
    if rw in('rail','subway','light_rail','monorail') and t.get('service') is None: RAIL[(rw,int(t.get('tunnel')=='yes'))].append(p); continue
    ww=t.get('waterway')
    if ww in('river','stream','canal') and t.get('tunnel') is None: F['stream'].append((shapely.linestrings(p),dict(k=ww),10 if ww=='river' else 13)); continue
    if cl and i not in used and (t.get('building') or land(t)): poly(shapely.polygons(p),t,'w')
log({k:len(v) for k,v in F.items()},{str(k):len(v) for k,v in R.items()},{str(k):len(v) for k,v in RAIL.items()})
ZM={3:8,2:10,1:12,0:14}
def merge(L):
    g=linemerge(shapely.multilinestrings([shapely.linestrings(x) for x in L])); return list(getattr(g,'geoms',[g]))
for (k,tu,sv,sw),L in R.items():
    if tu: continue     # 터널은 그리지 않는다
    for g in merge(L): F['side' if sw else 'path' if k==0 else 'service' if sv else 'road'].append((g,dict(k=k) if not sv else dict(k=1,s=1),14 if k==0 or sv else ZM[k]))
for (rw,tu),L in RAIL.items():
    for g in merge(L): F['rail'].append((g,dict(k='r' if rw=='rail' else 's',**(dict(u=1) if tu else {})),10))
# 길 이름: 영어 칸은 names.json 의 로마자(국어의 로마자 표기법)를 먼저 쓴다
RD,RM=AP['road_en'],AP['place_en']
C=collections.Counter()
for (n,k),L in NM.items():
    p=dict(n=n,k=k)
    c=NMT.get((n,'en')); e=RD.get(n) or (c.most_common(1)[0][0] if c else None)
    if e: p['en']=e; C['en']+=1
    C['길']+=1
    for g in merge(L):
        if g.length*88000>60: F['roadname'].append((g,p,{3:12,2:13,1:14}[k]))
from labels import once,clean
F['parkname']=once(F['parkname'])
for _,p,_ in F['parkname']:
    if RM.get(p['n']): p['en']=RM[p['n']]
    for z in('n','en','ja','zs','zt'): C['공원 '+z]+=z in p
log('길 이름',dict(C),len(F['roadname']))
# 역(names.json 의 네 언어 이름), 동·구
for n,s in AP['station'].items(): F['station'].append((shapely.points(s['x'],s['y']),dict(n=n,en=s['en'],ja=s['ja'],zs=s['zh-Hans'],zt=s['zh-Hant']),11))
adm=collections.Counter();mis=[]
DN={k.split(' ')[-1]:v for k,v in AP['dong'].items()}
for r,(t,m) in REL.items():
    if t.get('boundary')!='administrative' or t.get('admin_level') not in('6','8'): continue
    lv=t['admin_level']; lb=next((a for a,ro,c in m if c==0 and ro in('admin_centre','label') and a in NT),None)
    try: g=rel_area(m)
    except Exception: g=None
    if g is None: mis.append(t.get('name')); continue
    if not g.representative_point().within(BUF): continue
    q=names(t)
    if lv=='8':
        m_=re.fullmatch(r'(.*?)제?(\d+)동',q['n']); d=DN.get(q['n']); e=m_ and not d and DN.get(m_[1]+'동')     # 역삼1동 = 역삼동 + 1
        for z,y in(('ja','ja'),('zs','zh-Hans'),('zt','zh-Hant'),('en','en')):
            if d and d.get(y): q[z]=d[y]
            elif e and e.get(y): q[z]=re.sub('(-dong)$' if z=='en' else '(洞)$',(' ' if z=='en' else '')+m_[2]+r'\1',e[y])
    if RM.get(q['n']): q.setdefault('en',RM[q['n']])
    if 'en' in q: q['en']=re.sub(r'\([A-Za-z·]+\)','',q['en'])                 # 4(sa)-dong 의 괄호
    F['place'].append((g.representative_point(),q|dict(k='gu' if lv=='6' else 'dong'),9 if lv=='6' else 12)); adm[lv]+=1
    for z in('en','ja','zs','zt'): adm[lv+z]+=z in q
F['place'].append((shapely.points(126.978,37.5665),dict(n='서울',en='Seoul',ja='ソウル',zs='首尔',zt='首爾',k='city'),8))
log('행정구역',dict(adm),'못 만든 것',mis[:10])
# 주요 곳 이름
A={'bank':'bank','pharmacy':'med','hospital':'med','police':'gov','townhall':'gov','post_office':'gov','fire_station':'gov','courthouse':'gov','library':'cul','cinema':'cul','theatre':'cul','arts_centre':'cul','cafe':'cafe','fast_food':'food','university':'edu','college':'edu','school':'edu','marketplace':'shop','place_of_worship':'rel','restaurant':'food'}
SH={'convenience':'shop','supermarket':'shop','mall':'shop','department_store':'shop','bakery':'cafe','cosmetics':'shop','books':'shop','chemist':'shop','variety_store':'shop','electronics':'shop'}
TO={'hotel':'hotel','museum':'cul','attraction':'cul','gallery':'cul','viewpoint':'cul','hostel':'hotel'}
PR={'edu':0,'gov':1,'cul':1,'hotel':2,'shop':3,'med':3,'bank':3,'cafe':3,'food':4,'rel':5}
def poi(t,g):
    if not t.get('name'): return
    k=A.get(t.get('amenity')) or SH.get(t.get('shop')) or TO.get(t.get('tourism')) or('cul' if t.get('historic') in('palace','castle','monument','city_gate') else None)
    if not k: return
    main=k not in('cafe','food','rel') or 'brand' in t or 'brand:wikidata' in t
    q=names(t)
    F['poi' if main else 'poi2'].append((g,q|dict(k=k,r=0 if t.get('shop') in('mall','department_store') else PR[k]+(0 if t.get('brand') or k in('edu','gov') or t.get('amenity')=='hospital' or t.get('tourism')=='museum' or t.get('historic') else 2 if k=='cul' else 1)+(1 if t.get('shop')=='convenience' else 0)),14))
for t,x,y in NT.values(): poi(t,shapely.points(x,y))
for i,(t,refs) in W.items():
    if t.get('name') and (t.get('amenity') or t.get('shop') or t.get('tourism') or t.get('historic')):
        p=pts(refs)
        if len(p)>3: poi(t,shapely.points(*shapely.polygons(p).centroid.coords[0]))
for t,m in REL.values():
    if t.get('type')=='multipolygon' and t.get('name') and (t.get('amenity') or t.get('shop') or t.get('tourism')):
        try: g=rel_area(m)
        except Exception: g=None
        if g is not None and not g.is_empty: poi(t,g.representative_point())
for l in('parkname','station','poi','poi2'): F[l]=clean(F[l])
log({k:len(v) for k,v in F.items()}); c=collections.Counter(z for l in('poi','poi2') for _,p,_ in F[l] for z in p); log('곳 이름 언어',dict(c))
pickle.dump((dict(F),BUF,S),open('work/feat.pkl','wb'),4); log('끝')
