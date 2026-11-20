"""Signal-bars model for one national park: python build_park.py <slug>
Inputs, all keyless: OSM park boundary / ways / mobile masts (Overpass), Terrarium z12 DEM.
Output: data/<slug>/{data.json, composite.png}. Raw downloads are cached in cache/<slug>/."""
import io, json, math, os, sys, time
import numpy as np, requests
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

PARKS = {  # slug: (OSM name, state, lat, lon hint)
    "big-bend": ("Big Bend National Park", "TX", 29.3, -103.25),
    "yellowstone": ("Yellowstone National Park", "WY, MT, ID", 44.6, -110.5),
    "glacier": ("Glacier National Park", "MT", 48.7, -113.7),
    "grand-canyon": ("Grand Canyon National Park", "AZ", 36.1, -112.1),
    "death-valley": ("Death Valley National Park", "CA, NV", 36.5, -117.1),
}
slug = sys.argv[1]
NAME, STATE, HLAT, HLON = PARKS[slug]
Z, MAST_H, RANGE_KM = 12, 30, 40
C, OUT = f"cache/{slug}", f"data/{slug}"
os.makedirs(C, exist_ok=True); os.makedirs(OUT, exist_ok=True)
MIRRORS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
HDR = {"User-Agent": "national-park-signal-bars/1.0 (30DayMapChallenge)"}


def overpass(name, query):
    f = f"{C}/{name}.json"
    if os.path.exists(f): return json.load(open(f, encoding="utf-8"))["elements"]
    for i in range(9):
        try:
            r = requests.post(MIRRORS[i % 3], data={"data": query}, headers=HDR, timeout=300)
            if r.status_code == 200:
                json.dump(r.json(), open(f, "w", encoding="utf-8")); time.sleep(3)
                return r.json()["elements"]
            print(name, r.status_code)
        except Exception as e:
            print(name, e)
        time.sleep(10)
    raise SystemExit(f"overpass failed: {name}")


# ---- park rings (stitch every outer ring) ----
rels = overpass("park", f'[out:json][timeout:200];rel["name"="{NAME}"]["boundary"~"national_park|protected_area"]({HLAT-1.5},{HLON-1.5},{HLAT+1.5},{HLON+1.5});out geom;')
rel = max(rels, key=lambda e: len(e["members"]))
segs = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["role"] == "outer" and m.get("geometry")]
rings = []
while segs:
    ring = segs.pop(0)
    while ring[0] != ring[-1]:
        for i, s in enumerate(segs):
            if s[0] == ring[-1]: ring += s[1:]
            elif s[-1] == ring[-1]: ring += s[::-1][1:]
            elif s[-1] == ring[0]: ring = s[:-1] + ring
            elif s[0] == ring[0]: ring = s[::-1][:-1] + ring
            else: continue
            segs.pop(i); break
        else:
            break  # open ring: close it with a straight edge
    rings.append(ring)
lons = [p[0] for r in rings for p in r]; lats = [p[1] for r in rings for p in r]
W0, E0, S0, N0 = min(lons), max(lons), min(lats), max(lats)
PX = 156543.03 * math.cos(math.radians((S0 + N0) / 2)) / 2**Z  # metres per DEM pixel
PADD = 0.45  # degrees of DEM around the park so outside masts can shine in

# ---- DEM mosaic ----
tx = lambda lon: (lon + 180) / 360 * 2**Z
ty = lambda lat: (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**Z
x0, x1, y0, y1 = int(tx(W0 - PADD)), int(tx(E0 + PADD)), int(ty(N0 + PADD)), int(ty(S0 - PADD))
f = f"{C}/dem.npy"
if os.path.exists(f):
    dem = np.load(f)
else:
    dem = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), np.float32)
    s = requests.Session()
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            r = s.get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png", timeout=60)
            a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"), np.float32)
            dem[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    np.save(f, dem)
H, W = dem.shape


def ll2px(lon, lat): return (tx(lon) - x0) * 256, (ty(lat) - y0) * 256
def px2ll(px, py):
    return (x0 + px / 256) / 2**Z * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y0 + py / 256) / 2**Z))))


pad = 0.04
cx0, cy0 = map(int, ll2px(W0 - pad, N0 + pad)); cx1, cy1 = map(lambda v: int(v) + 1, ll2px(E0 + pad, S0 - pad))
h, w = cy1 - cy0, cx1 - cx0
print(slug, "crop", w, h, "PX", round(PX, 1))
im = Image.new("L", (w, h), 0); d = ImageDraw.Draw(im)
for r in rings: d.polygon([(ll2px(*p)[0] - cx0, ll2px(*p)[1] - cy0) for p in r], fill=1)
park = np.array(im, bool)

# ---- 1. access: distance to nearest mapped way ----
ways = overpass("ways", f'[out:json][timeout:300];way["highway"]({S0-pad},{W0-pad},{N0+pad},{E0+pad});out geom qt;')
rim = Image.new("L", (w, h), 0); dr = ImageDraw.Draw(rim)
for e in ways:
    if "geometry" in e: dr.line([(ll2px(g["lon"], g["lat"])[0] - cx0, ll2px(g["lon"], g["lat"])[1] - cy0) for g in e["geometry"]], fill=1)
