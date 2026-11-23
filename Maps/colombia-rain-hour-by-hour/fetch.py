# Fetch ECMWF IFS 9 km hourly rain (via Open-Meteo, keyless) on hex centers inside Colombia.
import json, math, time, urllib.request
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.prepared import prep
from shapely.ops import unary_union

def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "map-script"}), timeout=60))

topo = get("https://cdn.jsdelivr.net/npm/world-atlas@2/countries-10m.json")
sc, tr = topo["transform"]["scale"], topo["transform"]["translate"]
arcs = []
for a in topo["arcs"]:
    x = y = 0; pts = []
    for dx, dy in a:
        x += dx; y += dy; pts.append((x*sc[0]+tr[0], y*sc[1]+tr[1]))
    arcs.append(pts)
def ring(idx):
    out = []
    for i in idx:
        p = arcs[i] if i >= 0 else arcs[~i][::-1]
        out += p if not out else p[1:]
    return out
geom = next(g for g in topo["objects"]["countries"]["geometries"] if g["properties"]["name"] == "Colombia")
polys = geom["arcs"] if geom["type"] == "MultiPolygon" else [geom["arcs"]]
shapes = [Polygon(ring(p[0]), [ring(h) for h in p[1:]]) for p in polys]
shapes = [s for s in shapes if s.area > 0.02]  # drop tiny islands
col = unary_union(shapes); pc = prep(col)

# hex centers: pointy-top, width W deg lon (~17.8 km)
W = 0.16; rowh = W * 0.866
hexes = []; r = 0; lat = -4.5
while lat < 13.5:
    lon = -79.5 + (W/2 if r % 2 else 0)
    while lon < -66.5:
        if pc.contains(Point(lon, lat)): hexes.append((round(lon, 3), round(lat, 3)))
        lon += W
    lat += rowh; r += 1
print(len(hexes), "hexes")

vals = []; B = 50; t0 = None
for i in range(0, len(hexes), B):
    ch = hexes[i:i+B]
    u = ("https://api.open-meteo.com/v1/forecast?hourly=precipitation&models=ecmwf_ifs&forecast_days=10&timezone=GMT"
         f"&latitude={','.join(str(c[1]) for c in ch)}&longitude={','.join(str(c[0]) for c in ch)}")
    for tries in range(8):
        try: d = get(u); break
        except Exception as e:
            print("retry", e); time.sleep(20 + 20*tries)
    else: raise SystemExit("failed")
    d = d if isinstance(d, list) else [d]
    for x in d:
        t0 = x["hourly"]["time"][0]
        vals.append([round((v or 0)*10) for v in x["hourly"]["precipitation"]])
    print(i, flush=True); time.sleep(1.5)

def rings(g): return [[[round(x,4), round(y,4)] for x, y in g.exterior.coords]]
bnd = [rings(g)[0] for g in (col.geoms if isinstance(col, MultiPolygon) else [col])]
json.dump({"start": t0, "hexes": hexes, "w": W, "rain": vals, "boundary": bnd}, open("data.json", "w"), separators=(",", ":"))
