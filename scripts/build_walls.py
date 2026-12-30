# 걸어서 건너지 못하는 것(담·철길·물·건물·걷는 길에 없는 찻길)을 조각마다 x_y.wall 로 만든다. build_walk.py 가 폴더를 비우고 새로 만드니 그 뒤에 돌린다.
# python -X utf8 build_walls.py <osm.pkl> <걷는 길 조각 폴더> <앱의 toilets.tsv>
#
# x_y.wall(zlib): 'WBW1', 선 수, (점 수, (위도 차, 경도 차)…)…, 건물 수, (점 수, (위도 차, 경도 차)…)…  수는 모두 varint(차이는 zigzag)
# 선은 1e-6 도, 건물은 5e-6 도 단위. 건물은 마지막 점을 첫 점에 잇는다. 여러 조각에 걸친 것은 조각마다 넣는다
import math, os, pickle, re, sys, zlib
import numpy as np, shapely
PKL, WALK, TOILETS = sys.argv[1:4]
src = open(os.path.join(os.path.dirname(__file__), 'build_walk.py'), encoding='utf8').read()
exec('import struct\n' + src[src.index('X, Y = range'):src.index('D = pickle.load')])      # 조각 읽기(decode)는 build_walk.py 와 같다
KX, KY = 111320 * math.cos(math.radians(37.55)), 111320
NEAR = 60          # 걷는 길에서 이보다 먼 것은 붙는 선에 걸릴 일이 없다
STOP = 15          # 역 화장실 점에서 이만큼은 역 안으로 본다
REACH = 2100       # 걷는 길은 화장실 2km 안에서만 잰다

D = pickle.load(open(PKL, 'rb')); IDS = D['ids']; E7 = np.floor(D['xy'] * 1e7 + .5).astype(np.int64)
net, lines = set(), []
for x in X:
    for y in Y:
        pt, L = decode(open(f'{WALK}/{x}_{y}.bwt', 'rb').read())
        for _, ns in L:
            for a, b in zip(ns, ns[1:]): net |= {(pt[a], pt[b]), (pt[b], pt[a])}
            lines.append(shapely.LineString([(pt[i][1] * 1e-7 * KX, pt[i][0] * 1e-7 * KY) for i in ns]))
near_way = shapely.STRtree(lines)
T = [l.split('\t') for l in open(TOILETS, encoding='utf8') if l.strip() and l[0] != '#']
near_toilet = shapely.STRtree([shapely.Point(float(l[4]) * KX, float(l[5]) * KY) for l in T])

water = {m[0] for t, ms in D['rel'].values() if t.get('natural') == 'water' or t.get('waterway') == 'riverbank' for m in ms if m[2] == 1}
no = lambda v: v in (None, 'no')
def ground(t): return no(t.get('tunnel')) and no(t.get('bridge')) and no(t.get('covered')) and str(t.get('layer', '0')) == '0' and t.get('location') not in ('underground', 'overground')
def what(i, t):
    if t.get('barrier') in ('wall', 'fence', 'retaining_wall', 'city_wall', 'guard_rail', 'hedge'): return '담'
    if not ground(t): return
    if t.get('railway') in ('rail', 'light_rail', 'subway', 'narrow_gauge'): return '철길'
    if i in water or t.get('natural') == 'water' or t.get('waterway') in ('river', 'stream', 'canal', 'ditch', 'drain', 'riverbank'): return '물'
    if re.match('motorway|trunk|primary|secondary|tertiary|busway', t.get('highway', '')): return '찻길'
    if t.get('building'): return '건물'

def xy(r):
    q = np.searchsorted(IDS, r); q[q == len(IDS)] = 0; return E7[q[IDS[q] == r]] * 1e-7 * [KX, KY]

# 관계로 그린 건물: 바깥 테두리에서 안뜰을 뺀다. 테두리가 여러 줄로 나뉘어 있기도 하다
rel, member = [], set()
def rings(ms, inner):
    g = [shapely.LineString(p) for m in ms if m[2] == 1 and (m[1] == 'inner') == inner and m[0] in D['w'] for p in [xy(D['w'][m[0]][1])] if len(p) > 1]
    return shapely.union_all(shapely.get_parts(shapely.polygonize(shapely.get_parts(shapely.node(shapely.union_all(g))))) if g else [])
for t, ms in D['rel'].values():
    if no(t.get('building')) or not ground(t): continue
    g = shapely.difference(rings(ms, False), rings(ms, True))
    if g.is_empty: continue
    rel += [p for p in shapely.get_parts(g) if p.geom_type == 'Polygon']; member |= {m[0] for m in ms if m[2] == 1 and m[1] != 'inner'}

