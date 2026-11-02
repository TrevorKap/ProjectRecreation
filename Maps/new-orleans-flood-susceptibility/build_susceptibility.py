"""Build the New Orleans metro flood-susceptibility raster + hover grid.

Inputs (all public, no auth):
  - USGS 3DEP bare-earth elevation (NAVD88, metres), sampled at the 20 m model grid
  - NLCD 2021 land cover (open water) and percent impervious, 30 m
  - OpenStreetMap (Overpass): Mississippi River centreline, used only to keep the river out of the surge-water factor
Model: weighted linear combination of four factors, each scaled 0..1 (1 = most susceptible).
Outputs -> data/susceptibility.png, data/grid.json, data/meta.json
"""
import base64, json, os, tempfile
import numpy as np
import requests
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, uniform_filter

Image.MAX_IMAGE_PIXELS = None
# LaPlace to the Pearl River marshes, Belle Chasse to Mandeville. The page's pan limits equal this box, and its
# ~1.26:1 shape (101 x 80 km) matches the 11:9 map frame, so no blank map is ever visible.
W0, S0, E0, N0 = -90.575, 29.70, -89.525, 30.42
NX, NY = 5250, 3600                                 # model grid, 0.0002 deg (~19 x 22 m)
TILES = (3, 2)                                      # 3DEP is requested in tiles to stay under the server's size limit
WEIGHTS = dict(elev=0.40, sink=0.15, water=0.25, imperv=0.20)
RAMP = ["#D4E7F5", "#8FBDE6", "#4E86D2", "#2C5CC6", "#1B3FB4"]   # light blue (low) -> deep blue (high)
LANDMARKS = {
    "Lakeview": (-90.108, 30.005), "Gentilly": (-90.045, 30.000),
    "Lower Ninth Ward": (-90.010, 29.965), "New Orleans East": (-89.960, 30.020),
    "Mid-City": (-90.095, 29.975), "French Quarter": (-90.0645, 29.9584),
    "Garden District": (-90.085, 29.929), "Uptown": (-90.120, 29.930),
    "Metairie": (-90.178, 29.984), "Kenner": (-90.242, 29.994), "Chalmette": (-89.963, 29.943),
    "Gretna": (-90.054, 29.914), "Slidell": (-89.781, 30.275), "Mandeville": (-90.066, 30.358),
    "LaPlace": (-90.482, 30.070), "Belle Chasse": (-89.990, 29.855),
}
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(tempfile.gettempdir(), "nola_flood_cache_frame")
os.makedirs(CACHE, exist_ok=True)
UA = {"User-Agent": "30DayMappingChallenge-flood/1.0"}


def fetch(name, url, **params):
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        r = requests.get(url, params=params, headers=UA, timeout=600)
        r.raise_for_status()
        open(path, "wb").write(r.content)
    return path


def dem_tile(tx, ty):
    w0 = W0 + tx * (E0 - W0) / TILES[0]; w1 = W0 + (tx + 1) * (E0 - W0) / TILES[0]
    n1 = N0 - ty * (N0 - S0) / TILES[1]; s1 = N0 - (ty + 1) * (N0 - S0) / TILES[1]
    name = f"dem_{tx}{ty}.tif"
    if not os.path.exists(os.path.join(CACHE, name)):
        j = requests.get("https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage",
                         params=dict(bbox=f"{w0},{s1},{w1},{n1}", bboxSR=4326, imageSR=4326,
                                     size=f"{NX // TILES[0]},{NY // TILES[1]}", format="tiff", pixelType="F32",
                                     interpolation="RSP_BilinearInterpolation", f="json"), timeout=600).json()
        fetch(name, j["href"])
    return np.array(Image.open(os.path.join(CACHE, name)), dtype=np.float32)


def nlcd(layer, w=3500, h=2400):   # 0.0003 deg = ~30 m, the native NLCD resolution
    p = fetch(layer + ".tif", "https://www.mrlc.gov/geoserver/mrlc_display/wms", service="WMS", version="1.1.1",
              request="GetMap", layers=layer, styles="", srs="EPSG:4326", bbox=f"{W0},{S0},{E0},{N0}", width=w,
              height=h, format="image/geotiff")
    return Image.open(p)


# --- 3DEP DEM: stitch tiles ---
z = np.vstack([np.hstack([dem_tile(tx, ty) for tx in range(TILES[0])]) for ty in range(TILES[1])])
assert z.shape == (NY, NX), z.shape

