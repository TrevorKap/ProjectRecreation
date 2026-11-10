"""Join crime and poverty data to the constraint/opportunity model for story.html.

Inputs
  - data/grid.json, data/meta.json          the model (build_map.py)
  - data/story_points.json                   curated locations (survey suburbs, SAPS stations)
  - SAPS Police Recorded Crime Statistics 2024/2025, Murder: top 30 stations (p.17), typed in below
  - City of Cape Town 2024 Household Survey (open data, ArcGIS feature table, ~8,300 households, weighted)
  - City of Cape Town Official Planning Suburbs and Spatial Transformation Areas (open data)
Outputs -> data/story.json, data/uic.geojson, data/jobs.png

City services are fetched with curl because Python's certificate store rejects one of the City's chains here.
"""
import base64, json, math, os, subprocess, tempfile, urllib.parse
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
CACHE = os.path.join(tempfile.gettempdir(), "capetown_story_cache")
os.makedirs(CACHE, exist_ok=True)
CURL = r"C:\Windows\System32\curl.exe" if os.name == "nt" else "curl"
HS = "https://services6.arcgis.com/nyYfO9SxHU2ChQd9/arcgis/rest/services/2024_Household_Survey/FeatureServer/0/query"
ODP = "https://esapqa.capetown.gov.za/agsext/rest/services/Theme_Based"

# SAPS 2024/25 (Apr 2024-Mar 2025) murder, Cape Town stations in the national top 30: name -> (national rank, 2023/24, 2024/25)
SAPS = {"Delft": (2, 275, 264), "Nyanga": (3, 269, 252), "Mfuleni": (4, 257, 248), "Philippi East": (6, 165, 226),
        "Kraaifontein": (9, 165, 206), "Khayelitsha": (10, 209, 202), "Gugulethu": (11, 259, 198), "Harare": (12, 227, 183),
        "Mitchells Plain": (18, 145, 148), "Samora Machel": (29, 110, 121)}
WC_MURDERS, RSA_MURDERS = 4369, 24692        # SAPS 2024/25 murder totals, Western Cape and South Africa (p.16)
HUNGRY = {"Sometimes", "Often", "Always"}
LOW_INC = {" R1 - R400", " R401 - R800", " R801 - R1 600", " R1 601 - R3 200", "No income"}
MIN_N = 25                                      # suburbs with fewer interviews are drawn but left out of the comparisons


def fetch(name, url):
    p = os.path.join(CACHE, name)
    if not os.path.exists(p):
        subprocess.run([CURL, "-s", "--max-time", "300", url, "-o", p], check=True)
    return json.load(open(p, encoding="utf-8"))


def survey():
    p = os.path.join(CACHE, "household_survey_2024.json")
    if os.path.exists(p):
        return json.load(open(p))
    rows, off = [], 0
    fields = "suburb,dwellingtype,hunger_adult,hhincome,negevent_crime_violent,hhwgt"
    while True:
        q = urllib.parse.urlencode(dict(where="1=1", outFields=fields, resultOffset=off, resultRecordCount=2000, f="json"))
        subprocess.run([CURL, "-s", "--max-time", "300", f"{HS}?{q}", "-o", p + ".page"], check=True)
        j = json.load(open(p + ".page", encoding="utf-8"))
        feats = j["features"]; rows += [f["attributes"] for f in feats]; off += len(feats)
        if not feats or not j.get("exceededTransferLimit"):
            break
    json.dump(rows, open(p, "w"))
    return rows


def geojson(name, layer, fields, where="1=1"):
    feats, off = [], 0
    while True:
        q = urllib.parse.urlencode(dict(where=where, outFields=fields, outSR=4326, maxAllowableOffset=0.0002, geometryPrecision=5,
                                        resultOffset=off, resultRecordCount=1000, f="geojson"))
        j = fetch(f"{name}_{off}.json", f"{ODP}/{layer}/query?{q}")
        f = j.get("features", []); feats += f; off += len(f)
        if len(f) < 1000:
            return feats


def rings(geom):
    return [poly for poly in (geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]])]


def inside(lon, lat, geom):
    def in_ring(r):
        c = False
        for (x0, y0), (x1, y1) in zip(r, r[1:]):
            if (y0 > lat) != (y1 > lat) and lon < (x1 - x0) * (lat - y0) / (y1 - y0) + x0:
                c = not c
        return c
    return any(in_ring(p[0]) and not any(in_ring(h) for h in p[1:]) for p in rings(geom))


