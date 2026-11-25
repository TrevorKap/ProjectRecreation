"""Render maple-share raster, province stats and SVG outlines. usage: python -I build.py DEM_NPY"""
import sys, json, numpy as np, rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from rasterio.crs import CRS
from rasterio.transform import Affine
from shapely.geometry import shape, mapping
from scipy.ndimage import gaussian_filter, binary_dilation
from PIL import Image
LCC = CRS.from_proj4("+proj=lcc +lat_1=49 +lat_2=77 +lat_0=0 +lon_0=-95 +x_0=0 +y_0=0 +datum=NAD83 +units=m +no_defs")
LL = CRS.from_proj4("+proj=longlat +datum=WGS84 +no_defs")
T = Affine(1000, 0, -2600000, 0, -1000, 10500000); H, W = 4800, 5700
d = np.load("data/agg.npz"); maple, tot = d["maple"], d["tot"]
dem = np.load(sys.argv[1]); dem = np.where(dem < 0, 0, dem)
rd = lambda f: json.load(open(f, encoding="utf-8"))["features"]
def proj(g): return shape(transform_geom(LL, LCC, mapping(shape(g))))
ctry = rd("data/countries.json"); prov = [f for f in rd("data/admin1.json") if f["properties"]["admin"] == "Canada"]
rz = lambda geoms, v=1: rasterize([(proj(g), v) for g in geoms], (H, W), transform=T, dtype="uint8")
land = rz([f["geometry"] for f in ctry]) > 0
can = rz([f["geometry"] for f in ctry if f["properties"]["ADMIN"] == "Canada"]) > 0
# stats
share = np.divide(maple, tot, out=np.zeros_like(maple), where=tot > 0)
stats = {}
for f in prov:
    m = rz([f["geometry"]]) > 0
    stats[f["properties"]["name"]] = [float(maple[m].sum()/max(tot[m].sum(), 1)), float(tot[m].sum())]
stats["Canada"] = [float(maple[can].sum()/tot[can].sum()), float(tot[can].sum())]
json.dump(stats, open("data/stats.json", "w"), indent=1); print(json.dumps({k: round(v[0]*100, 1) for k, v in stats.items()}))
# crop to Canada
ys, xs = np.where(can); pad = 90
y0, y1, x0, x1 = max(ys.min()-pad, 0), min(ys.max()+pad, H), max(xs.min()-pad, 0), min(xs.max()+pad, W)
print("crop", x0, x1, y0, y1, x1-x0, y1-y0)
S = (slice(y0, y1), slice(x0, x1)); h, w = y1-y0, x1-x0
# hillshade
z = gaussian_filter(dem[S], 0.7) * 5
gy, gx = np.gradient(z, 1000)
az, alt = np.radians(315), np.radians(42)
slope = np.arctan(np.hypot(gx, gy)); asp = np.arctan2(-gx, gy)
hs = np.sin(alt)*np.cos(slope) + np.cos(alt)*np.sin(slope)*np.cos(az-asp)
hs = np.clip(hs, 0, 1); shade = 0.55 + 0.85*hs   # ~1 on flat
shade = shade[..., None]
paper = np.array([241, 238, 228], float); ocean = np.array([232, 234, 230], float)
lm = land[S][..., None]; cm = can[S]
base = np.where(lm, paper*np.clip(shade, .55, 1.02)*0.985, ocean)
base = np.where(cm[..., None], paper*np.clip(shade, .5, 1.02), base)
# vegetation colour
dens = np.clip(tot[S]/16/75, 0, 1)**0.65
t = np.clip(share[S]/0.45, 0, 1)**0.62
stops = [(0, (96, 130, 108)), (.14, (200, 190, 100)), (.32, (236, 176, 52)), (.55, (226, 104, 36)), (.78, (176, 34, 38)), (1, (88, 12, 32))]
col = np.zeros((h, w, 3))
for (a, ca), (b, cb) in zip(stops, stops[1:]):
    m = (t >= a) & (t <= b); f = ((t-a)/(b-a))[..., None]
    col = np.where(m[..., None], np.array(ca)*(1-f) + np.array(cb)*f, col)
veg = col*np.clip(shade*1.05, .5, 1.25)
a = (dens*cm)[..., None]
img = base*(1-a) + veg*a
Image.fromarray(np.clip(img, 0, 255).astype("uint8")).save("data/raster_full.png")
# outlines in image-pixel coords at 3240 px wide
OW = 3240; k = OW/w
def path(geom, tol):
    out = []
    g = geom.simplify(tol)
    for poly in (g.geoms if hasattr(g, "geoms") else [g]):
        if poly.geom_type != "Polygon": continue
        for ring in [poly.exterior]:
            c = np.array(ring.coords); px = (c[:, 0]-(-2600000+x0*1000))/1000*k; py = ((10500000-y0*1000)-c[:, 1])/1000*k
            out.append("M" + "L".join(f"{a:.1f},{b:.1f}" for a, b in zip(px, py)) + "Z")
    return "".join(out)
o = {"w": OW, "h": round(h*k), "prov": path(__import__("shapely").union_all([proj(f["geometry"]) for f in prov]), 0)}
o["prov_lines"] = [path(proj(f["geometry"]), 1500) for f in prov]
o["canada"] = path(__import__("shapely").union_all([proj(f["geometry"]) for f in ctry if f["properties"]["ADMIN"] == "Canada"]), 1500)
o.pop("prov"); json.dump(o, open("data/outlines.json", "w"))
Image.open("data/raster_full.png").resize((OW, round(h*k)), Image.LANCZOS).save("raster.png", optimize=True)
print("out", OW, round(h*k))
