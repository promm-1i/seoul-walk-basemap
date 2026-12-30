# 걷는 길 조각(BWT1)을 data/walk/ 로 모으고, 조각마다 줄 순서대로 길 이름과 표시를 적은 names.bin 을 만든다.
# python -X utf8 build_walk.py <조각 폴더(13/x/y.bwt)> <osm.pkl> <나올 폴더>
#
# names.bin(zlib): 'WNM1', 이름 수, (글자 바이트 수, UTF-8)…, 조각 수, (x, y, 줄 수, (이름 번호 0=없음, 표시)…)…  수는 모두 varint
# 표시: 1 차 연결로(*_link)  2 건널목  4 옆 큰길에서 빌린 이름  8 한쪽 통행 찻길  16 땅속·건물 안  32 다리 위  64 보도가 확인되지 않은 찻길 터널(걷지 않는다)  128 물가 산책로(둑 아래라 옆 길과 바로 이어지지 않는다)
import collections, math, os, pickle, re, shutil, struct, sys, zlib
import numpy as np, shapely
SRC, PKL, OUT = sys.argv[1:4]
X, Y = range(6980, 6991), range(3168, 3177)      # 서울을 덮는 확대 13 조각 99개

def tile_lon(x): return x / 8192 * 360 - 180
def tile_lat(y): return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 8192))))
def rnd(v): return math.floor(v + .5)            # 코틀린 roundToInt 와 같음

def decode(b):
    b = zlib.decompress(b); assert b[:4] == b'BWT1'; z, x, y = struct.unpack('<iii', b[4:16]); p = 16
    def var():
        nonlocal p
        v = s = 0
        while True:
            q = b[p]; p += 1; v |= (q & 127) << s
            if q < 128: return v
            s += 7
    zz = lambda v: (v >> 1) ^ -(v & 1)
    n = var(); la, lo = rnd(tile_lat(y + 1) * 1e7), rnd(tile_lon(x) * 1e7); pt = []
    for _ in range(n): la += zz(var()); lo += zz(var()); pt.append((la, lo))
    L = []
    for _ in range(var()):
        k = b[p]; p += 1; c = var(); i = 0; ns = []
        for _ in range(c): i += zz(var()); ns.append(i)
        L.append((k, ns))
    assert p == len(b); return pt, L

D = pickle.load(open(PKL, 'rb')); IDS = D['ids']; E7 = np.floor(D['xy'] * 1e7 + .5).astype(np.int64)
W = [(t, r) for t, r in D['w'].values() if 'highway' in t]
seg = {}
for t, r in W:
    q = np.searchsorted(IDS, r); q[q == len(IDS)] = 0; ok = IDS[q] == r
    c = [(int(E7[i, 1]), int(E7[i, 0])) if k else None for i, k in zip(q, ok)]
    for a, b in zip(c, c[1:]):
        if a and b: seg.setdefault((a, b), []).append(t)

kx, ky = 111320 * math.cos(math.radians(37.55)), 111320
# 큰길의 터널·지하차도는 보도가 적혀 있지 않으면 걷지 않는다. 골목과 이면도로는 60m 까지는 철길 밑 굴다리로 보아 걷는다
BIG = re.compile('(primary|secondary|tertiary)'); SMALL = {'residential', 'unclassified', 'living_street', 'road', 'service'}
def shut(t, r):
    h = t.get('highway', '')
    if t.get('tunnel') in (None, 'no', 'building_passage') or not (BIG.match(h) or h in SMALL): return False
    if t.get('foot') in ('yes', 'designated', 'permissive') or any(t.get(k) in ('yes', 'both', 'left', 'right', 'separate') for k in ('sidewalk', 'sidewalk:both', 'sidewalk:left', 'sidewalk:right')): return False
    if BIG.match(h): return True
    q = np.searchsorted(IDS, r); q[q == len(IDS)] = 0; p = E7[q[IDS[q] == r]] * 1e-7 * [kx, ky]
    return len(p) > 1 and float(np.hypot(*np.diff(p, axis=0).T).sum()) > 60
ROAD = re.compile('primary|secondary|tertiary|residential|unclassified|living_street|trunk|road')
def flags(t):
    f = 1 if t['highway'].endswith('_link') else 0
    if t.get('footway') == 'crossing' or t['highway'] == 'crossing' or t.get('path') == 'crossing' or t.get('cycleway') == 'crossing': f |= 2
    if t.get('oneway') in ('yes', '1', '-1') and ROAD.match(t['highway']): f |= 8
    if id(t) in SHUT: f |= 64
    if id(t) in LOW: f |= 128
    if t.get('indoor') in ('yes', 'corridor') or t.get('tunnel') not in (None, 'no') or str(t.get('layer', '0')).startswith('-'): f |= 16
    if t.get('bridge') not in (None, 'no'): f |= 32
    return f
SHUT = {id(t) for t, r in W if shut(t, r)}

# 물가 산책로: 이름 있는 하천에서 30m 안, 다리나 찻길 밑을 지나거나 땅보다 낮다고 적힌 길은 90m 안. 이름 없는 것은 공원 안의 평평한 물길이나 골짜기가 많아 뺀다
yes = lambda v: v not in (None, 'no')
def line(r):
    q = np.searchsorted(IDS, r); q[q == len(IDS)] = 0; p = E7[q[IDS[q] == r]] * 1e-7 * [kx, ky]
    return shapely.LineString(p) if len(p) > 1 else shapely.LineString()