# --- NLCD: open water mask (palette index 1) and impervious % (palette index = percent) ---
lc = np.array(nlcd("NLCD_2021_Land_Cover_L48")) == 1
water = np.array(Image.fromarray(lc).resize((NX, NY), Image.NEAREST))
imperv = np.array(nlcd("NLCD_2021_Impervious_L48").resize((NX, NY), Image.BILINEAR), dtype=np.float32) / 100
# 3DEP has no data over some open water / marsh in the east (file nodata is ~-3.4e38): drop those cells from "land"
has_dem = np.isfinite(z) & (np.abs(z) < 200)
land = ~water & has_dem
print(f"land cells without elevation data (excluded): {((~water) & ~has_dem).mean() * 100:.2f}% of grid")

# Surge water = large water bodies (Lake Pontchartrain, Lake Borgne, marshes, bayous, navigation canals) but NOT the
# Mississippi: it runs above the city on its natural levee. Cut everything within 1.5 km of the river centreline out of
# the water mask before labelling, so canals that join the river can't drag it in.
cfile = os.path.join(CACHE, "mississippi.json")
if not os.path.exists(cfile):
    r = requests.post("https://overpass-api.de/api/interpreter", headers=UA, timeout=300, data=dict(
        data=f'[out:json][timeout:120];way["waterway"="river"]["name"="Mississippi River"]({S0},{W0},{N0},{E0});out geom;'))
    r.raise_for_status()
    open(cfile, "w", encoding="utf-8").write(r.text)
ways = json.load(open(cfile, encoding="utf-8"))["elements"]
assert ways, "no Mississippi River ways returned"
lh, lw = lc.shape
buf = Image.new("L", (lw, lh), 0)
draw = ImageDraw.Draw(buf)
buf_px = int(3000 / ((E0 - W0) / lw * 111_200 * np.cos(np.radians((S0 + N0) / 2))))   # 3 km wide band
for w in ways:
    pts = [((g["lon"] - W0) / (E0 - W0) * lw, (N0 - g["lat"]) / (N0 - S0) * lh) for g in w["geometry"]]
    draw.line(pts, fill=255, width=buf_px, joint="curve")
lab, nlab = label(lc & (np.array(buf) == 0), structure=np.ones((3, 3)))
sizes = np.bincount(lab.ravel(), minlength=nlab + 1)
big = np.flatnonzero(sizes >= 1000)
surge = np.array(Image.fromarray(np.isin(lab, big[big > 0])).resize((NX, NY), Image.NEAREST))


def nanfilter(a, f):  # filter that ignores water cells
    return f(np.where(land, a, 0.0)) / np.maximum(f(land.astype(np.float32)), 1e-6)


zs = nanfilter(z, lambda x: gaussian_filter(x, 1.5))
sink = nanfilter(zs, lambda x: uniform_filter(x, 61)) - zs      # depth below the ~1.2 km neighbourhood mean (m)
mpp_y = (N0 - S0) / NY * 111_200
mpp_x = (E0 - W0) / NX * 111_200 * np.cos(np.radians((S0 + N0) / 2))
dist = distance_transform_edt(~surge, sampling=(mpp_y, mpp_x)).astype(np.float32)   # m to nearest surge water

f = dict(
    elev=np.clip((3.0 - zs) / 5.0, 0, 1),        # +3 m -> 0, -2 m and below -> 1
    sink=np.clip(sink / 1.0, 0, 1),              # 1 m or more below neighbours -> 1
    water=np.clip(1 - dist / 4000, 0, 1),        # on the shoreline -> 1, 4 km+ away -> 0
    imperv=np.clip(imperv, 0, 1),
)
S = sum(WEIGHTS[k] * f[k] for k in WEIGHTS)
lo, hi = np.percentile(S[land], [2, 98])
t = np.clip((S - lo) / (hi - lo), 0, 1)


def sample(a, lon, lat, r=2):
    c = int((lon - W0) / (E0 - W0) * NX); rw = int((N0 - lat) / (N0 - S0) * NY)
    return float(a[rw - r:rw + r + 1, c - r:c + r + 1].mean())