def centroid(feats):
    sx = sy = sa = 0.0
    for f in feats:
        for p in rings(f["geometry"]):
            r = p[0]
            for (x0, y0), (x1, y1) in zip(r, r[1:]):
                c = x0 * y1 - x1 * y0; sa += c; sx += (x0 + x1) * c; sy += (y0 + y1) * c
    return [round(sx / 3 / sa, 5), round(sy / 3 / sa, 5)]


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 111.32)


def wmean(vals, w):
    vals, w = np.asarray(vals, float), np.asarray(w, float)
    return float((vals * w).sum() / w.sum())


def wcorr(x, y, w):
    x, y, w = (np.asarray(v, float) for v in (x, y, w))
    mx, my = wmean(x, w), wmean(y, w)
    return float(((w * (x - mx) * (y - my)).sum()) / math.sqrt((w * (x - mx) ** 2).sum() * (w * (y - my) ** 2).sum()))


# ---------------------------------------------------------------- model grid
g = json.load(open(os.path.join(D, "grid.json"))); meta = json.load(open(os.path.join(D, "meta.json"), encoding="utf-8"))
W, H = g["w"], g["h"]; W0, S0, E0, N0 = g["bbox"]
dec = lambda k: np.frombuffer(base64.b64decode(g[k]), dtype=np.uint8).reshape(H, W)
land, cls = dec("land").astype(bool), dec("cls")
G = {k: dec(k).astype(float) for k in ("C", "O", "c_flood", "o_jobs", "o_transit")}
CELL = (E0 - W0) / W * 111.32 * math.cos(math.radians((N0 + S0) / 2)) * (N0 - S0) / H * 111.32


def sample(k, lon, lat, r=1):
    c, rw = int((lon - W0) / (E0 - W0) * W), int((N0 - lat) / (N0 - S0) * H)
    win, lw = G[k][rw - r:rw + r + 1, c - r:c + r + 1], land[rw - r:rw + r + 1, c - r:c + r + 1]
    return round(float(win[lw].mean()) / 100, 3) if lw.any() else None


stations = [(n, (a, b)) for n, a, b in meta["stations"]]
def nearest_rail(p):
    n, q = min(stations, key=lambda s: km(p, s[1])); return n, round(km(p, q), 1)


# ---------------------------------------------------------------- places
cur = json.load(open(os.path.join(D, "story_points.json"), encoding="utf-8"))
sub = geojson("suburbs", "ODP_SPLIT_5/FeatureServer/3", "OFC_SBRB_NAME")
sta = geojson("sta", "ODP_SPLIT_11/FeatureServer/20", "ZONE")
uic = [f for f in sta if f["properties"]["ZONE"] == "Urban Inner Core"]

saps = []
for n, (rank, prev, cur_m) in SAPS.items():
    if n in cur["saps_osm"]:
        p, approx = cur["saps_osm"][n], False
    else:
        p, approx = centroid([f for f in sub if f["properties"]["OFC_SBRB_NAME"] == cur["saps_area"][n]]), True
    rn, rk = nearest_rail(p)
    site = min(meta["sites"], key=lambda s: km(p, (s["lon"], s["lat"])))
    saps.append(dict(name=n, rank=rank, murders=cur_m, prev=prev, lon=p[0], lat=p[1], approx=approx,
                     jobs=sample("o_jobs", *p, r=4), flood=sample("c_flood", *p, r=4), rail=rn, rail_km=rk,
                     site=site["name"], site_rank=site["rank"], site_km=round(km(p, (site["lon"], site["lat"])), 1)))

# ---------------------------------------------------------------- survey -> suburbs
rows = survey()
by = {}
for r in rows:
    if r["suburb"]:
        by.setdefault(r["suburb"], []).append(r)
pts = []
for s, rs in by.items():
    loc = cur["survey_points"].get(s)
    if not loc:
        continue
    w = np.array([r["hhwgt"] for r in rs])
    ha = [(r["hunger_adult"] in HUNGRY, r["hhwgt"]) for r in rs if not str(r["hunger_adult"]).startswith("Not applicable")]
    inc = [(r["hhincome"] in LOW_INC, r["hhwgt"]) for r in rs if r["hhincome"] not in ("Don't know", "Refused", None)]
    pts.append(dict(name=s, lon=loc[0], lat=loc[1], n=len(rs), hh=round(float(w.sum())),
                    hunger=round(wmean(*zip(*ha)), 3) if ha else None,
                    lowinc=round(wmean(*zip(*inc)), 3) if inc else None,
                    violent=round(wmean([r["negevent_crime_violent"] == "Yes" for r in rs], w), 3),
                    informal=round(wmean([r["dwellingtype"] == "Informal settlement" for r in rs], w), 3),
                    jobs=sample("o_jobs", *loc, r=3), flood=sample("c_flood", *loc, r=3), rail_km=nearest_rail(loc)[1]))

