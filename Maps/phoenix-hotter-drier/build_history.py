"""One clear summer-afternoon Landsat surface-temperature pass of Phoenix for every year 1985-2024.

Source: Landsat Collection 2 Level-2 (Landsat 5, 7, 8, 9), path/row 037/037, via Microsoft Planetary Computer. For each year the scene
closest to 5 July (June 10 to August 31, under 10% cloud) is used; Landsat 7 only when no other sensor has a clear pass, because its
scan-line gaps cost pixels. Frames are block-averaged 4x4 on the same grid as build_data.py's lst frames.
Caveat found while building this: the absolute surface temperatures are NOT comparable across missions (Landsat 5 vs 8/9 overpass times,
calibration and product differences). On the chosen days Sky Harbor's air highs averaged 108.5 F in the first decade and 108.9 F in the last,
yet the metro-average surface temperature differs by ~8.6 C. So the frames are used for spatial pattern and city growth only, and the
change over time is carried by Sky Harbor's July mean daily high (NOAA RCC-ACIS), which has no sensor issue.
Outputs -> data/hist_frames.bin, data/hist_meta.json
"""
import json, os, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import numpy as np
import rasterio
os.environ["PROJ_LIB"] = os.path.join(os.path.dirname(rasterio.__file__), "proj_data")
import pystac_client, planetary_computer, requests
from PIL import Image
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds

W0, S0, E0, N0 = -112.30, 33.30, -111.80, 33.70
NX, NY, B = 1600, 1280, 4
T_RANGE = (10, 75)
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(tempfile.gettempdir(), "phx_microclimate_cache")
os.makedirs(CACHE, exist_ok=True)
DST = from_bounds(W0, S0, E0, N0, NX, NY)
UA = {"User-Agent": "30DayMappingChallenge-microclimate/1.0"}
CAT = "https://planetarycomputer.microsoft.com/api/stac/v1"


def nlcd(layer):
    p = os.path.join(CACHE, layer + ".tif")
    if not os.path.exists(p):
        r = requests.get("https://www.mrlc.gov/geoserver/mrlc_display/wms", headers=UA, timeout=600, params=dict(
            service="WMS", version="1.1.1", request="GetMap", layers=layer, styles="", srs="EPSG:4326",
            bbox=f"{W0},{S0},{E0},{N0}", width=NX, height=NY, format="image/geotiff"))
        r.raise_for_status(); open(p, "wb").write(r.content)
    return np.array(Image.open(p)).astype(np.float32)


def warp(href, resampling):
    with rasterio.open(href) as src:
        dst = np.zeros((NY, NX), np.float32)
        reproject(source=rasterio.band(src, 1), destination=dst, src_transform=src.transform, src_crs=src.crs,
                  dst_transform=DST, dst_crs="EPSG:4326", resampling=resampling)
    return dst


def scene(item_id):
    key = os.path.join(CACHE, f"hist_{item_id}.npy")
    if os.path.exists(key):
        return np.load(key)
    cat = pystac_client.Client.open(CAT, modifier=planetary_computer.sign_inplace)
    it = planetary_computer.sign(cat.get_collection("landsat-c2-l2").get_item(item_id))
    band = "lwir11" if "lwir11" in it.assets else "lwir"
    lw, qa = warp(it.assets[band].href, Resampling.bilinear), warp(it.assets["qa_pixel"].href, Resampling.nearest).astype(np.uint16)
    t = lw * 0.00341802 + 149.0 - 273.15
    t[(lw == 0) | ((qa & 0b11111) != 0)] = np.nan
    np.save(key, t)
    return t


def candidates(items, year):
    c = [i for i in items if i.datetime.year == year and i.id.split("_")[2] == "037037" and i.properties["eo:cloud_cover"] < 25
         and datetime(year, 6, 10, tzinfo=timezone.utc) <= i.datetime <= datetime(year, 8, 31, tzinfo=timezone.utc)]
    target = datetime(year, 7, 5, tzinfo=timezone.utc)
    return sorted(c, key=lambda i: (i.properties["platform"] == "landsat-7", abs((i.datetime - target).days)))   # Landsat 7 last: scan-line gaps


