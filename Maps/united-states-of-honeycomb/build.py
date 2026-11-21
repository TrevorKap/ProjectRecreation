"""data/colonies.json (Census of Ag 2022, Table 21) + us-atlas counties -> data/cells.json
Equal-area hex comb: each hex = HEX_KM2, each filled hex = UNIT colonies. Per-state filled count is
round(state colonies / UNIT); which hexes fill comes from county colonies spread over land by area."""
import json, math, os, re
import numpy as np
from pyproj import Transformer
from shapely import STRtree, points as mkpts
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import transform

H = os.path.dirname(os.path.abspath(__file__))
UNIT, HEX_KM2 = 5000, 1250.0
A = math.sqrt(HEX_KM2 / (1.5 * math.sqrt(3)))  # hex side, km (pointy-top)
W, V = math.sqrt(3) * A, 1.5 * A  # column / row spacing
NAMES = {1:"Alabama",2:"Alaska",4:"Arizona",5:"Arkansas",6:"California",8:"Colorado",9:"Connecticut",10:"Delaware",12:"Florida",13:"Georgia",15:"Hawaii",16:"Idaho",17:"Illinois",18:"Indiana",19:"Iowa",20:"Kansas",21:"Kentucky",22:"Louisiana",23:"Maine",24:"Maryland",25:"Massachusetts",26:"Michigan",27:"Minnesota",28:"Mississippi",29:"Missouri",30:"Montana",31:"Nebraska",32:"Nevada",33:"New Hampshire",34:"New Jersey",35:"New Mexico",36:"New York",37:"North Carolina",38:"North Dakota",39:"Ohio",40:"Oklahoma",41:"Oregon",42:"Pennsylvania",44:"Rhode Island",45:"South Carolina",46:"South Dakota",47:"Tennessee",48:"Texas",49:"Utah",50:"Vermont",51:"Virginia",53:"Washington",54:"West Virginia",55:"Wisconsin",56:"Wyoming"}

# ---- topojson -> shapely (lon/lat)
topo = json.load(open(os.path.join(H, "data/counties-10m.json")))
sc, tr = topo["transform"]["scale"], topo["transform"]["translate"]
arcs = []
for a in topo["arcs"]:
    x = y = 0; pts = []
    for dx, dy in a:
        x += dx; y += dy; pts.append((x * sc[0] + tr[0], y * sc[1] + tr[1]))
    arcs.append(pts)
def ring(idx):
    out = []
    for i in idx:
        p = arcs[i] if i >= 0 else arcs[~i][::-1]
        out += p if not out else p[1:]
    return out
def geom(g):
    polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
    ok = lambda r: len(r) >= 4
    return MultiPolygon([Polygon(ring(p[0]), [r for r in map(ring, p[1:]) if ok(r)]) for p in polys if p and ok(ring(p[0]))]).buffer(0)
counties = [(c["id"], c["properties"]["name"], geom(c)) for c in topo["objects"]["counties"]["geometries"]]

# ---- county values (suppressed counties share what the state total leaves over)
ALIAS = {"fairbanks": "fairbanksnorthstar"}
def norm(s):
    s = s.lower().replace("\u00f1", "n"); s = _norm(s); return ALIAS.get(s, s)
_norm = lambda s: re.sub(r"\b(county|parish|borough|census area|city and borough|municipality|city|and)\b|[^a-z]", "", s.lower().replace("saint", "st").replace("ste.", "ste"))
raw = json.load(open(os.path.join(H, "data/colonies.json")))
val, miss = {}, []
for fips, s in raw.items():
    cs = [c for c in counties if c[0][:2] == fips]
    byn = {}
    for c in cs: byn.setdefault(norm(c[1]), []).append(c[0])
    got, supp = {}, []
    for name, v in s["counties"].items():
        ids = byn.get(norm(name))
        if not ids: miss.append((fips, name, v)); continue
        for i in ids: (supp.append(i) if v is None else got.__setitem__(i, v / len(ids)))
    rest = max(s["total"] - sum(got.values()), 0)
    tgt = supp or [c[0] for c in cs if c[0] not in got]  # no (D) rows -> leftover goes to counties the table omits
    for i in tgt: got[i] = got.get(i, 0) + rest / max(len(tgt), 1)
    val.update(got)
print("unmatched table rows:", miss)

# ---- project: CONUS Albers; Alaska and Hawaii as insets
conus = Transformer.from_crs(4326, 5070, always_xy=True).transform
ak = Transformer.from_crs(4326, "+proj=aea +lat_1=55 +lat_2=65 +lat_0=50 +lon_0=-154 +units=m", always_xy=True).transform
hi = Transformer.from_crs(4326, "+proj=aea +lat_1=8 +lat_2=18 +lat_0=3 +lon_0=-157 +units=m", always_xy=True).transform
AK_SCALE = 0.27
def proj(fips, g):
    if fips == "02": g = transform(lambda x, y: tuple(np.array(ak(x, y)) * AK_SCALE), g)
    elif fips == "15": g = transform(hi, g)
    else: g = transform(conus, g)
    return g
polys = [(i, i[:2], proj(i[:2], g)) for i, _, g in counties if i[:2] in raw]
# insets: slide Alaska / Hawaii below the Southwest
def bounds(f):
    b = [p.bounds for _, s, p in polys if s == f]; return min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)
