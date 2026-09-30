import urllib.request, urllib.parse, json, time, sys
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://geohwp.houstontx.gov/arcgis/rest/services/03_BaseData_External/Parcels_Historic/FeatureServer/13/query"
XMIN,YMIN,XMAX,YMAX = -95.909743,29.516282,-95.012637,30.155908
CELL = 0.015  # deg, ~1.5km
WHERE = "YEAR_BUILT IS NOT NULL AND YEAR_BUILT <> '0' AND LONGITUDE IS NOT NULL"

def query_cell(xmin, ymin, xmax, ymax, depth=0):
    bbox = {"xmin":xmin,"ymin":ymin,"xmax":xmax,"ymax":ymax,"spatialReference":{"wkid":4326}}
    params = {
        "where": WHERE,
        "outFields": "YEAR_BUILT,LONGITUDE,LATITUDE,IMPR_SQ_FT,BUILDCOUNT",
        "geometry": json.dumps(bbox),
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "resultRecordCount": 2000,
        "f": "json",
        "returnGeometry": "false",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                d = json.load(resp)
            break
        except Exception as e:
            if attempt == 2:
                print(f"FAIL cell ({xmin:.4f},{ymin:.4f}) depth={depth}: {e}", file=sys.stderr)
                return []
            time.sleep(1.5)
    feats = d.get("features", [])
    if d.get("exceededTransferLimit") and depth < 4:
        # subdivide into 4 quadrants
        mx, my = (xmin+xmax)/2, (ymin+ymax)/2
        results = []
        for qx0,qy0,qx1,qy1 in [(xmin,ymin,mx,my),(mx,ymin,xmax,my),(xmin,my,mx,ymax),(mx,my,xmax,ymax)]:
            results.extend(query_cell(qx0,qy0,qx1,qy1, depth+1))
        return results
    return [f["attributes"] for f in feats]

def frange(a, b, step):
    v = a
    out = []
    while v < b:
        out.append(v)
        v += step
    return out

cells = []
for x in frange(XMIN, XMAX, CELL):
    for y in frange(YMIN, YMAX, CELL):
        cells.append((x, y, min(x+CELL, XMAX), min(y+CELL, YMAX)))

print(f"total cells: {len(cells)}", file=sys.stderr)

count = 0
t_start = time.time()
with open("data/parcels_raw.jsonl", "w") as out, ThreadPoolExecutor(max_workers=16) as ex:
    futs = {ex.submit(query_cell, *c): c for c in cells}
    done_n = 0
    for fut in as_completed(futs):
        recs = fut.result()
        for r in recs:
            out.write(json.dumps(r) + "\n")
        count += len(recs)
        done_n += 1
        if done_n % 50 == 0:
            elapsed = time.time() - t_start
            print(f"cells {done_n}/{len(cells)} records={count} elapsed={elapsed:.0f}s", file=sys.stderr)

print(f"DONE total_records={count} elapsed={time.time()-t_start:.0f}s", file=sys.stderr)
