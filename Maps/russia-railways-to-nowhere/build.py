"""Build data/rails.json from OSM Overpass dumps (data/lost_raw.json, optional data/active_raw.json)
and geoBoundaries ADM1 (data/adm1.geojson). Run: python -I build.py"""
import json, math, os
from shapely.geometry import shape, Point, LineString
from shapely.strtree import STRtree

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
R = 6371.0088


def km(g):
    t = 0
    for (x1, y1), (x2, y2) in zip(g, g[1:]):
        p1, p2 = math.radians(y1), math.radians(y2)
        a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(x2 - x1) / 2) ** 2
        t += 2 * R * math.asin(math.sqrt(a))
    return t


def load(p):
    with open(os.path.join(D, p), encoding="utf-8") as f:
        return json.load(f)


feats = load("adm1.geojson")["features"]
geoms = [shape(f["geometry"]).buffer(0) for f in feats]
names = [f["properties"]["shapeName"] for f in feats]
tree = STRtree(geoms)


def region(g):
    pt = Point(g[len(g) // 2])
    for i in tree.query(pt):
        if geoms[i].contains(pt):
            return names[i]
    j = tree.nearest(pt)  # coastline slop: nearest region
    return names[j]


def ways(p):
    for e in load(p)["elements"]:
        if e["type"] == "way" and e.get("geometry") and len(e["geometry"]) > 1:
            yield e, [(n["lon"], n["lat"]) for n in e["geometry"]]


BB = (28, 44, 62, 63)  # focus: European Russia + Urals
inbb = lambda g: BB[0] <= g[len(g) // 2][0] <= BB[2] and BB[1] <= g[len(g) // 2][1] <= BB[3]
out = {"abandoned": [], "disused": [], "bbox": BB}
reg = {}
tot = {"abandoned": 0.0, "disused": 0.0}
for e, g in ways("lost_raw.json"):
    k = e["tags"]["railway"]
    L = km(g)
    r = region(g)
    reg.setdefault(r, [0.0, 0.0])[0] += L
    if not inbb(g):
        continue
    tot[k] += L
    s = LineString(g).simplify(0.0004)  # ~40 m, detail for a regional view
    out[k].append([round(c, 4) for xy in s.coords for c in xy])

if os.path.exists(os.path.join(D, "active_raw.json")):
    act = 0.0
    for _, g in ways("active_raw.json"):
        L = km(g)
        reg.setdefault(region(g), [0.0, 0.0])[1] += L
        if inbb(g):
            act += L
    tot["active"] = act

out["totals"] = {k: round(v) for k, v in tot.items()}
cen = {n: g.representative_point() for n, g in zip(names, geoms)}
out["regions"] = {k: [round(a, 1), round(b, 1)] for k, (a, b) in reg.items()
                  if BB[0] <= cen[k].x <= BB[2] and BB[1] <= cen[k].y <= BB[3]}
with open(os.path.join(D, "rails.json"), "w") as f:
    json.dump(out, f, separators=(",", ":"))
print(out["totals"], len(out["abandoned"]), len(out["disused"]), os.path.getsize(os.path.join(D, "rails.json")) // 1024, "KB")
