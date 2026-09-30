import json, struct, random, sys, time
from shapely.geometry import Point, shape
from shapely.prepared import prep

t0 = time.time()
boundary = shape(json.load(open("data/houston_boundary.geojson"))["geometry"])
boundary_prep = prep(boundary)
bx0, by0, bx1, by1 = boundary.bounds

def parse_multi(year_str, sqft_str, buildcount):
    years = [y.strip() for y in year_str.split(",") if y.strip()]
    sqfts = [s.strip() for s in (sqft_str or "").split(",") if s.strip()]
    out = []
    if len(years) == len(sqfts) and len(years) > 0:
        pairs = zip(years, sqfts)
    else:
        # fallback: one building per year entry, sqft split evenly if available
        total_sqft = 0
        for s in sqfts:
            try: total_sqft += float(s)
            except: pass
        per = total_sqft / max(len(years), 1)
        pairs = [(y, per) for y in years]
    for y, s in pairs:
        try:
            yi = int(float(y))
            si = float(s)
        except:
            continue
        if 1800 <= yi <= 2026:
            out.append((yi, max(50, min(si, 20000))))
    return out

records = []  # (lon, lat, year, sqft)
n_in = 0
n_kept = 0
with open("data/parcels_raw.jsonl") as f:
    for line in f:
        n_in += 1
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        lon, lat = d.get("LONGITUDE"), d.get("LATITUDE")
        if lon is None or lat is None:
            continue
        if not (bx0 <= lon <= bx1 and by0 <= lat <= by1):
            continue
        if not boundary_prep.contains(Point(lon, lat)):
            continue
        for yi, si in parse_multi(d.get("YEAR_BUILT",""), d.get("IMPR_SQ_FT",""), d.get("BUILDCOUNT",1)):
            records.append((lon, lat, yi, si))
            n_kept += 1

print(f"read {n_in} raw rows -> {n_kept} buildings in city limits, {time.time()-t0:.1f}s", file=sys.stderr)

random.seed(42)
random.shuffle(records)
records.sort(key=lambda r: r[2])

years = [r[2] for r in records]
min_year, max_year = min(years), max(years)

buf = bytearray()
for lon, lat, yi, si in records:
    buf += struct.pack("<ffHH", lon, lat, yi, int(si))

with open("data/buildings.bin", "wb") as f:
    f.write(buf)

# per-year histogram
from collections import Counter
hist = Counter(years)
hist_arr = [hist.get(y, 0) for y in range(min_year, max_year+1)]

meta = {
    "count": len(records),
    "minYear": min_year,
    "maxYear": max_year,
    "histogram": hist_arr,
    "cityBounds": [bx0, by0, bx1, by1],
}
with open("data/meta.json", "w") as f:
    json.dump(meta, f)

print(f"DONE records={len(records)} years=[{min_year},{max_year}] bin_bytes={len(buf)}", file=sys.stderr)
