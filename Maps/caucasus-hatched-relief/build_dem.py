"""Fetch AWS Terrarium tiles for the Caucasus, crop to bbox, repack as
16-bit elevation (R,G) + water mask (B) PNG, and snap named peaks to DEM maxima."""
import math, io, json, urllib.request, numpy as np
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
Z = 8; N = 256 * 2**Z
W, E, S, Nn = 37.0, 51.0, 38.2, 45.6
def px(lon, lat):
    x = (lon + 180) / 360 * N
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
    return x, y
x0, y1 = px(W, S); x1, y0 = px(E, Nn)
x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
tx0, tx1, ty0, ty1 = x0 // 256, x1 // 256, y0 // 256, y1 // 256
def get(t):
    x, y = t
    u = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png"
    return t, np.array(Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=60).read())).convert("RGB"), dtype=np.float32)
tiles = [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1)]
with ThreadPoolExecutor(12) as ex: res = dict(ex.map(get, tiles))
big = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.float32)
for (x, y), a in res.items(): big[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = a
big = big[y0 - ty0 * 256:y1 - ty0 * 256, x0 - tx0 * 256:x1 - tx0 * 256]
h = big[..., 0] * 256 + big[..., 1] + big[..., 2] / 256 - 32768
H, Wd = h.shape
# water: Black Sea = connected h<=0 from seed; Caspian = connected h<=-27 from seed
from scipy import ndimage
def comp(mask, lon, lat):
    lab, _ = ndimage.label(mask); sx, sy = px(lon, lat)
    return lab == lab[int(sy) - y0, int(sx) - x0]
water = comp(h <= 0.5, 38.5, 43.0) | comp(h <= -26, 50.5, 41.5)
water = ndimage.binary_opening(water, iterations=1)
enc = np.clip((h + 500) * 10, 0, 65535).astype(np.uint16)
img = np.dstack([enc >> 8, enc & 255, water * 255]).astype(np.uint8)
Image.fromarray(img).save("data/dem.png", optimize=True)
peaks = [  # name, lat, lon (approx), official m, country, sector, note
 ("Elbrus", 43.355, 42.438, 5642, "Russia", "Western Greater Caucasus", "Dormant stratovolcano; highest summit in Europe by the Caucasus-watershed convention"),
 ("Dykh-Tau", 43.06, 43.13, 5205, "Russia", "Central Greater Caucasus", "Second-highest peak of the Caucasus"),
 ("Shkhara", 43.0, 43.11, 5193, "Georgia", "Central Greater Caucasus", "Highest point in Georgia"),
 ("Ushba", 43.125, 42.655, 4710, "Georgia", "Svaneti", "Twin-horned granite massif above Mazeri"),
 ("Kazbek", 42.698, 44.518, 5033, "Georgia / Russia", "Central Greater Caucasus", "Dormant stratovolcano above the Georgian Military Road"),
 ("Bazardüzü", 41.22, 47.85, 4466, "Azerbaijan / Russia", "Eastern Greater Caucasus", "Highest point in Azerbaijan"),
 ("Shahdag", 41.34, 48.0, 4243, "Azerbaijan", "Eastern Greater Caucasus", "Limestone massif; ski resort on its flank"),
 ("Aragats", 40.53, 44.2, 4090, "Armenia", "Lesser Caucasus", "Extinct stratovolcano; highest point in Armenia"),
 ("Ararat", 39.70, 44.30, 5137, "Türkiye", "Armenian Highland", "Stratovolcano rising from the Aras plain"),
]
out = []
for n, la, lo, el, c, s, note in peaks:
    cx, cy = px(lo, la); cx -= x0; cy -= y0; r = 14
    sub = h[int(cy) - r:int(cy) + r, int(cx) - r:int(cx) + r]
    j, i = np.unravel_index(sub.argmax(), sub.shape)
    gx, gy = int(cx) - r + i, int(cy) - r + j
    print(f"{n:10s} guess {cx:6.0f},{cy:6.0f} -> {gx},{gy}  dem {sub.max():.0f} official {el}")
    out.append(dict(name=n, x=gx + .5, y=gy + .5, m=el, country=c, sector=s, note=note))
json.dump(dict(w=Wd, h=H, ox=x0, oy=y0, n=N, peaks=out), open("data/meta.json", "w"), ensure_ascii=True)
print(Wd, H, water.mean())
