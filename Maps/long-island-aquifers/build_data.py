"""
Builds data/aquifers.geojson, data/contours.geojson, data/wells.geojson for the
Long Island aquifer map. All inputs are real USGS data.

1. USGS HA709 shapefiles (NY Water Science Center, "Long Island Hydrogeologic
   Datasets"): structure contours of each unit's upper surface, plus (INFER=29)
   the unit's mapped EXTENT line.
   - contours.geojson: the real contour lines (altitude in ft vs. sea level).
   - aquifers.geojson: extent polygons. The north edge of Lloyd and Magothy is
     the real USGS extent line. The rest of each polygon is the area covered by
     the unit's contour network (buffer-union, then smoothed); the southern edge
     is therefore the limit of USGS mapping offshore, not a geologic boundary.
2. USGS NWIS site service: active groundwater wells with their aquifer code.
"""
import io, json, os, urllib.parse, urllib.request, zipfile
import pyproj, shapefile
from shapely.geometry import LineString, MultiLineString, Polygon, Point, mapping
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, transform, unary_union

URL = "https://ny.water.usgs.gov/archived_files/projects/gisunit/Long_Island_HA709.zip"
RAW = "data/HA709/Long_Island_HA709"
EXTENT = 29  # INFER code for a unit's extent line
T = pyproj.Transformer.from_crs("EPSG:26918", "EPSG:4326", always_xy=True).transform

UNITS = {  # unit: (buffer m, label, north-cut)
    "Jameco": (1800, "Jameco aquifer", False),
    "Magothy": (2500, "Magothy aquifer", True),
    "Lloyd": (2500, "Lloyd aquifer", True),
}


def fetch_raw():
    if os.path.isdir(RAW):
        return
    req = urllib.request.Request(URL, headers={"User-Agent": "30DayMappingChallenge/1.0"})
    blob = urllib.request.urlopen(req, timeout=60).read()
    zipfile.ZipFile(io.BytesIO(blob)).extractall("data/HA709")


def read(unit):
    sf = shapefile.Reader(f"{RAW}/{unit}")
    contours, extent = [], []
    for shp, rec in zip(sf.shapes(), sf.records()):
        pts, parts = shp.points, list(shp.parts) + [len(shp.points)]
        for i in range(len(parts) - 1):
            seg = pts[parts[i]:parts[i + 1]]
            if len(seg) < 2:
                continue
            (extent if rec["INFER"] == EXTENT else contours).append((LineString(seg), rec["CONTOUR"]))
    return contours, extent


def north_cutter(extent_lines):
    """Polygon covering everything north of the real extent line (UTM meters)."""
    long_parts = [l for l in linemerge(unary_union(extent_lines)).geoms if l.length > 50000]
    long_parts.sort(key=lambda l: min(c[0] for c in l.coords))
    pts = []
    for l in long_parts:
        c = list(l.coords)
        if c[0][0] > c[-1][0]:
            c.reverse()
        pts += c
    return Polygon(pts + [(pts[-1][0], 5_200_000), (pts[0][0], 5_200_000)]).buffer(0)


def smooth(poly):
    return poly.buffer(5000).buffer(-5000).buffer(-1500).buffer(1500).simplify(150)


def feature(geom_utm, props):
    g = orient(transform(T, geom_utm), sign=-1.0)  # d3/mapbox-safe winding
    g = transform(lambda x, y, z=None: (round(x, 5), round(y, 5)), g)
    return {"type": "Feature", "geometry": mapping(g), "properties": props}


def wells():
    q = urllib.parse.urlencode({"format": "rdb", "bBox": "-74.2,40.45,-71.7,41.3", "siteType": "GW",
                                "siteStatus": "active", "siteOutput": "expanded"})
    req = urllib.request.Request("https://waterservices.usgs.gov/nwis/site/?" + q,
                                 headers={"User-Agent": "30DayMappingChallenge/1.0"})
    text = urllib.request.urlopen(req, timeout=120).read().decode("utf-8")
    lines = [l for l in text.split("\n") if l and not l.startswith("#")]
    head = lines[0].split("\t")
    ix = {n: i for i, n in enumerate(head)}
    out = []
    for row in lines[2:]:
        p = row.split("\t")
        try:
            lon, lat = float(p[ix["dec_long_va"]]), float(p[ix["dec_lat_va"]])
        except (ValueError, IndexError):
            continue
        code = p[ix["aqfr_cd"]] if len(p) > ix["aqfr_cd"] else ""
        unit = ("magothy" if code.startswith("211MAGT") else "lloyd" if code.startswith("211LLYD")
                else "jameco" if code.startswith("112JMCO") else "glacial" if code.startswith("112") else None)
        if not unit:
            continue
        depth = p[ix["well_depth_va"]] if len(p) > ix["well_depth_va"] else ""
        out.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                    "properties": {"unit": unit, "site": p[ix["station_nm"]].strip(),
                                   "depth_ft": float(depth) if depth else None}})
    return {"type": "FeatureCollection", "features": out}


def main():
    fetch_raw()
    aq, ct = [], []
    for unit, (buf, label, cut) in UNITS.items():
        contours, extent = read(unit)
        body = smooth(MultiLineString([l for l, _ in contours + extent]).buffer(buf))
        if body.geom_type != "Polygon":
            body = max(body.geoms, key=lambda p: p.area)
        body = Polygon(body.exterior.coords)
        if cut:
            body = body.difference(north_cutter([l for l, _ in extent])).simplify(150)
            if body.geom_type != "Polygon":
                body = max(body.geoms, key=lambda p: p.area)
        aq.append(feature(body, {"unit": unit.lower(), "label": label, "area_km2": round(body.area / 1e6),
                                 "n_contours": len(contours)}))
        for line, alt in contours:
            ct.append(feature(line.simplify(120), {"unit": unit.lower(), "alt_ft": alt,
                                                   "label": f"{alt:,} ft".replace("-", "\u2212")}))
        print(unit, round(body.area / 1e6), "km2,", len(contours), "contours")

    w = wells()
    # validation: how many wells sit inside the polygon of the unit they report?
    polys = {f["properties"]["unit"]: Polygon(f["geometry"]["coordinates"][0]) for f in aq}
    for u, poly in polys.items():
        pts = [Point(f["geometry"]["coordinates"]) for f in w["features"] if f["properties"]["unit"] == u]
        print(f"  {u}: {sum(poly.contains(p) for p in pts)}/{len(pts)} real wells inside polygon")

    for name, fc in (("aquifers", aq), ("contours", ct)):
        json.dump({"type": "FeatureCollection", "features": fc}, open(f"data/{name}.geojson", "w"))
    json.dump(w, open("data/wells.geojson", "w"))
    print("wells", len(w["features"]))


if __name__ == "__main__":
    main()
