# Overture 건물 조각(overture_dl/)을 OSM 조각 하나에 합친다. OSM 건물이 먼저, 겹치지 않는 것만 더하고 높이가 비면 채운다
import collections,os
import numpy as np, shapely
from overture import dec
from mvt import area
D=os.path.dirname(os.path.abspath(__file__))+'/overture_dl/'; N=collections.Counter(); SEEN=set()
def read(x,y):
    f=D+f'b_14_{x}_{y}.mvt.gz'
    if not os.path.exists(f): N['조각 없음']+=1; return
    for l,e,t,P,R in dec(f):
        if l!='building' or t!=3 or P.get('is_underground'): continue
        A=[]                                                 # 넓이가 + 면 바깥, - 면 바로 앞 바깥의 구멍
        for r in R:
            a=np.array(r)
            if len(a)<3: continue
            if area(a)>0: A.append([a,[]])
            elif A: A[-1][1].append(a)
        for o,h in A:
            g=shapely.polygons(o,holes=[shapely.linearrings(i) for i in h]) if h else shapely.polygons(o)
            yield g if g.is_valid else g.buffer(0),P
def merge(x,y,ff):
    """ff: 이 조각의 OSM 건물 [(모양, 속성)]. 조각 좌표(0~4096, 바깥 64)"""
    B=list(read(x,y))
    if not B: return ff
    O=[f[0] for f in ff]; G=np.array([b[0] for b in B],dtype=object); ar=shapely.area(G); cov=np.zeros(len(G)); inside=lambda g:(lambda c:0<=c.x<4096 and 0<=c.y<4096)(g.centroid)
    if O:
        Oa=np.array(O,dtype=object); Oa=np.where(shapely.is_valid(Oa),Oa,shapely.buffer(Oa,0)); i,j=shapely.STRtree(Oa).query(G,predicate='intersects'); s=shapely.area(shapely.intersection(G[i],Oa[j])); np.add.at(cov,i,s); oa=shapely.area(Oa)
        for a,b,v in zip(i,j,s):                             # 같은 건물(서로 반 넘게 겹침)인데 OSM 쪽에 높이가 없으면 채운다
            p=ff[b][1]
            if not p.get('h') and v>.5*ar[a] and v>.5*oa[b]:
                h=high(B[a][1])
                if h: ff[b][1]['h']=h; N['높이 채움']+=1
    for f in ff: N['OSM']+=inside(f[0])
    for g,(q,P),a,c in zip(G,B,ar,cov):
        osm=P['@geometry_source']=='OpenStreetMap'
        if c>.2*a: N['겹쳐서 뺌 '+('OSM' if osm else 'CC BY')]+=inside(g); continue
        g=shapely.simplify(g,1.2)
        if g.is_empty or g.area<=40: N['너무 작아 뺌']+=1; continue
        h=high(P); ff.append((g,dict(h=h) if h else {})); N['더함 '+('OSM 11-29' if osm else 'CC BY')]+=inside(g)
    N['합친 뒤']+=sum(inside(f[0]) for f in ff); N['높이 있음']+=sum(inside(f[0]) for f in ff if f[1].get('h'))
    return ff
def high(P):
    h=P.get('height') or (P.get('num_floors') or 0)*3.2
    return min(600,max(3,round(h))) if h>0 else None