# 역 안에서는 선로와 찻길이 막지 않는다. 화장실 점이 승강장이나 길 한가운데(지하역)에 찍혀 있고 나가는 곳은 양쪽에 있다
station = [shapely.Polygon(p) for t, r in D['w'].values() if t.get('building') == 'train_station' or t.get('railway') == 'station' for p in [xy(r)] if len(p) > 3 and r[0] == r[-1]]
stop = shapely.STRtree([shapely.make_valid(g) for g in station] + [shapely.Point(float(l[4]) * KX, float(l[5]) * KY).buffer(STOP) for l in T if l[6] == 'metro'])

kinds = {}
for i, (t, r) in D['w'].items():
    k = what(i, t)
    if not k or k == '건물' and i in member: continue
    q = np.searchsorted(IDS, r); q[q == len(IDS)] = 0; ok = IDS[q] == r
    c = [(int(E7[j, 1]), int(E7[j, 0])) if o else None for j, o in zip(q, ok)]; run = []
    for a, b in zip(c, c[1:]):
        if a and b and not (k == '찻길' and (a, b) in net):
            if not run: run = [a]
            run.append(b)
        elif run: kinds.setdefault(k, []).append(run); run = []
    if run: kinds.setdefault(k, []).append(run)

def tile(px, py): return tile_of(px / KX, py / KY)
def tile_of(lon, lat):
    p = math.radians(lat)
    return math.floor((lon + 180) / 360 * 8192), math.floor((1 - math.log(math.tan(p) + 1 / math.cos(p)) / math.pi) / 2 * 8192)
tiles = {(x, y): ([], []) for x in X for y in Y}
def put(ring, unit, pts):
    c = [(round(y / KY * 1e6 / unit), round(x / KX * 1e6 / unit)) for x, y in pts]
    c = [a for a, b in zip(c, [None] + c) if a != b]
    if len(c) < (3 if ring else 2): return
    p = np.array(pts); x0, y1 = tile(*p.min(0)); x1, y0 = tile(*p.max(0))
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            if (x, y) in tiles: tiles[x, y][ring].append(c)
def ring(s):
    # 안뜰이 있으면 바깥 테두리에서 안뜰까지 갔다가 되돌아오는 선을 넣어 한 줄로 잇는다
    out = list(s.exterior.coords)[:-1]
    for h in s.interiors:
        h = list(h.coords)[:-1]; i, j = min(((i, j) for i in range(len(out)) for j in range(len(h))), key=lambda v: math.dist(out[v[0]], h[v[1]]))
        out = out[:i + 1] + h[j:] + h[:j + 1] + out[i:]
    return out
for k, L in kinds.items():
    g = np.array([shapely.LineString([(o * 1e-7 * KX, a * 1e-7 * KY) for a, o in l]) for l in L]); n = 0
    g = g[np.unique(near_way.query(g, 'dwithin', NEAR)[0])]
    if k == '건물':
        g = np.array([shapely.Polygon(s.coords) for s in g if len(s.coords) > 3 and s.coords[0] == s.coords[-1]] + [rel[j] for j in np.unique(near_way.query(rel, 'dwithin', NEAR)[0])])
        g = g[np.unique(near_toilet.query(g, 'dwithin', REACH)[0])]; g = g[shapely.area(g) > 25]
    if k in ('철길', '찻길'): g = [p for s in g for p in shapely.get_parts(shapely.difference(s, shapely.union_all(stop.geometries[stop.query(s, 'intersects')]))) if p.length > 0]
    for s in shapely.simplify(g, 1.5 if k == '건물' else 1):
        if k == '건물': put(1, 5, ring(s)); n += 1; continue
        c = list(s.coords)
        for i in range(0, len(c) - 1, 15): put(0, 1, c[i:i + 16]); n += 1      # 긴 강과 철길은 끊어 담아야 둘레만 볼 수 있다
    print(k, n)

total = 0
for (x, y), parts in tiles.items():
    b = bytearray(b'WBW1')
    def var(v):
        while v > 127: b.append(v & 127 | 128); v >>= 7
        b.append(v)
    for l in parts:
        l.sort(key=lambda c: (c[0][0] // 400, c[0][1])); var(len(l)); la = lo = 0
        for c in l:
            var(len(c))
            for a, o in c: var((a - la) << 1 ^ (a - la) >> 63); var((o - lo) << 1 ^ (o - lo) >> 63); la, lo = a, o
    z = zlib.compress(bytes(b), 9); total += len(z); open(f'{WALK}/{x}_{y}.wall', 'wb').write(z)
print('조각', len(tiles), '크기', total)