flow = [line(r) for t, r in D['w'].values() if t.get('waterway') in ('river', 'stream', 'canal') and t.get('name') and not yes(t.get('tunnel'))]
wet = lambda t: t.get('natural') == 'water' or t.get('waterway') == 'riverbank'
pond = [line(r) for t, r in D['w'].values() if wet(t)]
for t, ms in D['rel'].values():
    if wet(t): pond += [line(D['w'][m[0]][1]) for m in ms if m[2] == 1 and m[0] in D['w']]
pond = shapely.get_parts(shapely.polygonize([g for g in pond if not g.is_empty]))
water = shapely.STRtree(flow + list(pond[np.unique(shapely.STRtree(flow).query(pond, 'intersects')[0])]))      # 하천이 지나는 물만. 연못가는 빼고
BR = [(line(r), set(r.tolist())) for t, r in W if yes(t.get('bridge')) and t['highway'] not in ('steps', 'proposed', 'construction')]
over = shapely.STRtree([g for g, _ in BR])
def low(t, r):
    if t['highway'] not in ('footway', 'path', 'cycleway', 'pedestrian') or yes(t.get('bridge')) or 'crossing' in (t.get('footway'), t.get('path'), t.get('cycleway')) or t.get('footway') == 'sidewalk': return False
    g = line(r)
    if g.is_empty: return False
    under = yes(t.get('tunnel')) or str(t.get('layer', '0')).startswith('-') or any(g.crosses(BR[i][0]) and not BR[i][1] & set(r.tolist()) for i in over.query(g, 'intersects'))
    p = shapely.line_interpolate_point(g, [.1, .3, .5, .7, .9], normalized=True)
    return len(set(water.query(p, 'dwithin', 90 if under else 30)[0].tolist())) > (1 if under else 2)      # 길을 다섯 자리에서 본다
LOW = {id(t) for t, r in W if low(t, r)}
def label(t):
    n = (t.get('name:ko') or t.get('name') or '').strip()
    return n if re.search('[가-힣]', n) else ''

# 이름 없는 보도·골목에 빌려줄 이름: 20m 안에서 나란히(20도) 가는 이름 있는 찻길
G, GN, GA = [], [], []
tiles = {}; st = collections.Counter()
for x in X:
    for y in Y:
        raw = open(f'{SRC}/13/{x}/{y}.bwt', 'rb').read(); pt, L = decode(raw); out = []
        for k, ns in L:
            c = collections.Counter(); T = {}
            for a, b in zip(ns, ns[1:]):
                A, B = pt[a], pt[b]
                for t in seg.get((A, B)) or seg.get((B, A)) or []: c[id(t)] += 1; T[id(t)] = t
            if not c: st['원본에서 못 찾은 줄'] += 1; out.append(['', 0, ns, k]); continue
            t = T[c.most_common(1)[0][0]]; n = label(t); st['막은 터널'] += id(t) in SHUT; st['물가 산책로'] += id(t) in LOW; st['다리'] += t.get('bridge') not in (None, 'no'); out.append([n, flags(t), ns, k])
            if n and ROAD.match(t['highway']):
                p = np.array([(pt[i][1] * 1e-7 * kx, pt[i][0] * 1e-7 * ky) for i in ns])
                for a, b in zip(p, p[1:]): G.append(shapely.LineString([a, b])); GN.append(n); GA.append(math.atan2(*(b - a)[::-1]) % math.pi)
        tiles[x, y] = (raw, pt, out)
tree = shapely.STRtree(G)
for raw, pt, out in tiles.values():
    for o in out:
        st['줄'] += 1
        if o[0]: st['이름 있음'] += 1; continue
        if o[1] & (2 | 16) or (o[3] & 63) in (11, 13): continue      # 건널목·땅속·계단·산길은 빌리지 않는다
        p = np.array([(pt[i][1] * 1e-7 * kx, pt[i][0] * 1e-7 * ky) for i in o[2]]); v = collections.Counter(); tot = 0
        for a, b in zip(p, p[1:]):
            l = float(np.hypot(*(b - a))); tot += l
            if l < 1: continue
            an = math.atan2(*(b - a)[::-1]) % math.pi; m = shapely.Point((a + b) / 2); best = None
            for i in tree.query(m, 'dwithin', 20):
                d = abs(GA[i] - an); d = min(d, math.pi - d)
                if d < math.radians(20):
                    q = m.distance(G[i])
                    if best is None or q < best[0]: best = q, GN[i]
            if best: v[best[1]] += l
        if v:
            n, l = v.most_common(1)[0]
            if l >= tot * .6: o[0] = n; o[1] |= 4; st['빌린 이름'] += 1

names = [n for n, _ in collections.Counter(o[0] for _, _, out in tiles.values() for o in out if o[0]).most_common()]; no = {n: i + 1 for i, n in enumerate(names)}; no[''] = 0
buf = bytearray(b'WNM1')
def var(v):
    while v > 127: buf.append(v & 127 | 128); v >>= 7
    buf.append(v)
var(len(names))
for n in names: e = n.encode(); var(len(e)); buf.extend(e)
var(len(tiles))
for (x, y), (_, _, out) in tiles.items():
    var(x); var(y); var(len(out))
    for o in out: var(no[o[0]]); var(o[1])
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
for (x, y), (raw, _, _) in tiles.items(): open(f'{OUT}/{x}_{y}.bwt', 'wb').write(raw)
open(f'{OUT}/names.bin', 'wb').write(zlib.compress(bytes(buf), 9))
print(dict(st), '이름', len(names), 'names.bin', os.path.getsize(f'{OUT}/names.bin'), '조각', len(tiles), sum(len(t[0]) for t in tiles.values()))
