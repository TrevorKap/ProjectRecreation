"""Pack a year (2017) of weekly Arizona temperature + wind, split by EPA Level III ecoregion, for the page.

Sources (public, no auth):
  - gridMET daily surface meteorology, ~4 km (U. Idaho THREDDS NetCDF subset): tmmx, tmmn, vs, th; every 7th day of 2017
  - EPA Level III ecoregions (the biome/climate divisions) and Census TIGERweb Arizona boundary
Output: data/frames.bin (per frame: temp, u, v as uint8 grids), data/meta.json, data/ecoregions.geojson, data/arizona.geojson
"""
import io, json, os
import numpy as np
import requests
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.io import netcdf_file
from scipy.ndimage import distance_transform_edt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = lambda n: os.path.join(HERE, "data", n)
BOX = dict(north=37.1, south=31.2, west=-115.0, east=-108.9)
VARS = dict(tmmx="daily_maximum_temperature", tmmn="daily_minimum_temperature", vs="daily_mean_wind_speed", th="daily_mean_wind_direction")
T_RANGE, UV_MAX = (-25, 45), 12.0
MISSING = 32767


def grid(ds):
    r = requests.get(f"https://thredds.northwestknowledge.net/thredds/ncss/agg_met_{ds}_1979_CurrentYear_CONUS.nc", timeout=300, params=dict(
        var=VARS[ds], timeStride=7, time_start="2017-01-01T00:00:00Z", time_end="2017-12-31T00:00:00Z", accept="netcdf", **BOX))
    r.raise_for_status()
    f = netcdf_file(io.BytesIO(r.content), mmap=False)
    v = f.variables[VARS[ds]]
    raw = v.data.astype(float)
    a = np.where(raw == MISSING, np.nan, raw * v.scale_factor + v.add_offset)
    return a, f.variables["lat"].data.astype(float), f.variables["lon"].data.astype(float), f.variables["day"].data


def fill(a):
    bad = np.isnan(a)
    if not bad.any():
        return a
    idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(idx)]


if __name__ == "__main__":
    tmx, lat, lon, day = grid("tmmx")
    tmn, *_ = grid("tmmn"); vs, *_ = grid("vs"); th, *_ = grid("th")
    temp = (tmx + tmn) / 2 - 273.15
    d = np.radians(th)
    u, v = -vs * np.sin(d), -vs * np.cos(d)                       # th = direction the wind blows FROM
    nt, ny, nx = temp.shape
    dates = [(np.datetime64("1900-01-01") + int(x)).astype(str) for x in day]
    print(nt, "frames", ny, "x", nx, dates[0], dates[-1])

    ov = "https://geodata.epa.gov/arcgis/rest/services/ORD/USEPA_Ecoregions_Level_III_and_IV/MapServer/11/query"
    eco = requests.get(ov, timeout=120, params=dict(where="STATE_NAME='Arizona'", outFields="US_L3NAME,NA_L1NAME", f="geojson", outSR=4326, maxAllowableOffset=0.01)).json()
    az = requests.get("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/0/query", timeout=60,
                      params=dict(where="STATE='04'", outFields="NAME", f="geojson", outSR=4326, maxAllowableOffset=0.003)).json()
    json.dump(eco, open(OUT("ecoregions.geojson"), "w")); json.dump(az, open(OUT("arizona.geojson"), "w"))

    dy, dx = abs(lat[1] - lat[0]), abs(lon[1] - lon[0])           # lat runs north -> south in the file
    tf = from_origin(lon[0] - dx / 2, lat[0] + dy / 2, dx, dy)
    inaz = rasterize([(az["features"][0]["geometry"], 1)], out_shape=(ny, nx), transform=tf, fill=0, dtype="uint8") == 1
    rid = rasterize([(f["geometry"], i) for i, f in enumerate(eco["features"])], out_shape=(ny, nx), transform=tf, fill=255, dtype="uint8")
    rid[~inaz] = 255

    regions = []
    LON, LAT = np.meshgrid(lon, lat)
    for i, f in enumerate(eco["features"]):
        m = rid == i
        regions.append(dict(name=f["properties"]["US_L3NAME"], share=float(m.sum() / inaz.sum()), lon=float(LON[m].mean()), lat=float(LAT[m].mean()),
                            t=[round(float(temp[k][m].mean()), 1) for k in range(nt)], ws=[round(float(vs[k][m].mean()), 1) for k in range(nt)]))
        print(f"{regions[-1]['name']:30s} share {regions[-1]['share']*100:4.1f}%  Jan {regions[-1]['t'][0]:5.1f}C  Jul {regions[-1]['t'][28]:5.1f}C")
    byn = {r["name"]: r for r in regions}
    assert sum(r["share"] for r in regions) > 0.98, "ecoregions should tile Arizona"
    # known climate: the low Sonoran desert runs far hotter in July than the high, forested AZ/NM Mountains
    assert byn["Sonoran Basin and Range"]["t"][28] > byn["Arizona/New Mexico Mountains"]["t"][28] + 5
    assert byn["Sonoran Basin and Range"]["t"][0] > byn["Colorado Plateaus"]["t"][0]

    out = bytearray(); tmin, tmax = 99, -99
    for k in range(nt):
        t_, u_, v_ = fill(temp[k])[::-1], fill(u[k])[::-1], fill(v[k])[::-1]    # flip to south -> north
        tmin, tmax = min(tmin, t_.min()), max(tmax, t_.max())
        tq = np.clip((t_ - T_RANGE[0]) / (T_RANGE[1] - T_RANGE[0]) * 254 + 1, 1, 255)
        uq, vq = (np.clip((c / UV_MAX * 0.5 + 0.5) * 255, 0, 255) for c in (u_, v_))
        for a in (tq, uq, vq):
            out += np.round(a).astype(np.uint8).tobytes()
    open(OUT("frames.bin"), "wb").write(out)
    meta = dict(lon0=float(lon[0]), lat0=float(lat[-1]), dlon=float(dx), dlat=float(dy), nx=nx, ny=ny, t_range=T_RANGE, uv_max=UV_MAX,
                dates=dates, regions=regions, temp_min=round(float(tmin), 1), temp_max=round(float(tmax), 1))
    json.dump(meta, open(OUT("meta.json"), "w"))
    print(len(out) / 1e6, "MB; temp", tmin, tmax)
