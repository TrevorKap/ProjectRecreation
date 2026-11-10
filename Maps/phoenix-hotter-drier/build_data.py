"""Build the data for the Phoenix hotter-and-drier story map.

Sources (all public, no auth):
  - Phoenix Sky Harbor daily max/min/precip 1948-2025, NOAA RCC-ACIS (GHCN USW00023183)
  - Arizona statewide annual mean temperature, precipitation and PDSI 1895-2025, NOAA NCEI Climate at a Glance (nClimDiv)
  - US Drought Monitor: weekly Arizona area by drought category 2000-2025 (stats API) and the early-June map of each year (polygons)
Outputs -> data/story.json, data/drought.json
"""
import json, os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = lambda n: os.path.join(HERE, "data", n)
CACHE = os.path.join(HERE, "data", "cache")
os.makedirs(CACHE, exist_ok=True)
AZ = (-115.2, 31.0, -108.6, 37.2)


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def phoenix():
    r = requests.post("https://data.rcc-acis.org/StnData", timeout=180, json=dict(
        sid="USW00023183", sdate="1948-01-01", edate="2025-12-31", elems=[dict(name="maxt"), dict(name="mint"), dict(name="pcpn")]))
    r.raise_for_status()
    rows = r.json()["data"]
    years = {}
    for d, mx, mn, pr in rows:
        y = int(d[:4]); a = years.setdefault(y, dict(n=0, hot110=0, warm_nights=0, summer_min=[], precip=0.0, trace_days=0))
        mx, mn = num(mx), num(mn)
        pr = 0.0 if pr == "T" else num(pr)
        if mx is None or mn is None:
            continue
        a["n"] += 1
        a["hot110"] += mx >= 110
        a["warm_nights"] += mn >= 90
        if d[5:7] in ("06", "07", "08"):
            a["summer_min"].append(mn)
        if pr:
            a["precip"] += pr
    out = []
    for y in sorted(years):
        a = years[y]
        if a["n"] < 350:     # skip incomplete years (2025 may be partial)
            continue
        out.append(dict(year=y, hot110=int(a["hot110"]), warm_nights=int(a["warm_nights"]), summer_min=round(float(np.mean(a["summer_min"])), 1), precip=round(a["precip"], 2)))
    return out


def ncei(param, scale="12"):
    r = requests.get(f"https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/statewide/time-series/2/{param}/{scale}/12/1895-2025.csv", timeout=60)
    r.raise_for_status()
    out = []
    for l in r.text.splitlines():
        if l[:2].isdigit() and "," in l:
            d, v = l.split(",")
            out.append([int(d[:4]), float(v)])
    return out


def usdm_stats():
    r = requests.get("https://usdmdataservices.unl.edu/api/StateStatistics/GetDroughtSeverityStatisticsByAreaPercent", timeout=120, headers={"Accept": "application/json"},
                     params=dict(aoi="04", startdate="1/1/2000", enddate="12/31/2025", statisticsType="2"))
    r.raise_for_status()
    rows = sorted(r.json(), key=lambda x: x["mapDate"])
    return [dict(d=x["mapDate"][:10], none=x["none"], d0=x["d0"], d1=x["d1"], d2=x["d2"], d3=x["d3"], d4=x["d4"]) for x in rows]


def june_tuesday(y):
    d = date(y, 6, 1)
    while d.weekday() != 1:
        d += timedelta(days=1)
    return d


