"""Terrarium z6 tiles -> elevation on the 1 km Canada Lambert grid. usage: python -I dem.py CACHE_DIR"""
import sys, io, time, os, numpy as np, requests, rasterio
from PIL import Image
from rasterio.warp import reproject, Resampling
from rasterio.transform import Affine
from rasterio.crs import CRS
from concurrent.futures import ThreadPoolExecutor
cache = sys.argv[1]; Z = 6
X0, X1, Y0, Y1 = 5, 24, 1, 26
os.makedirs(cache, exist_ok=True)
def get(xy):
    x, y = xy; f = f"{cache}/{x}_{y}.png"
    if not os.path.exists(f):
        for t in range(6):
            try:
                r = requests.get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png", timeout=60); r.raise_for_status(); break
            except requests.RequestException:
                if t == 5: raise
                time.sleep(2*(t+1))
        open(f, "wb").write(r.content)
    a = np.asarray(Image.open(f).convert("RGB")).astype(np.float32)
    return xy, a[..., 0]*256 + a[..., 1] + a[..., 2]/256 - 32768
mos = np.zeros(((Y1-Y0)*256, (X1-X0)*256), np.float32)
with ThreadPoolExecutor(6) as ex:
    for (x, y), e in ex.map(get, [(x, y) for x in range(X0, X1) for y in range(Y0, Y1)]):
        mos[(y-Y0)*256:(y-Y0+1)*256, (x-X0)*256:(x-X0+1)*256] = e
R = 40075016.68/(256*2**Z); O = 20037508.34
src_t = Affine(R, 0, -O+X0*256*R, 0, -R, O-Y0*256*R)
lcc = CRS.from_proj4("+proj=lcc +lat_1=49 +lat_2=77 +lat_0=0 +lon_0=-95 +x_0=0 +y_0=0 +datum=NAD83 +units=m +no_defs")
dst_t = Affine(1000, 0, -2600000, 0, -1000, 10500000)
out = np.zeros((4800, 5700), np.float32)
reproject(mos, out, src_transform=src_t, src_crs=CRS.from_proj4("+proj=merc +a=6378137 +b=6378137 +lat_ts=0 +lon_0=0 +x_0=0 +y_0=0 +k=1 +units=m +nadgrids=@null +no_defs"), dst_transform=dst_t, dst_crs=lcc, resampling=Resampling.bilinear)
np.save(f"{cache}/dem_lcc.npy", out); print(out.min(), out.max(), (out == 0).mean())