# --- colour-mapped PNG: alpha rises with susceptibility so low ground fades into the dark basemap ---
stops = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in RAMP], dtype=np.float32)
pos = t * (len(RAMP) - 1)
i0 = np.minimum(pos.astype(int), len(RAMP) - 2)
rgb = stops[i0] + (stops[i0 + 1] - stops[i0]) * (pos - i0)[..., None]
alpha = np.where(land, 0.22 + 0.73 * t, 0.0) * 255
# 256-colour palette with alpha keeps the PNGs several times smaller than RGBA with no visible banding on this ramp.
# Quantize once, then cut into west/east halves (each < 4096 px wide, the common mobile texture limit) so they share a palette.
q = Image.fromarray(np.dstack([rgb, alpha]).astype(np.uint8), "RGBA").quantize(256, method=Image.FASTOCTREE)
tiles = []
for name, (x0, x1) in dict(west=(0, NX // 2), east=(NX // 2, NX)).items():
    q.crop((x0, 0, x1, NY)).save(os.path.join(HERE, "data", f"susceptibility_{name}.png"), optimize=True)
    tiles.append(dict(url=f"./data/susceptibility_{name}.png", bbox=[W0 + x0 * (E0 - W0) / NX, S0, W0 + x1 * (E0 - W0) / NX, N0]))

# --- 200 m hover grid ---
B = 10
def blk(a): return a.reshape(NY // B, B, NX // B, B).mean((1, 3))
lf = blk(land.astype(np.float32))
def u8(a): return base64.b64encode(np.clip(np.round(a * 100), 0, 100).astype(np.uint8).tobytes()).decode()
grid = dict(
    w=NX // B, h=NY // B, bbox=[W0, S0, E0, N0],
    land=base64.b64encode((lf > 0.5).astype(np.uint8).tobytes()).decode(),
    t=u8(blk(t)), **{k: u8(blk(v)) for k, v in f.items()},
    elev_cm=base64.b64encode(np.round(blk(zs) * 100).astype("<i2").tobytes()).decode(),
)
json.dump(grid, open(os.path.join(HERE, "data", "grid.json"), "w"), separators=(",", ":"))

# --- neighbourhood check + sanity assertions ---
land_t = np.sort(t[land])
check = {n: dict(elev_m=round(sample(zs, *ll), 2), pct=round(float(np.searchsorted(land_t, sample(t, *ll)) / land_t.size * 100)))
         for n, ll in LANDMARKS.items()}
# --- parish outlines (Census TIGERweb) and per-parish stats from the same grid ---
pfile = os.path.join(CACHE, "parishes.json")
if not os.path.exists(pfile):
    r = requests.get("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/11/query", headers=UA, timeout=300,
                     params=dict(geometry=f"{W0},{S0},{E0},{N0}", geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326,
                                 spatialRel="esriSpatialRelIntersects", outFields="NAME,STATE", maxAllowableOffset=0.0004, f="geojson"))
    r.raise_for_status()
    open(pfile, "w", encoding="utf-8").write(r.text)
pj = json.load(open(pfile, encoding="utf-8"))
ids = Image.new("L", (NX, NY), 0)
idraw = ImageDraw.Draw(ids)
top = t >= np.quantile(t[land], 0.8)                  # top fifth of land by susceptibility
km2 = mpp_x * mpp_y / 1e6
parishes = []
for i, ft in enumerate(pj["features"], 1):
    g = ft["geometry"]; polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for poly in polys:
        idraw.polygon([((x - W0) / (E0 - W0) * NX, (N0 - y) / (N0 - S0) * NY) for x, y in poly[0]], fill=i)
    m = (np.array(ids) == i) & land
    parishes.append(dict(name=ft["properties"]["NAME"].replace(" Parish", "").replace(" County", " Co."), land_km2=round(float(m.sum() * km2), 1),
                         below_sea_pct=round(float((zs[m] < 0).mean() * 100), 1) if m.any() else None,
                         top_fifth_pct=round(float(top[m].mean() * 100), 1) if m.any() else None,
                         median_elev_m=round(float(np.median(zs[m])), 2) if m.any() else None))
    ft["properties"] = dict(name=parishes[-1]["name"])
json.dump(pj, open(os.path.join(HERE, "data", "parishes.json"), "w"), separators=(",", ":"))
np.savez_compressed(os.path.join(CACHE, "model.npz"), t=t.astype(np.float16), zs=zs.astype(np.float32), land=land, ids=np.array(ids))

meta = dict(bbox=[W0, S0, E0, N0], tiles=tiles, weights=WEIGHTS, ramp=RAMP, landmarks=LANDMARKS, check=check, parishes=parishes,
            land_share=round(float(land.mean()), 3))
json.dump(meta, open(os.path.join(HERE, "data", "meta.json"), "w"), indent=1)
for n, v in check.items():
    print(f"{n:18s} elev {v['elev_m']:+.2f} m   susceptibility percentile {v['pct']}")
# known geography: natural-levee high ground must rank drier than the old backswamp
for dry in ("French Quarter", "Garden District", "Uptown"):
    for wet in ("Lakeview", "Gentilly", "Lower Ninth Ward"):
        assert check[dry]["pct"] < check[wet]["pct"], f"{dry} should rank below {wet}"
for pr in parishes:
    print(pr)
print("sanity checks passed")