def load_year(args):
    year, items, land = args
    best = None
    for it in candidates(items, year):
        t = scene(it.id)
        frac = float((np.isfinite(t) & land).sum() / land.sum())
        if frac > .9:
            return it, t, frac
        if best is None or frac > best[2]:
            best = (it, t, frac)
    return best


if __name__ == "__main__":
    cat = pystac_client.Client.open(CAT, modifier=planetary_computer.sign_inplace)
    items = list(cat.search(collections=["landsat-c2-l2"], bbox=[W0, S0, E0, N0], datetime="1985-01-01/2024-12-31").items())
    water0 = nlcd("NLCD_2021_Land_Cover_L48") == 1
    with ThreadPoolExecutor(3) as ex:
        loaded = list(ex.map(load_year, [(y, items, ~water0) for y in range(1985, 2025)]))
    assert all(x is not None for x in loaded)
    chosen = [(y, x[0]) for y, x in zip(range(1985, 2025), loaded)]
    temps = [x[1] for x in loaded]

    canopy, imperv = nlcd("nlcd_tcc_conus_2021_v2021-4"), nlcd("NLCD_2021_Impervious_L48")
    water = nlcd("NLCD_2021_Land_Cover_L48") == 1
    land = ~water
    classes = {"Metro average": land, "Canopied (10%+)": (canopy >= 10) & land, "Bare and paved (60%+)": (canopy < 2) & (imperv >= 60) & land}
    out, years, dates, plat, series = bytearray(), [], [], [], {k: [] for k in classes}
    for (y, it), t in zip(chosen, temps):
        valid = np.isfinite(t) & land
        frac = valid.sum() / land.sum()
        assert frac > .7, (y, frac)
        m = {k: float(np.nanmean(t[c & valid])) for k, c in classes.items()}
        with np.errstate(all="ignore"):
            small = np.nanmean(t.reshape(NY // B, B, NX // B, B), axis=(1, 3))
        q = np.where(np.isfinite(small), np.clip((small - T_RANGE[0]) / (T_RANGE[1] - T_RANGE[0]) * 254 + 1, 1, 255), 0)
        out += np.round(q).astype(np.uint8).tobytes()
        years.append(y); dates.append(it.datetime.strftime("%Y-%m-%d")); plat.append(it.properties["platform"][-1])
        for k in classes: series[k].append(round(m[k], 1))
        print(y, dates[-1], "L" + plat[-1], f"valid {frac*100:.0f}%", {k: round(v, 1) for k, v in m.items()})
    r = requests.post("https://data.rcc-acis.org/StnData", timeout=120, json=dict(sid="USW00023183", sdate="1985-07-01", edate="2024-07-31", elems=[dict(name="maxt")]))
    r.raise_for_status()
    jul = {}
    for d, mx in r.json()["data"]:
        if d[5:7] == "07" and mx not in ("M", "T"):
            jul.setdefault(int(d[:4]), []).append(float(mx))
    air = [round(float(np.mean(jul[y])), 1) for y in years]
    slope, icpt = np.polyfit(np.array(years, float), np.array(air), 1)
    first, last = float(np.mean(air[:10])), float(np.mean(air[-10:]))
    print(f"Sky Harbor July mean high: first decade {first:.1f} F, last decade {last:.1f} F ({last-first:+.1f}); trend {slope*10:+.2f} F/decade")
    assert last > first + 1.0, "July highs should be at least 1 F warmer in the last decade"
    open(os.path.join(HERE, "data", "hist_frames.bin"), "wb").write(out)
    json.dump(dict(w=NX // B, h=NY // B, bbox=[W0, S0, E0, N0], t_range=T_RANGE, years=years, dates=dates, platform=plat, series=series, air_july_max=air,
                   trend=dict(slope=float(slope), icpt=float(icpt), first=round(first, 1), last=round(last, 1))),
              open(os.path.join(HERE, "data", "hist_meta.json"), "w"))
    print(len(years), "frames,", len(out) / 1e6, "MB")