cb = [p.bounds for _, s, p in polys if s not in ("02", "15")]
cx0, cy0 = min(b[0] for b in cb), min(b[1] for b in cb)
from shapely.affinity import translate
def place(f, tx, ty):
    global polys
    b = bounds(f); polys = [(i, s, translate(p, tx - b[0], ty - b[1]) if s == f else p) for i, s, p in polys]
place("02", cx0 + 100e3, cy0 - 60e3)
b = bounds("02"); place("15", b[2] + 150e3, cy0 - 40e3)

# ---- sample land on a fine grid, assign each point to a county and a hex
tree = STRtree([p for _, _, p in polys])
minx = min(p.bounds[0] for _, _, p in polys); maxx = max(p.bounds[2] for _, _, p in polys)
miny = min(p.bounds[1] for _, _, p in polys); maxy = max(p.bounds[3] for _, _, p in polys)
step = A * 1000 / 4
gx, gy = np.meshgrid(np.arange(minx, maxx, step), np.arange(miny, maxy, step))
P = mkpts(gx.ravel(), gy.ravel())
qi = tree.query(P, predicate="within")  # [point idx, polygon idx]
pi, ci = qi[0], qi[1]
ids = [i for i, _, _ in polys]
px, py = gx.ravel()[pi] / 1000, gy.ravel()[pi] / 1000  # km
npts = np.bincount(ci, minlength=len(polys))
colon = np.array([val.get(i, 0) for i in ids], float)
# counties too small to catch a grid point: attach their colonies to their centroid
extra = [(polys[k][2].representative_point(), colon[k], polys[k][1]) for k in np.where(npts == 0)[0] if not polys[k][2].is_empty]
w = colon[ci] / np.maximum(npts[ci], 1)
# pointy-top axial hex index of each point
q_f = (math.sqrt(3) / 3 * px - py / 3) / A; r_f = (2 / 3 * py) / A
def hexround(q, r):
    x, z = q, r; y = -x - z
    rx, ry, rz = np.round(x), np.round(y), np.round(z)
    dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
    m1 = (dx > dy) & (dx > dz); m2 = ~m1 & (dy > dz)
    rx = np.where(m1, -ry - rz, rx); rz = np.where(~m1 & ~m2, -rx - ry, rz)
    return rx.astype(int), rz.astype(int)
hq, hr = hexround(q_f, r_f)
sfips = np.array([int(polys[k][1]) for k in ci])
cells = {}
for q, r, ww, sf, c in zip(hq, hr, w, sfips, ci):
    d = cells.setdefault((q, r), {"m": 0.0, "n": 0, "s": {}})
    d["m"] += ww; d["n"] += 1; d["s"][sf] = d["s"].get(sf, 0) + 1
for pt, v, sf in extra:
    q, r = hexround(np.array([(math.sqrt(3) / 3 * pt.x / 1000 - pt.y / 3000) / A]), np.array([(2 / 3 * pt.y / 1000) / A]))
    k = (int(q[0]), int(r[0]))
    if k in cells: cells[k]["m"] += v
full = HEX_KM2 / (step / 1000) ** 2
keep = {k: d for k, d in cells.items() if d["n"] >= 0.3 * full}
print("hexes", len(keep), "of", len(cells))

# ---- fill: per state, top-K cells by lightly smoothed mass (overflow spills to neighbours)
nb = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1)]
state_of = {k: max(d["s"], key=d["s"].get) for k, d in keep.items()}
mass = {k: d["m"] / UNIT for k, d in keep.items()}
for _ in range(2):
    new = {}
    for k, m in mass.items():
        ns = [mass[(k[0] + a, k[1] + b)] for a, b in nb if state_of.get((k[0] + a, k[1] + b)) == state_of[k]]
        new[k] = 0.6 * m + 0.4 * (sum(ns) / len(ns) if ns else m)
    mass = new
rng = np.random.default_rng(7)
filled, stats = set(), {}
for f, s in raw.items():
    f = int(f)
    ks = [k for k in keep if state_of[k] == f]
    n = max(1, round(s["total"] / UNIT)) if s["total"] >= UNIT / 2 else 0
    n = min(n, len(ks))
    order = sorted(ks, key=lambda k: -(mass[k] + rng.random() * 1e-6))
    filled.update(order[:n])
    stats[f] = {"name": NAMES[f], "colonies": s["total"], "hexes": len(ks), "filled": n}
out = {"unit": UNIT, "hexKm2": HEX_KM2, "side": A,
       "states": [stats[k] for k in sorted(stats)],
       "idx": {str(k): n for n, k in enumerate(sorted(stats))},
       "cells": [[round(W * (k[0] + k[1] / 2), 1), round(V * k[1], 1), int(k in filled), sorted(stats).index(state_of[k])] for k in keep]}
json.dump(out, open(os.path.join(H, "data/cells.json"), "w"), separators=(",", ":"))
tot = sum(s["colonies"] for s in stats.values()); nf = len(filled)
print("colonies", tot, "filled hexes", nf, "of", len(keep), f"= {nf/len(keep):.0%}")
for s in sorted(stats.values(), key=lambda s: -s["filled"] / max(s["hexes"], 1))[:8]: print(s)
open(os.path.join(H, "index.html"), "w", encoding="utf-8").write(
    open(os.path.join(H, "template.html"), encoding="utf-8").read().replace("__DATA__", json.dumps(out, separators=(",", ":"))))
