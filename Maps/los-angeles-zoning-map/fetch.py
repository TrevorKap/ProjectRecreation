"""Download LA City Planning zoning polygons (Zoning_CPA_v2) as GeoJSON."""
import json, urllib.request, urllib.parse, pathlib, concurrent.futures as cf

U = "https://services1.arcgis.com/tzwalEyxl2rpamKs/arcgis/rest/services/Zoning_CPA_v2/FeatureServer/0/query"
OUT = pathlib.Path(__file__).parent / "data" / "zoning.geojson"

def page(off):
    q = dict(where="1=1", outFields="ZONE_CLASS,USE_DISTRICT,CATEGORY,ZONE_CMPLT", outSR=4326,
             geometryPrecision=6, resultOffset=off, resultRecordCount=2000, orderByFields="OBJECTID", f="geojson")
    with urllib.request.urlopen(U + "?" + urllib.parse.urlencode(q), timeout=120) as r:
        return json.load(r)["features"]

n = json.load(urllib.request.urlopen(U + "?where=1%3D1&returnCountOnly=true&f=json"))["count"]
with cf.ThreadPoolExecutor(6) as ex:
    feats = [f for p in ex.map(page, range(0, n, 2000)) for f in p]
assert len(feats) == n, (len(feats), n)
OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
print(n, "features ->", OUT, OUT.stat().st_size // 1e6, "MB")
