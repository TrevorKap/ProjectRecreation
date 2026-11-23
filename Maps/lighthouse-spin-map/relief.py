"""Bake relief.webp: a 6144x3072 equirectangular hillshade of the land for the globe.
Pixel value 0 = sea, 12..255 = land shade. Elevation: AWS Terrarium tiles (z5, keyless);
land mask: world-atlas land-50m rasterised at 2x. Run: python -I relief.py
"""
import io, json, math
import numpy as np, requests
from PIL import Image, ImageDraw
from concurrent.futures import ThreadPoolExecutor

Z, W, H = 5, 6144, 3072
N = 2 ** Z

def tile(xy):
    x, y = xy
    for _ in range(5):
        try:
            r = requests.get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png", timeout=40)
            if r.status_code == 200:
                a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"), dtype=np.float32)
                return xy, (a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768).astype(np.float32)
        except Exception:
            pass
    raise SystemExit(f"tile {xy} failed")

import os, sys
CACHE = sys.argv[1] if len(sys.argv) > 1 else "elev_mosaic.npy"   # tiles are slow to fetch, keep them
if os.path.exists(CACHE):
    mos = np.load(CACHE).astype(np.float32)
else:
    mos = np.zeros((N * 256, N * 256), np.float32)
    with ThreadPoolExecutor(16) as ex:
        for i, ((x, y), a) in enumerate(ex.map(tile, [(x, y) for y in range(N) for x in range(N)])):
            mos[y * 256:(y + 1) * 256, x * 256:(x + 1) * 256] = a
            if i % 200 == 0: print("tiles", i, "/", N * N, flush=True)
    np.save(CACHE, mos.astype(np.int16))

# mercator rows -> equirectangular rows
lat = np.radians(90 - (np.arange(H) + .5) * 180 / H)
ok = np.abs(lat) < math.radians(85.05)
yf = (1 - np.log(np.tan(np.pi / 4 + np.clip(lat, -1.4844, 1.4844) / 2)) / np.pi) / 2
s = np.clip(yf * mos.shape[0] - .5, 0, mos.shape[0] - 1.001)
i0 = s.astype(int); f = (s - i0)[:, None]
rows = mos[i0] * (1 - f) + mos[i0 + 1] * f
rows[~ok] = 0
elev = np.asarray(Image.fromarray(rows.astype(np.float32), "F").resize((W, H), Image.BILINEAR))

# hillshade, light from the north-west; two scales so mountain ranges read and fine ridges still show
from scipy.ndimage import gaussian_filter
R = 6371000.0
dx = R * np.maximum(np.cos(lat), .05)[:, None] * (2 * np.pi / W)
dy = R * np.pi / H
alt, az = math.radians(34), math.radians(315)
L = (math.cos(alt) * math.sin(az), math.cos(alt) * math.cos(az), math.sin(alt))
def shade(e, ex):
    gy, gx = np.gradient(e)
    nx, ny = -gx / dx * ex, gy / dy * ex     # y grid runs south, so flip for north-up
    return (nx * L[0] + ny * L[1] + L[2]) / np.sqrt(nx ** 2 + ny ** 2 + 1)
from scipy.ndimage import gaussian_filter1d
def smooth(e, sig):
    """Blur north-south by sig px, east-west by sig / cos(lat) so the blur is round on the ground."""
    v = gaussian_filter1d(e, sig, axis=0)
    lvl = np.clip(np.round(np.log2(1 / np.maximum(np.cos(lat), .12))), 0, 3).astype(int)
    for L in range(4):
        r = lvl == L
        if r.any(): v[r] = gaussian_filter1d(v[r], sig * 2 ** L, axis=1, mode="wrap")
    return v
e1 = smooth(np.maximum(elev, 0), 1.2)
e2 = smooth(np.maximum(elev, 0), 5)
sh = .6 * shade(e1, 9) + .4 * shade(e2, 14)
sh = np.clip((sh - math.sin(alt)) * 3.2 + .46, 0, 1)
sh = np.nan_to_num(sh, nan=.46)

# land mask from world-atlas land-50m
topo = requests.get("https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/land-50m.json", timeout=60).json()
sx, sy = topo["transform"]["scale"]; tx, ty = topo["transform"]["translate"]
arcs = []
for a in topo["arcs"]:
    x = y = 0; pts = []
    for dx_, dy_ in a:
        x += dx_; y += dy_; pts.append((x * sx + tx, y * sy + ty))
    arcs.append(pts)
def ring(idx):
    out = []
    for i in idx:
        p = arcs[i] if i >= 0 else arcs[~i][::-1]
        out += p[1:] if out else p
    return out
S = 2
big = Image.new("L", (W * S, H * S), 0); d = ImageDraw.Draw(big)
def px(p): return ((p[0] + 180) / 360 * W * S, (90 - p[1]) / 180 * H * S)
def unwrap(pts):
    """Make longitudes continuous across +-180 (Chukotka, Fiji) so the fill does not smear across the map."""
    out, off = [pts[0]], 0
    for (x0, _), (x1, y1) in zip(pts, pts[1:]):
        off += -360 if x1 - x0 > 180 else 360 if x1 - x0 < -180 else 0
        out.append((x1 + off, y1))
    return pts if abs(out[-1][0] - out[0][0]) > 180 else out   # a ring round the pole (Antarctica) stays as is
def poly(rings):
    rs = [unwrap(ring(r)) for r in rings]
    for sh_ in (0, -360, 360):                                  # draw each copy so a ring that spills past 180 wraps round
        for k, pts in enumerate(rs):
            d.polygon([px((x + sh_, y)) for x, y in pts], fill=255 if k == 0 else 0)
for g in topo["objects"]["land"]["geometries"]:
    if g["type"] == "Polygon": poly(g["arcs"])
    elif g["type"] == "MultiPolygon":
        for pg in g["arcs"]: poly(pg)
mask = np.asarray(big.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255

out = np.where(mask > .03, 12 + sh * 243, 0) * np.where(mask > .03, 1, 0)
out = np.maximum(out * (0.4 + 0.6 * np.minimum(mask * 1.5, 1)), np.where(mask > .03, 12, 0))
Image.fromarray(out.astype(np.uint8), "L").save("relief.webp", quality=82, method=6)
print("wrote relief.webp")