def thin(ring, n=260):
    s = max(1, len(ring) // n)
    pts = ring[::s]
    if pts[-1] != ring[-1]:
        pts.append(ring[-1])
    return [[round(x, 3), round(y, 3)] for x, y in pts]


def usdm_map(y):
    d = june_tuesday(y); key = os.path.join(CACHE, f"usdm_{d:%Y%m%d}.json")
    if not os.path.exists(key):
        r = requests.get(f"https://droughtmonitor.unl.edu/data/json/usdm_{d:%Y%m%d}.json", timeout=300)
        r.raise_for_status()
        polys = {}
        for f in r.json()["features"]:
            g, dm = f["geometry"], f["properties"]["DM"]
            parts = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for p in parts:
                xs = [c[0] for c in p[0]]; ys = [c[1] for c in p[0]]
                if max(xs) < AZ[0] or min(xs) > AZ[2] or max(ys) < AZ[1] or min(ys) > AZ[3]:
                    continue
                polys.setdefault(str(dm), []).append([thin(r_) for r_ in p])
        json.dump(dict(date=str(d), polys=polys), open(key, "w"))
    return json.load(open(key))


if __name__ == "__main__":
    ph = phoenix()
    print("phoenix years", ph[0]["year"], ph[-1]["year"], len(ph))
    tavg, pcp, pdsi = ncei("tavg"), ncei("pcp"), ncei("pdsi", "1")   # PDSI is monthly: the December value is the year-end reading
    stats = usdm_stats()
    print("usdm weeks", len(stats))
    with ThreadPoolExecutor(3) as ex:
        maps = list(ex.map(usdm_map, range(2000, 2026)))
    json.dump({m["date"][:4]: m for m in maps}, open(OUT("drought.json"), "w"), separators=(",", ":"))

    def mean(rows, a, b, k=1):
        return float(np.mean([r[k] if isinstance(r, list) else r for r in rows if a <= (r[0] if isinstance(r, list) else 0) <= b]))
    early_t = np.mean([v for y, v in tavg if 1895 <= y <= 1950]); late_t = np.mean([v for y, v in tavg if 2000 <= y <= 2025])
    hot_a = np.mean([p["hot110"] for p in ph if 1948 <= p["year"] <= 1977]); hot_b = np.mean([p["hot110"] for p in ph if 1996 <= p["year"] <= 2025])
    wn_a = np.mean([p["warm_nights"] for p in ph if 1948 <= p["year"] <= 1977]); wn_b = np.mean([p["warm_nights"] for p in ph if 1996 <= p["year"] <= 2025])
    print(f"AZ mean temp 1895-1950 {early_t:.1f}F, 2000-2025 {late_t:.1f}F  (+{late_t-early_t:.1f})")
    print(f"PHX days>=110F per yr 1948-77 {hot_a:.1f} vs 1996-2025 {hot_b:.1f}; nights>=90F {wn_a:.1f} vs {wn_b:.1f}")
    pd_a = np.mean([v for y, v in pdsi if 1895 <= y <= 1999]); pd_b = np.mean([v for y, v in pdsi if 2000 <= y <= 2025])
    d1 = [100 - s["none"] - s["d0"] for s in stats]
    print(f"AZ PDSI 1895-1999 {pd_a:.2f} vs 2000-2025 {pd_b:.2f}; mean % area in D1+ 2000-2025 {np.mean(d1):.0f}")
    # the story rests on these; fail loudly if the data stops supporting each claim
    assert late_t > early_t + 1.0, "Arizona should be at least 1 F warmer in 2000-2025 than 1895-1950"
    assert hot_b > hot_a * 2, "Phoenix should have far more 110F days recently"
    assert wn_b > wn_a, "Phoenix should have more 90F nights recently"
    assert pd_b < pd_a, "Arizona should be drier by PDSI since 2000"
    canopy = json.load(open(os.path.join(HERE, "..", "_alternates", "microclimate-micro-neighborhoods", "data", "meta.json")))["canopy_effect"]
    json.dump(dict(canopy=dict(per10=round(canopy["ols_canopy_c_per_pct"] * 10, 2)), phoenix=ph, tavg=tavg, pcp=pcp, pdsi=pdsi, usdm=stats,
                   summary=dict(early_t=round(early_t, 1), late_t=round(late_t, 1), hot_a=round(hot_a, 1), hot_b=round(hot_b, 1), wn_a=round(wn_a, 1), wn_b=round(wn_b, 1),
                                pd_a=round(pd_a, 2), pd_b=round(pd_b, 2))), open(OUT("story.json"), "w"), separators=(",", ":"))
    print("done")