allw = [r["hhwgt"] for r in rows]
city = dict(households=round(sum(allw)), n=len(rows), suburbs=len(by), placed=len(pts),
            hunger=round(wmean([r["hunger_adult"] in HUNGRY for r in rows if not str(r["hunger_adult"]).startswith("Not applicable")],
                               [r["hhwgt"] for r in rows if not str(r["hunger_adult"]).startswith("Not applicable")]), 3),
            violent=round(wmean([r["negevent_crime_violent"] == "Yes" for r in rows], allw), 3),
            informal=round(wmean([r["dwellingtype"] == "Informal settlement" for r in rows], allw), 3))

ok = [p for p in pts if p["n"] >= MIN_N and p["hunger"] is not None and p["jobs"] is not None]
ok.sort(key=lambda p: p["hunger"])
k = len(ok) // 3
def tier(ps):
    w = [p["hh"] for p in ps]
    return {f: round(wmean([p[f] for p in ps], w), 3) for f in ("hunger", "violent", "informal", "jobs", "flood", "rail_km")} | {"suburbs": len(ps)}
tiers = dict(low=tier(ok[:k]), high=tier(ok[-k:]))
corr = dict(hunger_violent=round(wcorr([p["hunger"] for p in ok], [p["violent"] for p in ok], [p["hh"] for p in ok]), 2),
            jobs_hunger=round(wcorr([p["jobs"] for p in ok], [p["hunger"] for p in ok], [p["hh"] for p in ok]), 2), suburbs=len(ok))

# ---------------------------------------------------------------- opportunity vs the City's own growth plan
img = Image.new("L", (W, H), 0); dr = ImageDraw.Draw(img)
for f in uic:
    for p in rings(f["geometry"]):
        dr.polygon([((x - W0) / (E0 - W0) * W, (N0 - y) / (N0 - S0) * H) for x, y in p[0]], fill=1)
uic_m = np.array(img, bool) & land
opp = land & ((cls == 2) | (cls == 3))
plan = dict(uic_km2=round(float(uic_m.sum() * CELL)), opp_km2=round(float(opp.sum() * CELL), 1),
            opp_in_uic_km2=round(float((opp & uic_m).sum() * CELL), 1))
hungry_pts = ok[-k:]
sites = []
for s in meta["sites"]:
    q = (s["lon"], s["lat"]); zone = next((f["properties"]["ZONE"] for f in sta if inside(*q, f["geometry"])), None)
    hp = min(hungry_pts, key=lambda p: km(q, (p["lon"], p["lat"])))
    sp = min(saps, key=lambda p: km(q, (p["lon"], p["lat"])))
    sites.append(dict(rank=s["rank"], name=s["name"], ha=s["ha"], zone=zone, rail_m=s["rail_m"], brt_m=s["brt_m"], c=s["c"],
                      hungry=hp["name"], hungry_km=round(km(q, (hp["lon"], hp["lat"])), 1),
                      saps=sp["name"], saps_km=round(km(q, (sp["lon"], sp["lat"])), 1)))
plan["sites_in_uic"] = sum(s["zone"] == "Urban Inner Core" for s in sites)

# rail stations inside the ten precincts' reach (within 3 km of the station or area centre)
walk = sorted({n for n, q in stations for p in saps if km(q, (p["lon"], p["lat"])) <= 3})
walk_pts = [[n, round(q[0], 5), round(q[1], 5)] for n, q in stations if n in walk]

json.dump(dict(saps=saps, murders=sum(s["murders"] for s in saps), wc_murders=WC_MURDERS, rsa_murders=RSA_MURDERS, survey=pts, city=city, tiers=tiers, corr=corr, plan=plan,
               sites=sites, walk=walk_pts, min_n=MIN_N),
          open(os.path.join(D, "story.json"), "w", encoding="utf-8"), indent=1)
json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": f["geometry"]} for f in uic]},
          open(os.path.join(D, "uic.geojson"), "w"), separators=(",", ":"))

# jobs raster (navy, alpha by score) for the "distance" chapter
j = G["o_jobs"] / 100
rgba = np.zeros((H, W, 4), np.uint8); rgba[..., :3] = (11, 36, 114); rgba[..., 3] = (np.clip(j, 0, 1) ** 0.8 * 210 * land).astype(np.uint8)
Image.fromarray(rgba).resize((W * 2, H * 2), Image.BILINEAR).save(os.path.join(D, "jobs.png"), optimize=True)

print("city", city); print("tiers", tiers); print("corr", corr); print("plan", plan)
for s in saps: print(s)
for s in sites: print(s)
print("rail stations near the ten:", len(walk_pts))
assert len(saps) == 10 and city["n"] > 8000, "inputs incomplete"