dist = ndi.distance_transform_edt(np.array(rim) == 0) * PX / 1000

# ---- 2. open sky: mean horizon angle, 16 azimuths, ~2.7 km ----
M = 90
z = dem[max(cy0 - M, 0):cy1 + M, max(cx0 - M, 0):cx1 + M].astype(np.float32)
steps = [1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 80]
hor = np.zeros_like(z)
for a in np.arange(16) * 2 * math.pi / 16:
    best = np.full_like(z, -90)
    for k in steps:
        dx, dy = round(k * math.cos(a)), round(k * math.sin(a)); dd = k * PX
        best = np.maximum(best, np.degrees(np.arctan2(np.roll(z, (-dy, -dx), (0, 1)) - z - dd * dd / (2 * 8.5e6), dd)))
    hor += np.maximum(best, 0)
oy, ox = cy0 - max(cy0 - M, 0), cx0 - max(cx0 - M, 0)
hor = (hor / 16)[oy:oy + h, ox:ox + w]

# ---- 3. radio: line of sight from every mobile mast OSM maps within reach ----
q = f'[out:json][timeout:200];(node["man_made"~"mast|tower"]["communication:mobile_phone"="yes"]({S0-PADD},{W0-PADD},{N0+PADD},{E0+PADD});node["man_made"~"mast|tower"]["communication:gsm"="yes"]({S0-PADD},{W0-PADD},{N0+PADD},{E0+PADD});node["man_made"~"mast|tower"]["communication:lte"="yes"]({S0-PADD},{W0-PADD},{N0+PADD},{E0+PADD}););out;'
masts = overpass("masts", q)
vis = np.zeros((H, W), bool)
n = 8000; th = np.arange(n) * 2 * math.pi / n
for m in masts:
    mpx, mpy = ll2px(m["lon"], m["lat"]); mi, mj = int(mpy), int(mpx)
    if not (0 <= mi < H and 0 <= mj < W): continue
    obs = dem[mi, mj] + MAST_H; runmax = np.full(n, -1e9)
    for k in range(1, int(RANGE_KM * 1000 / PX)):
        ii = np.round(mi + k * np.sin(th)).astype(int); jj = np.round(mj + k * np.cos(th)).astype(int)
        ok = (ii >= 0) & (ii < H) & (jj >= 0) & (jj < W); dd = k * PX
        ang = (np.where(ok, dem[ii.clip(0, H - 1), jj.clip(0, W - 1)], 0) - obs - dd * dd / (2 * 8.5e6)) / dd
        seen = ok & (ang + 1.5 / dd >= runmax)
        vis[ii[seen], jj[seen]] = True
        runmax = np.where(ok, np.maximum(runmax, ang), runmax)
    vis[mi, mj] = True
vis = ndi.binary_closing(vis, iterations=1)[cy0:cy1, cx0:cx1]

# ---- bars 0-5: mast line of sight (3) + way within 2 km (1) + open sky <10 deg (1) ----
bars = 3 * vis.astype(int) + (dist < 2) + (hor < 10)
stats = {"area_km2": float(park.sum() * PX**2 / 1e6), "los": float((vis & park).sum() / park.sum()),
         "remote": float(((dist > 2) & park).sum() / park.sum()), "maxdist": float(dist[park].max()),
         "bars": [float(((bars == i) & park).sum() / park.sum()) for i in range(6)], "n_masts": len(masts)}
print(stats)
COL = [(104, 110, 116), (122, 146, 126), (104, 172, 116), (76, 200, 104), (46, 226, 90), (25, 255, 106)]
out = np.zeros((h, w, 4), np.uint8)
for i, c in enumerate(COL): out[bars == i] = (*c, 232)
out[~park] = 0
Image.fromarray(out).save(f"{OUT}/composite.png", optimize=True)

# ---- vectors ----
feats = []
for e in ways:
    g = e.get("geometry")
    t = e["tags"]["highway"]
    if not g or t in ("residential", "service", "footway", "steps", "cycleway", "pedestrian"): continue
    feats.append({"type": "Feature", "properties": {"c": "paved" if t in ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential") or t.endswith("_link") else ("trail" if t in ("path", "bridleway") else "track")},
                  "geometry": {"type": "LineString", "coordinates": [[round(p["lon"], 5), round(p["lat"], 5)] for p in g]}})
tl, br = px2ll(cx0, cy0), px2ll(cx1, cy1)
json.dump({
    "name": NAME, "state": STATE,
    "quad": [[tl[0], tl[1]], [br[0], tl[1]], [br[0], br[1]], [tl[0], br[1]]],
    "park": {"type": "Feature", "properties": {}, "geometry": {"type": "MultiPolygon", "coordinates": [[[[round(a, 5), round(b, 5)] for a, b in r]] for r in rings]}},
    "routes": {"type": "FeatureCollection", "features": feats},
    "masts": [[m["lon"], m["lat"]] for m in masts],
    "stats": stats, "bounds": [[W0 - .02, S0 - .02], [E0 + .02, N0 + .02]],
}, open(f"{OUT}/data.json", "w"), separators=(",", ":"))
