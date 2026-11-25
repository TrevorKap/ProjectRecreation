"""North Cascades NP: DEM, imagery, land cover, tree fraction on one 20 m UTM 10N grid."""
import io, json, math, os, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling, transform_geom
from rasterio.windows import from_bounds
from PIL import Image
from scipy.ndimage import gaussian_filter

CRS, RES, ZOOM = "EPSG:32610", 20, 13
os.makedirs("cache", exist_ok=True)

# boundary -> UTM, grid
feat = json.load(open("cache/noca_nps.geojson"))["features"][0]["geometry"]
utm = transform_geom("EPSG:4326", CRS, feat)
xs = [c[0] for p in utm["coordinates"] for r in p for c in r]
ys = [c[1] for p in utm["coordinates"] for r in p for c in r]
pad = 1000
x0, x1 = math.floor((min(xs) - pad) / RES) * RES, math.ceil((max(xs) + pad) / RES) * RES
y0, y1 = math.floor((min(ys) - pad) / RES) * RES, math.ceil((max(ys) + pad) / RES) * RES
W, H = (x1 - x0) // RES, (y1 - y0) // RES
T = from_origin(x0, y1, RES, RES)
print("grid", W, H)
mask = rasterize([(utm, 1)], out_shape=(H, W), transform=T, fill=0, dtype="uint8")

def tile_range(z):
    lonlat = transform_geom(CRS, "EPSG:4326", {"type": "Polygon", "coordinates": [[(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]]})["coordinates"][0]
    lo = [p[0] for p in lonlat]; la = [p[1] for p in lonlat]
    n = 2 ** z
    tx = lambda lon: int((lon + 180) / 360 * n)
    ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return tx(min(lo)), tx(max(lo)), ty(max(la)), ty(min(la))

def mosaic(z, url, ext_mode):
    xa, xb, ya, yb = tile_range(z)
    nx, ny = xb - xa + 1, yb - ya + 1
    def get(a):
        x, y = a
        for _ in range(4):
            try:
                return a, Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(url.format(z=z, x=x, y=y), headers={"User-Agent": "mapping-challenge/1.0"}), timeout=60).read())).convert(ext_mode)
            except Exception as e:
                err = e
        raise err
    big = Image.new(ext_mode, (nx * 256, ny * 256))
    with ThreadPoolExecutor(16) as ex:
        for (x, y), im in ex.map(get, [(x, y) for y in range(ya, yb + 1) for x in range(xa, xb + 1)]):
            big.paste(im, ((x - xa) * 256, (y - ya) * 256))
    o = 20037508.342789244; s = 2 * o / 2 ** z
    return np.asarray(big), from_origin(-o + xa * s, o - ya * s, s / 256, s / 256)

def warp(src, st, scrs, dtype, method, nodata=None):
    d = np.zeros((H, W), dtype)
    reproject(src, d, src_transform=st, src_crs=scrs, dst_transform=T, dst_crs=CRS, resampling=method)
    return d

def save(name, arr, dtype):
    arr = arr if arr.ndim == 3 else arr[None]
    with rasterio.open(f"cache/{name}.tif", "w", driver="GTiff", height=H, width=W, count=len(arr), dtype=dtype, crs=CRS, transform=T, compress="deflate") as f:
        f.write(arr.astype(dtype))

# DEM (Terrarium)
if not os.path.exists("cache/dem.tif"):
    rgb, st = mosaic(ZOOM, "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png", "RGB")
    rgb = rgb.astype("float32")
    el = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768
    save("dem", warp(el, st, "EPSG:3857", "float32", Resampling.bilinear), "float32")
    print("dem ok")

# Sentinel-2 cloudless
if not os.path.exists("cache/rgb.tif"):
    img, st = mosaic(13, "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2021_3857/default/g/{z}/{y}/{x}.jpg", "RGB")
    bands = [warp(img[..., i], st, "EPSG:3857", "uint8", Resampling.cubic) for i in range(3)]
    save("rgb", np.stack(bands), "uint8")
    print("rgb ok")

# WorldCover
with rasterio.open("cache/wc.tif") as src:
    ll = transform_geom(CRS, "EPSG:4326", {"type": "Polygon", "coordinates": [[(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]]})["coordinates"][0]
    b = (min(p[0] for p in ll) - .002, min(p[1] for p in ll) - .002, max(p[0] for p in ll) + .002, max(p[1] for p in ll) + .002)
    win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
    wc = src.read(1, window=win); wt = src.window_transform(win)
cls = warp(wc, wt, "EPSG:4326", "uint8", Resampling.mode)
tree = warp((wc == 10).astype("float32"), wt, "EPSG:4326", "float32", Resampling.average)
tree = np.clip(gaussian_filter(tree, 1.0), 0, 1)
save("treefrac", tree, "float32")

# split classes by elevation (treeline ~1700 m)
with rasterio.open("cache/dem.tif") as f: dem = f.read(1)
hi = dem > 1700
code = np.zeros((H, W), "uint8")
code[cls == 10] = 1; code[cls == 20] = 2
code[(cls == 30) & ~hi] = 3; code[(cls == 30) & hi] = 4
code[(cls == 60) & ~hi] = 5; code[(cls == 60) & hi] = 6
code[cls == 70] = 7; code[cls == 80] = 8; code[cls == 90] = 9; code[cls == 50] = 10; code[cls == 40] = 11; code[cls == 100] = 4
save("classes", code, "uint8"); save("mask", mask, "uint8")
inside = mask == 1
print("class shares inside park:", {int(k): round(float((code[inside] == k).mean()) * 100, 2) for k in np.unique(code[inside])})
print("dem inside", dem[inside].min(), dem[inside].max(), "mean tree", tree[inside].mean())
