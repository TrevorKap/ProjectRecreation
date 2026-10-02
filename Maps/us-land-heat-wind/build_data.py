"""Fetch a year (2017) of weekly contiguous-US surface air temperature + wind and pack them for the page.

Source (public, no auth): NASA POWER daily regional API (MERRA-2 reanalysis): T2M, U10M, V10M on its native 0.5 x 0.625 deg grid.
Output: data/frames.bin  (per frame: temp, u, v as uint8 grids)  +  data/meta.json
"""
import json, os, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import numpy as np
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "cache")
os.makedirs(CACHE, exist_ok=True)
YEAR, STEP = 2017, 7
LON_EDGES = [-126, -116, -106, -96, -86, -76, -66]
LAT_EDGES = [24, 34, 44, 50]
PARAMS = ("T2M", "U10M", "V10M")
T_RANGE = (-40, 45)      # degC, quantised to 1..255
UV_MAX = 12.0            # m/s clamp for daily-mean wind components
DLAT, DLON = 0.5, 0.625
dates, d = [], datetime(YEAR, 1, 1)
while d.year == YEAR:
    dates.append(d.strftime("%Y%m%d")); d += timedelta(days=STEP)


def tile(job):
    (la0, la1, lo0, lo1), p = job
    key = os.path.join(CACHE, f"{p}_{la0}_{lo0}.json")
    if os.path.exists(key):
        return json.load(open(key))
    for attempt in range(6):
        r = requests.get("https://power.larc.nasa.gov/api/temporal/daily/regional", timeout=300, params={
            "parameters": p, "community": "RE", "longitude-min": lo0, "longitude-max": lo1, "latitude-min": la0,
            "latitude-max": la1, "start": f"{YEAR}0101", "end": f"{YEAR}1231", "format": "JSON"})
        if r.status_code == 200:
            out = [[f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0], [f["properties"]["parameter"][p].get(x, -999) for x in dates]]
                   for f in r.json()["features"]]
            json.dump(out, open(key, "w"))
            return out
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"{p} {la0},{lo0}: {r.status_code} {r.text[:200]}")


if __name__ == "__main__":
    jobs = [((LAT_EDGES[i], LAT_EDGES[i + 1], LON_EDGES[j], LON_EDGES[j + 1]), p)
            for i in range(len(LAT_EDGES) - 1) for j in range(len(LON_EDGES) - 1) for p in PARAMS]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(tile, jobs))
    pts = {p: {} for p in PARAMS}
    for (_, p), rows in zip(jobs, res):
        for la, lo, v in rows:
            pts[p][(round(la, 3), round(lo, 3))] = v
    keys = sorted(pts["T2M"])
    lats = sorted({k[0] for k in keys}); lons = sorted({k[1] for k in keys})
    lat0, lon0 = lats[0], lons[0]
    ny, nx = int(round((lats[-1] - lat0) / DLAT)) + 1, int(round((lons[-1] - lon0) / DLON)) + 1
    print("grid", ny, "x", nx, "points", len(keys))
    A = np.full((len(dates), 3, ny, nx), np.nan)
    for pi, p in enumerate(PARAMS):
        for (la, lo), v in pts[p].items():
            A[:, pi, int(round((la - lat0) / DLAT)), int(round((lo - lon0) / DLON))] = np.where(np.array(v) <= -900, np.nan, v)
    print("missing share", float(np.isnan(A).mean()))
    A = np.nan_to_num(A, nan=0.0)
    out = bytearray(); tmin, tmax = 99, -99
    for fi in range(len(dates)):
        t = A[fi, 0]
        tmin, tmax = min(tmin, t.min()), max(tmax, t.max())
        tq = np.clip((t - T_RANGE[0]) / (T_RANGE[1] - T_RANGE[0]) * 254 + 1, 1, 255)
        uq, vq = (np.clip((A[fi, k] / UV_MAX * 0.5 + 0.5) * 255, 0, 255) for k in (1, 2))
        for a in (tq, uq, vq):
            out += np.round(a).astype(np.uint8).tobytes()
    open(os.path.join(HERE, "data", "frames.bin"), "wb").write(out)
    meta = dict(lon0=lon0, lat0=lat0, dlon=DLON, dlat=DLAT, nx=nx, ny=ny, t_range=T_RANGE, uv_max=UV_MAX,
                dates=[f"{x[:4]}-{x[4:6]}-{x[6:]}" for x in dates], temp_min=round(float(tmin), 1), temp_max=round(float(tmax), 1))
    json.dump(meta, open(os.path.join(HERE, "data", "meta.json"), "w"))
    print(len(dates), "frames,", len(out) / 1e6, "MB; temp", tmin, tmax)
